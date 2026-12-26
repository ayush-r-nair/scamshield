import json
import platform
from collections import Counter
from pathlib import Path
from time import perf_counter
import numpy as np
import sklearn
import tldextract
from sklearn.calibration import calibration_curve
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, classification_report, confusion_matrix, log_loss)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from ml.features.url import FEATURE_NAMES, VERSION, InvalidURL, url_features
from ml.preprocessing.clean import METRICS, PRIVATE, save, sha
from ml.training.audit_url import CLASSES, assignments
from ml.features.hostname import HOST, RICH, hostname_features, host_text

SEED = 42
VIEWS = {"host": HOST, "full": FEATURE_NAMES}
LABELS = ["legitimate", "phishing"]
Batch = tuple[np.ndarray, np.ndarray]

def load_data(folder: Path, audit: dict, *, rich=False, final=False,
              evaluation_groups: list[str] | None = None,
              hosts: dict[str, list[str]] | None = None) -> tuple[Batch, Batch]:
    names = RICH if rich else FEATURE_NAMES
    evaluation = "test" if final else "validation"
    manifest, records = folder / "splits.csv", folder / "url.jsonl"
    if (sha(manifest) != audit["manifest_sha256"]
            or sha(records) != audit["cleaned_sha256"]["url"]
            or tldextract.__version__ != audit["suffix_package"]):
        raise ValueError("Phase 1 checksum or suffix package mismatch")
    parts = assignments(manifest)
    expected = audit["class_counts"]["url"]
    batches = {}
    seen = {}
    for part in ("train", evaluation):
        counts = expected[part]
        if set(counts) != set(CLASSES) or min(counts.values()) < 1:
            raise ValueError("Both URL classes required")
        size = sum(counts.values())
        batches[part] = (np.empty((size, len(names)), dtype=np.float32),
                         np.empty(size, dtype=np.int8))
        seen[part] = Counter()
    with records.open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            part = parts.pop(str(row["id"]), None)
            if part is None:
                raise ValueError("Unassigned or duplicate URL record")
            if part not in batches:
                continue
            if part == evaluation and evaluation_groups is not None:
                evaluation_groups.append(str(row["id"]))
            code = row["label"]
            index = seen[part].total()
            seen[part][code] += 1
            if seen[part][code] > expected[part].get(code, 0):
                raise ValueError("Unexpected URL class counts")
            try:
                features = (hostname_features if rich else url_features)(row["URL"])
            except InvalidURL as error:
                raise ValueError(f"Unavailable URL in {part}: {error}") from None
            if hosts is not None:
                hosts.setdefault(part, []).append(host_text(row["URL"]))
            x, y = batches[part]
            x[index] = [features[k] for k in names]
            # UCI code 0 is phishing. Make phishing the positive class for scoring.
            y[index] = int(CLASSES[code] == "phishing")
    if parts or any(seen[p] != expected[p] for p in batches):
        raise ValueError("Incomplete URL partitions")
    if evaluation_groups is not None:
        import csv
        with manifest.open(encoding="utf8", newline="") as stream:
            groups = {r["id"]: r["group"] for r in csv.DictReader(stream)
                      if r["dataset"] == "url" and r["split"] == evaluation}
        evaluation_groups[:] = [groups[key] for key in evaluation_groups]
    return batches["train"], batches[evaluation]

def candidates():
    yield "lr", make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=SEED))
    yield "rf", RandomForestClassifier(n_estimators=60, max_depth=12, min_samples_leaf=10,
                                       random_state=SEED, n_jobs=1)
    yield "hist", HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=15,
                                                  min_samples_leaf=30, early_stopping=False,
                                                  random_state=SEED)

def metrics(y: np.ndarray, scores: np.ndarray, threshold: float = .5) -> dict:
    predicted = (scores >= threshold).astype(int)
    matrix = confusion_matrix(y, predicted, labels=[0, 1])
    observed, means = calibration_curve(y, scores, n_bins=10)
    return dict(report=classification_report(y, predicted, labels=[0, 1], target_names=LABELS,
                                             output_dict=True, zero_division=0),
                confusion=matrix.tolist(), false_positive_rate=float(matrix[0, 1] / matrix[0].sum()),
                average_precision=float(average_precision_score(y, scores)),
                brier=float(brier_score_loss(y, scores)), log_loss=float(log_loss(y, scores)),
                calibration=dict(mean_score=means.tolist(), observed_fraction=observed.tolist()))

def synthetic_checks(model, names: tuple[str, ...]) -> dict:
    """Paired variations on reserved domains. No ground truth or performance claims."""
    hosts = ("www.example.org", "example.com", "portal.example.net", "shop-2.example.org")
    changes = {}
    for key, ending in (("base", ""), ("slash", "/"), ("path", "/products"),
                        ("query", "?page=2"), ("both", "/products?page=2")):
        rows = [url_features("https://" + host + ending) for host in hosts]
        x = np.array([[row[k] for k in names] for row in rows], dtype=np.float32)
        scores = model.predict_proba(x)[:, 1]
        if key == "base":
            base = scores
        changes[key] = dict(mean_score=float(scores.mean()),
                            max_abs_change=float(abs(scores - base).max()),
                            flips=int(((scores >= .5) != (base >= .5)).sum()))
    return dict(pairs_per_variant=len(hosts), variants=changes)

def compare(train: Batch, validation: Batch) -> dict:
    results = {}
    y = validation[1]
    sample = np.random.default_rng(SEED).choice(len(y), min(3000, len(y)), replace=False)
    if len(np.unique(y[sample])) < 2:
        raise ValueError("Importance sample lacks both classes")
    print("model       macroF1 precision recall  FPR     AP      Brier   fit_s", flush=True)
    with threadpool_limits(limits=1):
        for view, names in VIEWS.items():
            columns = [FEATURE_NAMES.index(k) for k in names]
            x_train, x_val = train[0][:, columns], validation[0][:, columns]
            for algorithm, model in candidates():
                name = f"{view}_{algorithm}"
                start = perf_counter()
                model.fit(x_train, train[1])
                fit = perf_counter() - start
                if list(model.classes_) != [0, 1]:
                    raise ValueError("Unexpected URL class order")
                start = perf_counter()
                scores = model.predict_proba(x_val)[:, 1]
                elapsed = perf_counter() - start
                result = metrics(y, scores)
                importance = permutation_importance(
                    model, x_val[sample], y[sample], scoring="average_precision",
                    n_repeats=3, random_state=SEED, n_jobs=1)
                result.update(fit_seconds=fit, batch_seconds=elapsed, features=names,
                              estimator=str(model), synthetic=synthetic_checks(model, names),
                              importance_n=len(sample),
                              mean_ap_drop=dict(zip(names, importance.importances_mean.tolist())))
                results[name] = result
                report = result["report"]
                fraud = report["phishing"]
                print(f"{name:11} {report['macro avg']['f1-score']:.4f}  "
                      f"{fraud['precision']:.4f}    {fraud['recall']:.4f}  "
                      f"{result['false_positive_rate']:.4f}  {result['average_precision']:.4f}  "
                      f"{result['brier']:.4f}  {fit:.2f}", flush=True)
    return results

if __name__ == "__main__":
    audit = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    print("Checking partitions and extracting offline features...", flush=True)
    train, validation = load_data(PRIVATE, audit)
    output = dict(partition="validation", seed=SEED, feature_version=VERSION, labels=LABELS,
                  positive_class="phishing", threshold=.5, source_codes=CLASSES,
                  manifest=audit["manifest_sha256"], url=audit["cleaned_sha256"]["url"],
                  train_n=len(train[1]), validation_n=len(validation[1]),
                  python=platform.python_version(), numpy=np.__version__,
                  sklearn=sklearn.__version__, suffix_package=tldextract.__version__,
                  results=compare(train, validation))
    save(METRICS / "url_validation.json", output)
    print("Saved artifacts/metrics/url_validation.json")
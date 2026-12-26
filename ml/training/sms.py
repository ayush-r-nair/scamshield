import csv
import hashlib
import json
import platform
from collections import Counter
from pathlib import Path
from time import perf_counter
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, classification_report, confusion_matrix, log_loss)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import FeatureUnion, make_pipeline
from sklearn.svm import LinearSVC
from threadpoolctl import threadpool_limits
from ml.sms_runtime import LABELS, decisions

SEED = 42
Batch = tuple[list[str], list[str], list[str]]

def load_data(folder: Path, audit: dict, *, final: bool = False) -> tuple[Batch, Batch]:
    evaluation = "test" if final else "validation"
    manifest, records = folder / "splits.csv", folder / "sms.jsonl"
    for path, expected in ((manifest, audit["manifest_sha256"]),
                           (records, audit["cleaned_sha256"]["sms"])):
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Phase 1 checksum mismatch for {path.name}")

    assignments, owners = {}, {}
    with manifest.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["dataset"] != "sms":
                continue
            key, group, part = row["id"], row["group"], row["split"]
            if not group or owners.setdefault(group, part) != part:
                raise ValueError("Missing or overlapping SMS group")
            if key in assignments or part not in ("train", "validation", "test"):
                raise ValueError("Invalid SMS assignment")
            assignments[key] = group, part

    batches: dict[str, Batch] = {p: ([], [], []) for p in ("train", evaluation)}
    with records.open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            group, part = assignments.pop(str(row["id"]))
            if part not in batches:
                continue
            texts, labels, groups = batches[part]
            if not row["TEXT"].strip() or row["label"] not in LABELS:
                raise ValueError("Invalid SMS record")
            texts.append(row["TEXT"])
            labels.append(row["label"])
            groups.append(group)
    if assignments or any(Counter(b[1]) != audit["class_counts"]["sms"][p]
                          for p, b in batches.items()):
        raise ValueError("Incomplete SMS partitions")
    return batches["train"], batches[evaluation]

def features(kind: str, char_range: tuple[int, int] = (3, 5)):
    word = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=15000)
    char = TfidfVectorizer(analyzer="char", ngram_range=char_range,
                           min_df=2, max_features=25000)
    return {"word": word, "char": char,
            "combined": FeatureUnion([("word", word), ("char", char)])}[kind]

def calibration_folds(train: Batch) -> list:
    splitter = StratifiedGroupKFold(3, shuffle=True, random_state=SEED)
    folds = list(splitter.split(*train))
    for fit, held in folds:
        for indices in (fit, held):
            if {train[1][i] for i in indices} != set(LABELS):
                raise ValueError("Missing class in calibration fold")
    return folds

def candidate(kind: str, algorithm: str, folds: list, *,
              c: float = 1.0, weight: str | None = None,
              char_range: tuple[int, int] = (3, 5)):
    classifier = {
        "nb": MultinomialNB(),
        "lr": LogisticRegression(max_iter=1000, random_state=SEED),
        "svm": LinearSVC(C=c, class_weight=weight, random_state=SEED, max_iter=5000),
    }[algorithm]
    pipeline = make_pipeline(features(kind, char_range), classifier)
    if algorithm == "svm":
        # Refit the vocabulary inside each fold as well as the classifier.
        return CalibratedClassifierCV(pipeline, cv=folds, method="sigmoid",
                                      ensemble=False, n_jobs=1)
    return pipeline

def evaluate(model, data: Batch) -> dict:
    texts, labels, groups = data
    if list(model.classes_) != LABELS:
        raise ValueError("Unexpected class order")
    start = perf_counter()
    probabilities = model.predict_proba(texts)
    elapsed = perf_counter() - start
    return score_predictions(probabilities, labels, groups, elapsed)


def score_predictions(probabilities: np.ndarray, labels: list[str], groups: list[str],
                      elapsed: float, threshold: float | None = None) -> dict:
    predicted = decisions(probabilities, threshold)
    target = np.asarray(labels) == "smishing"
    score = probabilities[:, LABELS.index("smishing")]
    report = classification_report(labels, predicted, labels=LABELS,
                                   output_dict=True, zero_division=0)
    # Resample whole template groups for a descriptive recall interval.
    _, index = np.unique(groups, return_inverse=True)
    positives = np.bincount(index, weights=target)
    hits = np.bincount(index, weights=target & (predicted == "smishing"))
    rng = np.random.default_rng(SEED)
    recalls = []
    for _ in range(1000):
        sample = rng.integers(len(hits), size=len(hits))
        total = positives[sample].sum()
        if total:
            recalls.append(hits[sample].sum() / total)
    return {
        "report": report,
        "confusion": confusion_matrix(labels, predicted, labels=LABELS).tolist(),
        "smishing_ap": float(average_precision_score(target, score)),
        "smishing_brier": float(brier_score_loss(target, score)),
        "recall_interval": np.quantile(recalls, [0.025, 0.975]).tolist(),
        "log_loss": float(log_loss(labels, probabilities, labels=LABELS)),
        "batch_seconds": elapsed,
    }

def compare(train: Batch, validation: Batch) -> dict:
    folds = calibration_folds(train)
    results = {}
    print("candidate       macroF1  smish_P smish_R AP      Brier   fit_s")
    with threadpool_limits(limits=1):
        for kind in ("word", "char", "combined"):
            for algorithm in ("nb", "lr", "svm"):
                name = f"{kind}_{algorithm}"
                model = candidate(kind, algorithm, folds)
                start = perf_counter()
                model.fit(*train[:2])
                duration = perf_counter() - start
                result = evaluate(model, validation)
                result["fit_seconds"] = duration
                results[name] = result
                report = result["report"]
                fraud = report["smishing"]
                print(f"{name:15} {report['macro avg']['f1-score']:.4f}   "
                      f"{fraud['precision']:.4f}  {fraud['recall']:.4f}  "
                      f"{result['smishing_ap']:.4f}  {result['smishing_brier']:.4f}  "
                      f"{duration:.2f}", flush=True)
                del model
    return results

if __name__ == "__main__":
    metrics = Path("artifacts/metrics")
    audit = json.loads((metrics / "splits.json").read_text(encoding="utf8"))
    train, validation = load_data(Path("data/processed"), audit)
    output = {"partition": "validation", "labels": LABELS, "seed": SEED,
              "manifest": audit["manifest_sha256"], "sms": audit["cleaned_sha256"]["sms"],
              "python": platform.python_version(), "sklearn": sklearn.__version__,
              "numpy": np.__version__, "results": compare(train, validation)}
    (metrics / "sms_validation.json").write_text(
        json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf8")
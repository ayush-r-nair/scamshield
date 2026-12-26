import json
import platform
from pathlib import Path
from time import perf_counter
import numpy as np
import sklearn
from threadpoolctl import threadpool_limits
from ml.training.sms import (LABELS, SEED, Batch, calibration_folds, candidate,
                             decisions, load_data, score_predictions)

# change one parameter at a time relative to the initial character SVM
VARIANTS = {
    "baseline": (1.0, None, (3, 5)),
    "stronger_reg": (0.5, None, (3, 5)),
    "weaker_reg": (2.0, None, (3, 5)),
    "balanced": (1.0, "balanced", (3, 5)),
    "shorter": (1.0, None, (2, 4)),
    "longer": (1.0, None, (4, 6)),
}
THRESHOLDS = (None, 0.40, 0.30)

def error_changes(actual: np.ndarray, baseline: np.ndarray, current: np.ndarray) -> dict:
    """Count changes on the same records without exporting text, IDs or scores."""
    fraud = actual == "smishing"
    before = baseline == "smishing"
    after = current == "smishing"
    return {
        "recovered": int((fraud & ~before & after).sum()),
        "new_misses": int((fraud & before & ~after).sum()),
        "new_false_alerts": int((~fraud & ~before & after).sum()),
        "removed_false_alerts": int((~fraud & before & ~after).sum()),
        "baseline_ham_misses_recovered": int((fraud & (baseline == "ham") & after).sum()),
    }

def experiment(train: Batch, validation: Batch) -> dict:
    folds = calibration_folds(train)
    texts, labels, groups = validation
    actual = np.asarray(labels)
    results = {}
    reference = None
    print("variant       rule    macroF1 precision recall missed_as_ham false_ham false_spam")
    with threadpool_limits(limits=1):
        for name, (c, weight, char_range) in VARIANTS.items():
            model = candidate("char", "svm", folds, c=c, weight=weight, char_range=char_range)
            start = perf_counter()
            model.fit(*train[:2])
            duration = perf_counter() - start
            if list(model.classes_) != LABELS:
                raise ValueError("Unexpected class order")
            start = perf_counter()
            probabilities = model.predict_proba(texts)
            elapsed = perf_counter() - start
            del model
            if name == "baseline":
                reference = decisions(probabilities)
            if reference is None:
                raise ValueError("Run baseline first")
            rules = {}
            for threshold in THRESHOLDS:
                rule = "argmax" if threshold is None else f"{threshold:.2f}"
                stats = score_predictions(probabilities, labels, groups, elapsed, threshold)
                stats["changes_vs_baseline"] = error_changes(
                    actual, reference, decisions(probabilities, threshold))
                rules[rule] = stats
                matrix = stats["confusion"]
                report = stats["report"]
                fraud = report["smishing"]
                print(f"{name:13} {rule:7} {report['macro avg']['f1-score']:.4f}  "
                      f"{fraud['precision']:.4f}    {fraud['recall']:.4f} "
                      f"{matrix[1][0]:8} {matrix[0][1]:13} {matrix[2][1]:10}", flush=True)
            results[name] = dict(C=c, class_weight=weight, ngram_range=char_range,
                                 fit_seconds=duration, rules=rules)
    return results

if __name__ == "__main__":
    metrics = Path("artifacts/metrics")
    audit = json.loads((metrics / "splits.json").read_text(encoding="utf8"))
    train, validation = load_data(Path("data/processed"), audit)
    output = dict(partition="validation", labels=LABELS, seed=SEED,
                  manifest=audit["manifest_sha256"], sms=audit["cleaned_sha256"]["sms"],
                  python=platform.python_version(), sklearn=sklearn.__version__,
                  numpy=np.__version__, results=experiment(train, validation))
    (metrics / "sms_tuning.json").write_text(
        json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf8")
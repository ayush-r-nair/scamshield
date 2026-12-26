import hashlib
import io
import json
import platform
from pathlib import Path
from time import perf_counter
import joblib
import numpy as np
import scipy
import sklearn
from threadpoolctl import threadpool_limits
from ml.sms_runtime import LABELS, THRESHOLD, VERSION, load_sms, predict_sms
from ml.training.sms import SEED, Batch, calibration_folds, candidate, load_data, score_predictions
from ml.evaluation.sms_report import render

PROBE = "Synthetic smoke check for SMS export"

def export(train: Batch, path: Path) -> tuple:
    model = candidate("char", "svm", calibration_folds(train), char_range=(2, 4))
    start = perf_counter()
    model.fit(*train[:2])
    fit_seconds = perf_counter() - start
    buffer = io.BytesIO()
    joblib.dump(dict(model=model, version=VERSION, threshold=THRESHOLD), buffer, compress=3)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    with path.open("xb") as stream:
        stream.write(payload)
    start = perf_counter()
    restored = load_sms(path, digest)
    loaded = perf_counter()
    first = predict_sms(restored, PROBE)
    first_ms = (perf_counter() - loaded) * 1000
    if first != predict_sms(model, PROBE):
        raise ValueError("SMS round-trip mismatch")
    np.testing.assert_allclose(model.predict_proba([PROBE]), restored.predict_proba([PROBE]))
    timings = []
    for _ in range(100):
        start_one = perf_counter()
        predict_sms(restored, PROBE)
        timings.append((perf_counter() - start_one) * 1000)
    return restored, dict(sha256=digest, bytes=len(payload), fit_seconds=fit_seconds,
                          load_ms=(loaded - start) * 1000, first_probe_ms=first_ms,
                          synthetic_warm_n=len(timings), warm_median_ms=float(np.median(timings)),
                          warm_p95_ms=float(np.percentile(timings, 95)))

def finalize(root: Path) -> None:
    metrics = root / "artifacts/metrics"
    models = root / "artifacts/models"
    path = models / f"{VERSION}.joblib"
    report = metrics / f"{VERSION}.json"
    if path.exists() or report.exists():
        raise FileExistsError("SMS v1 already started. Inspect existing files before proceeding.")
    audit = json.loads((metrics / "splits.json").read_text(encoding="utf8"))
    tuning = json.loads((metrics / "sms_tuning.json").read_text(encoding="utf8"))
    chosen = tuning["results"]["shorter"]
    if (tuning["partition"] != "validation" or tuning["seed"] != SEED
            or tuning["labels"] != LABELS or tuning["sklearn"] != sklearn.__version__
            or tuning["manifest"] != audit["manifest_sha256"]
            or tuning["sms"] != audit["cleaned_sha256"]["sms"]
            or chosen["ngram_range"] != [2, 4] or chosen["C"] != 1
            or chosen["class_weight"] is not None or f"{THRESHOLD:.2f}" not in chosen["rules"]):
        raise ValueError("Frozen SMS configuration or data differs from tuning")
    train, test = load_data(root / "data/processed", audit, final=True)
    models.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=1):
        model, metadata = export(train, path)
        texts, labels, groups = test
        start = perf_counter()
        probabilities = model.predict_proba(texts)
        scores = score_predictions(probabilities, labels, groups, perf_counter() - start, THRESHOLD)
    result = dict(version=VERSION, partition="test", labels=LABELS, threshold=THRESHOLD,
                  seed=SEED, manifest=audit["manifest_sha256"], sms=audit["cleaned_sha256"]["sms"],
                  train_n=len(train[0]), test_n=len(labels), artifact=metadata, scores=scores,
                  python=platform.python_version(), sklearn=sklearn.__version__,
                  numpy=np.__version__, scipy=scipy.__version__, joblib=joblib.__version__,
                  cpu=platform.processor(), system=platform.system(), thread_limit=1,
                  features="char TF-IDF 2-4, min_df=2, max_features=25000",
                  classifier="LinearSVC C=1, unweighted, sigmoid StratifiedGroupKFold(3)")
    with report.open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(f"Saved {path} and {report}")
    render(report)

if __name__ == "__main__":
    finalize(Path("."))
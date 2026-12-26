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
from ml.email_runtime import THRESHOLD, VERSION, load_email, predict_email
from ml.evaluation.email_report import render
from ml.evaluation.url_report import interval
from ml.training.email import SEED, evaluate, load, make

PROBE = ("Synthetic check", "This is a synthetic local message for model verification.")

def export(model, path: Path):
    buffer = io.BytesIO()
    joblib.dump(dict(model=model, version=VERSION, threshold=THRESHOLD,
                     sklearn=sklearn.__version__), buffer, compress=3)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    with path.open("xb") as stream:
        stream.write(payload)
    start = perf_counter()
    restored = load_email(path, digest)
    loaded = perf_counter()
    prediction = predict_email(restored, *PROBE)
    first_ms = (perf_counter() - loaded) * 1000
    if prediction != predict_email(model, *PROBE):
        raise ValueError("Email model round-trip mismatch")
    timings = []
    for _ in range(100):
        before = perf_counter()
        predict_email(restored, *PROBE)
        timings.append((perf_counter() - before) * 1000)
    return restored, dict(sha256=digest, bytes=len(payload), load_ms=(loaded-start)*1000,
                          first_ms=first_ms, median_ms=float(np.median(timings)),
                          p95_ms=float(np.percentile(timings, 95)), synthetic_warm_n=len(timings))

def finalize(root: Path, selected: str):
    folder = root / "artifacts/metrics"
    path = root / "artifacts/models" / f"{VERSION}.joblib"
    report = folder / f"{VERSION}.json"
    if path.exists() or report.exists():
        raise FileExistsError("Email v1 already started. Inspect existing files.")
    audit = json.loads((folder / "email_splits.json").read_text(encoding="utf8"))
    tuning = json.loads((folder / "email_validation.json").read_text(encoding="utf8"))
    if (tuning["partition"] != "validation" or tuning["sha256"] != audit["sha256"]
            or tuning["seed"] != SEED or tuning["threshold"] != THRESHOLD
            or tuning["sklearn"] != sklearn.__version__ or selected not in tuning["results"]):
        raise ValueError("Email configuration or data mismatch")
    train, test = load(root / "data/processed/email_v1.jsonl", audit, final=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    kind, algorithm = selected.split("_")
    with threadpool_limits(limits=1):
        model = make(kind, algorithm, train)
        start = perf_counter()
        model.fit(*train[:2])
        fit = perf_counter() - start
        restored, metadata = export(model, path)
        metadata["fit_seconds"] = fit
        scores, values = evaluate(restored, test)
    scores["recall_interval"] = interval(test[2], np.asarray(test[1]), values, THRESHOLD)
    output = dict(version=VERSION, partition="test", labels=["legitimate", "phishing"],
                  positive_class=1, threshold=THRESHOLD, candidate=selected, seed=SEED,
                  split_sha256=audit["sha256"], train_n=len(train[1]), test_n=len(test[1]),
                  test_groups=len(set(test[2])), artifact=metadata, scores=scores,
                  python=platform.python_version(), cpu=platform.processor(), system=platform.system(),
                  sklearn=sklearn.__version__, numpy=np.__version__, scipy=scipy.__version__,
                  joblib=joblib.__version__, model_type=type(model).__name__,
                  features="word TF-IDF 1-2, min_df=2, max_features=15000",
                  classifier="LinearSVC C=1, sigmoid, StratifiedGroupKFold(3)")
    with report.open("x", encoding="utf8") as stream:
        json.dump(output, stream, indent=2, allow_nan=False)
    render(report)

if __name__ == "__main__":
    finalize(Path("."), "word_svm")
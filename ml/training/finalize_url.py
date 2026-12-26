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
from ml.evaluation.url_report import interval, render
from ml.training.url import LABELS, SEED, load_data, metrics
from ml.training.url_chars import pipeline
from ml.url_runtime import THRESHOLD, VERSION, load_url, predict_url

PROBE = "https://www.example.org/products?id=2"

def export(model, path: Path):
    buffer = io.BytesIO()
    joblib.dump(dict(model=model, version=VERSION, threshold=THRESHOLD,
                     sklearn=sklearn.__version__), buffer, compress=3)
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).hexdigest()
    with path.open("xb") as stream:
        stream.write(payload)
    start = perf_counter()
    restored = load_url(path, digest)
    loaded = perf_counter()
    prediction = predict_url(restored, PROBE)
    first_ms = (perf_counter() - loaded) * 1000
    if prediction != predict_url(model, PROBE) or prediction != predict_url(restored, "http://example.org"):
        raise ValueError("URL round-trip or hostname invariance failure")
    timings = []
    for _ in range(100):
        start_one = perf_counter()
        predict_url(restored, PROBE)
        timings.append((perf_counter() - start_one) * 1000)
    return restored, dict(sha256=digest, bytes=len(payload), load_ms=(loaded-start)*1000,
                          first_ms=first_ms, median_ms=float(np.median(timings)),
                          p95_ms=float(np.percentile(timings, 95)), synthetic_warm_n=len(timings))

def finalize(root: Path):
    folder = root / "artifacts/metrics"
    path = root / "artifacts/models" / f"{VERSION}.joblib"
    report = folder / f"{VERSION}.json"
    if path.exists() or report.exists():
        raise FileExistsError("URL v1 already started. Inspect existing files.")
    audit = json.loads((folder / "splits.json").read_text(encoding="utf8"))
    tuning = json.loads((folder / "url_chars.json").read_text(encoding="utf8"))
    model = pipeline()
    if (tuning["manifest"] != audit["manifest_sha256"] or tuning["seed"] != SEED
            or tuning["url"] != audit["cleaned_sha256"]["url"] or tuning["pipeline"] != str(model)
            or tuning["sklearn"] != sklearn.__version__ or tuning["partition"] != "validation"
            or f"{THRESHOLD:.2f}" not in tuning["rules"]):
        raise ValueError("URL selection mismatch")
    path.parent.mkdir(parents=True, exist_ok=True)
    hosts, groups = {}, []
    train, test = load_data(root / "data/processed", audit, final=True, hosts=hosts,
                            evaluation_groups=groups)
    with threadpool_limits(limits=1):
        start = perf_counter()
        model.fit(hosts["train"], train[1])
        fit = perf_counter() - start
        restored, metadata = export(model, path)
        metadata["fit_seconds"] = fit
        start = perf_counter()
        scores = restored.predict_proba(hosts["test"])[:, 1]
        batch = perf_counter() - start
    result = metrics(test[1], scores, THRESHOLD)
    result.update(batch_seconds=batch, recall_interval=interval(groups, test[1], scores, THRESHOLD))
    output = dict(version=VERSION, partition="test", labels=LABELS, threshold=THRESHOLD,
                  positive_class="phishing", source_codes={"0": "phishing", "1": "legitimate"},
                  seed=SEED, manifest=tuning["manifest"], url=tuning["url"], pipeline=str(model),
                  train_n=len(train[1]), test_n=len(test[1]), test_groups=len(set(groups)),
                  artifact=metadata, scores=result, cpu=platform.processor(), system=platform.system(),
                  sklearn=sklearn.__version__, numpy=np.__version__, python=platform.python_version(),
                  scipy=scipy.__version__, joblib=joblib.__version__, suffix_package=audit["suffix_package"],
                  description="Hostname character TF-IDF (2–4, up to 30,000 terms) and logistic regression (C=2).")
    with report.open("x", encoding="utf8") as stream:
        json.dump(output, stream, indent=2, allow_nan=False)
    render(report)

if __name__ == "__main__":
    finalize(Path("."))
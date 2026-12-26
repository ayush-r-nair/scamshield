import hashlib
import json
import pytest
import sklearn
from ml.sms_runtime import LABELS, load_sms, predict_sms
from ml.training.finalize_sms import finalize

def test_synthetic_finalization(tmp_path, monkeypatch):
    data = tmp_path / "data/processed"
    metrics = tmp_path / "artifacts/metrics"
    data.mkdir(parents=True)
    metrics.mkdir(parents=True)
    rows, manifest = [], ["dataset,id,group,split"]
    for i, part in enumerate(["train"] * 12 + ["validation", "test"]):
        for label in LABELS:
            key = len(rows)
            rows.append(json.dumps(dict(id=key, label=label, TEXT=f"syntheticprobe {label} {i}")))
            manifest.append(f"sms,{key},group{i},{part}")

    def save(name, lines):
        payload = "\n".join(lines).encode()
        (data / name).write_bytes(payload)
        return hashlib.sha256(payload).hexdigest()

    counts = {"train": dict.fromkeys(LABELS, 12), "test": dict.fromkeys(LABELS, 1)}
    audit = dict(manifest_sha256=save("splits.csv", manifest),
                 cleaned_sha256={"sms": save("sms.jsonl", rows)}, class_counts={"sms": counts})
    (metrics / "splits.json").write_text(json.dumps(audit))
    chosen = dict(ngram_range=[2, 4], C=1, class_weight=None, rules={"0.30": {}})
    tuning = dict(partition="validation", seed=42, labels=LABELS, sklearn=sklearn.__version__,
                  sms=audit["cleaned_sha256"]["sms"], manifest="wrong", results={"shorter": chosen})
    (metrics / "sms_tuning.json").write_text(json.dumps(tuning))
    with pytest.raises(ValueError, match="differs"):
        finalize(tmp_path)
    tuning["manifest"] = audit["manifest_sha256"]
    (metrics / "sms_tuning.json").write_text(json.dumps(tuning))
    finalize(tmp_path)
    report = (metrics / "sms-v1.json").read_text()
    result = json.loads(report)
    assert "syntheticprobe" not in report
    assert result["test_n"] == 3 and result["threshold"] == .30
    assert (metrics / "sms-v1.png").read_bytes().startswith(b"\x89PNG")
    assert "Held-out results on 3" in (metrics / "sms-v1.md").read_text(encoding="utf8")
    with pytest.raises(FileExistsError):
        finalize(tmp_path)
    path = tmp_path / "artifacts/models/sms-v1.joblib"
    digest = result["artifact"]["sha256"]
    model = load_sms(path, digest)
    for bad in (" ", "a" * 10001):
        with pytest.raises(ValueError):
            predict_sms(model, bad)
    path.write_bytes(b"corrupt")
    monkeypatch.setattr("joblib.load", lambda *_: pytest.fail("unsafe load"))
    with pytest.raises(ValueError, match="integrity"):
        load_sms(path, digest)
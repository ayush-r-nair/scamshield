import json
import pytest
import sklearn
import tldextract
from ml.features.hostname import RICH, hostname_features
from ml.features.url import InvalidURL
from ml.preprocessing.clean import sha
from ml.training.finalize_url import finalize
from ml.training.url import load_data
from ml.training.url_chars import compare, pipeline
from ml.training.tune_url import tune
from ml.url_runtime import load_url, predict_url

def test_synthetic_hostname():
    features = hostname_features("https://a23b.example.org/")
    assert tuple(features) == RICH and len(RICH) == 17
    assert features["digit_run"] == features["transitions"] == 2
    assert features["max_subdomain"] == 4
    assert features == hostname_features("http://a23b.example.org/path?x=2")

def test_synthetic_export(tmp_path, monkeypatch):
    data = tmp_path / "data/processed"
    metrics = tmp_path / "artifacts/metrics"
    data.mkdir(parents=True)
    metrics.mkdir(parents=True)
    manifest = ["dataset,id,group,split"]
    rows, counts = [], {}
    for part, n in (("train", 36), ("validation", 8), ("test", 9)):
        counts[part] = {"0": n, "1": n}
        for i in range(n):
            for code, stem in (("0", "red"), ("1", "green")):
                key = len(rows)
                manifest.append(f"url,{key},g{key},{part}")
                rows.append(json.dumps(dict(id=key, label=code, URL=f"https://{stem}{key}.example/")))
    (data / "splits.csv").write_text("\n".join(manifest))
    (data / "url.jsonl").write_text("\n".join(rows))
    audit = dict(manifest_sha256=sha(data / "splits.csv"), class_counts={"url": counts},
                 cleaned_sha256={"url": sha(data / "url.jsonl")}, suffix_package=tldextract.__version__)
    (metrics / "splits.json").write_text(json.dumps(audit))
    hosts = {}
    train, val = load_data(data, audit, rich=True, hosts=hosts)
    assert set(hosts) == {"train", "validation"} and len(tune(train, val)) == 12
    tuning = dict(manifest=audit["manifest_sha256"], url=audit["cleaned_sha256"]["url"],
                  seed=42, partition="validation", sklearn=sklearn.__version__, pipeline=str(pipeline()),
                  **compare(pipeline(), train, val, hosts))
    (metrics / "url_chars.json").write_text(json.dumps(tuning))
    finalize(tmp_path)
    result = json.loads((metrics / "url-v1.json").read_text())
    assert result["test_n"] == result["test_groups"] == 18
    assert (metrics / "url-v1.png").is_file() and (metrics / "url-v1.md").is_file()
    with pytest.raises(FileExistsError):
        finalize(tmp_path)
    path = tmp_path / "artifacts/models/url-v1.joblib"
    digest = result["artifact"]["sha256"]
    model = load_url(path, digest)
    with pytest.raises(InvalidURL):
        predict_url(model, "missing")
    label, score = predict_url(model, "https://red.example/")
    assert (label == "phishing") == (score >= .30)
    path.write_bytes(b"invalid")
    monkeypatch.setattr("joblib.load", lambda *_: pytest.fail("unsafe load"))
    with pytest.raises(ValueError, match="integrity"):
        load_url(path, digest)
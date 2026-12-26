import json
import pytest
import sklearn
from ml.email_runtime import load_email, predict_email
from ml.features.email import InvalidEmail, email_text
from ml.preprocessing.email import keys, prepare
from ml.training.email import compare, load
from ml.training.finalize_email import finalize

def synthetic_rows():
    for i in range(60):
        source, word = ("nazario", "verify") if i % 2 else ("enron", "meeting")
        name = chr(97 + i // 26) + chr(97 + i % 26)
        yield i, dict(source=source, label=str(i % 2), subject="", body=word + " " + name)

def test_email_fields():
    assert email_text("Nazario [URL]", "X-Spam: marker\nHi a@example.org https://example.org/") == "hi"
    for value in ("", "[URL]", "x" * 100001, "a\x00"):
        with pytest.raises(InvalidEmail):
            email_text("", value)

def test_email_synthetic_comparison(tmp_path):
    rows = list(synthetic_rows())
    rows.extend([(60, dict(rows[0][1], label="1")),
                 (61, rows[1][1]), (62, dict(rows[2][1], label="1", source="nazario"))])
    path = tmp_path / "emails.jsonl"
    audit = prepare(rows, keys("", "meeting aa"), path)
    assert audit["excluded"]["source_or_label"] == 1
    assert audit["excluded"]["conflicting_representatives"] == 1
    assert audit["excluded"]["legacy_overlap"] == 1
    train, val = load(path, audit)
    _, test = load(path, audit, final=True)
    assert set(train[2]).isdisjoint(val[2] + test[2])
    assert set(val[2]).isdisjoint(test[2])
    results = compare(train, val)
    assert len(results) == 9
    json.dumps(results, allow_nan=False)
    path.write_text("invalid")
    with pytest.raises(ValueError, match="integrity"):
        load(path, audit)

def test_email_export(tmp_path, monkeypatch):
    folder = tmp_path / "artifacts/metrics"
    folder.mkdir(parents=True)
    data = tmp_path / "data/processed"
    data.mkdir(parents=True)
    rows = list(synthetic_rows())
    for i in range(0, 60, 4):
        rows[i][1]["source"] = "spamassassin"
    audit = prepare(rows, set(), data / "email_v1.jsonl")
    (folder / "email_splits.json").write_text(json.dumps(audit))
    tuning = dict(partition="validation", sha256=audit["sha256"], seed=42,
                  threshold=.5, sklearn=sklearn.__version__, results={"word_svm": {}})
    (folder / "email_validation.json").write_text(json.dumps(tuning))
    finalize(tmp_path, "word_svm")
    with pytest.raises(FileExistsError):
        finalize(tmp_path, "word_svm")
    output = json.loads((folder / "email-v1.json").read_text())
    digest = output["artifact"]["sha256"]
    path = tmp_path / "artifacts/models/email-v1.joblib"
    model = load_email(path, digest)
    label, score = predict_email(model, "", "Synthetic probe")
    assert (score >= .5) == (label == "phishing")
    assert (folder / "email-v1.png").is_file()
    with pytest.raises(InvalidEmail):
        predict_email(model, "", "")
    path.write_bytes(b"invalid")
    monkeypatch.setattr("joblib.load", lambda *_: pytest.fail("unsafe load"))
    with pytest.raises(ValueError, match="integrity"):
        load_email(path, digest)
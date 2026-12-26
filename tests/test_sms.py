import hashlib
import json
import numpy as np
import pytest
from ml.training.sms import LABELS, calibration_folds, candidate, compare, decisions, load_data
from ml.training.tune_sms import error_changes, experiment

def test_alert_override_and_paired_errors():
    scores = np.array([[.6, .4, 0], [.32, .35, .33], [.2, .29, .51]])
    assert decisions(scores).tolist() == LABELS
    assert decisions(scores, .4).tolist() == ["smishing", "smishing", "spam"]
    actual = np.array(["smishing", "smishing", "ham", "spam"])
    before = np.array(["ham", "smishing", "ham", "smishing"])
    after = np.array(["smishing", "spam", "smishing", "spam"])
    assert error_changes(actual, before, after) == dict(
        recovered=1, new_misses=1, new_false_alerts=1, removed_false_alerts=1,
        baseline_ham_misses_recovered=1)

def test_synthetic_comparison():
    labels = LABELS * 18
    groups = [str(i // 6) for i in range(len(labels))]
    train = ([f"synthetic {label} item {i}" for i, label in enumerate(labels)],
             labels, groups)
    validation = ([f"unseenmarker {label}" for label in LABELS], LABELS, list("abc"))
    folds = calibration_folds(train)
    for fit, held in folds:
        assert {groups[i] for i in fit}.isdisjoint(groups[i] for i in held)
    pipeline = candidate("word", "lr", folds).fit(*train[:2])
    assert "unseenmarker" not in pipeline[0].vocabulary_
    results = compare(train, validation)
    assert len(results) == 9
    json.dumps(results, allow_nan=False)
    for metrics in results.values():
        assert [sum(row) for row in metrics["confusion"]] == [1, 1, 1]
        assert 0 <= metrics["smishing_brier"] <= 1

    tuned = experiment(train, validation)
    assert len(tuned) == 6
    assert "unseenmarker" not in json.dumps(tuned, allow_nan=False)
    baseline = tuned["baseline"]["rules"]["argmax"]
    assert baseline["report"] == results["char_svm"]["report"]
    assert not any(baseline["changes_vs_baseline"].values())
    for variant in tuned.values():
        rules = variant["rules"]
        assert list(rules) == ["argmax", "0.40", "0.30"]
        hits = [rule["confusion"][1][1] for rule in rules.values()]
        assert hits == sorted(hits)

def test_synthetic_split_checks(tmp_path):
    manifest = tmp_path / "splits.csv"
    records = tmp_path / "sms.jsonl"
    header = "dataset,id,group,split\nemail,1,e,test\nsms,1,a,train\nsms,2,b,validation\n"
    manifest.write_text(header + "sms,3,c,test\n")
    records.write_text("".join(json.dumps(dict(id=i, TEXT="synthetic", label="ham"))
                               + "\n" for i in (3, 2, 1)))

    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    counts = {"train": {"ham": 1}, "validation": {"ham": 1}}
    audit = {"manifest_sha256": digest(manifest), "class_counts": {"sms": counts},
             "cleaned_sha256": {"sms": digest(records)}}
    train, validation = load_data(tmp_path, audit)
    assert train[2] == ["a"] and validation[2] == ["b"]
    manifest.write_text(header + "sms,3,a,test\n")
    with pytest.raises(ValueError, match="checksum"):
        load_data(tmp_path, audit)
    audit["manifest_sha256"] = digest(manifest)
    with pytest.raises(ValueError, match="overlapping"):
        load_data(tmp_path, audit)
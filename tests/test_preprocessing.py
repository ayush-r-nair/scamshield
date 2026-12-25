"""Synthetic Phase 1 fixtures only."""
import csv
import json
import socket
from collections import Counter

import pytest

from ml.preprocessing.clean import PRIVATE, METRICS, SOURCES, clean, sha
from ml.preprocessing.split import build, check, domain, groups_for_text


def test_quarantine(tmp_path):
    source = tmp_path / "fixture.csv"
    source.write_text("TEXT,LABEL\nA,Spam\na,spam\n A ,Smishing\nb,ham\nB,ham\nc,spam\nd,smishing\n")
    report = clean("sms", source, tmp_path)
    assert report["excluded"] == {"conflict": 3, "duplicate": 1}
    assert report["after"] == {"ham": 1, "spam": 1, "smishing": 1}
    source.write_text("TEXT,LABEL\nA,unexpected\n")
    with pytest.raises(ValueError, match="Unexpected label"):
        clean("sms", source, tmp_path)


def test_templates_and_threads():
    groups = groups_for_text({
        1: {"TEXT": "your example order number 123"},
        2: {"subject": "Re: example conversation", "body": "Your example order number 456!"},
        3: {"subject": "example conversation", "body": "Another text"},
    })
    assert len(set(groups.values())) == 1
    with pytest.raises(ValueError, match="overlap"):
        check(groups, dict.fromkeys(groups, 0), {1: "train", 2: "test", 3: "train"})


def test_pipeline(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Network attempted")

    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(socket.socket, "connect", offline)
    assert domain("https://a.example.co.uk") == domain("https://b.example.co.uk") == "example.co.uk"
    meta = {}
    for kind, header, labels in [
        ("sms", ["TEXT", "LABEL"], ["ham", "spam", "smishing"]),
        ("email", ["subject", "body", "label"], ["0", "1"]),
        ("url", ["URL", "label"], ["0", "1"]),
    ]:
        source = tmp_path / f"{kind}.csv"
        with source.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            for n in range(60):
                fields = {"sms": [f"sample{n} https://example.org"],
                          "email": ["", f"body{n}"],
                          "url": [f"https://demo{n}.org"]}[kind]
                writer.writerow([*fields, labels[n % len(labels)]])
            if kind == "url":
                writer.writerow(["https://a.example.org", "0"])
        meta[kind] = clean(kind, source, tmp_path)
    result = build(tmp_path, meta)
    assert result["excluded_urls"] == 1
    assert result == build(tmp_path, meta)
    verify_manifest(tmp_path, result)
    (tmp_path / "sms.jsonl").write_text("")
    with pytest.raises(ValueError, match="changed"):
        build(tmp_path, meta)


def test_local_manifest():
    manifest = PRIVATE / "splits.csv"
    if not manifest.exists() and not PRIVATE.exists():
        pytest.skip("No local datasets")
    if not manifest.exists() and not any(PRIVATE.glob("*.jsonl")):
        pytest.skip("Run cleaning and splitting for local verification")
    report = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    verify_manifest(PRIVATE, report)


def verify_manifest(folder, report):
    manifest = folder / "splits.csv"
    assert sha(manifest) == report["manifest_sha256"]
    owners, membership = {}, {}
    with manifest.open(newline="") as f:
        for kind, i, group, part in list_header_skipped(f):
            key = kind, int(i)
            assert key not in membership
            membership[key] = part
            if part == "excluded":
                assert kind == "url" and not group
            else:
                assert group and owners.setdefault(group, part) == part
    assert Counter(membership.values())["excluded"] == report["excluded_urls"]
    for kind in SOURCES:
        path = folder / f"{kind}.jsonl"
        assert sha(path) == report["cleaned_sha256"][kind]
        counts = {part: Counter() for part in ("train", "validation", "test")}
        with path.open(encoding="utf8") as f:
            for line in f:
                row = json.loads(line)
                part = membership.pop((kind, row["id"]))
                if part != "excluded":
                    counts[part][row["label"]] += 1
        assert counts == report["class_counts"][kind]
        assert all(set(c) == SOURCES[kind][-1] for c in counts.values())
    assert not membership


def list_header_skipped(f):
    reader = csv.reader(f)
    assert next(reader) == ["dataset", "id", "group", "split"]
    return reader

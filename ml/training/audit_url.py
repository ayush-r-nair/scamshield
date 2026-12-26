import csv
import json
from collections import Counter
from pathlib import Path
import numpy as np
import tldextract
from ml.features.url import FEATURE_NAMES, VERSION, InvalidURL, url_features
from ml.preprocessing.clean import METRICS, PRIVATE, save, sha

CLASSES = {"0": "phishing", "1": "legitimate"}

def assignments(path: Path) -> dict[str, str]:
    rows, owners = {}, {}
    with path.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["dataset"] != "url":
                continue
            key, part, group = row["id"], row["split"], row["group"]
            if key in rows or part not in ("train", "validation", "test", "excluded"):
                raise ValueError("Invalid URL assignment")
            if part != "excluded" and (not group or owners.setdefault(group, part) != part):
                raise ValueError("Missing or overlapping URL group")
            rows[key] = part
    return rows

def audit_training(folder: Path, audit: dict) -> dict:
    manifest, records = folder / "splits.csv", folder / "url.jsonl"
    if (sha(manifest) != audit["manifest_sha256"]
            or sha(records) != audit["cleaned_sha256"]["url"]
            or tldextract.__version__ != audit["suffix_package"]):
        raise ValueError("Phase 1 checksum or suffix package mismatch")
    parts = assignments(manifest)
    expected = audit["class_counts"]["url"]["train"]
    if set(expected) != set(CLASSES):
        raise ValueError("Unexpected URL label mapping")
    arrays = {code: np.empty((size, len(FEATURE_NAMES)), dtype=np.float32)
              for code, size in expected.items()}
    accepted, seen = Counter(), Counter()
    rejected = {code: Counter() for code in CLASSES}
    with records.open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            part = parts.pop(str(row["id"]), None)
            if part is None:
                raise ValueError("Unassigned or duplicate URL record")
            if part != "train":
                continue
            code = row["label"]
            seen[code] += 1
            if seen[code] > expected.get(code, 0):
                raise ValueError("Unexpected URL training counts")
            try:
                features = url_features(row["URL"])
            except InvalidURL as error:
                rejected[code][str(error)] += 1
                continue
            arrays[code][accepted[code]] = [features[name] for name in FEATURE_NAMES]
            accepted[code] += 1
    if parts or seen != expected:
        raise ValueError("Incomplete URL data")

    classes = {}
    for code, label in CLASSES.items():
        values = arrays[code][:accepted[code]]
        summaries = {}
        if len(values):
            for name, column in zip(FEATURE_NAMES, values.T):
                summaries[name] = dict(mean=float(column.mean(dtype=np.float64)),
                                       median=float(np.median(column)),
                                       p95=float(np.percentile(column, 95)),
                                       nonzero=int(np.count_nonzero(column)))
        classes[label] = dict(total=seen[code], accepted=accepted[code],
                              rejected=rejected[code], features=summaries)
    return dict(partition="train", version=VERSION, features=FEATURE_NAMES,
                manifest=audit["manifest_sha256"], url=audit["cleaned_sha256"]["url"],
                suffix_package=tldextract.__version__, classes=classes)

if __name__ == "__main__":
    metadata = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    result = audit_training(PRIVATE, metadata)
    output = METRICS / "url_features_train.json"
    save(output, result)
    for label, stats in result["classes"].items():
        print(label, stats["accepted"], "/", stats["total"], "rejected", dict(stats["rejected"]))
    print("Saved", output.name)
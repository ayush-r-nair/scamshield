import csv
import hashlib
import re
from collections import Counter
from pathlib import Path

from ml.preprocessing.audit import ROOT, length_summary
from ml.preprocessing.clean import METRICS, save, sha
from ml.features.email import MARKER, TOKENS

RAW = ROOT / "data/raw/email/meajor-v2.csv"
MD5 = "aa8f59e96787cbd696c0b650e5400dc9"
SIZE = 191121228

def verify(path: Path):
    with path.open("rb") as stream:
        if path.stat().st_size != SIZE or hashlib.file_digest(stream, "md5").hexdigest() != MD5:
            raise ValueError("MeAJOR v2 file differs from Zenodo metadata")

def read_rows(path: Path):
    csv.field_size_limit(8_000_000)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        names = reader.fieldnames or []
        if len(set(names)) != len(names) or not {"subject", "body", "source", "label"} <= set(names):
            raise ValueError("Unexpected email schema")
        for i, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"Malformed email row {i}")
            row["label"] = row["label"].removesuffix(".0")
            if not re.fullmatch(r"[a-zA-Z0-9_ .-]{1,48}", row["source"]):
                row["source"] = "unknown"
            if row["label"] not in ("0", "1"):
                row["label"] = "unavailable"
            yield i, row

def audit(path: Path):
    verify(path)
    totals, lengths = {}, []
    for _, row in read_rows(path):
        counts = totals.setdefault(row["source"], Counter())
        counts[row["label"]] += 1
        text = row["subject"] + " " + row["body"]
        lengths.append(len(text) - 1)
        counts["blank_subject"] += not row["subject"].strip()
        counts["blank_body"] += not row["body"].strip()
        counts["marker"] += bool(MARKER.search(text))
        counts["placeholder"] += bool(TOKENS.search(text))
    return dict(doi="10.5281/zenodo.18471483", version="2.0", bytes=SIZE, md5=MD5,
                sha256=sha(path), rows=len(lengths), counts=totals, lengths=length_summary(lengths))

if __name__ == "__main__":
    result = audit(RAW)
    save(METRICS / "email_audit.json", result)
    print(result)

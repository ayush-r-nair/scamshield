import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from ml.features.email import InvalidEmail, fields
from ml.preprocessing.audit import ROOT, digest
from ml.preprocessing.clean import PRIVATE, METRICS, save, sha
from ml.preprocessing.split import SEED, assign, groups_for_text

FILES = {
    "nazario": ("nazario-v1.csv", 7811841, "4022d055bb7cf8602f30f768f652e91e"),
    "spamassassin": ("SpamAssasin.csv", 14879195, "d921e0b2333bfaa058bd38193e6b3fbd"),
    "enron": ("Enron.csv", 44837129, "10489e0fdcc8af6fe62135c689367d40"),
}

def allowed(source: str, code: str) -> bool:
    return (source in ("spamassassin", "enron") and code == "0"
            or source == "nazario" and code == "1")

def curated(folder: Path, metadata: dict):
    csv.field_size_limit(8_000_000)
    index = 0
    for source, (name, size, md5) in FILES.items():
        path = folder / name
        with path.open("rb") as stream:
            if path.stat().st_size != size or hashlib.file_digest(stream, "md5").hexdigest() != md5:
                raise ValueError(f"Publisher checksum mismatch for {name}")
        counts = Counter()
        metadata[source] = dict(file=name, bytes=size, md5=md5, sha256=sha(path), counts=counts)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            names = reader.fieldnames or []
            if len(names) != len(set(names)) or not {"subject", "body", "label"} <= set(names):
                raise ValueError("Unexpected curated schema")
            for row in reader:
                index += 1
                if None in row or None in row.values() or row["label"] not in ("0", "1"):
                    counts["invalid"] += 1
                    continue
                counts[row["label"]] += 1
                yield index, dict(source=source, label=row["label"], subject=row["subject"], body=row["body"])

def keys(subject: str, body: str) -> set[bytes]:
    return {digest(("text", x)) for x in (body, (subject + " " + body).strip()) if x}

def existing(folder: Path, splits: dict) -> set[bytes]:
    hashes = set()
    for source in ("sms", "email"):
        path = folder / f"{source}.jsonl"
        if sha(path) != splits["cleaned_sha256"][source]:
            raise ValueError("Phase 1 text checksum mismatch")
        with path.open(encoding="utf8") as stream:
            for line in stream:
                row = json.loads(line)
                try:
                    hashes.update(keys(*fields(row.get("subject", ""), row.get("body", row.get("TEXT")))))
                except InvalidEmail:
                    continue
    return hashes

def prepare(rows, previous: set[bytes], path: Path) -> dict:
    records, seen, conflicts = {}, {}, set()
    excluded = Counter()
    for i, row in rows:
        if not allowed(row["source"], row["label"]):
            excluded["source_or_label"] += 1
            continue
        if "folder internal data" in row["subject"].lower():
            excluded["mailbox_metadata"] += 1
            continue
        try:
            title, body = fields(row["subject"], row["body"])
        except InvalidEmail as error:
            excluded[str(error)] += 1
            continue
        if keys(title, body) & previous:
            excluded["legacy_overlap"] += 1
            continue
        key = body or title
        if key in seen:
            if records[seen[key]]["label"] != row["label"]:
                conflicts.add(seen[key])
            excluded["duplicate"] += 1
            continue
        seen[key] = i
        records[i] = dict(id=i, subject=title, body=body, source=row["source"], label=row["label"])
    for i in conflicts:
        del records[i]
    excluded["conflicting_representatives"] = len(conflicts)
    if {r["label"] for r in records.values()} != {"0", "1"}:
        raise ValueError("Both verified classes are required")
    groups = groups_for_text(records)
    parts = assign(groups, {i: row["label"] for i, row in records.items()})
    counts = {p: Counter() for p in ("train", "validation", "test")}
    sources = {p: Counter() for p in counts}
    with path.open("w", encoding="utf8", newline="\n") as stream:
        for i, row in records.items():
            counts[parts[i]][row["label"]] += 1
            sources[parts[i]][row["source"]] += 1
            stream.write(json.dumps(dict(row, group=groups[i], split=parts[i])) + "\n")
    return dict(seed=SEED, rows=len(records), groups=len(set(groups.values())), excluded=excluded,
                sha256=sha(path), counts=counts, sources=sources, group_overlap=0)

if __name__ == "__main__":
    sources = {}
    splits = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    result = prepare(curated(ROOT / "data/raw/email", sources), existing(PRIVATE, splits),
                     PRIVATE / "email_v1.jsonl")
    result.update(raw=sources, doi="10.5281/zenodo.8339691")
    save(METRICS / "email_splits.json", result)
    print(result)
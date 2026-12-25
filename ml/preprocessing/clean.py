"""Build private, deduplicated JSONL files from the audited CSVs."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

if __package__:
    from .audit import ROOT, SOURCES, digest, web_host
else:
    from audit import ROOT, SOURCES, digest, web_host

PRIVATE = ROOT / "data/processed"
METRICS = ROOT / "artifacts/metrics"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2) + "\n", encoding="utf8")


def clean(kind, path, out):
    _, encoding, target, columns, allowed = SOURCES[kind]
    csv.field_size_limit(8_000_000)
    counts, excluded, kept = Counter(), Counter(), Counter()
    first, conflicts, rejected = {}, set(), []
    with path.open(encoding=encoding, newline="") as f:
        reader = csv.DictReader(f, strict=True)
        header = reader.fieldnames or []
        if len(header) != len(set(header)) or not {target, *columns} <= set(header):
            raise ValueError("Invalid CSV header")
        for i, row in enumerate(reader, 1):
            if None in row or None in row.values():
                raise ValueError(f"Malformed record {i}")
            label = row[target].strip().casefold()
            if label not in allowed:
                raise ValueError(f"Unexpected label in record {i}")
            counts[label] += 1
            fields = [row[c].strip() for c in columns]
            if not any(fields) or (kind == "url" and not web_host(fields[0])):
                rejected.append((i, "invalid_content"))
                continue
            key = digest(fields if kind == "url" else
                         [" ".join(v.casefold().split()) for v in fields])
            if key not in first:
                first[key] = (i, label, fields)
            else:
                if label != first[key][1]:
                    conflicts.add(key)
                rejected.append((i, key))

    output = out / f"{kind}.jsonl"
    with output.open("w", encoding="utf8", newline="\n") as f:
        for key, (i, label, fields) in first.items():
            if key in conflicts:
                rejected.append((i, key))
                continue
            record = dict(zip(columns, fields), id=i, label=label)
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            kept[label] += 1
    with (out / f"{kind}_excluded.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "reason"])
        for i, key in sorted(rejected):
            reason = "conflict" if key in conflicts else "duplicate"
            if isinstance(key, str):
                reason = key
            excluded[reason] += 1
            writer.writerow([i, reason])
    if set(kept) != allowed or sum(counts.values()) != sum(kept.values()) + sum(excluded.values()):
        raise ValueError("Missing class or inconsistent cleaning totals")
    return dict(before=counts, after=kept, excluded=excluded, conflict_groups=len(conflicts),
                file=path.name, bytes=path.stat().st_size, raw_sha256=sha(path),
                cleaned_sha256=sha(output), encoding=encoding, input_columns=header)


if __name__ == "__main__":
    audit = json.loads((METRICS / "dataset_audit.json").read_text(encoding="utf8"))
    PRIVATE.mkdir(parents=True, exist_ok=True)
    report = {}
    for kind, source in SOURCES.items():
        path = ROOT / "data/raw" / kind / source[0]
        if sha(path) != audit[kind]["sha256"]:
            raise SystemExit(f"{kind}: source changed since audit. Review before continuing.")
        report[kind] = clean(kind, path, PRIVATE)
        print(kind, report[kind]["after"], "excluded", report[kind]["excluded"])
    save(METRICS / "cleaning.json", report)

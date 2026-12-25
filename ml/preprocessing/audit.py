#auditing file for preprocessing all 3 datasets 

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
# Encoding, label column, content columns and recognized labels.
# Numeric labels are kept as codes until their meanings are verified.
SOURCES = {
    "sms": ("Dataset_5971.csv", "cp1252", "LABEL", ("TEXT",), {"ham", "spam", "smishing"}),
    "email": ("CEAS_08.csv", "utf-8-sig", "label", ("subject", "body"), {"0", "1"}),
    "url": ("PhiUSIIL_Phishing_URL_Dataset.csv", "utf-8-sig", "label", ("URL",), {"0", "1"}),
}


def digest(fields):
    # Preserve field boundaries without keeping messages in memory.
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).digest()


def length_summary(lengths):
    if not lengths:
        return None
    lengths.sort()
    return {f"p{p}": lengths[round((len(lengths) - 1) * p / 100)]
            for p in (0, 25, 50, 75, 95, 100)}


def web_host(value):
    """Structural check only. Never request or resolve a URL."""
    if len(value) > 8192 or any(c.isspace() or ord(c) < 32 for c in value):
        return None
    try:
        parts = urlsplit(value)
        if parts.scheme in ("http", "https") and parts.hostname:
            _ = parts.port  # Reject invalid or out-of-range ports.
            return parts.hostname.rstrip(".")
    except ValueError:
        pass
    return None


def audit(kind, path):
    _, encoding, target, columns, allowed = SOURCES[kind]
    csv.field_size_limit(8_000_000)
    labels, blanks, hosts = Counter(), Counter(), Counter()
    rows, contents = set(), set()
    groups = defaultdict(set)
    lengths = {name: [] for name in columns}
    count = malformed = empty = invalid_url = 0
    with path.open("rb") as source:
        checksum = hashlib.file_digest(source, "sha256").hexdigest()
    with path.open(encoding=encoding, newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, [])
        if len(set(header)) != len(header) or not {target, *columns}.issubset(header):
            raise ValueError("Missing or duplicate column names")
        for values in reader:
            if len(values) != len(header):
                malformed += 1
                continue
            count += 1
            row = dict(zip(header, values))
            blanks.update(name if name in (*columns, target) else f"column_{i}"
                          for i, (name, value) in enumerate(row.items(), 1) if not value.strip())
            label = row[target].strip().casefold()
            if label not in allowed:
                label = "unknown"
            labels[label] += 1
            rows.add(digest(values))
            fields = tuple(row[name] for name in columns)
            for name in columns:
                lengths[name].append(len(row[name]))
            if not any(field.strip() for field in fields):
                empty += 1
                continue
            contents.add(digest(fields))
            if kind == "url":
                # Paths and query values may be case sensitive.
                key = fields[0].strip()
                host = web_host(key)
                if host:
                    hosts[digest(host)] += 1
                else:
                    invalid_url += 1
            else:
                key = tuple(" ".join(field.casefold().split()) for field in fields)
            groups[digest(key)].add(label)
    if not count:
        raise ValueError("No structurally valid records")
    result = {
        "file": path.name, "sha256": checksum, "encoding_used": encoding,
        "rows": count + malformed, "wrong_width_rows_excluded": malformed,
        "columns": len(header), "label_counts": dict(labels),
        "label_percent": {k: round(100 * v / count, 2) for k, v in labels.items()},
        "blank_cells_by_column": dict(blanks), "empty_content_rows": empty,
        "extra_identical_rows": count - len(rows),
        "extra_identical_content_rows": count - empty - len(contents),
        "extra_normalized_content_rows": count - empty - len(groups),
        "conflicting_normalized_groups": sum(len(v - {"unknown"}) > 1 for v in groups.values()),
        "character_lengths": {k: length_summary(v) for k, v in lengths.items()},
    }
    if kind == "url":
        result.update(nonempty_urls_failing_basic_check=invalid_url,
                      unique_hostnames=len(hosts),
                      repeated_hostnames=sum(n > 1 for n in hosts.values()))
    return result


if __name__ == "__main__":
    reports = {}
    for kind, (filename, *_) in SOURCES.items():
        print(f"Checking {kind}...", flush=True)
        try:
            reports[kind] = audit(kind, ROOT / "data" / "raw" / kind / filename)
        except (OSError, ValueError, csv.Error) as error:
            raise SystemExit(f"{kind}: check file, encoding and CSV structure ({type(error).__name__})")
    output = ROOT / "artifacts" / "metrics" / "dataset_audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    summary = json.dumps(reports, indent=2, sort_keys=True)
    output.write_text(summary + "\n", encoding="utf-8")
    print(summary)
    print("Saved", output.relative_to(ROOT))

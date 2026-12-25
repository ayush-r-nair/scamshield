"""Freeze a private split manifest. No model fitting or network requests."""
import csv
import json
import random
import re
from collections import Counter, defaultdict
from ipaddress import ip_address

import tldextract

if __package__:
    from .clean import PRIVATE, METRICS, SOURCES, digest, save, sha, web_host
else:
    from clean import PRIVATE, METRICS, SOURCES, digest, save, sha, web_host

SEED = 42
RATIOS = {"train": .7, "validation": .15, "test": .15}
EXTRACT = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
LINK = re.compile(r"https?://[^\s<>\"']+", re.I)


def domain(url):
    host = web_host(url)
    if not host:
        return None
    try:
        return str(ip_address(host))
    except ValueError:
        pass
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return EXTRACT(host).top_domain_under_public_suffix or host


def text_keys(row):
    body = row.get("TEXT") or row.get("body") or row["subject"]
    norm = " ".join(body.casefold().split())
    yield digest(("body", norm))
    # Approximate campaign templates despite changed links, codes and punctuation.
    template = re.sub(r"\d+", "0", LINK.sub(" LINK ", norm))
    words = re.findall(r"\w+", template)
    if len(words) >= 5:
        yield digest(("template", words))
    if row.get("subject"):
        subject = " ".join(row["subject"].casefold().split())
        subject = re.sub(r"^(?:(?:re|fw|fwd):\s*)+", "", subject)
        if len(subject) >= 12:
            yield digest(("thread", subject))


def groups_for_text(records):
    # Merge intersecting body, template and thread keys transitively.
    parent, seen = {}, {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, row in records.items():
        parent[i] = i
        for key in text_keys(row):
            a, b = root(i), root(seen.setdefault(key, i))
            parent[max(a, b)] = min(a, b)
    return {i: root(i) for i in records}


def assign(groups, labels):
    members = defaultdict(list)
    for i, group in groups.items():
        members[group].append(i)
    order = list(members)
    random.Random(SEED).shuffle(order)
    order.sort(key=lambda group: -len(members[group]))
    totals = Counter(labels.values())
    counts = {part: Counter() for part in RATIOS}
    result = {}
    for group in order:
        batch = Counter(labels[i] for i in members[group])

        def cost(part):
            # Change in class-wise squared deviation from the requested sizes.
            return sum(n * (2 * (counts[part][k] - totals[k] * RATIOS[part]) + n)
                       / totals[k] for k, n in batch.items())

        part = min(RATIOS, key=cost)
        counts[part].update(batch)
        for i in members[group]:
            result[i] = part
    check(groups, labels, result)
    return result


def check(groups, labels, result):
    if groups.keys() != result.keys() or labels.keys() != result.keys():
        raise ValueError("Missing split membership")
    owners = {}
    for i, part in result.items():
        if owners.setdefault(groups[i], part) != part:
            raise ValueError("Group overlap")
    for part in RATIOS:
        if {labels[i] for i in result if result[i] == part} != set(labels.values()):
            raise ValueError(f"Missing class in {part}. Review grouping before continuing.")


def build(folder, cleaning):
    def read(kind):
        path = folder / f"{kind}.jsonl"
        if sha(path) != cleaning[kind]["cleaned_sha256"]:
            raise ValueError(f"{kind}: cleaned data changed")
        with path.open(encoding="utf8") as f:
            for line in f:
                row = json.loads(line)
                yield (kind, row["id"]), row

    texts = dict(pair for kind in ("sms", "email") for pair in read(kind))
    groups = groups_for_text(texts)
    labels = {i: (i[0], row["label"]) for i, row in texts.items()}
    parts = assign(groups, labels)
    protected = set()
    for i, row in texts.items():
        if parts[i] != "train":
            for field in ("TEXT", "subject", "body"):
                for match in LINK.finditer(row.get(field, "")):
                    host = domain(match.group().rstrip(".,;!?)"))
                    if host:
                        protected.add(host)
    del texts
    urls, url_labels = {}, {}
    withheld = 0
    for i, row in read("url"):
        host = domain(row["URL"])
        if not host or host in protected:
            parts[i] = "excluded"
            withheld += 1
        else:
            urls[i] = digest(("domain", host)).hex()
            url_labels[i] = ("url", row["label"])
        labels[i] = ("url", row["label"])
    parts.update(assign(urls, url_labels))
    groups.update(urls)
    manifest = folder / "splits.csv"
    counts = {kind: {p: Counter() for p in RATIOS} for kind in SOURCES}
    with manifest.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["dataset", "id", "group", "split"])
        for i, (kind, label) in labels.items():
            part = parts[i]
            writer.writerow([kind, i[1], groups.get(i, ""), part])
            if part != "excluded":
                counts[kind][part][label] += 1
    return dict(seed=SEED, target=RATIOS, class_counts=counts, excluded_urls=withheld,
                protected_domains=len(protected), manifest_sha256=sha(manifest),
                group_overlap=0, suffix_package=tldextract.__version__,
                cleaned_sha256={k: v["cleaned_sha256"] for k, v in cleaning.items()})


if __name__ == "__main__":
    metadata = json.loads((METRICS / "cleaning.json").read_text(encoding="utf8"))
    report = build(PRIVATE, metadata)
    save(METRICS / "splits.json", report)
    print(json.dumps(report, indent=2))

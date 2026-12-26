import csv
import json
from collections import Counter
from threadpoolctl import threadpool_limits
from backend.app.engines.evidence import extract
from backend.app.engines.fusion import Policy, fuse
from backend.app.engines.scan import Engine
from backend.app.engines.categories import Matcher
from ml.preprocessing.clean import METRICS, PRIVATE, digest, save
from ml.preprocessing.split import domain
from ml.training.sms import load_data

def compare():
    audit = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    _, (texts, labels, _) = load_data(PRIVATE, audit)
    with (PRIVATE / "splits.csv").open(encoding="utf8", newline="") as stream:
        trained = {r["group"] for r in csv.DictReader(stream)
                   if r["dataset"] == "url" and r["split"] == "train"}
    engine = Engine(matcher=Matcher())
    if engine.errors:
        raise RuntimeError("Missing trusted model")
    counts, excluded = Counter(), Counter()
    reasons, types, filtered = Counter(), Counter(), Counter()
    tables = {name: Counter() for name in ("sms", "behavior", "fusion", "escalation", "text_heavy")}
    with threadpool_limits(limits=1):
        for text, label in zip(texts, labels):
            links, truncated = extract(text, include_ambiguous=True)
            if not links:
                excluded["no_link"] += 1
                continue
            hosts = [domain(i.value) if not i.error else None for i in links]
            if truncated or not all(hosts):
                excluded["incomplete_links"] += 1
                continue
            if any(digest(("domain", host)).hex() in trained for host in hosts):
                excluded["url_training_overlap"] += 1
                continue
            result = engine.scan("message", text)
            if result.decision.coverage not in ((3, 3), (2, 2)):
                raise ValueError("Missing detector on matched input")
            counts[label] += 1
            if not result.links:
                filtered[label] += 1
            if result.decision.index is None:
                reasons["+".join(w for w in result.decision.warnings if w != "low_result_withheld")] += 1
                types["no_link" if not result.links else "explicit" if any(not x.inferred_scheme for x in result.links)
                      else "known_suffix" if any(x.features["suffix_known"] for x in result.links)
                      else "unknown_suffix"] += 1
            alternate = fuse(result.text.signal, result.url, result.behavior, Policy(escalate=True),
                             tuple(w for w in result.decision.warnings
                                   if w not in ("detectors_disagree", "strong_individual_signal",
                                                "low_result_withheld")))
            heavy = 65 * result.text.signal.score + 15 * result.behavior.score
            heavy = heavy / .8 if result.url.score is None else heavy + 20 * result.url.score
            values = dict(sms=result.text.signal.score * 100, behavior=result.behavior.score * 100,
                          text_heavy=None if heavy < 30 and result.decision.warnings else heavy,
                          fusion=result.decision.index, escalation=alternate.index)
            for name, value in values.items():
                actual = "positive" if label == "smishing" else "negative"
                key = "abstained" if value is None else "flagged" if value >= 30 else "below"
                tables[name][actual + "_" + key] += 1
                if value is not None and value >= 60:
                    tables[name][actual + "_high_or_above"] += 1
    return dict(partition="validation", manifest=audit["manifest_sha256"], counts=counts,
                excluded=excluded, tables=tables, threshold=30, abstention_reasons=reasons,
                link_types=types, no_remaining_link=filtered)

if __name__ == "__main__":
    result = compare()
    save(METRICS / "fusion_validation.json", result)
    print(result)

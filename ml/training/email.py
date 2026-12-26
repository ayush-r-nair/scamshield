import json
from collections import Counter
from pathlib import Path
from time import perf_counter
import numpy as np
import sklearn
from sklearn.model_selection import StratifiedGroupKFold
from threadpoolctl import threadpool_limits
from ml.preprocessing.clean import METRICS, PRIVATE, save, sha
from ml.preprocessing.email import allowed
from ml.training.sms import SEED, candidate
from ml.training.url import metrics

def load(path: Path, audit: dict, final=False):
    if sha(path) != audit["sha256"]:
        raise ValueError("Email split integrity failure")
    part = "test" if final else "validation"
    batches = {p: ([], [], [], []) for p in ("train", part)}
    owners, ids = {}, set()
    with path.open(encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            p, g = row["split"], row["group"]
            if (row["id"] in ids or p not in audit["counts"] or owners.setdefault(g, p) != p
                    or not allowed(row["source"], row["label"])):
                raise ValueError("Invalid email assignment")
            ids.add(row["id"])
            if p not in batches:
                continue
            texts, labels, groups, sources = batches[p]
            texts.append((row["subject"] + " " + row["body"]).strip())
            labels.append(int(row["label"]))
            groups.append(g)
            sources.append(row["source"])
    for p, (_, y, _, sources) in batches.items():
        if Counter(map(str, y)) != audit["counts"][p] or set(y) != {0, 1} or Counter(sources) != audit["sources"][p]:
            raise ValueError("Incomplete email split")
    return batches["train"], batches[part]

def make(kind, algorithm, train):
    folds = []
    if algorithm == "svm":
        folds = list(StratifiedGroupKFold(3, shuffle=True, random_state=SEED).split(*train[:3]))
        for pair in folds:
            if any(set(np.asarray(train[1])[indices]) != {0, 1} for indices in pair):
                raise ValueError("Missing class in grouped calibration")
    return candidate(kind, algorithm, folds, char_range=(3, 4))

def evaluate(model, batch):
    if list(model.classes_) != [0, 1]:
        raise ValueError("Email class order mismatch")
    start = perf_counter()
    scores = model.predict_proba(batch[0])[:, 1]
    elapsed = perf_counter() - start
    labels = np.asarray(batch[1])
    sources = np.asarray(batch[3])
    rates = {s: float((scores[sources == s] >= .5).mean()) for s in sorted(set(batch[3]))}
    result = metrics(labels, scores)
    result.update(batch_seconds=elapsed, alert_rate_by_source=rates)
    return result, scores

def compare(train, val):
    results = {}
    with threadpool_limits(limits=1):
        for kind in ("word", "char", "combined"):
            for algorithm in ("nb", "lr", "svm"):
                name = f"{kind}_{algorithm}"
                model = make(kind, algorithm, train)
                start = perf_counter()
                model.fit(*train[:2])
                elapsed = perf_counter() - start
                result, _ = evaluate(model, val)
                result.update(fit_seconds=elapsed, kind=kind, algorithm=algorithm)
                results[name] = result
                r = result["report"]
                print(name, *(round(v, 4) for v in (r["macro avg"]["f1-score"],
                      r["phishing"]["precision"], r["phishing"]["recall"],
                      result["average_precision"], result["brier"], elapsed)), flush=True)
                del model
    return results

if __name__ == "__main__":
    audit = json.loads((METRICS / "email_splits.json").read_text(encoding="utf8"))
    results = compare(*load(PRIVATE / "email_v1.jsonl", audit))
    save(METRICS / "email_validation.json", dict(partition="validation", threshold=.5,
         sklearn=sklearn.__version__, seed=SEED, sha256=audit["sha256"], results=results))
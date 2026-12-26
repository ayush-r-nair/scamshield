import json
from time import perf_counter
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from threadpoolctl import threadpool_limits
from ml.features.hostname import HOST, RICH, VERSION
from ml.training.url import METRICS, PRIVATE, SEED, load_data, metrics, save, sklearn

VIEWS = {"baseline": HOST, "rich": RICH,
         "reduced": tuple(k for k in RICH if k not in ("host_dots", "subdomain_depth",
                                                        "max_subdomain", "registered_length"))}
THRESHOLDS = (.30, .40, .50, .60, .70)

def build(algorithm: str, balanced: bool):
    params = dict(random_state=SEED, class_weight="balanced" if balanced else None)
    if algorithm == "rf":
        return RandomForestClassifier(n_estimators=60, max_depth=12, min_samples_leaf=10,
                                      n_jobs=1, **params)
    if algorithm == "hist":
        return HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=15,
                                               min_samples_leaf=30, early_stopping=False, **params)
    raise ValueError("Unknown model")

def select(x: np.ndarray, view: str) -> np.ndarray:
    return x[:, [RICH.index(name) for name in VIEWS[view]]]

def tune(train, validation):
    results = {}
    with threadpool_limits(limits=1):
        for view in VIEWS:
            x, z = select(train[0], view), select(validation[0], view)
            for alg in ("rf", "hist"):
                for balanced in (False, True):
                    key = f"{view}_{alg}" + ("_balanced" if balanced else "")
                    model = build(alg, balanced)
                    start = perf_counter()
                    model.fit(x, train[1])
                    fit = perf_counter() - start
                    start = perf_counter()
                    scores = model.predict_proba(z)[:, 1]
                    batch = perf_counter() - start
                    rules = {f"{t:.2f}": metrics(validation[1], scores, t) for t in THRESHOLDS}
                    results[key] = dict(features=VIEWS[view], fit_seconds=fit, batch_seconds=batch,
                                        rules=rules)
                    best = max(rules, key=lambda k: rules[k]["report"]["macro avg"]["f1-score"])
                    r = rules[best]
                    print(key, best, *(round(v, 4) for v in (
                        r["report"]["macro avg"]["f1-score"], r["report"]["phishing"]["precision"],
                        r["report"]["phishing"]["recall"], r["false_positive_rate"],
                        r["average_precision"], r["brier"])), flush=True)
    return results

if __name__ == "__main__":
    audit = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    results = tune(*load_data(PRIVATE, audit, rich=True))
    save(METRICS / "url_tuning.json", dict(partition="validation", seed=SEED,
         manifest=audit["manifest_sha256"], url=audit["cleaned_sha256"]["url"],
         version=VERSION, sklearn=sklearn.__version__, results=results))
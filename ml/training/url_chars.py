import json
from time import perf_counter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits
from ml.training.url import METRICS, PRIVATE, SEED, load_data, metrics, save, sklearn

def pipeline():
    return make_pipeline(TfidfVectorizer(analyzer="char", ngram_range=(2, 4), min_df=5, max_features=30000, sublinear_tf=True), LogisticRegression(C=2, max_iter=500, random_state=SEED))

def compare(model, train, val, hosts):
    with threadpool_limits(limits=1):
        start = perf_counter()
        model.fit(hosts["train"], train[1])
        fit = perf_counter() - start
        start = perf_counter()
        scores = model.predict_proba(hosts["validation"])[:, 1]
        batch = perf_counter() - start
    rules = {}
    for threshold in (.30, .40, .50, .60, .70):
        result = metrics(val[1], scores, threshold)
        rules[f"{threshold:.2f}"] = result
        r = result["report"]
        print(threshold, *(round(v, 4) for v in (r["macro avg"]["f1-score"],
              r["phishing"]["precision"], r["phishing"]["recall"], result["false_positive_rate"],
              result["average_precision"], result["brier"])))
    return dict(rules=rules, fit_seconds=fit, batch_seconds=batch)

if __name__ == "__main__":
    audit = json.loads((METRICS / "splits.json").read_text(encoding="utf8"))
    hosts = {}
    train, val = load_data(PRIVATE, audit, hosts=hosts)
    result = compare(pipeline(), train, val, hosts)
    save(METRICS / "url_chars.json", dict(partition="validation", seed=SEED,
         manifest=audit["manifest_sha256"], url=audit["cleaned_sha256"]["url"],
         sklearn=sklearn.__version__, pipeline=str(pipeline()), **result))
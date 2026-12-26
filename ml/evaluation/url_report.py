import json
from pathlib import Path
import numpy as np
from matplotlib.figure import Figure

def interval(groups: list[str], y: np.ndarray, scores: np.ndarray, threshold: float) -> list:
    _, index = np.unique(groups, return_inverse=True)
    count = np.bincount(index, weights=y)
    hits = np.bincount(index, weights=y * (scores >= threshold))
    rng = np.random.default_rng(42)
    estimates = []
    for _ in range(1000):
        sample = rng.integers(len(count), size=len(count))
        total = count[sample].sum()
        if total:
            estimates.append(hits[sample].sum() / total)
    return np.quantile(estimates, [.025, .975]).tolist()

def render(path: Path):
    data = json.loads(path.read_text(encoding="utf8"))
    s, a = data["scores"], data["artifact"]
    matrix = np.array(s["confusion"])
    fig = Figure(figsize=(10, 4.5), layout="constrained")
    left, right = fig.subplots(1, 2)
    left.imshow(matrix / matrix.sum(axis=1, keepdims=True), vmin=0, vmax=1, cmap="Blues")
    left.set(xticks=[0, 1], yticks=[0, 1], xticklabels=data["labels"], yticklabels=data["labels"],
             xlabel="Predicted", ylabel="Actual", title="URL test counts · shading by row")
    for (i, j), n in np.ndenumerate(matrix):
        left.text(j, i, f"{n:,}", ha="center", va="center",
                  color="white" if n > matrix[i].sum() / 2 else "black")
    right.plot([0, 1], [0, 1], "--", color="gray")
    right.plot(s["calibration"]["mean_score"], s["calibration"]["observed_fraction"],
               "o-", color="#107D74")
    right.set(xlim=(0, 1), ylim=(0, 1), xlabel="Mean phishing score",
              ylabel="Observed phishing fraction", title="Reliability on this test split")
    fig.savefig(path.with_suffix(".png"), dpi=140)
    rows = []
    for label in data["labels"] + ["macro avg"]:
        r = s["report"][label]
        rows.append(f"| {label} | {r['precision']:.4f} | {r['recall']:.4f} | "
                    f"{r['f1-score']:.4f} | {int(r['support'])} |")
    low, high = s["recall_interval"]
    card = f"""# URL v1 model card

Offline hostname evidence for triage. Never treat a low score as proof of safety.
See the [UCI PhiUSIIL source card](../../docs/dataset_cards/README.md)
and [selection and reproduction notes](../../docs/url_features.md).

{data['description']} Training used {data['train_n']:,} URLs. Seed {data['seed']}.
Phishing is source code 0 and model class 1. Flag scores at or above {data['threshold']:.2f}.

## Domain-grouped test on {data['test_n']:,} URLs

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

Accuracy {s['report']['accuracy']:.2%}, false positive rate {s['false_positive_rate']:.2%},
average precision {s['average_precision']:.4f}, Brier score {s['brier']:.4f},
log loss {s['log_loss']:.4f}. Phishing recall has a 95% domain bootstrap
interval of {low:.2%} to {high:.2%} (1,000 resamples of the fitted model's test groups).

![Test confusion matrix and reliability](url-v1.png)

The model missed {matrix[1,0]:,} phishing URLs and flagged {matrix[0,1]:,} legitimate URLs.
The source classes have different collection patterns. Scores may reflect those
patterns and are unverified on current traffic. A hostname cannot distinguish
different pages on one site. No DNS, content or reputation checks are performed.

## Runtime

{data['cpu']}, one native thread. Fit {a['fit_seconds']:.3f} s, test batch
{s['batch_seconds']:.3f} s on precomputed inputs. File {a['bytes']:,} bytes.
Verification and loading {a['load_ms']:.2f} ms. First synthetic prediction
{a['first_ms']:.2f} ms. Over 100 warm synthetic calls including parsing,
median {a['median_ms']:.2f} ms and p95 {a['p95_ms']:.2f} ms. Process startup excluded.
[Metadata and SHA-256](url-v1.json)
"""
    path.with_suffix(".md").write_text(card, encoding="utf8")
    print("\n".join(rows))

if __name__ == "__main__":
    render(Path("artifacts/metrics/url-v1.json"))
import json
from pathlib import Path
import numpy as np
from matplotlib.figure import Figure

def render(path: Path):
    data = json.loads(path.read_text(encoding="utf8"))
    scores, artifact = data["scores"], data["artifact"]
    labels = data["labels"]
    matrix = np.array(scores["confusion"])
    fig = Figure(figsize=(10, 4.5), layout="constrained")
    left, right = fig.subplots(1, 2)
    left.imshow(matrix / matrix.sum(axis=1, keepdims=True), cmap="Blues", vmin=0, vmax=1)
    left.set(xticks=[0, 1], xticklabels=labels, yticks=[0, 1], yticklabels=labels,
             xlabel="Predicted", ylabel="Actual", title="Email test counts · shading by row")
    for (i, j), n in np.ndenumerate(matrix):
        left.text(j, i, f"{n:,}", ha="center", va="center",
                  color="white" if n > matrix[i].sum()/2 else "black")
    right.plot([0, 1], [0, 1], "--", color="gray")
    right.plot(scores["calibration"]["mean_score"], scores["calibration"]["observed_fraction"],
               "o-", color="#107D74")
    right.set(xlim=(0, 1), ylim=(0, 1), xlabel="Mean phishing score",
              ylabel="Observed phishing fraction", title="Reliability on historical sources")
    fig.savefig(path.with_suffix(".png"), dpi=140)
    report = scores["report"]
    rows = []
    for name in labels + ["macro avg"]:
        r = report[name]
        rows.append(f"| {name} | {r['precision']:.4f} | {r['recall']:.4f} | "
                    f"{r['f1-score']:.4f} | {int(r['support'])} |")
    low, high = scores["recall_interval"]
    rates = scores["alert_rate_by_source"]
    card = f"""# Email v1 model card

Experimental subject and body classifier for triage. Source identity predicts
the label perfectly in this curated sample. Text style can still reveal that
identity. Treat these scores as within-collection results only. Detection on
new campaigns, ordinary spam and current inbox traffic remains unverified.

See the [data selection and training procedure](../../docs/email.md).
Selected pipeline **{data['candidate']}**, training size {data['train_n']:,},
seed {data['seed']}. The phishing decision uses class 1 at {data['threshold']:.2f}.

## Grouped held-out evaluation on {data['test_n']:,} emails

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

Accuracy {report['accuracy']:.2%}, average precision {scores['average_precision']:.4f},
Brier score {scores['brier']:.4f}, log loss {scores['log_loss']:.4f}.
Group bootstrap 95% interval for phishing recall {low:.2%} to {high:.2%}
(1,000 draws conditional on this fitted model and these sources).
The model missed {matrix[1,0]} Nazario messages. False positive rates were
{rates['enron']:.2%} on Enron and {rates['spamassassin']:.2%} on SpamAssassin.

![Email counts and reliability](email-v1.png)

## Runtime

{data['cpu']}, one native thread. Training took {artifact['fit_seconds']:.3f} s.
Artifact size {artifact['bytes']:,} bytes. Verification and load took
{artifact['load_ms']:.2f} ms. First synthetic prediction {artifact['first_ms']:.2f} ms.
Across 100 repeated synthetic probes including normalization, median
{artifact['median_ms']:.2f} ms and p95 {artifact['p95_ms']:.2f} ms.
Batch prediction on preprocessed test text took {scores['batch_seconds']:.3f} s.
Process startup excluded. [Metadata and digest](email-v1.json)
"""
    path.with_suffix(".md").write_text(card, encoding="utf8")
    print("\n".join(rows))

if __name__ == "__main__":
    render(Path("artifacts/metrics/email-v1.json"))

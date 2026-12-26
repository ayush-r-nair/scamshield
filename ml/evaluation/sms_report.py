import json
from pathlib import Path
import numpy as np
from matplotlib.figure import Figure

def render(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf8"))
    labels, scores, artifact = data["labels"], data["scores"], data["artifact"]
    report = scores["report"]
    matrix = np.array(scores["confusion"])
    fig = Figure(figsize=(10, 4), layout="constrained")
    left, right = fig.subplots(1, 2)
    left.imshow(matrix / matrix.sum(axis=1, keepdims=True), cmap="Blues", vmin=0, vmax=1)
    left.set(xticks=range(3), yticks=range(3), xticklabels=labels, yticklabels=labels,
             xlabel="Predicted", ylabel="Actual", title="Counts shaded by row share")
    for (i, j), count in np.ndenumerate(matrix):
        left.text(j, i, str(count), ha="center", va="center",
                  color="white" if count > matrix[i].sum() / 2 else "black")
    for offset, key, color in zip((-1, 0, 1), ("precision", "recall", "f1-score"),
                                  ("#25476a", "#108374", "#cc7722")):
        right.bar(np.arange(3) + offset * .25, [report[k][key] for k in labels],
                  width=.24, label=key, color=color)
    right.set(xticks=range(3), xticklabels=labels, ylim=(0, 1.2), yticks=np.arange(0, 1.1, .2),
              title="Held-out SMS performance")
    right.legend(ncol=3, loc="upper center")
    fig.savefig(path.with_suffix(".png"), dpi=150)
    rows = []
    for name in labels + ["macro avg"]:
        r = report[name]
        rows.append(f"| {name} | {r['precision']:.3f} | {r['recall']:.3f} | "
                    f"{r['f1-score']:.3f} | {int(r['support'])} |")
    low, high = scores["recall_interval"]
    card = f"""# SMS v1 model card

Decision support for message triage. The smishing score cannot establish fraud or safety.
See the [source and limitations](../../docs/dataset_cards/README.md) and
[validation procedure](../../docs/sms_validation.md).

{data['features']}. {data['classifier']}. Seed {data['seed']}.
Training used {data['train_n']} records. Validation selected the configuration.
Predict smishing if its score reaches {data['threshold']:.2f}, otherwise use the largest score.

## Held-out results on {data['test_n']} messages

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
{chr(10).join(rows)}

Accuracy {report['accuracy']:.3f}. Smishing average precision {scores['smishing_ap']:.3f},
Brier score {scores['smishing_brier']:.4f}, multiclass log loss {scores['log_loss']:.4f}.
The 95% group bootstrap interval for smishing recall is {low:.1%} to {high:.1%}
(1,000 resamples, conditional on this fitted model).

![Confusion counts and class scores]({path.stem}.png)

Template groups are heuristic. Source artifacts, class imbalance and evolving
scams limit generalization. Performance on current Indian messages is unknown.

## Local runtime

{data['system']} / {data['cpu']}, one native thread. Fit {artifact['fit_seconds']:.3f} s.
Artifact {artifact['bytes']} bytes. Integrity check and load {artifact['load_ms']:.2f} ms.
First synthetic prediction {artifact['first_probe_ms']:.2f} ms. Across 100 repeated
synthetic probes, median {artifact['warm_median_ms']:.2f} ms and p95
{artifact['warm_p95_ms']:.2f} ms. Timings exclude process startup.
Held-out batch prediction took {scores['batch_seconds']:.3f} s.
See [metadata and SHA-256]({path.name}).
"""
    path.with_suffix(".md").write_text(card, encoding="utf8")
    print("\n".join(rows))


if __name__ == "__main__":
    render(Path("artifacts/metrics/sms-v1.json"))
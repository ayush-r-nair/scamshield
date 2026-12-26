# SMS v1 model card

Decision support for message triage. The smishing score cannot establish fraud or safety.
See the [source and limitations](../../docs/dataset_cards/README.md) and
[validation procedure](../../docs/sms_validation.md).

char TF-IDF 2-4, min_df=2, max_features=25000. LinearSVC C=1, unweighted, sigmoid StratifiedGroupKFold(3). Seed 42.
Training used 4059 records. Validation selected the configuration.
Predict smishing if its score reaches 0.30, otherwise use the largest score.

## Held-out results on 869 messages

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| ham | 0.995 | 1.000 | 0.997 | 725 |
| smishing | 0.864 | 0.886 | 0.875 | 79 |
| spam | 0.847 | 0.769 | 0.806 | 65 |
| macro avg | 0.902 | 0.885 | 0.893 | 869 |

Accuracy 0.972. Smishing average precision 0.925,
Brier score 0.0195, multiclass log loss 0.0982.
The 95% group bootstrap interval for smishing recall is 80.7% to 95.5%
(1,000 resamples, conditional on this fitted model).

![Confusion counts and class scores](sms-v1.png)

Template groups are heuristic. Source artifacts, class imbalance and evolving
scams limit generalization. Performance on current Indian messages is unknown.

## Local runtime

Windows / AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, one native thread. Fit 1.928 s.
Artifact 723871 bytes. Integrity check and load 129.22 ms.
First synthetic prediction 1.25 ms. Across 100 repeated
synthetic probes, median 0.72 ms and p95
0.83 ms. Timings exclude process startup.
Held-out batch prediction took 0.080 s.
See [metadata and SHA-256](sms-v1.json).

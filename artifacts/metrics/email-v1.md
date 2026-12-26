# Email v1 model card

Experimental subject and body classifier for triage. Source identity predicts
the label perfectly in this curated sample. Text style can still reveal that
identity. Treat these scores as within-collection results only. Detection on
new campaigns, ordinary spam and current inbox traffic remains unverified.

See the [data selection and training procedure](../../docs/email.md).
Selected pipeline **word_svm**, training size 13,840,
seed 42. The phishing decision uses class 1 at 0.50.

## Grouped held-out evaluation on 2,966 emails

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| legitimate | 0.9975 | 0.9993 | 0.9984 | 2745 |
| phishing | 0.9907 | 0.9683 | 0.9794 | 221 |
| macro avg | 0.9941 | 0.9838 | 0.9889 | 2966 |

Accuracy 99.70%, average precision 0.9948,
Brier score 0.0025, log loss 0.0117.
Group bootstrap 95% interval for phishing recall 94.53% to 99.03%
(1,000 draws conditional on this fitted model and these sources).
The model missed 7 Nazario messages. False positive rates were
0.09% on Enron and 0.00% on SpamAssassin.

![Email counts and reliability](email-v1.png)

## Runtime

AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, one native thread. Training took 15.306 s.
Artifact size 340,254 bytes. Verification and load took
92.49 ms. First synthetic prediction 1.37 ms.
Across 100 repeated synthetic probes including normalization, median
0.72 ms and p95 0.82 ms.
Batch prediction on preprocessed test text took 0.385 s.
Process startup excluded. [Metadata and digest](email-v1.json)

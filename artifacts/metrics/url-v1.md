# URL v1 model card

Offline hostname evidence for triage. Never treat a low score as proof of safety.
See the [UCI PhiUSIIL source card](../../docs/dataset_cards/README.md)
and [selection and reproduction notes](../../docs/url_features.md).

Hostname character TF-IDF (2–4, up to 30,000 terms) and logistic regression (C=2). Training used 162,257 URLs. Seed 42.
Phishing is source code 0 and model class 1. Flag scores at or above 0.30.

## Domain-grouped test on 34,769 URLs

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| legitimate | 0.7395 | 0.9186 | 0.8194 | 19996 |
| phishing | 0.8361 | 0.5619 | 0.6721 | 14773 |
| macro avg | 0.7878 | 0.7403 | 0.7457 | 34769 |

Accuracy 76.71%, false positive rate 8.14%,
average precision 0.8240, Brier score 0.1869,
log loss 0.5788. Phishing recall has a 95% domain bootstrap
interval of 55.35% to 57.07% (1,000 resamples of the fitted model's test groups).

![Test confusion matrix and reliability](url-v1.png)

The model missed 6,472 phishing URLs and flagged 1,627 legitimate URLs.
The source classes have different collection patterns. Scores may reflect those
patterns and are unverified on current traffic. A hostname cannot distinguish
different pages on one site. No DNS, content or reputation checks are performed.

## Runtime

AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD, one native thread. Fit 8.671 s, test batch
0.664 s on precomputed inputs. File 514,033 bytes.
Verification and loading 145.09 ms. First synthetic prediction
0.94 ms. Over 100 warm synthetic calls including parsing,
median 0.37 ms and p95 0.41 ms. Process startup excluded.
[Metadata and SHA-256](url-v1.json)

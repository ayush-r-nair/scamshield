# URL feature selection

Run from the repository root after the initial split. Use the pinned environment.

```powershell
python -B -m ml.training.audit_url
```

The command verifies both file digests and the suffix package version, checks
URL group separation, and joins records by dataset and ID. It reads the
combined files but computes statistics only on training rows. It replaces
`artifacts/metrics/url_features_train.json`. No URL, domain, row ID or fitted
preprocessor is exported. See the [source card](dataset_cards/README.md).
UCI code 0 means phishing and 1 means legitimate.

## Shared extractor

Use `ml.features.url.url_features` and the fixed order in `FEATURE_NAMES`.
The input is a single absolute HTTP(S) string up to 8,192 characters.
InvalidURL means unavailable. Keep it separate from numeric feature vectors.
The parser does not follow links, resolve hosts or decode query values.

| Feature group | Measurement |
|---|---|
| Lengths | Character counts for full input, host, path, query and fragment |
| Structure | Nonempty slash-separated path segments and ampersand-separated query fields |
| Host | Dots, hyphens and fraction of digits in the parsed host |
| Whole URL | Fraction of digits and count of percent escapes |
| Authority and scheme | HTTPS, user information, explicit port differing from the scheme default |
| Host type | IP literal, IDNA label, recognized public suffix and subdomain depth |

Host counts exclude brackets, port, credentials and a trailing root dot.
The bundled tldextract snapshot uses the same public suffix policy as the split generator.
For IP addresses and unknown suffixes, depth is zero and suffix_known is zero.
Indicators describe structure only. HTTPS, IDNA or an unusual port cannot
establish legitimacy, fraud or domain ownership.

## Before training

Compare rejection counts by class, then inspect the means, medians, 95th
percentiles and nonzero counts among accepted rows. Review large differences
in URL length, HTTPS use and empty paths as possible dataset shortcuts.
Do not change the frozen split or silently treat rejected rows as legitimate.
The audit fits no model. Reserve validation for comparing candidates and
the held-out test for the frozen decision.

## Hostname validation

The training audit accepted all 162,257 assigned rows. All 93,315 legitimate
URLs use HTTPS with empty paths, queries and fragments. Of 68,942 phishing
URLs, 49,002 have a nonempty path. This difference can inflate validation
scores even when domains are disjoint.

Run from the project root with the pinned environment.

```powershell
python -B -m ml.training.url
```

The command replaces `artifacts/metrics/url_validation.json`. It checks the
initial hashes and group assignments, then extracts training and validation
features. Invalid assigned inputs stop the run. No test features, fitted
models or raw URLs are exported.

Compare scaled logistic regression, a 60-tree random forest capped at depth
12 and histogram boosting with 15 leaves and 100 iterations. Scaling is
fitted inside the training pipeline. Each estimator runs with one native
thread and seed 42. The host view uses host length, dots, hyphens, digit
ratio, IP and IDNA indicators, suffix recognition and subdomain depth.
The full view includes all 19 features as a shortcut diagnostic.

UCI 0 becomes positive class 1 for phishing. At scores of 0.5 or higher
predict phishing. Matrix rows are actual and columns predicted, both in
legitimate, phishing order. FPR is the fraction of legitimate validation
rows flagged. Review macro F1, phishing precision, recall, average precision,
Brier score, log loss and reliability points (nonempty bins of width 0.1).
Batch timing covers validation probabilities only.

Check mean average precision drops after shuffling each column three times
on the same seeded sample of up to 3,000 validation rows. Correlated inputs
can mask importance. Shuffling can create unrealistic combinations.
Separate synthetic probes compare four reserved hosts with and without a
slash, path, query or both. Inspect prediction flips and score changes.
These probes cannot estimate real-world false alarms. Host-only models
should be invariant but can still learn collection patterns. Review the
diagnostics before choosing a candidate. Keep the test partition locked.

## Hostname selection and frozen evaluation

Full histogram boosting reached 99.60% validation macro F1, but a slash
alone flipped three of four synthetic decisions. HTTPS and path length
dominated its permutation results. Exclude these full URL models from selection.

Run `python -B -m ml.training.tune_url` to compare RF and histogram boosting
with and without balanced class weights at thresholds 0.30 through 0.70 in
steps of 0.10. The 17-feature view adds entropy, character diversity,
digit and consonant runs, registrable domain length, longest subdomain label,
vowel and adjacent repeat ratios, and letter-digit transitions. The reduced
view removes dot count, depth and both domain length features. See
[all 12 fits](../artifacts/metrics/url_tuning.json).

| Best validation setting per view | Threshold | Macro F1 | Phishing recall |
|---|---:|---:|---:|
| Original eight, balanced boosting | 0.30 | 68.84% | 50.80% |
| Enhanced 17, balanced boosting | 0.30 | 71.12% | 45.62% |
| Reduced 13, balanced boosting | 0.30 | 69.45% | 47.82% |
| Hostname character logistic regression | 0.30 | 74.99% | 56.83% |

Run `python -B -m ml.training.url_chars` for the [character comparison](../artifacts/metrics/url_chars.json).
After input validation, extract the lowercase IDNA hostname without a trailing
root dot or one leading www. Ignore scheme, credentials, port, path, query
and fragment. Fit character TF-IDF (2–4, minimum document frequency 5,
30,000 term cap, sublinear TF) on training hosts only. Use logistic regression
with C=2. The 0.30 cutoff yielded the highest macro F1 among the five tested
cutoffs and a 7.99% validation false positive rate. At 0.40 this rate fell
to 4.12% but recall fell to 49.39%. The lower cutoff prioritizes detection.

The [frozen result](../artifacts/metrics/url-v1.md) uses 33,718 test domain
groups. Test metrics are for reporting only. See [reproduction](training.md).

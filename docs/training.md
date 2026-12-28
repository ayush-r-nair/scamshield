# Model training and evaluation

Start with [data access](../data/README.md) for the sources and preparation
order. Keep raw files, private splits and trained pipelines local.
The [split metadata](../artifacts/metrics/splits.json) pins the cleaned inputs
and group manifest. Use the repository's pinned Python environment.

## Results

| Task | Selected model | Validation macro F1 | Test macro F1 | Test detection |
|---|---|---:|---:|---:|
| [SMS](../artifacts/metrics/sms-v1.md) | Calibrated character SVM | 89.48% | 89.29% | 70/79 smishing |
| [URL](../artifacts/metrics/url-v1.md) | Hostname character logistic regression | 74.99% | 74.57% | 8,301/14,773 phishing |
| [Email](../artifacts/metrics/email-v1.md) | Calibrated word SVM | 98.77% | 98.89% | 214/221 phishing |

SMS misclassified nine smishing messages as spam. The URL model missed
6,472 phishing examples. Its reliability plot shows that observed phishing
fractions generally exceed mean scores in this sample. Treat scores as
signals for review. A low score cannot rule out fraud. No paired fusion or
external generalization claim follows from these independent datasets.

Email v1 uses [a separate grouped split](email.md). The [publisher](https://zenodo.org/records/8339691)
does not establish a spam-versus-phishing separation for CEAS-08. An
[independent evaluation](https://journalcybersecurity.com/wp-content/uploads/6-Oct-2026.pdf#page=6)
also describes the mixed positive class. CEAS-08 remains excluded. Email v1
uses Nazario positives and legitimate Enron and SpamAssassin mail. Source
identity alone predicts the labels. New-source performance remains unknown.

## Reproduction

For an independent reproduction, start with an empty directory outside
the existing checkout. The following PowerShell commands copy the training
source and dependency list into a new sibling folder without copying any
private data, existing models or published test outputs. Run once from the
repository root with the Python 3.11 environment activated.

```powershell
$experiment = New-Item -ItemType Directory -Path ../scamshield-experiment -ErrorAction Stop
Copy-Item -Recurse ml,backend,tests,requirements.txt -Destination $experiment.FullName
Set-Location $experiment.FullName
python -m pip install --only-binary=:all: -r requirements.txt
```

Use the [data guide](../data/README.md) to acquire and prepare the source
files inside that folder. Compare the regenerated audit and split hashes
with the original reports before proceeding. Do not run this procedure
in the existing evaluation workspace.

From the project root in the activated environment, after data preparation, run the
experiments on the frozen splits. The validation commands replace their
aggregate reports. See [SMS](sms_validation.md) and [URL](url_features.md).

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python -B -m ml.training.sms
python -B -m ml.training.tune_sms
python -B -m ml.training.audit_url
python -B -m ml.training.url
python -B -m ml.training.tune_url
python -B -m ml.training.url_chars
python -B -m ml.preprocessing.email
python -B -m ml.training.email
```

All three v1 test sets have been scored once. Only on an independent reproduction
with the same inputs and frozen decisions, run the guarded exporters
`python -B -m ml.training.finalize_sms`, `python -B -m ml.training.finalize_url`
and `python -B -m ml.training.finalize_email`.
The repository already contains the three test JSON reports. Existing
exports or reports block repeat runs by design. Preserve the published
reports and the original evaluation workspace. For an independent build,
use a separate experiment directory with fresh output paths and verify
the input and split hashes before training. Never use test results for
model selection. Regenerate charts and cards
without scoring via `python -B -m ml.evaluation.sms_report`,
`python -B -m ml.evaluation.url_report` or `python -B -m ml.evaluation.email_report`.

The runtime entry points are `load_sms` / `predict_sms` in `ml.sms_runtime`
and `load_url` / `predict_url` in `ml.url_runtime`. Only load files produced
by this project with an independently trusted digest. Joblib can execute
code. Never accept a model or matching digest from an untrusted caller.
Missing or corrupt artifacts and invalid inputs require unavailable status.
SMS and URL use their own 0.30 decision policies. Email uses
`load_email` and `predict_email` in `ml.email_runtime` with threshold 0.50.

For deployment, compare each locally produced artifact with the reviewed
[runtime pins](../backend/app/engines/scan.py). Independent builds can
produce different bytes. A mismatch leaves that detector unavailable.
Review provenance, dependencies and evaluation metadata before considering
a new model version. Never disable verification.

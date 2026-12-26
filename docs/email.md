# Email classifier

## Data and scope

Use Arifa Islam Champa's [Phishing Email Curated Datasets v1](https://zenodo.org/records/8339691)
(13 September 2023, DOI 10.5281/zenodo.8339691). Zenodo lists CC BY 4.0.
Credit the curator and the publications listed on the record. Preserve the
privacy of the underlying messages. Keep files, derived text and models
local. The preparation below changes the selection and normalizes the text.

Save the following in the ignored directory `data/raw/email/`. The
[manifest](../artifacts/metrics/email_splits.json) records file sizes,
publisher MD5 values, local SHA-256 values and measured counts.

| Zenodo file | Local filename | Included | Excluded |
|---|---|---|---|
| Nazario.csv | nazario-v1.csv | 1,565 label 1 phishing candidates | mailbox metadata removed during cleaning |
| SpamAssasin.csv | SpamAssasin.csv | 4,091 label 0 legitimate | 1,718 label 1 |
| Enron.csv | Enron.csv | 15,791 label 0 legitimate | 13,976 label 1 |

Only the dedicated Nazario phishing collection supplies positives.
The two other archives contain spam labels. Their positive rows cannot
reliably distinguish phishing from ordinary spam. Neither CEAS-08 nor
[MeAJOR v2](https://zenodo.org/records/18471483) contributes training
examples. The [MeAJOR audit](../artifacts/metrics/email_audit.json) found
108,684 TREC rows and one row with unusable metadata. The CSV had no
separately identifiable Nazario rows. To reproduce that optional audit,
save meajor_cleaned_preprocessed.csv as meajor-v2.csv and run
`python -B -m ml.preprocessing.email_audit`.

**Source bias is a major limitation.** The archive alone would separate
the selected labels perfectly. The classifier receives no source, sender,
receiver, dates, link flags or extracted metadata. However, formatting,
writing style and vocabulary can identify an archive. Even a perfect split
by message group cannot establish performance on new sources. Ordinary spam
is outside this binary benchmark. Independent, mixed-label evaluation is
needed before interpreting scores as inbox risk.

## Reproduction

Use the original Phase 1 SMS and CEAS-08 processed files for overlap checks.
They and the original split manifest remain unchanged. From the activated
repository environment run the following for a fresh experiment.

```powershell
python -B -m ml.preprocessing.email
python -B -m ml.training.email
```

The loader checks sizes and publisher digests. It removes mailbox control
messages, invalid text and repeats. It checks exact normalized overlap with
usable SMS and CEAS-08 texts. URL tokens, tokens containing @, common
technical headers, known source names and placeholders are stripped.
Digits collapse to 0. Subject and body are limited to 300 and 2,000 normalized
characters respectively. The combined raw input limit is 100,000 characters.
Missing text raises an unavailable error. No email links are accessed.

After exclusions, 19,772 messages formed 15,709 groups. Matching normalized
bodies, templates and longer subject keys are joined transitively. This
heuristic can miss reworded campaigns and reply chains. Seed 42 assigns
whole groups to training (12,810 legitimate and 1,030 phishing), validation
and test (each 2,745 legitimate and 221 phishing). No assigned group crosses
partitions. The private email_v1.jsonl stores assignments alongside texts.
Recheck embedded domain overlap separately before future fusion evaluation.

## Candidates

Compare word 1–2 grams (15,000 terms), character 3–4 grams (25,000 terms)
and their sparse union. Each TF-IDF branch requires two training documents.
Compare multinomial Naive Bayes, logistic regression and linear SVM. For SVM
fit sigmoid calibration from three stratified grouped training folds with
both vectorizers fitted inside each fold. Final estimators use training only.
Validation compares macro F1, phishing precision, recall, average precision
and probability quality at a fixed 0.50 threshold. See the [nine results](../artifacts/metrics/email_validation.json).

## Frozen model

The word SVM matched the combined SVM's 214/221 validation detections with
three false alarms instead of five. It also led on macro F1 and average
precision. The combined model had slightly lower Brier loss. The simpler
word SVM with C=1 and grouped sigmoid calibration was frozen before test.
See the [model card](../artifacts/metrics/email-v1.md).

Only in a clean reproduction, run `python -B -m ml.training.finalize_email`.
The v1 exporter refuses to overwrite prior results. For chart regeneration
alone run `python -B -m ml.evaluation.email_report`. Use
`ml.email_runtime.load_email(path, trusted_sha256)` on local project-produced
bytes only. Call `predict_email(model, subject, body)` on extracted plain text.
Passing an empty string for one field is supported. The function does not
parse MIME, open attachments, verify senders or retrieve links. An error or
an unavailable score cannot establish safety.

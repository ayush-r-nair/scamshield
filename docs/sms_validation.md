# Phase 2 SMS comparison

From the repository root with the pinned environment and original Phase 1
files in place, run the following in PowerShell.

```powershell
.\.venv\Scripts\python.exe -B -m ml.training.sms
```

Each run replaces artifacts/metrics/sms_validation.json. The checksums cover
the complete files, including locked rows. Only train and validation batches
are retained. No model is saved and no test predictions are made.

Compare word unigrams and bigrams (15k cap), character sequences of length
3–5 (25k cap), and their sparse concatenation. Both branches discard terms
seen in fewer than two training documents. NB and logistic regression use
native probabilities. Linear SVM uses sigmoid calibration on three grouped
out-of-fold training predictions per experiment (one prediction per record).
The final SVM pipeline fits all training rows. Native thread pools use one thread.

Review macro F1, which weights the three classes equally. Check smishing
precision (how often alerts are correct), recall (how many cases are caught)
and average precision (ranking across thresholds). Lower Brier score and
log loss indicate better probability predictions. Both reflect more than
calibration alone. Prefer logistic regression when results are comparable.

Confusion matrix rows are true classes and columns are predictions in the
listed label order. The 95% recall interval uses 1,000 validation group
bootstrap draws, skipping draws without positives. It omits training and
selection uncertainty. Batch seconds measure one predict_proba call on the
whole validation set. They exclude model loading.

Review the aggregate results and freeze the candidate before test evaluation.
See the [dataset card](dataset_cards/README.md) for source limitations.

## Character SVM follow-up

The initial character SVM caught 68/79 validation smishing messages. Five
went to ham and six to spam. Eleven spam messages and zero ham messages
triggered smishing alerts. Macro F1 was 0.8902. Recheck these counts in
the baseline argmax row before comparing variants.

```powershell
.\.venv\Scripts\python.exe -B -m ml.training.tune_sms
```

This replaces artifacts/metrics/sms_tuning.json and preserves sms_validation.json.
Each fit changes at most one baseline setting. C of 0.5 or 2 changes how
strongly training errors are penalized, balanced weights give minority
classes more influence, and shorter or longer character sequences change
the context available to the model. The vocabulary cap stays fixed.

Argmax picks the most probable class. The other rules additionally flag
smishing at or above 0.40 or 0.30, preserving all existing smishing alerts.
These are experimental overrides. They leave probability metrics unchanged.
Console false_ham and false_spam count smishing alerts on each actual class.
The JSON compares individual decisions against baseline argmax in aggregate.
Check recovered misses alongside new misses, ham false alerts, spam false
alerts, macro F1 and precision. Prefer the baseline if gains are marginal.
Repeated validation comparisons can overstate improvements. Keep the final
test locked until both the pipeline and decision rule are frozen.

## Frozen SMS v1

Selected shorter (2–4) character sequences, C=1, no class weights and the
0.30 override. Validation recall rose from 68/79 to 73/79 at the cost of
three additional false alerts. Precision fell from 86.08% to 83.91%.
Keep the same training partition and three-fold calibration procedure.

Run once from the project root after tests pass.

```powershell
.\.venv\Scripts\python.exe -B -m ml.training.finalize_sms
```

The exporter reserves artifacts/models/sms-v1.joblib before test prediction.
Keep this file private. An existing model or results file blocks reruns.
If interrupted, inspect existing outputs before any recovery attempt.
If artifacts/metrics/sms-v1.json exists, rebuild the PNG and Markdown only
with `python -B -m ml.evaluation.sms_report`.

Use ml.sms_runtime.load_sms with the SHA-256 from a trusted local run or
reviewed repository metadata. Never accept an outside model and checksum
pair. Use predict_sms for the frozen override and smishing score. The
estimator's default predict method omits that override.

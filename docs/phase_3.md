# Phase 3 · Local risk engine

Run from the repository root with the Phase 2 virtual environment and locally
produced artifacts. The engine requires no service or account. It performs
no network lookups. No API, web form or upload route is included here.

## Local use

```powershell
python -B -m pytest tests -q -p no:cacheprovider
python -B -m ml.evaluation.fusion
```

The second command requires the private Phase 1 manifest, SMS records and
trusted local models. It replaces the aggregate validation report. It never
fits a model or reopens a Phase 2 test partition for scoring.

```python
from backend.app.engines.scan import Engine

engine = Engine()
report = engine.scan("message", "Send your OTP immediately")  # synthetic
print(report.status, report.decision.index, report.decision.band)
```

Use `engine.scan("email", body, subject=subject, sender=sender)` or
`engine.scan("url", value)`. The optional sender is unverified and has no
weight. For screenshots call `engine.screenshot(image_bytes, "message")`
or select `"email"` to analyze the extracted text as body. Review
`report.ocr.text` and resubmit corrections through the text route. OCR text
is sensitive plain text for editing. Escape it at rendering time and never
log reports. The UI belongs to a later phase.

The engine loads each local model independently using pinned Phase 2
SHA-256 values. Replacing a model requires a reviewed pin update. Never
accept an external Joblib file. Missing or invalid files degrade only the
affected detector. See [model cards and dataset limitations](phase_2.md).

## Evidence and limits

Offsets are half-open Python character indices into the original text.
Email uses subject, a line feed and body when subject is present.
Screenshot offsets reference recognized text. Evidence excerpts are
HTML-escaped for inert display, so slice the original before escaping.
Do not turn them into links. SMS modeling separately applies NFC and
whitespace normalization. Email uses the Phase 2 field normalizer.

Maximum lengths are 10,000 characters for SMS, 100,000 for subject and body
together, 1,000 for subject, 320 for sender and 8,192 for a URL.
Extraction recognizes visible HTTP(S), www and dotted domain candidates.
Bare domains get an explicit inferred HTTPS flag. In prose, a dotted token
without a scheme, www prefix, port, path, query or fragment must have a
recognized offline public suffix. This can miss new or private suffixes.
Standalone URL input bypasses this prose filter. First occurrence wins
for duplicate identical candidates. Inspect at most eight distinct links.
Report truncation, rejected links and per-link structural features. The
URL score uses the maximum available hostname score. A single outlier can
dominate. Dotted words can be false matches, and obfuscated addresses,
line breaks and OCR errors can hide links. No ownership claims are made.

Behavior v1 counts each family once and caps the sum at 100. Urgency adds
10, threats 15, claimed authority 15, credential requests 30, payment
requests 25, unrealistic incentives 15 and isolation 20. English clause
and negation checks suppress common security reminders. They can miss
sarcasm, indirect quotations, paraphrases and unusual spacing. These
matches explain rule points only. They do not explain classifier internals.

## Decision policy

Multiply available scores by weights 45 for text, 35 for URLs and 20 for
behavior, divide by the available weight sum and scale to 100. Use the
smishing score for messages. For URL-only input use the URL signal alone.
No URL in a message is not applicable. A successful empty rule scan is zero.
Each signal distinguishes available, unavailable, failed, partial and
not applicable. Coverage is a pair of fully available and applicable counts.
Partial URL evidence contributes a score but does not count as complete.
OCR is a prerequisite and has no separate numeric weight.

Bands start at 0 (low detected risk), 30 (moderate), 60 (high) and 80
(critical). Compare before rounding. No scores or unusable OCR causes
abstention. A detector failure, individual model alert, sensitive request,
uncertain input or other warning suppresses a low conclusion. Retain the
base value for audit. Display only the nullable final index and band.
An available score range of at least 0.60 signals disagreement. Rule points
and model scores differ in meaning, so this is a heuristic. Individual
scores of 0.90 or above get a separate warning. The index is not a probability.

Escalation defaults off. With `Policy(escalate=True)`, a strong URL and
available behavioral score of at least 0.30 raise a lower index to 60 and
record the reason. This policy is provisional. No gain has been demonstrated.

## OCR and categories

Pillow 13.0.0 and Tesseract 5.4.0.20240606 with English data were tested
locally. Windows installation used
`winget install --id UB-Mannheim.TesseractOCR --exact --version 5.4.0.20240606 --source winget`.
Use the standard Program Files location or inject a trusted reader.
Accept single-frame PNG or JPEG, at most 5,000,000 bytes and 8 million
pixels, 16 to 6,000 pixels per side. Apply orientation, grayscale and
contrast, then pipe PNG to Tesseract with an eight-second timeout and one
OpenMP thread. No temporary screenshot files. Require eight alphanumeric
characters, mean word confidence at least 65 and at most 10,000 extracted
characters. These quality gates cannot ensure accurate transcription.

Profiles v1 include nine suspected categories plus two contrast profiles.
The engine checks the default Hugging Face cache for all-MiniLM-L6-v2
revision c9745ed1d9f207416be6d2e6f8de32d1f16199bf (English, Apache-2.0
per its cached model card). It compares the ten runtime files against the
local snapshot digests in backend/app/engines/minilm.json. These pins detect
changes relative to the reviewed installation. No weights are committed.
The optional environment used sentence-transformers 6.3.0, torch 2.16.0 and
transformers 5.27.1. Loading sets PyTorch CPU threads to one. Restart the
process after provisioning the cache. Missing dependencies, a digest mismatch
or load errors leave rule-based categorization or unknown active.
For a different location of that same trusted snapshot, supply
`Engine(matcher=Matcher.local(trusted_folder))` using Matcher from
`backend.app.engines.categories`. Local files only, CPU, safetensors and
no remote code. Cache reference vectors per instance. Take the best cosine
over two reference strings per profile and 400-character chunks with stride
320. Beyond 32 chunks fall back to rules. Require similarity 0.50 and
margin 0.07, otherwise return unknown. Contrast winners also return unknown.
These thresholds lack real-world category validation. A local integration test
loads the pretrained model with network calls blocked, checks two synthetic
reference sentences and verifies that switching to rules preserves the risk
decision. Run `python -B -m ml.evaluation.categories` for the [synthetic
diagnostic](../artifacts/metrics/categories_synthetic.json). The fixed thresholds
matched 18 of 22 hand-written labels. Three intended categories returned
unknown and one ambiguous example was assigned courier. Six total predictions
were unknown. This small fixture set cannot establish real-world accuracy.

## Measured validation diagnostic

The [aggregate report](../artifacts/metrics/fusion_validation.json) uses the
SMS validation split. Of 869 messages, 801 had no detected link, three had
incomplete extraction and two overlapped URL training domain groups. The
remaining 63 included 18 smishing, 30 ham and 15 spam. Compare at the
moderate-or-higher cut of 30 with smishing as the positive class.

| Signal | Smishing flagged | Other flagged | Abstained |
|---|---:|---:|---:|
| SMS | 15 | 5 | 0 |
| Behavior | 0 | 0 | 0 |
| [Original fusion](../artifacts/metrics/fusion_baseline.json) | 14 | 5 | 28 |
| Revised extraction, same weights | 14 | 3 | 13 |
| Revised with escalation | 14 | 3 | 13 |
| Revised with experimental weights 65/20/15 | 15 | 4 | 11 |

Nineteen original abstentions had only inferred links without a recognized
suffix. The evaluation still selects the original 63 using the broad parser.
After filtering, 24 ham, three spam and one smishing message had no remaining
link and used text and behavior only. No link-level truth labels are available.
Revised fusion withheld two positive and 11 negative cases. Of the remaining
positive cases, two fell below 30. The text-heavy variant caught one more
positive with one extra false alert. Keep the original weights given this
small, reused validation subset. No general improvement over SMS alone
has been established. No test data were used to tune
the policy. The email training representation strips URL tokens, so this
diagnostic makes no claim about email or screenshots. A fresh matched
evaluation is needed before claiming gains.

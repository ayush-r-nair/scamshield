# Dataset sources and preparation

Source review on 26 December 2026. The three manual downloads are independent
classification tasks. Keep raw CSV files and derived records local. The aggregate
[initial audit](../../artifacts/metrics/dataset_audit.json) records SHA-256 hashes,
missing cells, class counts and character length percentiles.

## SMS

Sandhya Mishra and Devpriya Soni, [Mendeley Data v1, 2022](https://data.mendeley.com/datasets/f45bkkt8pr/1),
CC BY 4.0. Save Dataset_5971.csv under data/raw/sms. Read as Windows-1252
because strict UTF-8 failed. The original encoding remains uncertain.
Use TEXT and case-normalized LABEL only. Ignore the three supplied flags.
The 5,971 records include 4,844 ham, 489 spam and 638 smishing messages.
All 34 conflicting normalized groups span spam and smishing. Quarantine all
members. The source uses internet examples and OCR, so wording and labeling
artifacts may persist. Do not assume coverage of recent Indian scams.

## Email

The email classifier uses [a separate email v1 corpus](../email.md) and private split.
The following hold applies to CEAS-08 only.

Arifa Islam Champa, [Phishing Email Curated Datasets v1, Zenodo 2023](https://zenodo.org/records/8339691).
Save CEAS_08.csv under data/raw/email. The publisher MD5 matches
1f0d59191eec892a709995d48cd8decb. The [NLM catalog](https://datasetcatalog.nlm.nih.gov/dataset?q=0002120019)
lists CC BY 4.0 for DOI 10.5281/zenodo.8339691. Keep messages private.
Rights to redistribute individual underlying emails remain unverified.

The [curators' study](https://www.researchgate.net/publication/382212910_Curated_Datasets_and_Feature_Analysis_for_Phishing_Email_Detection_with_Machine_Learning)
reports 17,312 legitimate and 21,842 scam emails for CEAS-08. These totals
match raw codes 0 and 1 respectively. This mapping is inferred from counts.
The [original CEAS challenge](https://ceas.cc/2008/challenge.html) evaluated
spam filtering. The study does not establish that ordinary spam was separated
from phishing in this subset. Preserve numeric codes and **hold phishing
training and evaluation** pending evidence of that distinction or an approved
alternative source.

Use subject and body. Keep blank subjects when a body exists. Ignore sender,
receiver, date and URLs flag. Historical boilerplate, quoted replies and
source-specific text can still leak labels. Inspect markers before training.

## URL

Arvind Prasad and Shalini Chandra, [UCI PhiUSIIL, 2024](https://archive.ics.uci.edu/dataset/967/phiusil-phishing-url-dataset),
CC BY 4.0. Extract PhiUSIIL_Phishing_URL_Dataset.csv under data/raw/url.
UCI specifies 0 for phishing (100,945) and 1 for legitimate (134,850).
Keep URL and label only. Ignore all supplied features and file identifiers.
No pages are visited. Curated website sampling and URL lengths may create
shortcuts that fail on current traffic.

## Reproduction and review

Use Python 3.11 and the root requirements.txt. Run from the repository root.

```powershell
python ml/preprocessing/audit.py
python ml/preprocessing/clean.py
python ml/preprocessing/split.py
python -m pytest tests -q
```

Stop on errors. Read CSV cells as strings. Cleaning trims fields, compares
case-folded whitespace-collapsed text or trimmed case-sensitive URL strings,
and retains the first nonconflicting representative. The one-based data record
ID excludes the header. Exclusion logs contain only IDs and reasons. Keep
data/processed private, including JSONL, exclusions and splits.csv.

Group identical message bodies across both text sources. Also link matching
templates of at least five tokens after masking HTTP(S) links, digits and
punctuation, and email subjects of at least 12 characters after reply-prefix
removal. Merge matches transitively. This heuristic can merge unrelated
messages or miss paraphrases. Group URL records by offline registrable domain,
falling back to hostname or IP. Exclude ungroupable URLs and domains detected
in explicit HTTP(S) links in held-out communications. Bare or obfuscated links
can escape this check. Recheck overlap with the final extractor before fusion.

Seed 42 shuffles ties before largest-group-first assignment targeting
70/15/15 by class and dataset. Review artifacts/metrics/cleaning.json and
splits.json for losses, class distributions and hashes. Zero group overlap
applies only to the implemented keys. Preserve the reviewed manifest, keep
test membership locked, and use validation for model selection. No training
or evaluation is part of this procedure.

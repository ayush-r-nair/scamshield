# Data access

The dashboard uses trained classifiers. It does not need the training
CSVs for inference. This directory holds local files only, apart from
this guide. The repository publishes preparation code, aggregate counts,
checksums and evaluation reports. Individual emails and messages can
contain identifying details. Redistribution rights for underlying
messages are also uncertain.

## What went into each classifier?

| Task | Training | Validation | Held-out test | Grouping |
|---|---:|---:|---:|---|
| SMS | 4,059 | 869 | 869 | Related messages and templates |
| Email | 13,840 | 2,966 | 2,966 | Bodies, templates and subjects |
| URL | 162,257 | 34,769 | 34,769 | Registrable domain or fallback host |

Check the [SMS and URL split report](../artifacts/metrics/splits.json)
and [email manifest](../artifacts/metrics/email_splits.json). The email
counts above come from the separate email v1 selection. CEAS-08 appears
in the initial audit and overlap checks only.

## Try synthetic inputs

These examples show the API fields. They are invented for testing and
have no ground-truth labels. Submit each object to the corresponding
[API route](../docs/api.md).

| Route | JSON body |
|---|---|
| Message | `{"text":"The library closes at six."}` |
| Email | `{"subject":"Schedule","body":"The meeting starts at noon.","sender":"team@example.org"}` |
| URL | `{"url":"https://example.org/shop"}` |

For OCR, take a screenshot of the first sentence and select Message.
The [browser tests](../frontend/tests/dashboard.spec.ts) also generate
readable and blank images in memory.

## Reproduce the datasets

1. In a separate working copy, create `data/raw/sms`, `data/raw/email` and
   `data/raw/url`. Download only from the publisher records linked below.
2. Follow the [dataset cards](../docs/dataset_cards/README.md) for the
   Mishra and Soni SMS CSV, CEAS-08 and UCI PhiUSIIL. Review attribution,
   licenses and filename conventions before processing.
3. Follow the [email selection guide](../docs/email.md) for Nazario,
   SpamAssassin and Enron. Keep the original files local. Never open links
   found inside them.
4. Compare hashes with the [audit](../artifacts/metrics/dataset_audit.json)
   and email manifest. Run the preparation commands in the dataset cards,
   then follow [training and evaluation](../docs/training.md).

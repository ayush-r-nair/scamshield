# ScamShield

ScamShield helps you inspect a suspicious message, email, URL or screenshot
before acting on it. The local dashboard highlights requests for sensitive
information, shows which detectors agree or disagree, and suggests ways to
verify the request independently.

![ScamShield desktop overview with four scan modes and detector availability](docs/images/overview-1440.png)

[Mobile view](docs/images/overview-375.png) · [API reference](docs/api.md) ·
[Data sources](data/README.md) · [Model evaluation](docs/training.md) ·
[Benchmarks and Docker](docs/testing-and-docker.md)

## What happens during a scan?

A message can ask for an OTP while linking to a familiar-looking domain.
ScamShield keeps those findings separate. You can see the text prediction,
the exact words matched by a rule and the hostname score alongside the
combined assessment. A low hostname score cannot verify a page or its owner.

| Input | Analysis | What to check |
|---|---|---|
| Message | SMS classifier, behavioral rules and embedded links | Requests for credentials, payment or urgent action |
| Email | Subject and body classifier, rules and links | Sender identity remains unverified |
| URL | Offline hostname classifier and structural features | No page content, redirects or live reputation checks |
| Screenshot | English Tesseract OCR followed by message or email analysis | Review extracted words and links, correct errors and rescan |

```mermaid
flowchart TD
    A["Next.js dashboard"] --> B["FastAPI validation and resource limits"]
    B -->|Screenshot| C["Pillow and Tesseract"]
    C -->|Usable text| D["Message or email analysis"]
    C -->|Insufficient text| R["Review extraction and resubmit"]
    B -->|Message or email| D
    B -->|URL| E["Offline hostname model"]
    D -->|Extracted links| E
    D --> F["Text classifier"]
    D --> G["Behavioral rules"]
    D --> H["Category matching"]
    E --> I["Risk index and evidence coverage"]
    F --> I
    G --> I
    H --> J["Report and recommended actions"]
    I --> J
    J --> A
    R --> A
```

The [risk engine](docs/risk-engine.md) weights text, URL and rule signals
45/35/20 and renormalizes over available scores. The 0–100 index is a
decision aid. A score of 70 does **not** mean a 70% probability of fraud.
An unavailable index means the evidence was insufficient. Review warnings
even when a score is present.

## Getting started

### Explore a fresh clone

**Trained models and raw datasets are excluded from Git.** You can run
the synthetic checks below with Python 3.11 before obtaining any data.
Use PowerShell from the repository root.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m pytest tests/test_api.py tests/test_engine.py -k "not local" -q -p no:cacheprovider
```

To explore the UI with missing detectors, start the API in that terminal.

```powershell
.\.venv\Scripts\python.exe -B -m backend.app.main
```

In a second terminal with Node.js 22 and npm installed, run the following.

```powershell
cd frontend
$env:NEXT_TELEMETRY_DISABLED = '1'
npm.cmd ci --ignore-scripts --no-audit --no-fund
npm.cmd run dev
```

Open [the dashboard](http://127.0.0.1:3000) and try a
[synthetic example](data/README.md). Check [API readiness](http://127.0.0.1:8000/health).
Missing models limit results. Local OCR requires
[English Tesseract](docs/risk-engine.md#ocr-and-categories).

### Run all four modes with Docker Compose

Place trusted, project-produced `sms-v1.joblib`, `email-v1.joblib` and
`url-v1.joblib` in `artifacts/models/`. Only load artifacts whose hashes
match the reviewed [model pins](backend/app/engines/scan.py). Joblib
deserialization can execute code. There is no public model download.
See [training and export](docs/training.md) for independent reproduction.

Stop any development servers on ports 3000 and 8000. From the repository
root with Docker Desktop running in Linux container mode, run these commands.

```powershell
docker compose up --build --wait --wait-timeout 100
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
```

Visit [the dashboard](http://127.0.0.1:3000). The default images include
English OCR and use rule-based categories. Optional MiniLM matching
requires separately provisioned local weights. To stop both services,
run `docker compose down`.

### Try a message through the API

```powershell
$body = @{text="Send your OTP immediately at https://example.org/verify"} | ConvertTo-Json
$scan = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/v1/analyze/message -ContentType application/json -Body $body
$scan.status
$scan.report.decision
$scan.report.evidence
```

This example is synthetic. Keep real messages out of shell history.
The [API guide](docs/api.md) covers uploads, limits and error responses.

## Evaluation

Each row measures a separate classifier on its own grouped held-out set.
Follow the model links for class-level results and confusion matrices.

| Classifier | Test records | Macro F1 | Target class | Target recall |
|---|---:|---:|---|---:|
| [SMS v1](artifacts/metrics/sms-v1.md) | 869 | 89.29% | Smishing | 70/79 |
| [URL v1](artifacts/metrics/url-v1.md) | 34,769 | 74.57% | Phishing | 8,301/14,773 |
| [Email v1](artifacts/metrics/email-v1.md) | 2,966 | 98.89% | Phishing | 214/221 |

The URL classifier missed 6,472 phishing URLs. Email labels align with
the source archives, so the high email score may reflect archive-specific
writing patterns. A [63-message validation comparison](docs/risk-engine.md#measured-validation-diagnostic)
did not establish a gain from combining signals over the SMS model alone.

## Verification and privacy

The local Windows suite passed 54 tests. Two Chrome tests against Docker
Compose exercised all four modes at 1440 and 375 pixels, including OCR
correction and blank-image handling. On a Ryzen 5 5600H, median warm
in-process latency ranged from 6.57 ms for a URL to 142.74 ms for a
screenshot across 30 synthetic requests per mode.
See [reproduction commands and measurement limits](docs/testing-and-docker.md).

Scans run locally. The app keeps no scan history, renders links as inert
text and uses an offline public suffix snapshot. Installation and image
builds need network access. The API has no authentication. Keep it on
loopback and omit private content from bug reports and screenshots.

## Follow the code

1. Start in [the dashboard](frontend/app/page.tsx). Follow the scan form
   into [the API client](frontend/app/api.ts) to see the request payload.
2. Find the matching [FastAPI route](backend/app/main.py) and its
   [validation schema](backend/app/schemas/scans.py).
3. Trace the [scan service](backend/app/services/scans.py) into the
   [engine](backend/app/engines/scan.py). Compare the extracted evidence
   with the inputs to [risk fusion](backend/app/engines/fusion.py).
4. Return to [the report component](frontend/app/reports.tsx) to see how
   the UI handles disagreement, missing scores and corrected OCR text.
5. For the training side, follow the [data guide](data/README.md) through
   preparation, group splits, validation and frozen model evaluation.

## Further work

- Evaluate email classification on sources containing both classes.
- Investigate disagreement when an urgent credential request includes a low-scoring hostname.
- Improve warning readability and test OCR correction on more screenshot layouts.

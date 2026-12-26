# ScamShield

ScamShield aims to help people assess suspicious messages, emails, URLs and
screenshots locally. The planned reports will explain warning signs and
suggest ways to verify a request independently.

## Current status

The [Phase 3 local engine](docs/phase_3.md) combines SMS, URL and experimental
email classifiers with behavioral evidence and English screenshot OCR.
The [Phase 4 FastAPI backend](docs/phase_4.md) exposes six local endpoints.
The dashboard is pending. Optional semantic matching defaults to
rule-based categories when offline weights are unavailable.

| Held-out task | Records | Macro F1 | Target precision | Target recall |
|---|---:|---:|---:|---:|
| [SMS smishing](artifacts/metrics/sms-v1.md) | 869 | 89.29% | 86.42% | 88.61% |
| [URL phishing](artifacts/metrics/url-v1.md) | 34,769 | 74.57% | 83.61% | 56.19% |
| [Email phishing](artifacts/metrics/email-v1.md) | 2,966 | 98.89% | 99.07% | 96.83% |

Email labels are confounded with archive source. Generalization to current
inboxes is unknown. The hostname model misses many phishing URLs. No model can verify
safety. See the [Phase 2 report](docs/phase_2.md) for limitations and commands.

## Windows setup

With Python 3.11 installed, run these commands in PowerShell from the
repository root. Skip the first command if you already have a project environment.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest tests/smoke -v
```

The tests check the Python environment, pinned package versions and imports,
and offline domain extraction using a synthetic example.

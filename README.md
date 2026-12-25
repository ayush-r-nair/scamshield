# ScamShield

ScamShield aims to help people assess suspicious messages, emails, URLs and
screenshots locally. The planned reports will explain warning signs and
suggest ways to verify a request independently.

## Current status

The development environment and smoke tests are ready. No datasets have
been audited, no models have been trained, and scanning is unavailable.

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

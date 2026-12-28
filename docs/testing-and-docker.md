# Testing, benchmarks and Docker

## Windows baseline · 28 December 2026

Ayush ran the following from the repository root on a Ryzen 5 5600H laptop
with 16 GB RAM, 12 logical CPUs, Windows build 26300 and Python 3.11.9.
The suite passed 54 tests in 19.89 seconds.

```powershell
.\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider
.\.venv\Scripts\python.exe -B -m backend.benchmark --samples 30
```

FastAPI TestClient ran serially with all three v1 classifiers, English OCR
and the local MiniLM snapshot enabled. App initialization after imports took
6,700.308 ms. Peak Python working set was 657.48 MiB. Each route used
one fixed synthetic input, one first request and 30 warm requests.
The first requests share one app and run in table order.

| Route | First ms | Warm mean ms | Median ms | P95 ms | Python CPU (% of one core) |
|---|---:|---:|---:|---:|---:|
| Message | 92.870 | 22.644 | 23.243 | 24.850 | 100.9 |
| Email | 22.753 | 18.517 | 17.925 | 20.827 | 101.0 |
| URL | 8.278 | 6.572 | 6.565 | 7.053 | 102.3 |
| Screenshot | 147.329 | 144.778 | 142.742 | 157.607 | 16.5 |

Warm P95 is the 29th sorted observation. Timings include in-process
request handling and OCR wait time, excluding browser and network time.
CPU and memory exclude the separate Tesseract process. CPU can exceed
100% across threads. This small run measures repeat latency only.
It cannot establish production throughput, accuracy or Docker performance.

## Run the containers

Use Docker Desktop with Linux containers and Compose. Stop any local
servers on ports 3000 and 8000. Keep the three trusted project-produced
files under `artifacts/models/` as `sms-v1.joblib`, `email-v1.joblib` and
`url-v1.joblib`. Restore them from your trusted local build or follow
[model training](training.md) for training provenance. The backend verifies
the pinned digests before loading. Do not substitute third-party files.
The whole directory is mounted read-only. Keep unrelated files out.

```powershell
docker compose config --quiet
docker compose up --build --wait --wait-timeout 100
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
```

Open http://127.0.0.1:3000 on the Docker host. The browser calls the
loopback API directly. The build needs internet access for base images,
Debian packages including English Tesseract, PyPI wheels and npm packages.
Runtime uses a bridge with IP masquerading disabled, local-only DNS
upstream and loopback port bindings. These settings do not guarantee a
complete egress firewall. The public
suffix parser uses its packaged snapshot. The default container uses
category rules and reports semantic matching unavailable. It does not
download MiniLM. Category results can differ from the Windows baseline.

For the browser smoke test, install Chrome and Node 22 on the host.
Run from the repository root with the containers up.

```powershell
Push-Location frontend
try {
    npm.cmd ci --ignore-scripts --no-audit --no-fund
    $env:REUSE_DASHBOARD = '1'
    npm.cmd test
} finally {
    Remove-Item Env:REUSE_DASHBOARD -ErrorAction SilentlyContinue
    Pop-Location
}
docker compose down
```

The CI workflow exercises synthetic backend cases, frontend compilation
and Compose configuration without the private datasets or model files.

## Verification

The first internal-only Docker network prevented host access. After
switching to the bridge above, Compose built and started both images.
Docker reported the two loopback bindings and disabled masquerading.
The frontend returned HTTP 200 and API health reported all three
classifiers and OCR available, semantic revision null as expected.
Using the existing host Playwright installation with REUSE_DASHBOARD=1,
both Chrome tests passed in 5.9 seconds (1440 and 375 px). They cover
four routes, inert evidence, blank OCR, corrected text and model metrics.
The Python offline test blocks DNS and socket connections during engine
startup and scans. Browser tests reject external requests. No packet
capture, physical phone test or hosted CI execution was performed.
Base tags and system packages can change on future clean builds.

# Phase 4 · Understanding the local API

An API is an agreement about how programs communicate. The dashboard will
know the request format and response fields. It won't have to know how to
load a model, recognize screenshot text or calculate the risk index.

## Follow one scan

1. A client sends an HTTP request to a server. The method describes the
   operation. GET reads information. POST submits data to process. The path
   identifies the operation. Together they form an endpoint.
2. Uvicorn listens on the local computer and passes the request to FastAPI.
   The path prefix `/v1` identifies the first API contract.
3. FastAPI finds the matching Python function. In [main.py](../backend/app/main.py)
   the decorator `@app.post("/v1/analyze/message")` registers that function.
   The annotation `payload: Message` tells FastAPI to use the Pydantic
   [input schema](../backend/app/schemas/scans.py) to validate JSON.
4. The [scan service](../backend/app/services/scans.py) passes the validated
   text to the Phase 3 engine. The model files are checked at startup and
   reused. No training runs when a user sends a request.
5. FastAPI converts the structured result to JSON. An HTTP 200 means the
   request was handled. Check the separate analysis status and warnings
   before displaying the result.

## Try it with two PowerShell terminals

From the repository root, with Python 3.11, trusted local models and the
[Phase 3 dependencies](phase_3.md), use the first terminal for the server.
Install the requirements only when setting up the environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m backend.app.main
```

Wait for startup. The process remains open while it listens on port 8000.
Use a second terminal for this synthetic example.

```powershell
$base = "http://127.0.0.1:8000"
Invoke-RestMethod "$base/health"
$payload = @{text="Never share your OTP."} | ConvertTo-Json
$result = Invoke-RestMethod "$base/v1/analyze/message" -Method Post -ContentType "application/json" -Body $payload
$result.status
$result.report.decision
$result.report.advice
```

Press Ctrl+C in the first terminal to stop the server. Avoid putting real
private messages in terminal history. Use synthetic examples for testing.

## Contract

| Method | Path | Data |
|---|---|---|
| GET | `/health` | Startup readiness of detectors, OCR and optional semantic model |
| GET | `/v1/models` | Model versions, expected digests, thresholds and matching historical test reports when available |
| POST | `/v1/analyze/message` | JSON with required text, up to 10,000 characters |
| POST | `/v1/analyze/email` | JSON with subject or body, optional sender. Limits of 1,000 for subject, 100,000 combined and 320 for sender |
| POST | `/v1/analyze/url` | JSON with url, up to 8,192 characters. Offline parsing only |
| POST | `/v1/analyze/screenshot` | Multipart image file and source_type set to message or email |

Example JSON bodies for the email and URL endpoints follow.

```json
{"subject":"Meeting","body":"Tomorrow at noon","sender":"team@example.org"}
```

```json
{"url":"https://example.org/products"}
```

Multipart requests send binary bytes alongside text fields. To test with a
synthetic image, replace the filename with a local PNG you created.

```powershell
curl.exe -F "source_type=message" -F "image=@synthetic.png;type=image/png" http://127.0.0.1:8000/v1/analyze/screenshot
```

The machine-readable schema is at `/openapi.json`. Public CDN-backed
documentation pages are disabled to keep the service offline.

## Reading a response

The envelope carries request_id, input_type, processing_ms (scan time
excluding upload), limitations, status and report. Complete means all
applicable scoring signals were available. Partial means a score could
still be returned with a detector missing. Insufficient means the final
index is null. Never substitute zero for a missing score.

Display report.decision.index and band together. The base index is for
audit only. Coverage is [available, applicable]. Check the warnings,
conflict and escalation fields alongside report.text, url, behavior,
links, evidence, category and advice. For screenshots, show report.ocr.text
in a plain-text editor and submit corrections to the relevant text endpoint.
Keep excerpts inert. See [offset and scoring conventions](phase_3.md).

Validation errors contain a request ID and a short error code without the
raw input. 400 indicates a malformed request, 408 upload timeout, 413 excess
bytes, 415 unsupported format, 422 invalid fields or image, 503 busy or
unavailable service and 504 scan deadline exceeded.

## Local operation

The built-in launcher disables access logs and binds only to loopback.
CORS permits the two local UI origins on port 3000. CORS is a browser
restriction, not authentication. Do not expose this local server publicly.
Responses use no-store. File bytes stay in memory with a 5 MB limit, a
16 KiB multipart overhead allowance and the Phase 3 image and pixel checks.
The request guard counts streamed bytes, including requests without a
Content-Length. JSON is capped at 1,210,000 bytes. Uploads have 12 seconds.
One process accepts four concurrent POST handlers and one CPU scan.
A timed-out scan keeps its slot until its thread returns. The 15-second
response deadline does not terminate the thread. Tesseract has its own
eight-second process timeout. Use a single worker on the development laptop.

Run `.\.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider`
to check the API, engine and model pipelines. API integration tests use
synthetic inputs with real local detectors where installed. They block
Python DNS and socket connections during model startup and inference.

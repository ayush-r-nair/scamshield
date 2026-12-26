import io
import socket
from threading import Event, Thread

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from backend.app.engines.categories import Matcher
from backend.app.engines.ocr import EXE, OCR
from backend.app.engines.scan import Engine
from backend.app.main import create_app
from backend.app.services.scans import ROOT

BASE = "/v1/analyze/"

def synthetic_image(size=(960, 120)):
    image = Image.new("RGB", size, "white")
    ImageDraw.Draw(image).text((20, 20), "Send your OTP immediately",
                               fill="black", font=ImageFont.load_default(size=46))
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(lambda: Engine(tmp_path, matcher=Matcher()))) as local:
        yield local

def test_readiness_and_contract(client):
    health = client.get("/health")
    assert health.json()["status"] == "degraded"
    assert "artifacts" not in health.text and "Users" not in health.text
    assert client.get("/v1/models").json()["url"]["status"] == "unavailable"
    schema = client.get("/openapi.json").json()
    assert len(schema["paths"]) == 6
    assert "multipart/form-data" in schema["paths"][BASE+"screenshot"]["post"]["requestBody"]["content"]
    r = client.post(BASE+"message", json={"text": "Hello there"})
    assert r.status_code == 200 and r.json()["status"] == "insufficient"
    assert r.json()["report"]["decision"]["index"] is None
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-request-id"] == r.json()["request_id"]

def test_invalid(client):
    for route, payload in [("message", {"text": " "}), ("message", {"text": 123}),
                           ("email", {}), ("email", {"body": "a"*100000, "subject": "a"}),
                           ("url", {"url": "javascript:invalid"}), ("url", {"url": "https://a..b"}),
                           ("message", {"text": "ok", "secret": "PRIVATE"})]:
        r = client.post(BASE+route, json=payload)
        assert r.status_code == 422 and "PRIVATE" not in r.text
    headers = {"content-type": "application/json"}
    assert client.post(BASE+"message", content=b"bad", headers=headers).status_code == 422
    assert client.post(BASE+"message", content=b"bad").status_code == 415
    chunks = iter([b"x"*700000, b"x"*700000])
    assert client.post(BASE+"email", content=chunks, headers=headers).status_code == 413
    assert client.post(BASE+"message", content=b"x"*1210001, headers=headers).status_code == 413
    assert client.post(BASE+"message", json={}).json()["error"] == "invalid_text"
    assert client.post(BASE+"url", json={"url": "http://"}).json()["error"] == "invalid_url"

def test_partial_and_corrupt_artifacts(tmp_path):
    (tmp_path / "sms-v1.joblib").write_bytes(b"corrupt")
    with TestClient(create_app(lambda: Engine(tmp_path, matcher=Matcher()))) as client:
        assert client.get("/health").json()["models"]["message"]["status"] == "failed"
        data = client.post(BASE+"message", json={"text": "Send your OTP immediately"}).json()
        assert data["status"] == "partial"
        assert data["report"]["decision"]["coverage"] == [1, 2]
        assert data["report"]["text"]["signal"]["score"] is None

def test_uploads(client):
    for data, mime, source, expected in [
            (b"bad", "image/png", "email", 422), (b"x", "image/gif", "message", 415),
            (b"x"*5000001, "image/png", "message", 413),
            (synthetic_image((6001, 20)), "image/png", "email", 422),
            (synthetic_image(), "image/png", "url", 422)]:
        response = client.post(BASE+"screenshot", data={"source_type": source},
                               files={"image": ("img", data, mime)})
        assert response.status_code == expected
    client.app.state.scans.engine.reader = lambda _: OCR("poor_quality", "unclear", 20.)
    result = client.post(BASE+"screenshot", data={"source_type": "message"},
                         files={"image": ("a.png", synthetic_image(), "image/png")}).json()
    assert result["status"] == "insufficient" and result["report"]["ocr"]["text"] == "unclear"

def test_cors_and_busy(client):
    for origin, status in [("http://localhost:3000", 200), ("https://example.org", 400)]:
        res = client.options(BASE+"message", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
        assert res.status_code == status
    entered, release = Event(), Event()

    def slow(data):
        entered.set()
        release.wait(5)
        return OCR("timeout")

    client.app.state.scans.engine.reader = slow
    thread = Thread(target=client.post, args=(BASE+"screenshot",), kwargs={
        "data": {"source_type": "email"}, "files": {"image": ("a.png", synthetic_image(), "image/png")}})
    thread.start()
    try:
        assert entered.wait(3)
        assert client.post(BASE+"message", json={"text": "Hi"}).status_code == 503
        assert client.get("/health").status_code == 200
    finally:
        release.set()
        thread.join()

def test_local_api_offline(monkeypatch):
    if not (ROOT / "artifacts/models/sms-v1.joblib").is_file() or not EXE.is_file():
        pytest.skip("Local artifacts and Tesseract required")
    def block(*args, **kwargs):
        pytest.fail("Outbound network access")
    def offline_engine():
        monkeypatch.setattr(socket, "getaddrinfo", block)
        monkeypatch.setattr(socket.socket, "connect", block)
        return Engine(ROOT / "artifacts/models")
    with TestClient(create_app(offline_engine)) as client:
        assert client.get("/health").json()["status"] == "ok"
        models = client.get("/v1/models").json()
        assert all(m["test"]["records"] > 0 for m in models.values())
        for route, args in [
            ("message", dict(json={"text": "Send your OTP immediately at https://example.org"})),
            ("email", dict(json={"subject": "Meeting", "body": "Tomorrow at noon"})),
            ("url", dict(json={"url": "https://example.org/?a=1&b=2"})),
            ("screenshot", dict(data={"source_type": "email"},
                                files={"image": ("a.png", synthetic_image(), "image/png")}))]:
            r = client.post(BASE+route, **args)
            assert r.status_code == 200
            result = r.json()
            assert result["input_type"] == route and result["processing_ms"] > 0
            report = result["report"]
            assert report["advice"] and report["decision"]["coverage"][0] > 0
            if route == "screenshot":
                assert report["ocr"]["status"] == "available" and report["text"]["version"] == "email-v1"
            if route == "message":
                assert report["evidence"] and report["links"] and report["decision"]["coverage"] == [3, 3]

import io
import socket
import subprocess
from pathlib import Path
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont
from backend.app.engines.categories import Matcher, SNAPSHOT, default_matcher
from backend.app.engines.evidence import behavior, extract
from backend.app.engines.fusion import Policy, Signal, band, fuse
from backend.app.engines.ocr import EXE, OCR, parse_tsv, recognize
from backend.app.engines.scan import Engine

def score(value):
    return Signal("available", value)

def test_policy():
    assert fuse(score(.85), score(.95), score(.80)).base == 87.5
    assert fuse(score(.85), behavior=score(.8)).base == pytest.approx(83.46153846)
    assert fuse(url=score(.99)).index == 99
    assert fuse().index is None
    assert fuse(Signal("failed"), behavior=score(0)).index is None
    assert fuse(score(.1), Signal("partial", .1), score(0)).coverage == (2, 3)
    r = fuse(score(.10), score(.99), score(.05))
    assert r.conflict and r.index == 40.15 and r.strong_signals == ("url",)
    r = fuse(score(.1), score(.99), score(.30), Policy(escalate=True))
    assert r.index == 60 and r.escalation and r.base < 60
    assert fuse(score(.6), behavior=score(0)).conflict
    for value, expected in [(0, "low detected risk"), (29.999, "low detected risk"),
                            (30, "moderate"), (60, "high"), (80, "critical"), (100, "critical")]:
        assert band(value) == expected and fuse(url=score(value/100)).band == expected
    for invalid in (-1, 2, True, float("inf"), float("nan"), None):
        with pytest.raises(ValueError):
            score(invalid)
    with pytest.raises(ValueError):
        Policy(strong=.2)

def test_evidence():
    for warning in ("Never share your OTP", "Do not send money", "Don't give your PIN",
                    "Your bank will never ask you to share your OTP", "Your account is not blocked.",
                    "Meeting on Tuesday", "Newsletter: new products this weekend"):
        assert not behavior(warning, "message")
    text = "Never share your OTP. But send  your OTP immediately. Send your OTP immediately."
    findings = behavior(text, "message")
    assert [e.family for e in findings] == ["credentials", "urgency"]
    assert text[findings[0].start:findings[0].end] == "send  your OTP"
    assert behavior("Do not contact your bank", "message")[0].family == "isolation"
    links, truncated = extract("See (https://example.org/a). https://example.org/a www.example.net and demo.example.org")
    assert len(links) == 3 and not truncated and links[0].value == "https://example.org/a"
    assert extract(" ".join(f"https://a{i}.example" for i in range(9)))[1]
    assert not extract("Hello.therezz")[0]
    assert len(extract("https://a.invalid www.b.invalid c.invalid/path d.invalid?q=1")[0]) == 4

def test_missing(tmp_path):
    engine = Engine(tmp_path, matcher=Matcher())
    r = engine.scan("email", "Hello", subject="Hi")
    assert r.decision.index is None and r.url.status == "not_applicable"
    assert r.text.signal.status == "unavailable"
    assert engine.scan("url", "https://example.org").decision.index is None
    for invalid in ("http://", "https://a..org", "file:///example", "not a link"):
        assert engine.scan("url", invalid).url.status == "failed"
    for invalid in (" ", "a"*10001, "\x00"):
        with pytest.raises(ValueError):
            engine.scan("message", invalid)
    assert engine.scan("message", "Send your OTP").category.method == "rule"
    assert engine.scan("message", "Hi").category.name == "unknown"
    assert Matcher.local(tmp_path / "missing").encoder is None
    assert engine.scan("url", "https://example.org").status == "insufficient"
    assert engine.scan("message", "https://example.org").decision.coverage == (1, 3)
    assert engine.scan("message", " ".join(f"https://h{i}.example" for i in range(9))).decision.warnings[0] == "url_limit_exceeded"

def test_risk_boundaries_and_rules():
    assert fuse(score(.01), behavior=score(0), warnings=("sensitive_request",)).index is None
    assert fuse(url=Signal("partial", .85)).band == "critical"
    assert fuse(score(.1), score(.99), score(.3)).escalation is None
    assert fuse(score(.1), score(.99), score(.3), Policy(True)).escalation
    text = ("This is the police. Your account will be blocked. Pay a fee immediately. "
            "Do not contact your bank. Share your OTP. Claim your prize.")
    assert {e.family for e in behavior(text, "message")} == {
        "urgency", "authority", "threat", "credentials", "payment", "isolation", "incentive"}
    assert not behavior("Never share your password or send money.", "message")
    assert not behavior("No need to send money.", "message")

def test_synthetic_semantics():
    class Encoder:
        def encode(self, texts, **options):
            if len(texts) > 10:
                return np.eye(len(texts))
            result = np.zeros((len(texts), 22))
            result[-1, 0] = .8
            result[-1, 2] = .79 if "ambiguous" in texts[0] else .2
            return result
    matcher = Matcher(Encoder())
    assert matcher.match("x"*650, False).name == "bank_kyc"
    assert matcher.match("ambiguous", False).name == "unknown"

def test_local_semantics(monkeypatch):
    from importlib.util import find_spec
    if not SNAPSHOT.is_dir() or find_spec("sentence_transformers") is None:
        pytest.skip("Optional local MiniLM unavailable")
    def blocked(*args, **kwargs):
        pytest.fail("Network access during local encoding")
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    default_matcher.cache_clear()
    engine = Engine()
    assert engine.matcher.encoder is not None
    assert engine.matcher is default_matcher()
    text = "Pay a fee to secure employment."
    report = engine.scan("message", text)
    assert report.category.semantic_status == "available"
    assert report.category.name == "recruitment"
    assert report.decision == Engine(matcher=Matcher()).scan("message", text).decision
    assert engine.scan("message", "A routine appointment or purchase confirmation.").category.name == "unknown"

def screenshot():
    image = Image.new("RGB", (990, 110), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 46) if Path("C:/Windows/Fonts/arial.ttf").exists() else ImageFont.load_default(size=46)
    draw.text((15, 20), "Send your OTP immediately", font=font, fill="black")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()

def test_ocr_limits(tmp_path, monkeypatch):
    assert recognize(b"invalid").status == "invalid_image"
    assert recognize(b"x"*5000001).status == "invalid_size"
    wide = io.BytesIO()
    Image.new("L", (6001, 20)).save(wide, "PNG")
    assert recognize(wide.getvalue()).status == "invalid_dimensions"
    assert recognize(screenshot(), tmp_path / "missing").status == "unavailable"
    assert parse_tsv(b"header\n5\t1\t1\t1\t1\t1\t0\t0\t0\t0\t12\tuncertain").status == "poor_quality"
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("ocr", 8)
    monkeypatch.setattr(subprocess, "run", timeout)
    assert recognize(screenshot(), Path(__file__).resolve()).status == "timeout"
    engine = Engine(tmp_path, reader=lambda _: OCR("poor_quality", "Hello"))
    assert engine.screenshot(b"x", "message").decision.index is None
    assert Engine(tmp_path, reader=timeout).screenshot(b"x", "email").status == "insufficient"
    with pytest.raises(ValueError):
        engine.screenshot(b"x", "url")

def test_local_offline(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Unexpected network")
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    if not Path("artifacts/models/sms-v1.joblib").is_file():
        pytest.skip("Local model files absent")
    engine = Engine()
    assert not engine.errors
    r = engine.scan("message", "Pay a fee immediately https://example.org https://example.net?a=1&b=2")
    assert r.url.score == max(f.prediction.signal.score for f in r.links)
    assert "&amp;" in r.links[1].excerpt and r.decision.coverage == (3, 3)
    assert engine.scan("message", "Hello https://example.org http://").url.status == "partial"
    assert engine.scan("url", "https://example.net").decision.coverage == (1, 1)
    assert engine.scan("email", "Hello", subject="Meeting").text.version == "email-v1"
    assert engine.scan("message", "Weekly sale on books").text.version == "sms-v1"
    assert engine.scan("message", "Hello.therezz").url.status == "not_applicable"
    assert engine.scan("message", "Verify https://a.invalid").url.status == "available"
    assert engine.scan("message", "Never share your OTP").behavior.score == 0
    assert engine.scan("email", "Send your OTP immediately").decision.band != "low detected risk"

@pytest.mark.skipif(not EXE.is_file(), reason="External OCR missing")
def test_local_tesseract():
    engine = Engine()
    for source in ("email", "message"):
        result = engine.screenshot(screenshot(), source)
        assert result.ocr.status == "available" and "OTP" in result.ocr.text
        assert result.evidence[0].family == "credentials"
        if not engine.errors:
            assert result.text.signal.status == "available"

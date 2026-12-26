import re
import unicodedata
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Callable, Literal
from ml import email_runtime, sms_runtime, url_runtime
from ml.features.url import url_features
from .categories import Category, Matcher, default_matcher, recommendations
from .evidence import MAX_LINKS, Evidence, Link, behavior, extract, link
from .fusion import Decision, Policy, Signal, fuse
from .ocr import OCR, recognize

Source = Literal["message", "email", "url"]
PINS = {
    "message": (sms_runtime, "79120d3966a8b097b29705b0b14e13308bfeff72e7de2a19c812b34604297e21"),
    "email": (email_runtime, "aa29a709c860234b6c827603b754399fc983a74a9a3b6e8ae274145aab5308bd"),
    "url": (url_runtime, "ba5f92b70753d9fa11d661b5b77ab08319d5828b4de018943849624e02a64b0f"),
}

@dataclass(frozen=True)
class Prediction:
    signal: Signal
    label: str | None = None
    version: str = ""

@dataclass(frozen=True)
class URLFinding:
    start: int
    end: int
    excerpt: str
    inferred_scheme: bool
    prediction: Prediction
    features: dict

@dataclass(frozen=True)
class Report:
    source: Source
    text: Prediction
    url: Signal
    behavior: Signal
    links: list[URLFinding]
    evidence: list[Evidence]
    category: Category
    decision: Decision
    advice: list[str]
    ocr: OCR | None = None

    @property
    def status(self) -> str:
        if self.decision.index is None:
            return "insufficient"
        return "partial" if self.decision.coverage[0] < self.decision.coverage[1] else "complete"

def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())

class Engine:
    def __init__(self, folder: Path = Path("artifacts/models"), *, policy: Policy = Policy(),
                 matcher: Matcher | None = None, reader: Callable[[bytes], OCR] = recognize):
        self.policy, self.matcher, self.reader = policy, matcher or default_matcher(), reader
        self.models, self.errors = {}, {}
        for key, (module, digest) in PINS.items():
            kind = "sms" if key == "message" else key
            try:
                loader = getattr(module, "load_" + kind)
                self.models[key] = loader(folder / (module.VERSION + ".joblib"), digest)
            except FileNotFoundError:
                self.errors[key] = Signal("unavailable", reason="missing_model")
            except Exception:
                self.errors[key] = Signal("failed", reason="model_load_failed")

    def predict(self, key: Source, *args: str) -> Prediction:
        module = PINS[key][0]
        if key in self.errors:
            return Prediction(self.errors[key], version=module.VERSION)
        try:
            kind = "sms" if key == "message" else key
            predict = getattr(module, "predict_" + kind)
            label, score = predict(self.models[key], *args)
            return Prediction(Signal("available", score), label, module.VERSION)
        except Exception:
            return Prediction(Signal("failed", reason="prediction_failed"), version=module.VERSION)

    def inspect_link(self, raw: str, item: Link) -> URLFinding:
        if item.error:
            pred, features = Prediction(Signal("failed", reason=item.error)), {}
        else:
            pred, features = self.predict("url", item.value), url_features(item.value)
        return URLFinding(item.start, item.end, escape(raw[item.start:item.end]),
                          item.inferred_scheme, pred, features)

    def screenshot(self, data: bytes, source: Literal["message", "email"]) -> Report:
        if source not in ("message", "email"):
            raise ValueError("Select message or email")
        try:
            result = self.reader(data)
        except Exception:
            result = OCR("failed")
        if (result.status != "available" or result.confidence is None or not 65 <= result.confidence <= 100
                or not result.text.strip() or len(result.text) > 10000):
            missing = Signal("unavailable", reason="unusable_ocr")
            decision = fuse(missing, behavior=missing, warnings=("ocr_" + result.status,))
            return Report(source, Prediction(missing), Signal(), missing, [], [], Category(),
                          decision, ["Review or correct the extracted text and resubmit."], result)
        return self._scan(source, result.text, "", "", result)

    def scan(self, source: Source, text: str, *, subject: str = "", sender: str = "") -> Report:
        return self._scan(source, text, subject, sender, None)

    def _scan(self, source: Source, text: str, subject: str, sender: str, ocr: OCR | None) -> Report:
        if not isinstance(source, str) or source not in PINS or any(not isinstance(v, str) for v in (text, subject, sender)):
            raise ValueError("Invalid source or input")
        if source != "email" and (subject or sender):
            raise ValueError("Unexpected email fields")
        limit = {"message": 10000, "email": 100000, "url": 8192}[source]
        if len(subject) > 1000 or len(sender) > 320 or len(subject) + len(text) > limit:
            raise ValueError("Input too long")
        raw = subject + "\n" + text if subject else text
        if not raw.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", raw + sender):
            raise ValueError("Empty or malformed input")
        warnings, evidence = [], []
        prediction, rules = Prediction(Signal()), Signal()
        category = Category(semantic_status="not_applicable")
        if source == "url":
            items, truncated = [link(raw)], False
        else:
            items, truncated = extract(raw)
            args = (subject, text) if source == "email" else (normalize(text),)
            prediction = self.predict(source, *args)
            if sender:
                warnings.append("sender_not_verified")
            if source == "email" and (len(text) > 2000 or len(subject) > 300):
                warnings.append("email_model_may_truncate")
            if not re.search("[a-zA-Z]{2}", raw) or any(c.isalpha() and not c.isascii() for c in raw):
                warnings.append("language_or_input_uncertain")
            evidence = behavior(raw, "ocr" if ocr else source)
            if prediction.label in ("smishing", "phishing"):
                warnings.append("text_model_alert")
            if any(e.family in ("credentials", "payment") for e in evidence):
                warnings.append("sensitive_request")
            rules = Signal("available", min(100, sum(item.points for item in evidence)) / 100)
            category = self.matcher.match(raw, bool(evidence))
        findings = [self.inspect_link(raw, item) for item in items]
        signals = [f.prediction.signal for f in findings]
        scores = [s.score for s in signals if s.score is not None]
        url = Signal()
        if truncated:
            warnings.append("url_limit_exceeded")
        elif len(findings) == MAX_LINKS:
            warnings.append("high_url_count")
        if scores:
            partial = truncated or len(scores) != len(signals)
            url = Signal("partial" if partial else "available", max(scores))
            if any(f.prediction.label == "phishing" for f in findings):
                warnings.append("url_model_alert")
        elif signals:
            url = Signal("failed" if any(s.status == "failed" for s in signals) else "unavailable",
                         reason="no_valid_url_score")
        decision = fuse(prediction.signal, url, rules, self.policy, tuple(warnings))
        advice = recommendations(category, {item.family for item in evidence}, bool(decision.warnings))
        if findings:
            advice.append("Use a known address instead of following a supplied link. Hostname checks miss many threats.")
        if ocr:
            advice.append("Check extracted words and links against the screenshot before acting.")
        return Report(source, prediction, url, rules, findings, evidence, category, decision, advice, ocr)

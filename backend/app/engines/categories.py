import hashlib
import json
import re
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
import numpy as np

VERSION = "profiles-v1"
REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
SNAPSHOT = (Path.home() / ".cache/huggingface/hub" /
            "models--sentence-transformers--all-MiniLM-L6-v2/snapshots" / REVISION)
PROFILES = {
    "bank_kyc": ("kyc|bank verification", "Update bank identity documents or lose access.", "Check KYC requests in the bank's own app."),
    "payment": ("upi|qr code|collect request", "Approve a transfer to receive a refund.", "Review the amount and recipient independently before approving anything."),
    "recruitment": ("job offer|recruiter|hiring|job interview", "Pay a fee to secure employment.", "Check the vacancy on the employer's official careers page."),
    "courier": ("parcel|courier|delivery fee", "A package is held pending a delivery charge.", "Look up the shipment through the courier's own app."),
    "investment": ("investment|guaranteed returns|double your money", "Invest now for an unrealistic profit.", "Verify the provider independently before transferring money."),
    "rewards": ("lottery|prize|jackpot|reward", "A surprise prize requires payment.", "Verify the promotion independently and avoid paying to claim it."),
    "authority": ("digital arrest|police|arrest warrant|customs", "A caller claims official power and demands secrecy.", "Contact the agency through a separately sourced number."),
    "account": ("otp|password|verification code|one.time password", "Send a secret login code to restore access.", "Review sign-in activity from the official app."),
    "phishing": ("sign in|login|verify your account", "Follow a link to confirm credentials.", "Open the service directly to check the request."),
    "advice": ("never share|do not share", "Security reminder. Never give anyone a password.", ""),
    "routine": ("meeting|receipt", "A routine appointment or purchase confirmation.", ""),
}

@dataclass(frozen=True)
class Category:
    name: str = "unknown"
    method: str = "none"
    semantic_status: str = "unavailable"
    similarity: float | None = None
    margin: float | None = None
    version: str = VERSION

class Matcher:
    def __init__(self, encoder=None):
        self.encoder = encoder
        if encoder is not None:
            examples = [s for pattern, description, _ in PROFILES.values()
                        for s in (description, pattern.replace("|", " "))]
            self.refs = self.encode(examples)

    @classmethod
    def local(cls, trusted_folder: Path):
        if not trusted_folder.is_dir():
            return cls()
        try:
            pins = json.loads(Path(__file__).with_name("minilm.json").read_text(encoding="ascii"))
            for name, expected in pins.items():
                with (trusted_folder / name).open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        return cls()
            from sentence_transformers import SentenceTransformer
            import torch
            torch.set_num_threads(1)
            return cls(SentenceTransformer(str(trusted_folder.resolve()), device="cpu",
                                           local_files_only=True, trust_remote_code=False,
                                           model_kwargs={"use_safetensors": True}))
        except Exception:
            return cls()

    def encode(self, texts):
        matrix = np.asarray(self.encoder.encode(texts, normalize_embeddings=True, show_progress_bar=False))
        if matrix.ndim != 2 or len(matrix) != len(texts) or not np.isfinite(matrix).all():
            raise ValueError("Invalid local embeddings")
        return matrix

    def match(self, text: str, indicators: bool) -> Category:
        status = "unavailable"
        if self.encoder is not None:
            try:
                chunks = [text[i:i+400] for i in range(0, len(text), 320)]
                if len(chunks) <= 32:
                    scores = (self.encode(chunks) @ self.refs.T).reshape(len(chunks), -1, 2).max(axis=(0, 2))
                    first, second = scores.argsort()[-2:][::-1]
                    best, gap = float(scores[first]), float(scores[first] - scores[second])
                    name = list(PROFILES)[first]
                    if best < .50 or gap < .07 or name in ("routine", "advice"):
                        name = "unknown"
                    return Category(name, "semantic", "available", best, gap)
                status = "too_long"
            except Exception:
                status = "failed"
        if indicators:
            for name, (pattern, _, advice) in PROFILES.items():
                if advice and re.search(r"\b(?:" + pattern + r")\b", text, re.I):
                    return Category(name, "rule", status)
        return Category(semantic_status=status)

@lru_cache(maxsize=1)
def default_matcher() -> Matcher:
    return Matcher.local(SNAPSHOT)

def recommendations(category: Category, families: set[str], incomplete: bool) -> list[str]:
    steps = ["Verify the request through a known contact or official app, independently of this message."]
    if incomplete:
        steps.insert(0, "Review the input and any missing checks before relying on this result.")
    if "credentials" in families:
        steps.append("Keep passwords, PINs and one-time codes private.")
    if "payment" in families:
        steps.append("Pause the payment and confirm the request with the intended recipient.")
    if category.name in PROFILES and PROFILES[category.name][2]:
        steps.append(PROFILES[category.name][2])
    return steps

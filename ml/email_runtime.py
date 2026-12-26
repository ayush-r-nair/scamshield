import hashlib
import io
from pathlib import Path
import joblib
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.pipeline import Pipeline
from ml.features.email import email_text

VERSION = "email-v1"
THRESHOLD = .5

def load_email(path: Path, trusted_sha256: str):
    limit = 64 * 1024 * 1024
    with path.open("rb") as stream:
        payload = stream.read(limit + 1)
    if len(payload) > limit or hashlib.sha256(payload).hexdigest() != trusted_sha256:
        raise ValueError("Email artifact integrity check failed")
    bundle = joblib.load(io.BytesIO(payload))
    model = bundle["model"]
    if (bundle["version"] != VERSION or bundle["threshold"] != THRESHOLD
            or bundle["sklearn"] != sklearn.__version__
            or not isinstance(model, (Pipeline, CalibratedClassifierCV))
            or list(model.classes_) != [0, 1]):
        raise ValueError("Incompatible email artifact")
    return model

def predict_email(model, subject: str, body: str) -> tuple[str, float]:
    text = email_text(subject, body)
    score = float(model.predict_proba([text])[0, 1])
    return ("phishing" if score >= THRESHOLD else "legitimate"), score
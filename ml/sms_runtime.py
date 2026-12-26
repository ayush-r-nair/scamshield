import hashlib
import io
from pathlib import Path
import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV

LABELS = ["ham", "smishing", "spam"]
THRESHOLD = 0.30
VERSION = "sms-v1"

def decisions(probabilities: np.ndarray, threshold: float | None = None) -> np.ndarray:
    predicted = np.asarray(LABELS)[probabilities.argmax(axis=1)]
    if threshold is not None:
        predicted[probabilities[:, LABELS.index("smishing")] >= threshold] = "smishing"
    return predicted

def load_sms(path: Path, trusted_sha256: str) -> CalibratedClassifierCV:
    with path.open("rb") as stream:
        payload = stream.read(32 * 1024 * 1024 + 1)
    if len(payload) > 32 * 1024 * 1024 or hashlib.sha256(payload).hexdigest() != trusted_sha256:
        raise ValueError("SMS artifact integrity check failed")
    # Deserialize exactly the bytes verified above. A digest supplied by a
    # third party alongside their file cannot establish trust.
    bundle = joblib.load(io.BytesIO(payload))
    model = bundle["model"]
    if (bundle["version"] != VERSION or bundle["threshold"] != THRESHOLD
            or not isinstance(model, CalibratedClassifierCV) or list(model.classes_) != LABELS):
        raise ValueError("Incompatible SMS artifact")
    return model

def predict_sms(model: CalibratedClassifierCV, text: str) -> tuple[str, float]:
    if not isinstance(text, str) or not text.strip() or len(text) > 10000:
        raise ValueError("Missing or oversized SMS")
    probs = model.predict_proba([text])
    return str(decisions(probs, THRESHOLD)[0]), float(probs[0, LABELS.index("smishing")])
import hashlib
import io
from pathlib import Path
import joblib
import sklearn
from sklearn.pipeline import Pipeline
from ml.features.hostname import host_text
from ml.features.url import url_features

VERSION = "url-v1"
THRESHOLD = .30

def load_url(path: Path, trusted_sha256: str) -> Pipeline:
    limit = 32 * 1024 * 1024
    with path.open("rb") as stream:
        payload = stream.read(limit + 1)
    if len(payload) > limit or hashlib.sha256(payload).hexdigest() != trusted_sha256:
        raise ValueError("URL model integrity check failed")
    bundle = joblib.load(io.BytesIO(payload))
    model = bundle["model"]
    if (bundle["version"] != VERSION or bundle["threshold"] != THRESHOLD
            or bundle["sklearn"] != sklearn.__version__ or not isinstance(model, Pipeline)
            or list(model.classes_) != [0, 1]):
        raise ValueError("Incompatible URL model")
    return model

def predict_url(model: Pipeline, value: str) -> tuple[str, float]:
    url_features(value)
    score = float(model.predict_proba([host_text(value)])[0, 1])
    return ("phishing" if score >= THRESHOLD else "legitimate"), score
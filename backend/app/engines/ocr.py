import io
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from PIL import Image, ImageOps

EXE = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe" if os.name == "nt" else "/usr/bin/tesseract")

@dataclass(frozen=True)
class OCR:
    status: str
    text: str = ""
    confidence: float | None = None

def parse_tsv(data: bytes) -> OCR:
    if len(data) > 2_000_000:
        return OCR("oversized_output")
    lines, scores = {}, []
    for line in data.decode("utf8").splitlines()[1:]:
        row = line.split("\t", 11)
        if len(row) != 12 or row[0] != "5" or not row[11].strip():
            continue
        confidence = float(row[10])
        if not 0 <= confidence <= 100:
            return OCR("invalid_confidence")
        lines.setdefault(tuple(row[1:5]), []).append(row[11].strip())
        scores.append(confidence)
    text = "\n".join(" ".join(words) for words in lines.values())
    if len(text) > 10000:
        return OCR("oversized_output")
    mean = sum(scores) / len(scores) if scores else None
    usable = mean is not None and mean >= 65 and sum(c.isalnum() for c in text) >= 8
    return OCR("available" if usable else "poor_quality", text, mean)

def recognize(data: bytes, executable: Path = EXE) -> OCR:
    if not isinstance(data, bytes) or not 0 < len(data) <= 5_000_000:
        return OCR("invalid_size")
    try:
        with Image.open(io.BytesIO(data), formats=("PNG", "JPEG")) as image:
            if (image.width * image.height > 8_000_000 or max(image.size) > 6000
                    or min(image.size) < 16 or getattr(image, "n_frames", 1) != 1):
                return OCR("invalid_dimensions")
            gray = ImageOps.exif_transpose(image).convert("L")
            gray.info.clear()
            buf = io.BytesIO()
            ImageOps.autocontrast(gray).save(buf, format="PNG")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return OCR("invalid_image")
    if not executable.is_absolute() or not executable.is_file():
        return OCR("unavailable")
    try:
        run = subprocess.run([str(executable), "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
                             input=buf.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=8, check=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parse_tsv(run.stdout)
    except subprocess.TimeoutExpired:
        return OCR("timeout")
    except (OSError, ValueError, subprocess.CalledProcessError):
        return OCR("failed")
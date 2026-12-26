import asyncio
import json
import subprocess
from pathlib import Path
from time import perf_counter
from fastapi import HTTPException, Request
from threadpoolctl import threadpool_limits
from backend.app.engines.categories import REVISION, VERSION
from backend.app.engines.ocr import EXE
from backend.app.engines.scan import Engine, PINS
from backend.app.schemas.scans import ScanResponse

ROOT = Path(__file__).resolve().parents[3]

def ocr_ready() -> bool:
    try:
        result = subprocess.run([str(EXE), "--list-langs"], capture_output=True, timeout=4,
                                check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return b"eng" in result.stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return False

def metadata(engine: Engine) -> dict:
    models = {}
    for key, (module, digest) in PINS.items():
        entry = dict(version=module.VERSION, threshold=module.THRESHOLD,
                     status=engine.errors[key].status if key in engine.errors else "available",
                     sha256=digest, test=None)
        try:
            data = json.loads((ROOT / "artifacts/metrics" / f"{module.VERSION}.json").read_text(encoding="utf8"))
            if data["artifact"]["sha256"] == digest and data["version"] == module.VERSION and data["partition"] == "test":
                entry["test"] = dict(records=data["test_n"], labels=data["labels"],
                                     report=data["scores"]["report"], confusion=data["scores"]["confusion"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        models[key] = entry
    return models

def run_scan(engine: Engine, kind: str, *args, **kwargs):
    with threadpool_limits(limits=1):
        if kind == "screenshot":
            return engine.screenshot(*args)
        return engine.scan(kind, *args, **kwargs)

class Scans:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.models = metadata(engine)
        self.health = dict(status="degraded" if engine.errors else "ok",
                           models={k: {"version": v["version"], "status": v["status"]}
                                   for k, v in self.models.items()},
                           ocr=ocr_ready(), profiles=VERSION,
                           semantic_revision=REVISION if engine.matcher.encoder is not None else None)
        if not self.health["ocr"]:
            self.health["status"] = "degraded"
        self.slot = asyncio.Semaphore(1)

    async def analyze(self, request: Request, kind: str, *args, **kwargs) -> ScanResponse:
        if self.slot.locked():
            raise HTTPException(503, "busy")
        await self.slot.acquire()
        start = perf_counter()
        task = asyncio.create_task(asyncio.to_thread(run_scan, self.engine, kind, *args, **kwargs))

        def release(done):
            self.slot.release()
            if not done.cancelled():
                done.exception()

        task.add_done_callback(release)
        try:
            report = await asyncio.wait_for(asyncio.shield(task), timeout=15)
        except TimeoutError:
            raise HTTPException(504, "scan_timeout") from None
        except ValueError:
            raise HTTPException(422, "invalid_input") from None
        except Exception:
            raise HTTPException(503, "analysis_unavailable") from None
        if report.ocr and report.ocr.status in ("invalid_size", "invalid_dimensions", "invalid_image"):
            raise HTTPException(422, report.ocr.status)
        limitations = ["Risk is a provisional index. A low result cannot establish safety."]
        if report.links:
            limitations.append("Hostname analysis cannot verify page content or ownership.")
        if report.source == "email":
            limitations.append("Historical email results may reflect archive differences. Sender identity is unverified.")
        return ScanResponse(request_id=request.scope["request_id"], input_type=kind,
                            status=report.status, report=report, limitations=limitations,
                            processing_ms=round((perf_counter()-start)*1000, 3))
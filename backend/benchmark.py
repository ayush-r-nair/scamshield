import argparse
import io
import json
import math
import os
import platform
import statistics
import time
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from backend.app.main import create_app

def peak_mib() -> float:
    if os.name == "nt":
        import ctypes as ct
        from ctypes import wintypes as win

        class Counters(ct.Structure):
            _fields_ = [("cb", win.DWORD), ("faults", win.DWORD),
                        ("peak", ct.c_size_t), ("remaining", ct.c_size_t * 7)]

        counters = Counters()
        counters.cb = ct.sizeof(counters)
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = win.HANDLE
        memory = kernel.K32GetProcessMemoryInfo
        memory.argtypes = [win.HANDLE, ct.POINTER(Counters), win.DWORD]
        if not memory(kernel.GetCurrentProcess(), ct.byref(counters), counters.cb):
            raise ct.WinError(ct.get_last_error())
        return counters.peak / 2**20
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (2**20 if platform.system() == "Darwin" else 1024)

def synthetic_cases() -> dict:
    image = Image.new("RGB", (960, 120), "white")
    ImageDraw.Draw(image).text((20, 20), "Send your OTP immediately",
                               fill="black", font=ImageFont.load_default(size=46))
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return {
        "message": {"json": {"text": "Send your OTP immediately at https://example.org/verify"}},
        "email": {"json": {"subject": "Meeting", "body": "The meeting starts tomorrow at noon."}},
        "url": {"json": {"url": "https://example.org/"}},
        "screenshot": {"data": {"source_type": "message"},
                       "files": {"image": ("synthetic.png", buf.getvalue(), "image/png")}},
    }

def measure(client: TestClient, route: str, payload: dict, count: int) -> dict:
    samples = []
    for i in range(count + 1):
        if i == 1:
            cpu, wall = time.process_time(), time.perf_counter()
        start = time.perf_counter()
        response = client.post("/v1/analyze/" + route, **payload)
        elapsed = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        data = response.json()
        if data["status"] != "complete" or data["report"]["decision"]["index"] is None:
            raise RuntimeError(f"{route}: incomplete result, check local detectors")
        samples.append(elapsed)
    utilization = 100 * (time.process_time() - cpu) / (time.perf_counter() - wall)
    warm = sorted(samples[1:])
    return dict(first_ms=round(samples[0], 3), warm_n=count,
                mean_ms=round(statistics.mean(warm), 3),
                median_ms=round(statistics.median(warm), 3),
                p95_ms=round(warm[math.ceil(.95 * count)-1], 3),
                warm_python_cpu_pct_one_core=round(utilization, 1))

def main():
    parser = argparse.ArgumentParser(description="Serial synthetic in-process API benchmark")
    parser.add_argument("--samples", type=int, default=30)
    args = parser.parse_args()
    if not 1 <= args.samples <= 200:
        parser.error("Use 1 to 200 warm samples per route")
    cases = synthetic_cases()
    start = time.perf_counter()
    with TestClient(create_app()) as client:
        startup = time.perf_counter() - start
        health = client.get("/health").json()
        if health["status"] != "ok":
            raise RuntimeError("Check local models and Tesseract before benchmarking")
        results = {key: measure(client, key, payload, args.samples) for key, payload in cases.items()}
    print(json.dumps(dict(workload="synthetic, serial, FastAPI TestClient",
                          system=platform.platform(), python=platform.python_version(),
                          processor=platform.processor(), logical_cpus=os.cpu_count(),
                          health=health, app_startup_ms=round(startup*1000, 3),
                          peak_python_mib=round(peak_mib(), 2), routes=results), indent=2))

if __name__ == "__main__":
    main()

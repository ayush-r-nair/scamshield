from contextlib import asynccontextmanager
from typing import Callable
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from backend.app.api.limits import IMAGE_LIMIT, ImageParser, RequestLimits, failure
from backend.app.engines.scan import Engine
from backend.app.schemas.scans import Email, Error, Message, ScanResponse, URL
from backend.app.services.scans import ROOT, Scans

UPLOAD = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["image", "source_type"], "additionalProperties": False,
    "properties": {"image": {"type": "string", "format": "binary"},
                   "source_type": {"type": "string", "enum": ["message", "email"]}}}}}}}

async def image_input(request: Request) -> tuple[bytes, str]:
    try:
        form = await ImageParser(request.headers, request.stream(), max_files=1, max_fields=1,
                                 max_part_size=64).parse()
    except Exception:
        raise HTTPException(400, "invalid_multipart") from None
    try:
        file, source = form.get("image"), form.get("source_type")
        if not isinstance(file, UploadFile) or source not in ("message", "email"):
            raise HTTPException(422, "invalid_screenshot_fields")
        data = await file.read(IMAGE_LIMIT + 1)
        if len(data) > IMAGE_LIMIT:
            raise HTTPException(413, "too_large")
        signatures = {"image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}
        if file.content_type not in signatures:
            raise HTTPException(415, "unsupported_image")
        if not data.startswith(signatures[file.content_type]):
            raise HTTPException(422, "invalid_image")
        return data, source
    finally:
        await form.close()

def create_app(factory: Callable[[], Engine] | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        engine = factory() if factory else Engine(ROOT / "artifacts/models")
        app.state.scans = Scans(engine)
        yield

    app = FastAPI(title="ScamShield", version="1.0.0", lifespan=lifespan,
                  docs_url=None, redoc_url=None, redirect_slashes=False,
                  responses={code: {"model": Error} for code in (400, 408, 413, 415, 422, 503, 504)})
    app.add_middleware(RequestLimits)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
                       expose_headers=["X-Request-ID"])

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = first["loc"][-1] if first["loc"] else None
        code = "invalid_" + field if field in ("text", "subject", "body", "sender", "url") else "invalid_input"
        if first["type"] == "json_invalid":
            code = "invalid_json"
        return failure(request.scope, 422, code)

    @app.exception_handler(StarletteHTTPException)
    async def rejected(request: Request, exc: StarletteHTTPException):
        code = exc.detail if isinstance(exc, HTTPException) else "invalid_request"
        return failure(request.scope, exc.status_code, code)

    @app.get("/health")
    async def health():
        return app.state.scans.health

    @app.get("/v1/models")
    async def models():
        return app.state.scans.models

    @app.post("/v1/analyze/message")
    async def message(request: Request, payload: Message) -> ScanResponse:
        return await app.state.scans.analyze(request, "message", payload.text)

    @app.post("/v1/analyze/email")
    async def email(request: Request, payload: Email) -> ScanResponse:
        return await app.state.scans.analyze(request, "email", payload.body,
                                             subject=payload.subject, sender=payload.sender or "")

    @app.post("/v1/analyze/url")
    async def url(request: Request, payload: URL) -> ScanResponse:
        return await app.state.scans.analyze(request, "url", payload.url)

    @app.post("/v1/analyze/screenshot", openapi_extra=UPLOAD)
    async def screenshot(request: Request) -> ScanResponse:
        data, source = await image_input(request)
        return await app.state.scans.analyze(request, "screenshot", data, source)

    return app

app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, access_log=False)
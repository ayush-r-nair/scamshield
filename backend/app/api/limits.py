import asyncio
from uuid import uuid4
from starlette.datastructures import Headers, MutableHeaders
from starlette.formparsers import MultiPartParser
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

IMAGE_LIMIT = 5_000_000
MULTIPART_LIMIT = IMAGE_LIMIT + 16384
JSON_LIMIT = 1_210_000

class ImageParser(MultiPartParser):
    spool_max_size = MULTIPART_LIMIT

def failure(scope: Scope, status: int, code: str) -> JSONResponse:
    return JSONResponse({"request_id": scope["request_id"], "error": code}, status_code=status,
                        headers={"Cache-Control": "no-store", "X-Request-ID": scope["request_id"]})

class RequestLimits:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.uploads = asyncio.Semaphore(4)

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        scope["request_id"] = str(uuid4())

        async def respond(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Request-ID"] = scope["request_id"]
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        async def reject(status, code):
            await failure(scope, status, code)(scope, receive, send)

        if scope["method"] != "POST":
            return await self.app(scope, receive, respond)
        if self.uploads.locked():
            return await reject(503, "busy")
        photo = scope["path"] == "/v1/analyze/screenshot"
        headers = Headers(scope=scope)
        media = headers.get("content-type", "").split(";")[0].strip().lower()
        if media != ("multipart/form-data" if photo else "application/json") or "content-encoding" in headers:
            return await reject(415, "unsupported_media")
        limit = MULTIPART_LIMIT if photo else JSON_LIMIT
        length = headers.get("content-length", "0")
        if not length.isdecimal() or len(length) > 12:
            return await reject(400, "invalid_length")
        if int(length) > limit:
            return await reject(413, "too_large")
        async with self.uploads:
            body = bytearray()
            try:
                async with asyncio.timeout(12):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunk = message.get("body", b"")
                        if len(body) + len(chunk) > limit:
                            return await reject(413, "too_large")
                        body.extend(chunk)
                        if not message.get("more_body", False):
                            break
            except TimeoutError:
                return await reject(408, "upload_timeout")
            delivered = False

            async def replay():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            await self.app(scope, replay, respond)
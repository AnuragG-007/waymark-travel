"""Bound browser API requests before parsing or entering database transactions."""
from uuid import uuid4

from anyio import fail_after
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_UPLOAD = 4 * 1024 * 1024

MAX_JSON = 32 * 1024
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class BrowserAPIGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_private(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
            await send(message)

        async def refuse(status: int, code: str) -> None:
            await JSONResponse(
                {"error": {"code": code, "trace_id": str(uuid4())}}, status_code=status
            )(scope, receive, send_private)

        if scope["method"] not in WRITE_METHODS:
            await self.app(scope, receive, send_private)
            return
        headers = Headers(scope=scope)
        if headers.get("x-waymark") != "1" and headers.get("x-civicassist") != "1":
            await refuse(403, "write_header_required")
            return

        path = scope["path"].rstrip("/")
        is_photo = scope["method"] == "POST" and path.startswith("/v1/issues/") and path.endswith("/photos")
        limit = MAX_UPLOAD if is_photo else MAX_JSON
        media_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        photo_type = media_type in {"application/octet-stream", "image/jpeg", "image/png", "image/webp"}
        supported = photo_type if is_photo else media_type == "application/json" or media_type.endswith("+json")
        length = headers.get("content-length")
        size = 0
        if length is not None:
            if not length.isascii() or not length.isdecimal():
                await refuse(400, "invalid_content_length")
                return
            # Bound the conversion even when a header has an unusually long digit string.
            normalized = length.lstrip("0") or "0"
            if len(normalized) > len(str(limit)) or int(normalized) > limit:
                await refuse(413, "photo_too_large" if is_photo else "request_too_large")
                return
            size = int(normalized)
        if size and not supported:
            await refuse(415, "unsupported_content_type")
            return

        body = bytearray()
        try:
            with fail_after(15):
                while True:
                    chunk = await receive()
                    if chunk["type"] == "http.disconnect":
                        return
                    if chunk["type"] != "http.request":
                        await refuse(400, "invalid_request_body")
                        return
                    data = chunk.get("body", b"")
                    if len(body) + len(data) > limit:
                        await refuse(413, "photo_too_large" if is_photo else "request_too_large")
                        return
                    body.extend(data)
                    if not chunk.get("more_body", False):
                        break
        except TimeoutError:
            await refuse(408, "request_timeout")
            return
        if body and not supported:
            await refuse(415, "unsupported_content_type")
            return

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send_private)

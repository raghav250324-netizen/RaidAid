"""Security helpers shared by the whole backend: secret redaction (logs and errors), path containment,
request body limits, security headers and the per-IP rate limit. Kept in one small module so the rules are easy to audit."""
import json
import logging
import re
from pathlib import Path
from typing import Annotated

from fastapi import HTTPException
from fastapi import Path as PathParam
from pydantic import Field
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

REDACTED = "[redacted]"

# ---- input shapes shared by every endpoint ----
RESOURCE_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"  # scout and run ids: letters, digits, "_" and "-" only
TAG_MAX_LENGTH = 32  # raw length accepted from a request; real tags are much shorter and are checked again by normalize_tag
NOTE_MAX_LENGTH = 1000
ResourceId = Annotated[str, PathParam(pattern=RESOURCE_ID_PATTERN)]
TagField = Annotated[str, Field(max_length=TAG_MAX_LENGTH)]

# ---- request body limits (bytes) ----
BODY_LIMIT_DEFAULT = 1 * 1024 * 1024  # JSON bodies: rules, overrides, constraints...
BODY_LIMIT_SLACK = 64 * 1024  # lets a route answer slightly oversized uploads with its own friendly message
BODY_LIMITS = {  # (method, path) -> limit; the routes still enforce their exact limits (10 MB image, 5 MB export)
    ("POST", "/scout"): 10 * 1024 * 1024 + BODY_LIMIT_SLACK,
    ("POST", "/village/import"): 5 * 1024 * 1024 + BODY_LIMIT_SLACK,
}

# Shapes of secrets that may appear in an exception message or a URL even when we do not know their value.
_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),  # Google API keys
    re.compile(r"(?i)\b(api[_-]?key|key|password|passwd|token|secret)=([^&\s'\"]+)"),
)
_installed = False


def redact(text: str) -> str:
    """Replace every configured secret, and anything shaped like a key or password, with [redacted]."""
    for secret in settings.secret_values():
        text = text.replace(secret, REDACTED)
    text = _SECRET_PATTERNS[0].sub(REDACTED, text)
    return _SECRET_PATTERNS[1].sub(lambda m: f"{m.group(1)}={REDACTED}", text)


class UnsafePathError(ValueError):
    """A file name that would leave its folder (or is not a valid name at all)."""


def safe_join(base: Path, name: str) -> Path:
    """base / name, but only if the result is really inside base once symlinks and ".." are resolved.
    Every file path built from a request value (a tag, an id, a hash) goes through this."""
    try:
        root = base.resolve()
        candidate = (root / name).resolve()
    except (OSError, ValueError) as e:  # for example an embedded NUL character
        raise UnsafePathError("Not a valid file name.") from e
    if candidate == root or not candidate.is_relative_to(root):
        raise UnsafePathError("That file name is outside its folder.")
    return candidate


def _too_large(limit: int) -> HTTPException:
    return HTTPException(413, f"That request is too large (the limit is {limit // 1024:,} KB).")


class BodyLimitMiddleware:
    """Stops oversized request bodies before they are buffered in memory: by Content-Length when it is sent,
    and by counting bytes as they stream in when it is not (chunked uploads)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        limit = BODY_LIMITS.get((scope["method"], scope["path"]), BODY_LIMIT_DEFAULT)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > limit:
            await self._reject(send, limit)
            return

        received = 0

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _too_large(limit)  # an HTTPException: FastAPI passes it through while reading the body, so the client gets a 413
            return message

        await self.app(scope, counting_receive, send)

    @staticmethod
    async def _reject(send: Send, limit: int) -> None:
        body = json.dumps({"detail": _too_large(limit).detail}).encode()
        await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


def install_log_redaction() -> None:
    """Make every log line pass through redact(), including tracebacks, whichever logger or handler wrote it. Safe to call twice."""
    global _installed
    if _installed:
        return
    original = logging.Formatter.format

    def format_redacted(self: logging.Formatter, record: logging.LogRecord) -> str:
        return redact(original(self, record))

    logging.Formatter.format = format_redacted  # type: ignore[method-assign]
    _installed = True

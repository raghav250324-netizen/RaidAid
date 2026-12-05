"""Security helpers shared by the whole backend: secret redaction (logs and errors), path containment,
request body limits, security headers and the per-IP rate limit. Kept in one small module so the rules are easy to audit."""

import json
import logging
import re
import time
from pathlib import Path
from typing import Annotated

from fastapi import HTTPException
from fastapi import Path as PathParam
from pydantic import Field
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

REDACTED = "[redacted]"

# ---- input shapes shared by every endpoint ----
RESOURCE_ID_PATTERN = (
    r"^[A-Za-z0-9_-]{1,64}$"  # scout and run ids: letters, digits, "_" and "-" only
)
TAG_MAX_LENGTH = 32  # raw length accepted from a request; real tags are much shorter and are checked again by normalize_tag
NOTE_MAX_LENGTH = 1000
ResourceId = Annotated[str, PathParam(pattern=RESOURCE_ID_PATTERN)]
TagField = Annotated[str, Field(max_length=TAG_MAX_LENGTH)]

# ---- request body limits (bytes) ----
BODY_LIMIT_DEFAULT = 1 * 1024 * 1024  # JSON bodies: rules, overrides, constraints...
BODY_LIMIT_SLACK = (
    64 * 1024
)  # lets a route answer slightly oversized uploads with its own friendly message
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
    if "\\" in name:  # a separator on Windows, an ordinary character on Linux: refuse on both
        raise UnsafePathError("Not a valid file name.")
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
                    raise _too_large(
                        limit
                    )  # an HTTPException: FastAPI passes it through while reading the body, so the client gets a 413
            return message

        await self.app(scope, counting_receive, send)

    @staticmethod
    async def _reject(send: Send, limit: int) -> None:
        body = json.dumps({"detail": _too_large(limit).detail}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    # The API only serves JSON and images; the interactive docs (/docs) load their assets from a CDN, so they get a looser policy.
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
    # Browsers only honour this over HTTPS (a deployment); on http://localhost it is ignored, so development is unaffected.
    (b"strict-transport-security", b"max-age=63072000; includeSubDomains"),
    # The API never needs a powerful browser feature.
    (
        b"permissions-policy",
        b"camera=(), microphone=(), geolocation=(), payment=(), usb=(), display-capture=()",
    ),
]
DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")
DOCS_CSP = b"frame-ancestors 'none'; base-uri 'none'"


class SecurityHeadersMiddleware:
    """Adds the basic security headers to every HTTP response, and a Server-Timing header with how long the app took
    to start answering (measured, shown in the browser dev tools network panel)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        docs = scope["path"].startswith(DOCS_PATHS)
        started = time.perf_counter()

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                timing = f"app;dur={(time.perf_counter() - started) * 1000:.1f}".encode()
                names = {name for name, _ in message.get("headers", [])}
                extra = [
                    (n, DOCS_CSP if (docs and n == b"content-security-policy") else v)
                    for n, v in SECURITY_HEADERS
                    if n not in names
                ]
                extra.append((b"server-timing", timing))
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.app(scope, receive, send_with_headers)


# ---- per-IP rate limit on the endpoints that start work or call a model ----
RATE_WINDOW_SECONDS = 60.0
RATE_LIMITED_PREFIXES = (
    "/scout",
    "/runs",
    "/village",
)  # POST only; reads, the WebSocket and /health are never limited
_hits: dict[str, list[float]] = {}
MAX_TRACKED_CLIENTS = (
    10_000  # a memory guard: above this, clients with nothing recent are forgotten
)
FORWARDED_IP_MAX_LENGTH = (
    64  # longer than any IPv6 address; keeps a forged header from growing the table keys
)


def reset_rate_limits() -> None:
    _hits.clear()


def client_ip(scope: Scope) -> str:
    """The address the rate limit counts. By default the TCP peer, which a client cannot fake.
    Behind a reverse proxy every request has the proxy's address, so with TRUSTED_PROXY=1 the last X-Forwarded-For entry
    (the one the proxy itself appended) is used instead. Without that setting the header is ignored, because any client
    can send one with a made-up address to dodge the limit."""
    peer = (scope.get("client") or ("unknown", 0))[0]
    if not settings.trusted_proxy:
        return str(peer)
    forwarded = dict(scope["headers"]).get(b"x-forwarded-for", b"").decode("latin-1")
    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    return hops[-1][:FORWARDED_IP_MAX_LENGTH] if hops else str(peer)


def rate_limit_hit(ip: str, now: float, limit: int) -> int | None:
    """Record a request. Returns None if allowed, otherwise the seconds until the client may try again."""
    if limit <= 0:
        return None
    recent = [t for t in _hits.get(ip, []) if now - t < RATE_WINDOW_SECONDS]
    if len(recent) >= limit:
        _hits[ip] = recent
        return max(1, int(RATE_WINDOW_SECONDS - (now - recent[0])) + 1)
    recent.append(now)
    _hits[ip] = recent
    if len(_hits) > MAX_TRACKED_CLIENTS:
        for key in [k for k, v in _hits.items() if not v or now - v[-1] >= RATE_WINDOW_SECONDS]:
            del _hits[key]
    return None


class RateLimitMiddleware:
    """At most `settings.rate_limit_per_minute` POSTs per client IP to the endpoints that start runs, scans or imports."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not scope["path"].startswith(RATE_LIMITED_PREFIXES)
        ):
            await self.app(scope, receive, send)
            return
        wait = rate_limit_hit(client_ip(scope), time.monotonic(), settings.rate_limit_per_minute)
        if wait is None:
            await self.app(scope, receive, send)
            return
        body = json.dumps(
            {"detail": f"Too many requests. Wait {wait} seconds and try again."}
        ).encode()
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"retry-after", str(wait).encode()),
        ]
        await send({"type": "http.response.start", "status": 429, "headers": headers})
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

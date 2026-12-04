"""Security helpers shared by the whole backend: secret redaction (logs and errors), path containment,
request body limits, security headers and the per-IP rate limit. Kept in one small module so the rules are easy to audit."""
import logging
import re

from app.config import settings

REDACTED = "[redacted]"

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

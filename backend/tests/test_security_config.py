"""Secrets come only from the environment, are never printed or logged, and the example file has none."""

import logging

from app import security
from app.config import BACKEND_DIR, Settings, settings

FAKE_KEY = "AIzaSyFAKEFAKEFAKEFAKEFAKEFAKEFAKE12345"


def test_secrets_are_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("COC_PASSWORD", "correct-horse-battery")
    s = Settings(_env_file=None)
    assert s.gemini_api_key == FAKE_KEY and s.coc_password == "correct-horse-battery"


def test_settings_repr_never_contains_a_secret(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("COC_PASSWORD", "correct-horse-battery")
    monkeypatch.setenv("COC_EMAIL", "player@example.com")
    s = Settings(_env_file=None)
    shown = repr(s) + str(s)
    assert (
        FAKE_KEY not in shown
        and "correct-horse-battery" not in shown
        and "player@example.com" not in shown
    )


def test_redact_removes_configured_secrets_and_key_shaped_text(monkeypatch):
    monkeypatch.setattr(settings, "coc_password", "correct-horse-battery")
    out = security.redact(
        "login failed for correct-horse-battery at https://x/y?key=abc123&other=1 and " + FAKE_KEY
    )
    assert "correct-horse-battery" not in out and FAKE_KEY not in out and "abc123" not in out
    assert "other=1" in out  # only the secret part is removed


def test_short_values_are_not_treated_as_secrets(monkeypatch):
    monkeypatch.setattr(
        settings, "gemini_api_key", "key"
    )  # tests use short stand-ins; "key" must not blank out ordinary words
    assert security.redact("the key words") == "the key words"


def test_log_lines_and_tracebacks_are_redacted(monkeypatch, caplog):
    security.install_log_redaction()
    monkeypatch.setattr(settings, "gemini_api_key", FAKE_KEY)
    logger = logging.getLogger("war_council")
    with caplog.at_level(logging.ERROR, logger="war_council"):
        try:
            raise RuntimeError(f"request failed, key={FAKE_KEY}")
        except RuntimeError:
            logger.exception("call failed with %s", FAKE_KEY)
    formatted = "\n".join(logging.Formatter().format(r) for r in caplog.records)
    assert FAKE_KEY not in formatted and security.REDACTED in formatted


def test_env_example_has_no_secret_values():
    secret_names = ("COC_EMAIL", "COC_PASSWORD", "GEMINI_API_KEY")
    lines = (BACKEND_DIR / ".env.example").read_text(encoding="utf-8").splitlines()
    values = {
        ln.split("=", 1)[0]: ln.split("=", 1)[1]
        for ln in lines
        if "=" in ln and not ln.startswith("#")
    }
    assert all(values.get(name, "") == "" for name in secret_names)

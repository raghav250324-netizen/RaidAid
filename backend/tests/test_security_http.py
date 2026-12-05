"""Item 6: CORS, security headers, error handler, rate limit, timeouts."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app import db, llm, security, village
from app.config import settings
from app.main import app

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    return tmp_path


def test_server_timing_header_is_a_measured_duration(env):
    r = client.get("/health")
    name, value = r.headers["server-timing"].split(";dur=")
    assert name == "app" and float(value) >= 0


def test_the_model_client_is_built_once_per_key_and_timeout(monkeypatch):
    built = []

    class FakeClient:
        def __init__(self, **kw):
            built.append(kw)

    monkeypatch.setattr(llm.genai, "Client", FakeClient)
    a = llm._client("key-a", 1000)
    assert llm._client("key-a", 1000) is a
    assert llm._client("key-b", 1000) is not a
    assert len(built) == 2


def test_security_headers_on_every_response(env):
    for r in (client.get("/health"), client.get("/runs/nope"), client.get("/runs/a b")):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert r.headers["x-frame-options"] == "DENY"


def test_hsts_and_permissions_policy_on_every_response(env, monkeypatch):
    def boom(run_id=None):
        raise RuntimeError("unexpected")

    ok, missing = client.get("/health"), client.get("/runs/nope")
    monkeypatch.setattr(llm, "budget_state", boom)
    crashed = client.get("/usage")  # the 500 handler builds its own response
    for r in (ok, missing, crashed):
        assert r.headers["strict-transport-security"] == "max-age=63072000; includeSubDomains"
        policy = r.headers["permissions-policy"]
        for feature in ("camera=()", "microphone=()", "geolocation=()", "display-capture=()"):
            assert feature in policy
    assert crashed.status_code == 500


def test_the_rate_limit_ignores_x_forwarded_for_unless_a_proxy_is_trusted(monkeypatch):
    scope = {"client": ("10.0.0.5", 1234), "headers": [(b"x-forwarded-for", b"1.2.3.4, 5.6.7.8")]}
    monkeypatch.setattr(settings, "trusted_proxy", False)
    assert security.client_ip(scope) == "10.0.0.5"  # a client cannot pick its own address
    monkeypatch.setattr(settings, "trusted_proxy", True)
    assert security.client_ip(scope) == "5.6.7.8"  # the entry the trusted proxy appended
    assert security.client_ip({"client": ("10.0.0.5", 1), "headers": []}) == "10.0.0.5"
    assert security.client_ip({"client": None, "headers": []}) == "unknown"


def test_spoofed_forwarded_addresses_do_not_dodge_the_limit(env, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    monkeypatch.setattr(settings, "trusted_proxy", False)
    codes = [
        client.post(
            "/scout?town_hall=10", content=b"x", headers={"x-forwarded-for": f"9.9.9.{n}"}
        ).status_code
        for n in range(4)
    ]
    assert codes == [400, 400, 429, 429]


def test_trusted_proxy_is_off_by_default():
    from app.config import Settings

    assert Settings.model_fields["trusted_proxy"].default is False


def test_docs_keep_working_with_a_looser_csp(env):
    r = client.get("/docs")
    assert r.status_code == 200 and "default-src" not in r.headers["content-security-policy"]


def test_cors_allows_only_the_configured_frontend(env):
    ok = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    bad = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
    pre = client.options(
        "/runs/battle",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in pre.headers


def test_cors_origin_is_configurable(monkeypatch):
    monkeypatch.setattr(settings, "frontend_origin", "https://a.example/, https://b.example")
    assert settings.allowed_origins() == ["https://a.example", "https://b.example"]


def test_unexpected_errors_get_a_plain_message_and_no_traceback(env, monkeypatch):
    def boom():
        raise RuntimeError("secret detail at C:\\Users\\me\\file.py")

    monkeypatch.setattr(llm, "budget_state", lambda run_id=None: boom())
    r = client.get("/usage")
    assert r.status_code == 500
    assert r.json() == {"detail": "Something went wrong on the server. Try again."}
    assert "Traceback" not in r.text and "secret detail" not in r.text
    assert r.headers["x-content-type-options"] == "nosniff"


def test_rate_limit_returns_429_with_retry_after(env, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    codes = [client.post("/scout?town_hall=10", content=b"x").status_code for _ in range(5)]
    assert codes[:3] == [400, 400, 400]  # allowed through; the route rejects the bad image
    assert codes[3:] == [429, 429]
    r = client.post("/scout?town_hall=10", content=b"x")
    assert int(r.headers["retry-after"]) >= 1 and "Too many requests" in r.json()["detail"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_rate_limit_ignores_reads_and_health(env, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    assert all(client.get("/health").status_code == 200 for _ in range(10))
    assert all(client.get("/runs/abc").status_code == 404 for _ in range(10))


def test_rate_limit_is_per_client_and_can_be_turned_off(monkeypatch):
    assert security.rate_limit_hit("1.1.1.1", 0.0, 1) is None
    assert security.rate_limit_hit("1.1.1.1", 1.0, 1) is not None
    assert security.rate_limit_hit("2.2.2.2", 1.0, 1) is None  # another client is unaffected
    assert security.rate_limit_hit("1.1.1.1", 61.0, 1) is None  # the window slides
    for t in range(5):
        assert security.rate_limit_hit("3.3.3.3", float(t), 0) is None  # 0 = off


def test_clash_login_has_a_timeout(monkeypatch):
    monkeypatch.setattr(settings, "coc_email", "me@example.com")
    monkeypatch.setattr(settings, "coc_password", "pass-word-1")
    monkeypatch.setattr(settings, "coc_timeout_seconds", 0.05)

    async def never(self, *a, **k):
        await asyncio.sleep(5)

    monkeypatch.setattr(village.coc.Client, "login", never)
    with pytest.raises(village.VillageError, match="Could not reach"):
        asyncio.run(village._login())


def test_model_client_gets_a_timeout_in_milliseconds(env, monkeypatch):
    seen = {}

    def fake_client(**kw):
        seen.update(kw)
        raise RuntimeError("stop here")

    monkeypatch.setattr(settings, "replay", False)
    monkeypatch.setattr(settings, "gemini_api_key", "AIza" + "x" * 30)
    monkeypatch.setattr(settings, "llm_timeout_seconds", 12.0)
    monkeypatch.setattr(llm, "REPLAY_DIR", env / "replay")
    monkeypatch.setattr(llm.genai, "Client", fake_client)
    from pydantic import BaseModel

    class Empty(BaseModel):
        pass

    with pytest.raises(RuntimeError):
        llm.generate(model="m", prompt="p", schema=Empty)
    assert seen["http_options"].timeout == 12000

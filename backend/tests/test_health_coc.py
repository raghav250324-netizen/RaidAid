"""GET /health/coc: checks the Clash of Clans login and one player read, with a friendly answer for every failure."""

import coc
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings

client = TestClient(main.app)


class FakeCoc:
    """Stands in for coc.Client. `fail` is raised by get_player (or by login when it is a credentials error)."""

    closed = False

    def __init__(self, fail: Exception | None = None):
        self.fail = fail

    async def login(self, email: str, password: str) -> None:
        if isinstance(self.fail, coc.InvalidCredentials):
            raise self.fail

    async def get_player(self, tag: str):
        if self.fail is not None:
            raise self.fail
        return type("Player", (), {"tag": tag, "name": "Chief"})()

    async def close(self) -> None:
        FakeCoc.closed = True


@pytest.fixture
def creds(monkeypatch):
    monkeypatch.setattr(settings, "coc_email", "me@example.com")
    monkeypatch.setattr(settings, "coc_password", "pass-word-1")
    FakeCoc.closed = False


def use(monkeypatch, fail=None):
    monkeypatch.setattr(main.coc, "Client", lambda **kw: FakeCoc(fail))


def test_a_readable_player_answers_with_tag_and_name(creds, monkeypatch):
    use(monkeypatch)
    r = client.get("/health/coc", params={"tag": "#2pp"})
    assert r.status_code == 200 and r.json() == {"tag": "#2PP", "name": "Chief"}
    assert FakeCoc.closed  # the client is always closed


@pytest.mark.parametrize(
    ("fail", "status", "words"),
    [
        (coc.NotFound(), 404, "Player not found"),
        (coc.InvalidCredentials(), 401, "login failed"),
        (RuntimeError("socket closed"), 502, "Could not reach"),
    ],
)
def test_every_failure_gets_a_friendly_message(creds, monkeypatch, fail, status, words):
    use(monkeypatch, fail)
    r = client.get("/health/coc", params={"tag": "#2PP"})
    assert r.status_code == status and words in r.json()["detail"]
    assert "socket closed" not in r.text and FakeCoc.closed


def test_missing_credentials_and_bad_tags(monkeypatch):
    monkeypatch.setattr(settings, "coc_email", "")
    assert client.get("/health/coc", params={"tag": "#2PP"}).status_code == 503
    assert client.get("/health/coc", params={"tag": "not a tag!"}).status_code == 400

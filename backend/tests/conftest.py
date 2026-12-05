import os

import pytest

from app import db, security
from app.storage import PostgresStorage

_postgres: list[PostgresStorage] = []  # one pool for the whole test session


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Every test starts with an empty per-IP rate-limit table (all TestClient requests share one IP)."""
    security.reset_rate_limits()
    yield
    security.reset_rate_limits()


@pytest.fixture(autouse=True)
def websocket_without_origin(monkeypatch):
    """The test client sends no Origin header, so tests opt in to origin-less WebSockets (the server refuses them
    by default; tests/test_security_ws.py turns this off again to check that)."""
    from app.config import settings

    monkeypatch.setattr(settings, "ws_allow_missing_origin", True)


@pytest.fixture(autouse=True)
def postgres_when_asked():
    """With TEST_DATABASE_URL set (the CI Postgres job), every test runs against an emptied Postgres database
    instead of its own SQLite file. Without it nothing changes: SQLite is the default."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        yield
        return
    if not _postgres:
        _postgres.append(PostgresStorage(url))
    _postgres[0].clear_for_tests()
    previous = db.use_storage(_postgres[0])
    yield
    db.use_storage(previous)

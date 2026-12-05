"""How the app picks its storage, and the Postgres glue that needs no real database: placeholder conversion, the schema
created once under an advisory lock, one pool and one checkpointer per process. (test_storage.py runs the same domain
tests on a real Postgres when TEST_DATABASE_URL is set.)"""

import json
import types
from contextlib import contextmanager
from typing import ClassVar

import langgraph.checkpoint.postgres  # imported before the pool is faked: it subscripts the real ConnectionPool
import pytest

from app import db
from app.config import settings
from app.storage import PostgresStorage, SqliteStorage


class FakePool:
    made: ClassVar[list[dict]] = []
    check_connection = object()

    def __init__(self, url: str, **kw):
        FakePool.made.append(kw)
        self.log: list[tuple[str, tuple]] = []

    def open(self) -> None:
        self.opened = True

    @contextmanager
    def connection(self):
        log = self.log

        class Conn:
            def execute(self, sql, params=()):
                log.append((sql, params))
                row = (json.dumps({"id": "r1", "status": "done"}),)
                return types.SimpleNamespace(fetchone=lambda: row, fetchall=lambda: [row])

        yield Conn()


@pytest.fixture
def pg(monkeypatch):
    FakePool.made = []
    monkeypatch.setattr("psycopg_pool.ConnectionPool", FakePool)
    return PostgresStorage("postgresql://user:secret@db.example/app")


def test_queries_use_percent_placeholders_and_the_schema_is_made_once(pg):
    assert pg.get_run("r1") == {"id": "r1", "status": "done"}
    pg.get_run("r1")
    assert len(FakePool.made) == 1  # one pool per process
    assert FakePool.made[0]["kwargs"] == {"prepare_threshold": None}  # safe behind pgbouncer
    log = pg._pool.log
    assert log[0] == ("SELECT pg_advisory_xact_lock(%s)", (727274,))
    creates = [sql for sql, _ in log if sql.startswith("CREATE TABLE")]
    assert creates and all("AUTOINCREMENT" not in sql for sql in creates)
    assert any("BIGSERIAL" in sql for sql in creates)
    selects = [entry for entry in log if entry[0].startswith("SELECT data FROM runs")]
    assert selects == [("SELECT data FROM runs WHERE id = %s", ("r1",))] * 2


def test_updates_lock_the_row_and_runs_order_by_sequence(pg):
    pg.update_run("r1", status="failed")
    pg.latest_run("#P", "battle", ("approved",))
    sqls = [sql for sql, _ in pg._pool.log]
    assert "SELECT data FROM runs WHERE id = %s FOR UPDATE" in sqls
    assert any(sql.endswith("ORDER BY created_at DESC, seq DESC") for sql in sqls)
    assert pg.cache_key() == "postgres" and pg.kind == "postgres"


def test_clear_for_tests_truncates_every_table(pg):
    pg.clear_for_tests()
    sqls = [sql for sql, _ in pg._pool.log]
    assert any(sql.startswith("TRUNCATE scout_maps, runs") for sql in sqls)
    assert sum("checkpoint" in sql for sql in sqls) == 3


def test_one_checkpointer_per_process_with_autocommit_dict_rows(pg, monkeypatch):
    made = []

    class FakeSaver:
        def __init__(self, pool):
            made.append(pool)

        def setup(self) -> None:
            self.ready = True

    monkeypatch.setattr(langgraph.checkpoint.postgres, "PostgresSaver", FakeSaver)
    first = pg.checkpointer()
    assert pg.checkpointer() is first and first.ready and len(made) == 1
    kwargs = FakePool.made[-1]["kwargs"]
    assert kwargs["autocommit"] is True and kwargs["prepare_threshold"] is None
    assert kwargs["row_factory"].__name__ == "dict_row"


def test_the_app_uses_postgres_only_when_database_url_is_set(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "_override", None)
    monkeypatch.setattr(db, "_postgres", None)
    monkeypatch.setattr(settings, "database_url", "")
    assert isinstance(db.storage(), SqliteStorage) and db.storage_kind() == "sqlite"
    monkeypatch.setattr(settings, "database_url", "postgresql://user:secret@db.example/app")
    chosen = db.storage()
    assert isinstance(chosen, PostgresStorage) and db.storage() is chosen  # built once, lazily
    assert db.local_sqlite() is not chosen  # the benchmark can still force a local file


def test_settings_and_usage_totals_through_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    previous = db.use_storage(None)
    try:
        assert db.get_setting("rules") is None
        db.set_setting("rules", '{"a": 1}')
        db.set_setting("rules", '{"a": 2}')  # replaces
        assert db.get_setting("rules") == '{"a": 2}'
        db.log_call("r1", False, 10, 5)
        db.log_call("r1", True)
        assert db.usage_totals() == {
            "live_calls": 1,
            "replayed_calls": 1,
            "input_tokens": 10,
            "output_tokens": 5,
        }
    finally:
        db.use_storage(previous)

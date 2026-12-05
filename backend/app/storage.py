"""The one storage interface. Every read and write of persistent data goes through a `Storage`.

Two backends implement it and differ only in how they connect, their table definitions and the LangGraph checkpointer:
  - SqliteStorage: a local file. The default for development and CI.
  - PostgresStorage: hosted Postgres, used when DATABASE_URL is set (the Vercel deployment).
The domain methods (runs, events, scout maps, memory, ...) are written once, in `Storage`, in SQL that both databases accept.
The rest of the app does not import this module directly: it calls the functions in app/db.py, which forward here."""

import json
import sqlite3
import threading
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS scout_maps (id TEXT PRIMARY KEY, cache_key TEXT UNIQUE, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plans (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, round INTEGER NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, agent TEXT NOT NULL, type TEXT NOT NULL, text TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS village_states (id INTEGER PRIMARY KEY AUTOINCREMENT, player_tag TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_calls (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, day TEXT NOT NULL, replayed INTEGER NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scout_images (id TEXT PRIMARY KEY, jpeg BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS player_profiles (tag TEXT PRIMARY KEY, data TEXT NOT NULL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outcomes (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL UNIQUE, stars INTEGER NOT NULL, destruction REAL NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lessons (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, town_hall INTEGER NOT NULL, text TEXT NOT NULL, outcome_id INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

# Speeds up the lookups the app does on every poll and every run: events and plans of a run, the latest village state,
# and the call counts behind the budget caps.
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, id);
CREATE INDEX IF NOT EXISTS idx_plans_run ON plans(run_id, id);
CREATE INDEX IF NOT EXISTS idx_village_player ON village_states(player_tag, id);
CREATE INDEX IF NOT EXISTS idx_calls_run ON model_calls(run_id, replayed);
CREATE INDEX IF NOT EXISTS idx_calls_day ON model_calls(day, replayed);
"""

# The same tables for Postgres: only the column types differ. `runs` gets a `seq` column because Postgres has no rowid
# (it keeps "newest run first" stable when two runs share a timestamp).
POSTGRES_SCHEMA = (
    SQLITE_SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    .replace("BLOB", "BYTEA")
    .replace("REAL", "DOUBLE PRECISION")
    .replace(
        "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY,",
        "CREATE TABLE IF NOT EXISTS runs (seq BIGSERIAL, id TEXT PRIMARY KEY,",
    )
)
TABLES = (
    "scout_maps",
    "runs",
    "plans",
    "events",
    "village_states",
    "model_calls",
    "scout_images",
    "player_profiles",
    "outcomes",
    "lessons",
    "settings",
)
SCHEMA_LOCK_KEY = (
    727274  # Postgres advisory lock so two cold instances never create the tables at the same time
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _statements(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]


class Storage(ABC):
    """Everything the app stores. Placeholders are `?` in every query; a backend converts them if its driver needs it."""

    kind: str = ""
    row_lock: str = ""  # appended to a SELECT that is followed by an UPDATE of the same row
    run_order_tiebreak: str = "rowid"  # the column that orders two runs created at the same instant

    def __init__(self) -> None:
        self._run_lock = (
            threading.Lock()
        )  # the graph thread and API routes both update runs in one process

    # ---- what a backend provides ----

    @abstractmethod
    def session(self) -> AbstractContextManager[Any]:
        """A transaction. Yields an object whose execute(sql, params) returns a cursor. Commits on exit, rolls back on error."""

    @abstractmethod
    def checkpointer(self) -> Any:
        """The LangGraph checkpoint saver that keeps paused and resumable runs."""

    @abstractmethod
    def cache_key(self) -> str:
        """Identifies the database in use, so per-database caches (the compiled graphs) are never shared across databases."""

    # ---- scout maps ----

    def get_scout_by_key(self, cache_key: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.execute(
                "SELECT data FROM scout_maps WHERE cache_key = ?", (cache_key,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def get_scout(self, scout_id: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.execute("SELECT data FROM scout_maps WHERE id = ?", (scout_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_scout(self, scout_map: dict[str, Any], cache_key: str | None = None) -> dict[str, Any]:
        """Insert (new id) or update (id already set) a ScoutMap."""
        scout_map.setdefault("id", uuid.uuid4().hex[:12])
        with self.session() as s:
            s.execute(
                "INSERT INTO scout_maps (id, cache_key, data, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
                (scout_map["id"], cache_key, json.dumps(scout_map), _now()),
            )
        return scout_map

    def save_image(self, scout_id: str, jpeg: bytes) -> None:
        """The prepared screenshot, kept so the Attack Blueprint can show it after a reload."""
        with self.session() as s:
            s.execute(
                "INSERT INTO scout_images (id, jpeg) VALUES (?, ?) "
                "ON CONFLICT(id) DO UPDATE SET jpeg = excluded.jpeg",
                (scout_id, jpeg),
            )

    def get_image(self, scout_id: str) -> bytes | None:
        with self.session() as s:
            row = s.execute("SELECT jpeg FROM scout_images WHERE id = ?", (scout_id,)).fetchone()
        return bytes(row[0]) if row else None

    # ---- runs, plans, events ----

    def create_run(self, run: dict[str, Any]) -> dict[str, Any]:
        with self.session() as s:
            s.execute(
                "INSERT INTO runs (id, data, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (run["id"], json.dumps(run), _now(), _now()),
            )
        return run

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.execute("SELECT data FROM runs WHERE id = ?", (run_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def update_run(self, run_id: str, **fields: Any) -> dict[str, Any]:
        """Read-modify-write of one run. The lock keeps it atomic inside this process; `row_lock` keeps it atomic across instances."""
        with self._run_lock, self.session() as s:
            row = s.execute(
                # row_lock is a class constant ("" or " FOR UPDATE"), never request data; run_id is a bound parameter
                "SELECT data FROM runs WHERE id = ?" + self.row_lock,  # noqa: S608
                (run_id,),
            ).fetchone()
            run = json.loads(row[0]) if row else {}
            run.update(fields)
            s.execute(
                "UPDATE runs SET data = ?, updated_at = ? WHERE id = ?",
                (json.dumps(run), _now(), run_id),
            )
        return run

    def latest_run(
        self, player_tag: str, kind: str, statuses: tuple[str, ...]
    ) -> dict[str, Any] | None:
        """Newest run of this kind for the player whose status is one of `statuses`."""
        with self.session() as s:
            rows = s.execute(
                # run_order_tiebreak is a class constant column name ("rowid" or "seq"), never request data
                f"SELECT data FROM runs ORDER BY created_at DESC, {self.run_order_tiebreak} DESC"  # noqa: S608
            ).fetchall()
        for (data,) in rows:
            run: dict[str, Any] = json.loads(data)
            if (
                run.get("player_tag") == player_tag
                and run.get("kind", "battle") == kind
                and run.get("status") in statuses
            ):
                return run
        return None

    def save_plan(self, run_id: str, round_: int, plan: dict[str, Any]) -> None:
        with self.session() as s:
            s.execute(
                "INSERT INTO plans (run_id, round, data, created_at) VALUES (?, ?, ?, ?)",
                (run_id, round_, json.dumps(plan), _now()),
            )

    def list_plans(self, run_id: str) -> list[dict[str, Any]]:
        with self.session() as s:
            rows = s.execute(
                "SELECT round, data FROM plans WHERE run_id = ? ORDER BY id", (run_id,)
            ).fetchall()
        return [{"round": r, "plan": json.loads(d)} for r, d in rows]

    def add_event(
        self, run_id: str, agent: str, type_: str, text: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        with self.session() as s:
            row = s.execute(
                "INSERT INTO events (run_id, agent, type, text, data, created_at) VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
                (run_id, agent, type_, text, json.dumps(data), _now()),
            ).fetchone()
        return {
            "id": row[0],
            "run_id": run_id,
            "agent": agent,
            "type": type_,
            "text": text,
            "data": data,
        }

    def list_events(self, run_id: str, after_id: int = 0) -> list[dict[str, Any]]:
        with self.session() as s:
            rows = s.execute(
                "SELECT id, run_id, agent, type, text, data, created_at FROM events WHERE run_id = ? AND id > ? ORDER BY id",
                (run_id, after_id),
            ).fetchall()
        return [
            {
                "id": r[0],
                "run_id": r[1],
                "agent": r[2],
                "type": r[3],
                "text": r[4],
                "data": json.loads(r[5]),
                "created_at": r[6],
            }
            for r in rows
        ]

    # ---- village states and player profiles ----

    def save_village_state(self, state: dict[str, Any]) -> None:
        with self.session() as s:
            s.execute(
                "INSERT INTO village_states (player_tag, data, created_at) VALUES (?, ?, ?)",
                (state["player_tag"], json.dumps(state), _now()),
            )

    def latest_village_state(self, player_tag: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.execute(
                "SELECT data FROM village_states WHERE player_tag = ? ORDER BY id DESC LIMIT 1",
                (player_tag,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def get_profile(self, tag: str, max_age_seconds: float) -> dict[str, Any] | None:
        """A cached player profile younger than max_age_seconds, else None."""
        with self.session() as s:
            row = s.execute(
                "SELECT data, fetched_at FROM player_profiles WHERE tag = ?", (tag,)
            ).fetchone()
        if row is None:
            return None
        age = (datetime.now(UTC) - datetime.fromisoformat(row[1])).total_seconds()
        return json.loads(row[0]) if age <= max_age_seconds else None

    def save_profile(self, tag: str, data: dict[str, Any]) -> None:
        with self.session() as s:
            s.execute(
                "INSERT INTO player_profiles (tag, data, fetched_at) VALUES (?, ?, ?) ON CONFLICT(tag) DO UPDATE SET data = excluded.data, fetched_at = excluded.fetched_at",
                (tag, json.dumps(data), _now()),
            )

    # ---- model call log (the budget caps and the usage meter read it) ----

    def log_call(
        self, run_id: str | None, replayed: bool, input_tokens: int = 0, output_tokens: int = 0
    ) -> None:
        """Every model call (live or replayed) goes in the log; only live calls count against the caps."""
        with self.session() as s:
            s.execute(
                "INSERT INTO model_calls (run_id, day, replayed, input_tokens, output_tokens, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, _now()[:10], int(replayed), input_tokens, output_tokens, _now()),
            )

    def run_usage(self, run_id: str) -> dict[str, Any]:
        with self.session() as s:
            live = s.execute(
                "SELECT COUNT(*), COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0) FROM model_calls WHERE run_id = ? AND replayed = 0",
                (run_id,),
            ).fetchone()
            replayed = s.execute(
                "SELECT COUNT(*) FROM model_calls WHERE run_id = ? AND replayed = 1", (run_id,)
            ).fetchone()[0]
        return {
            "live_calls": int(live[0]),
            "replayed_calls": int(replayed),
            "input_tokens": int(live[1]),
            "output_tokens": int(live[2]),
        }

    def usage_totals(self) -> dict[str, Any]:
        """Measured usage over every run in this database (what /usage shows). Read from the log, so it is the same on every instance."""
        with self.session() as s:
            live = s.execute(
                "SELECT COUNT(*), COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0) FROM model_calls WHERE replayed = 0"
            ).fetchone()
            replayed = s.execute("SELECT COUNT(*) FROM model_calls WHERE replayed = 1").fetchone()[
                0
            ]
        return {
            "live_calls": int(live[0]),
            "replayed_calls": int(replayed),
            "input_tokens": int(live[1]),
            "output_tokens": int(live[2]),
        }

    def calls_today(self) -> int:
        with self.session() as s:
            row = s.execute(
                "SELECT COUNT(*) FROM model_calls WHERE day = ? AND replayed = 0", (_now()[:10],)
            ).fetchone()
        return int(row[0])

    # ---- memory across runs: outcomes (what really happened) and lessons (one line the Critic learned) ----

    def save_outcome(self, run_id: str, stars: int, destruction: float, source: str) -> int | None:
        """Returns the outcome id, or None if this run already has an outcome."""
        with self.session() as s:
            row = s.execute(
                "INSERT INTO outcomes (run_id, stars, destruction, source, created_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(run_id) DO NOTHING RETURNING id",
                (run_id, stars, destruction, source, _now()),
            ).fetchone()
        return int(row[0]) if row else None

    def get_outcome(self, run_id: str) -> dict[str, Any] | None:
        with self.session() as s:
            row = s.execute(
                "SELECT id, run_id, stars, destruction, source FROM outcomes WHERE run_id = ?",
                (run_id,),
            ).fetchone()
        return (
            dict(zip(("id", "run_id", "stars", "destruction", "source"), row, strict=False))
            if row
            else None
        )

    def add_lesson(self, run_id: str, town_hall: int, text: str, outcome_id: int | None) -> None:
        with self.session() as s:
            s.execute(
                "INSERT INTO lessons (run_id, town_hall, text, outcome_id, created_at) VALUES (?, ?, ?, ?, ?)",
                (run_id, town_hall, text, outcome_id, _now()),
            )

    def recent_lessons(self, town_hall: int | None = None, n: int = 3) -> list[dict[str, Any]]:
        """Newest first. With town_hall, only lessons learned at that Town Hall level."""
        sql, args = "SELECT run_id, town_hall, text, created_at FROM lessons", []
        if town_hall is not None:
            sql, args = sql + " WHERE town_hall = ?", [town_hall]
        with self.session() as s:
            rows = s.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, n)).fetchall()
        return [
            dict(zip(("run_id", "town_hall", "text", "created_at"), r, strict=False)) for r in rows
        ]

    def lessons_for(self, town_hall: int, n: int = 3) -> list[dict[str, Any]]:
        """The lessons the agents will be shown, newest first, with their ids so the feed can say which one was used."""
        with self.session() as s:
            rows = s.execute(
                "SELECT id, text FROM lessons WHERE town_hall = ? ORDER BY id DESC LIMIT ?",
                (town_hall, n),
            ).fetchall()
        return [{"id": i, "text": t} for i, t in rows]

    # ---- settings (small JSON documents; the player's rules live here when there is no writable disk) ----

    def get_setting(self, key: str) -> str | None:
        with self.session() as s:
            row = s.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self.session() as s:
            s.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )


class SqliteStorage(Storage):
    """A local SQLite file. `path` is a function so tests (and the benchmark) can point the app at another file."""

    kind = "sqlite"

    def __init__(self, path: Callable[[], Path]) -> None:
        super().__init__()
        self._path = path
        self._ready: set[str] = set()  # files whose tables already exist in this process
        self._ready_lock = threading.Lock()

    def cache_key(self) -> str:
        return str(self._path())

    def _open(self) -> sqlite3.Connection:
        path = self._path()
        existed = str(path) in self._ready and path.exists()
        conn = sqlite3.connect(path)
        if not existed:  # first use of this file in this process, or the file was deleted
            cols = [r[1] for r in conn.execute("PRAGMA table_info(lessons)")]
            if (
                cols and "town_hall" not in cols
            ):  # an older, never-written lessons table: replace it
                conn.execute("DROP TABLE lessons")
            conn.executescript(SQLITE_SCHEMA + INDEXES)
            with self._ready_lock:
                self._ready.add(str(path))
        return conn

    @contextmanager
    def session(self) -> Iterator[sqlite3.Connection]:
        conn = self._open()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def checkpointer(self) -> Any:
        from langgraph.checkpoint.sqlite import SqliteSaver

        return SqliteSaver(sqlite3.connect(self._path(), check_same_thread=False))


class _PostgresSession:
    """Wraps a psycopg connection so the shared `?` placeholders work."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        return self._conn.execute(sql.replace("?", "%s"), params)


class PostgresStorage(Storage):
    """Hosted Postgres through a small connection pool. Safe for several function instances sharing one database."""

    kind = "postgres"
    row_lock = " FOR UPDATE"
    run_order_tiebreak = "seq"

    def __init__(self, url: str) -> None:
        super().__init__()
        self._url = url
        self._pool: Any = None
        self._saver: Any = None
        self._pool_lock = threading.Lock()

    def cache_key(self) -> str:
        return "postgres"

    def _connection_kwargs(self, **extra: Any) -> dict[str, Any]:
        # prepare_threshold=None: no server-side prepared statements, which a pooled (pgbouncer) endpoint cannot keep.
        return {"prepare_threshold": None, **extra}

    def _open_pool(self, **kwargs: Any) -> Any:
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(
            self._url,
            min_size=0,
            max_size=4,
            kwargs=kwargs,
            check=ConnectionPool.check_connection,
            open=False,
        )
        pool.open()
        return pool

    def _get_pool(self) -> Any:
        with self._pool_lock:
            if self._pool is None:
                pool = self._open_pool(**self._connection_kwargs())
                with pool.connection() as conn:
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK_KEY,))
                    for statement in _statements(POSTGRES_SCHEMA + INDEXES):
                        conn.execute(statement)
                self._pool = pool
            return self._pool

    @contextmanager
    def session(self) -> Iterator[_PostgresSession]:
        with self._get_pool().connection() as conn:  # commits on exit, rolls back on error
            yield _PostgresSession(conn)

    def checkpointer(self) -> Any:
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row

        with self._pool_lock:
            if self._saver is None:  # one saver (and pool) per process
                # The saver needs autocommit connections that return rows as dicts (its documented setup).
                pool = self._open_pool(
                    **self._connection_kwargs(autocommit=True, row_factory=dict_row)
                )
                saver = PostgresSaver(pool)
                saver.setup()
                self._saver = saver
            return self._saver

    def clear_for_tests(self) -> None:
        """Empty every table (including the checkpoint tables if they exist). For tests only."""
        with self.session() as s:
            s.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY")
            for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
                s.execute(
                    f"DO $$ BEGIN IF to_regclass('{table}') IS NOT NULL THEN TRUNCATE {table}; END IF; END $$"
                )

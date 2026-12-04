import json
import os
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.config import BACKEND_DIR

DB_PATH = Path(
    os.environ.get("WAR_COUNCIL_DB") or BACKEND_DIR / "war_council.db"
)  # the env var lets QA use a separate database

SCHEMA = """
CREATE TABLE IF NOT EXISTS scout_maps (id TEXT PRIMARY KEY, cache_key TEXT UNIQUE, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plans (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, round INTEGER NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, agent TEXT NOT NULL, type TEXT NOT NULL, text TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS village_states (id INTEGER PRIMARY KEY AUTOINCREMENT, player_tag TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_calls (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, day TEXT NOT NULL, replayed INTEGER NOT NULL, input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scout_images (id TEXT PRIMARY KEY, jpeg BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS player_profiles (tag TEXT PRIMARY KEY, data TEXT NOT NULL, fetched_at TEXT NOT NULL);
"""

# Speeds up the lookups the app does on every poll and every run: events and plans of a run, the latest village state,
# and the call counts behind the budget caps. Created with the tables (and added to an existing database on first use).
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_events_run ON events(run_id, id);
CREATE INDEX IF NOT EXISTS idx_plans_run ON plans(run_id, id);
CREATE INDEX IF NOT EXISTS idx_village_player ON village_states(player_tag, id);
CREATE INDEX IF NOT EXISTS idx_calls_run ON model_calls(run_id, replayed);
CREATE INDEX IF NOT EXISTS idx_calls_day ON model_calls(day, replayed);
"""

_ready: set[str] = set()  # database files whose tables and indexes already exist in this process
_ready_lock = threading.Lock()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def ready(path: Path) -> bool:
    """True when this process already created the tables in `path` and the file is still there."""
    return str(path) in _ready and path.exists()


def mark_ready(path: Path) -> None:
    with _ready_lock:
        _ready.add(str(path))


def connect() -> sqlite3.Connection:
    existed = ready(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    if (
        not existed
    ):  # first use of this file in this process, or the file was deleted: create everything once
        conn.executescript(SCHEMA + INDEXES)
        mark_ready(DB_PATH)
    return conn


def get_scout_by_key(cache_key: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT data FROM scout_maps WHERE cache_key = ?", (cache_key,)).fetchone()
    return json.loads(row[0]) if row else None


def get_scout(scout_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT data FROM scout_maps WHERE id = ?", (scout_id,)).fetchone()
    return json.loads(row[0]) if row else None


def save_scout(scout_map: dict, cache_key: str | None = None) -> dict:
    """Insert (new id) or update (id already set) a ScoutMap."""
    scout_map.setdefault("id", uuid.uuid4().hex[:12])
    with connect() as c:
        c.execute(
            "INSERT INTO scout_maps (id, cache_key, data, created_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
            (
                scout_map["id"],
                cache_key,
                json.dumps(scout_map),
                datetime.now(UTC).isoformat(),
            ),
        )
    return scout_map


# ---- runs, plans, events, village states, lessons ----


def create_run(run: dict) -> dict:
    with connect() as c:
        c.execute(
            "INSERT INTO runs (id, data, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (run["id"], json.dumps(run), _now(), _now()),
        )
    return run


def get_run(run_id: str) -> dict | None:
    with connect() as c:
        row = c.execute("SELECT data FROM runs WHERE id = ?", (run_id,)).fetchone()
    return json.loads(row[0]) if row else None


_run_lock = (
    threading.Lock()
)  # the graph thread and API routes both update runs: keep read-modify-write atomic


def update_run(run_id: str, **fields) -> dict:
    with _run_lock:
        run = get_run(run_id) or {}
        run.update(fields)
        with connect() as c:
            c.execute(
                "UPDATE runs SET data = ?, updated_at = ? WHERE id = ?",
                (json.dumps(run), _now(), run_id),
            )
    return run


def save_plan(run_id: str, round_: int, plan: dict) -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO plans (run_id, round, data, created_at) VALUES (?, ?, ?, ?)",
            (run_id, round_, json.dumps(plan), _now()),
        )


def list_plans(run_id: str) -> list[dict]:
    with connect() as c:
        rows = c.execute(
            "SELECT round, data FROM plans WHERE run_id = ? ORDER BY id", (run_id,)
        ).fetchall()
    return [{"round": r, "plan": json.loads(d)} for r, d in rows]


def add_event(run_id: str, agent: str, type_: str, text: str, data: dict) -> dict:
    with connect() as c:
        cur = c.execute(
            "INSERT INTO events (run_id, agent, type, text, data, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, agent, type_, text, json.dumps(data), _now()),
        )
    return {
        "id": cur.lastrowid,
        "run_id": run_id,
        "agent": agent,
        "type": type_,
        "text": text,
        "data": data,
    }


def list_events(run_id: str, after_id: int = 0) -> list[dict]:
    with connect() as c:
        rows = c.execute(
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


def save_village_state(state: dict) -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO village_states (player_tag, data, created_at) VALUES (?, ?, ?)",
            (state["player_tag"], json.dumps(state), _now()),
        )


def latest_village_state(player_tag: str) -> dict | None:
    with connect() as c:
        row = c.execute(
            "SELECT data FROM village_states WHERE player_tag = ? ORDER BY id DESC LIMIT 1",
            (player_tag,),
        ).fetchone()
    return json.loads(row[0]) if row else None


def log_call(
    run_id: str | None, replayed: bool, input_tokens: int = 0, output_tokens: int = 0
) -> None:
    """Every model call (live or replayed) goes in the log; only live calls count against the caps."""
    with connect() as c:
        c.execute(
            "INSERT INTO model_calls (run_id, day, replayed, input_tokens, output_tokens, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, _now()[:10], int(replayed), input_tokens, output_tokens, _now()),
        )


def run_usage(run_id: str) -> dict:
    with connect() as c:
        live = c.execute(
            "SELECT COUNT(*), COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0) FROM model_calls WHERE run_id = ? AND replayed = 0",
            (run_id,),
        ).fetchone()
        replayed = c.execute(
            "SELECT COUNT(*) FROM model_calls WHERE run_id = ? AND replayed = 1", (run_id,)
        ).fetchone()[0]
    return {
        "live_calls": live[0],
        "replayed_calls": replayed,
        "input_tokens": live[1],
        "output_tokens": live[2],
    }


def calls_today() -> int:
    with connect() as c:
        return c.execute(
            "SELECT COUNT(*) FROM model_calls WHERE day = ? AND replayed = 0", (_now()[:10],)
        ).fetchone()[0]


def save_image(scout_id: str, jpeg: bytes) -> None:
    """The prepared screenshot, kept so the Attack Blueprint can show it after a reload."""
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO scout_images (id, jpeg) VALUES (?, ?)", (scout_id, jpeg))


def get_image(scout_id: str) -> bytes | None:
    with connect() as c:
        row = c.execute("SELECT jpeg FROM scout_images WHERE id = ?", (scout_id,)).fetchone()
    return bytes(row[0]) if row else None


def get_profile(tag: str, max_age_seconds: float) -> dict | None:
    """A cached player profile younger than max_age_seconds, else None."""
    with connect() as c:
        row = c.execute(
            "SELECT data, fetched_at FROM player_profiles WHERE tag = ?", (tag,)
        ).fetchone()
    if row is None:
        return None
    age = (datetime.now(UTC) - datetime.fromisoformat(row[1])).total_seconds()
    return json.loads(row[0]) if age <= max_age_seconds else None


def save_profile(tag: str, data: dict) -> None:
    with connect() as c:
        c.execute(
            "INSERT INTO player_profiles (tag, data, fetched_at) VALUES (?, ?, ?) ON CONFLICT(tag) DO UPDATE SET data = excluded.data, fetched_at = excluded.fetched_at",
            (tag, json.dumps(data), _now()),
        )


def latest_run(player_tag: str, kind: str, statuses: tuple[str, ...]) -> dict | None:
    """Newest run of this kind for the player whose status is one of `statuses`."""
    with connect() as c:
        rows = c.execute("SELECT data FROM runs ORDER BY created_at DESC, rowid DESC").fetchall()
    for (data,) in rows:
        run = json.loads(data)
        if (
            run.get("player_tag") == player_tag
            and run.get("kind", "battle") == kind
            and run.get("status") in statuses
        ):
            return run
    return None

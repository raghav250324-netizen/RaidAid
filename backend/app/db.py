import json
import sqlite3
import uuid
from datetime import datetime, timezone

from app.config import BACKEND_DIR

DB_PATH = BACKEND_DIR / "war_council.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS scout_maps (id TEXT PRIMARY KEY, cache_key TEXT UNIQUE, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plans (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, round INTEGER NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, agent TEXT NOT NULL, type TEXT NOT NULL, text TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS village_states (id INTEGER PRIMARY KEY AUTOINCREMENT, player_tag TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lessons (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, created_at TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    return conn


def get_scout_by_key(cache_key: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT data FROM scout_maps WHERE cache_key = ?", (cache_key,)).fetchone()
    return json.loads(row[0]) if row else None


def get_scout(scout_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT data FROM scout_maps WHERE id = ?", (scout_id,)).fetchone()
    return json.loads(row[0]) if row else None


def save_scout(scout_map: dict, cache_key: str | None = None) -> dict:
    """Insert (new id) or update (id already set) a ScoutMap."""
    scout_map.setdefault("id", uuid.uuid4().hex[:12])
    with _conn() as c:
        c.execute(
            "INSERT INTO scout_maps (id, cache_key, data, created_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
            (scout_map["id"], cache_key, json.dumps(scout_map), datetime.now(timezone.utc).isoformat()),
        )
    return scout_map


# ---- runs, plans, events, village states, lessons ----

def create_run(run: dict) -> dict:
    with _conn() as c:
        c.execute("INSERT INTO runs (id, data, created_at, updated_at) VALUES (?, ?, ?, ?)", (run["id"], json.dumps(run), _now(), _now()))
    return run


def get_run(run_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT data FROM runs WHERE id = ?", (run_id,)).fetchone()
    return json.loads(row[0]) if row else None


def update_run(run_id: str, **fields) -> dict:
    run = get_run(run_id) or {}
    run.update(fields)
    with _conn() as c:
        c.execute("UPDATE runs SET data = ?, updated_at = ? WHERE id = ?", (json.dumps(run), _now(), run_id))
    return run


def save_plan(run_id: str, round_: int, plan: dict) -> None:
    with _conn() as c:
        c.execute("INSERT INTO plans (run_id, round, data, created_at) VALUES (?, ?, ?, ?)", (run_id, round_, json.dumps(plan), _now()))


def list_plans(run_id: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute("SELECT round, data FROM plans WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    return [{"round": r, "plan": json.loads(d)} for r, d in rows]


def add_event(run_id: str, agent: str, type_: str, text: str, data: dict) -> dict:
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO events (run_id, agent, type, text, data, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (run_id, agent, type_, text, json.dumps(data), _now()),
        )
    return {"id": cur.lastrowid, "run_id": run_id, "agent": agent, "type": type_, "text": text, "data": data}


def list_events(run_id: str, after_id: int = 0) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            "SELECT id, run_id, agent, type, text, data, created_at FROM events WHERE run_id = ? AND id > ? ORDER BY id", (run_id, after_id)
        ).fetchall()
    return [{"id": r[0], "run_id": r[1], "agent": r[2], "type": r[3], "text": r[4], "data": json.loads(r[5]), "created_at": r[6]} for r in rows]


def save_village_state(state: dict) -> None:
    with _conn() as c:
        c.execute("INSERT INTO village_states (player_tag, data, created_at) VALUES (?, ?, ?)", (state["player_tag"], json.dumps(state), _now()))


def latest_village_state(player_tag: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT data FROM village_states WHERE player_tag = ? ORDER BY id DESC LIMIT 1", (player_tag,)).fetchone()
    return json.loads(row[0]) if row else None


def last_lessons(n: int = 3) -> list[str]:
    with _conn() as c:
        rows = c.execute("SELECT text FROM lessons ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return [r[0] for r in rows]


def latest_run(player_tag: str, kind: str, statuses: tuple[str, ...]) -> dict | None:
    """Newest run of this kind for the player whose status is one of `statuses`."""
    with _conn() as c:
        rows = c.execute("SELECT data FROM runs ORDER BY created_at DESC, rowid DESC").fetchall()
    for (data,) in rows:
        run = json.loads(data)
        if run.get("player_tag") == player_tag and run.get("kind", "battle") == kind and run.get("status") in statuses:
            return run
    return None

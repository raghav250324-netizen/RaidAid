import json
import sqlite3
import uuid
from datetime import datetime, timezone

from app.config import BACKEND_DIR

DB_PATH = BACKEND_DIR / "war_council.db"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS scout_maps (id TEXT PRIMARY KEY, cache_key TEXT UNIQUE, data TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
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

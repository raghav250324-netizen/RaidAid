"""Memory across runs: outcomes (what really happened) and lessons (one line the Critic learned).
The `runs` table lives in app/db.py; outcomes and lessons point at it by run_id."""

from datetime import UTC, datetime

from app import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS outcomes (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL UNIQUE, stars INTEGER NOT NULL,
    destruction REAL NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lessons (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, town_hall INTEGER NOT NULL,
    text TEXT NOT NULL, outcome_id INTEGER NOT NULL, created_at TEXT NOT NULL);
"""


_memory_ready: set[str] = (
    set()
)  # database files whose memory tables were already checked in this process


def _conn():
    conn = db.connect()
    key = str(db.DB_PATH)
    if key in _memory_ready and db.DB_PATH.exists():
        return conn
    cols = [r[1] for r in conn.execute("PRAGMA table_info(lessons)")]
    if cols and "town_hall" not in cols:  # an older, never-written lessons table: replace it
        conn.execute("DROP TABLE lessons")
    conn.executescript(SCHEMA)
    _memory_ready.add(key)
    return conn


def _now() -> str:
    return datetime.now(UTC).isoformat()


def save_outcome(run_id: str, stars: int, destruction: float, source: str) -> int | None:
    """Returns the outcome id, or None if this run already has an outcome."""
    with _conn() as c:
        try:
            cur = c.execute(
                "INSERT INTO outcomes (run_id, stars, destruction, source, created_at) VALUES (?, ?, ?, ?, ?)",
                (run_id, stars, destruction, source, _now()),
            )
        except Exception:  # noqa: BLE001 - UNIQUE(run_id) violation: outcome already recorded
            return None
    return cur.lastrowid


def get_outcome(run_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute(
            "SELECT id, run_id, stars, destruction, source FROM outcomes WHERE run_id = ?",
            (run_id,),
        ).fetchone()
    return (
        dict(zip(("id", "run_id", "stars", "destruction", "source"), row, strict=False))
        if row
        else None
    )


def add_lesson(run_id: str, town_hall: int, text: str, outcome_id: int | None) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO lessons (run_id, town_hall, text, outcome_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (run_id, town_hall, text, outcome_id, _now()),
        )


def recent_lessons(town_hall: int | None = None, n: int = 3) -> list[dict]:
    """Newest first. With town_hall, only lessons learned at that Town Hall level."""
    sql, args = "SELECT run_id, town_hall, text, created_at FROM lessons", []
    if town_hall is not None:
        sql, args = sql + " WHERE town_hall = ?", [town_hall]
    with _conn() as c:
        rows = c.execute(sql + " ORDER BY id DESC LIMIT ?", [*args, n]).fetchall()
    return [dict(zip(("run_id", "town_hall", "text", "created_at"), r, strict=False)) for r in rows]


def lessons_for(town_hall: int, n: int = 3) -> list[dict]:
    """The lessons the agents will be shown, newest first, with their ids so the feed can say which one was used."""
    with _conn() as c:
        rows = c.execute(
            "SELECT id, text FROM lessons WHERE town_hall = ? ORDER BY id DESC LIMIT ?",
            (town_hall, n),
        ).fetchall()
    return [{"id": i, "text": t} for i, t in rows]


def lesson_texts(town_hall: int, n: int = 3) -> list[str]:
    """What the Strategist and Village Optimizer get in their prompts."""
    return [lesson["text"] for lesson in recent_lessons(town_hall, n)]

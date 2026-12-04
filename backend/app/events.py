"""Every agent step becomes an event: (run_id, agent, type, text, data). Stored so the War Room can read them."""
from app import db


def emit(run_id: str, agent: str, type_: str, text: str, data: dict | None = None) -> dict:
    return db.add_event(run_id, agent, type_, text, data or {})

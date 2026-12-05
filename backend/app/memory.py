"""Memory across runs: outcomes (what really happened) and lessons (one line the Critic learned).
The tables live behind the storage interface (app/storage.py); outcomes and lessons point at a run by run_id."""

from typing import Any

from app import db


def save_outcome(run_id: str, stars: int, destruction: float, source: str) -> int | None:
    """Returns the outcome id, or None if this run already has an outcome."""
    return db.storage().save_outcome(run_id, stars, destruction, source)


def get_outcome(run_id: str) -> dict[str, Any] | None:
    return db.storage().get_outcome(run_id)


def add_lesson(run_id: str, town_hall: int, text: str, outcome_id: int | None) -> None:
    db.storage().add_lesson(run_id, town_hall, text, outcome_id)


def recent_lessons(town_hall: int | None = None, n: int = 3) -> list[dict[str, Any]]:
    """Newest first. With town_hall, only lessons learned at that Town Hall level."""
    return db.storage().recent_lessons(town_hall, n)


def lessons_for(town_hall: int, n: int = 3) -> list[dict[str, Any]]:
    """The lessons the agents will be shown, newest first, with their ids so the feed can say which one was used."""
    return db.storage().lessons_for(town_hall, n)


def lesson_texts(town_hall: int, n: int = 3) -> list[str]:
    """What the Strategist and Village Optimizer get in their prompts."""
    return [lesson["text"] for lesson in recent_lessons(town_hall, n)]

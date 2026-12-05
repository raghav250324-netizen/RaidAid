"""The app's persistent data. Every function here forwards to the active Storage (app/storage.py):
a local SQLite file by default, or hosted Postgres when DATABASE_URL is set. Callers never know which."""

import threading
from typing import Any

from app.config import DB_FILE, settings
from app.storage import PostgresStorage, SqliteStorage, Storage

DB_PATH = (
    DB_FILE  # WAR_COUNCIL_DB lets QA use a separate database; tests and the benchmark replace this
)

_sqlite = SqliteStorage(
    lambda: DB_PATH
)  # reads DB_PATH on every use, so replacing it takes effect at once
_postgres: PostgresStorage | None = None
_override: Storage | None = None  # set by tests that need a specific storage
_lock = threading.Lock()


def storage() -> Storage:
    """The storage in use right now."""
    global _postgres
    if _override is not None:
        return _override
    if settings.database_url:
        with _lock:
            if _postgres is None:
                _postgres = PostgresStorage(settings.database_url)
        return _postgres
    return _sqlite


def use_storage(value: Storage | None) -> Storage | None:
    """Make `value` the storage (None goes back to the default). Returns the previous override so it can be restored."""
    global _override
    previous, _override = _override, value
    return previous


def local_sqlite() -> Storage:
    """The local SQLite storage, whatever DATABASE_URL says (the benchmark uses it with a throwaway file)."""
    return _sqlite


def storage_kind() -> str:
    return storage().kind


# ---- scout maps ----


def get_scout_by_key(cache_key: str) -> dict[str, Any] | None:
    return storage().get_scout_by_key(cache_key)


def get_scout(scout_id: str) -> dict[str, Any] | None:
    return storage().get_scout(scout_id)


def save_scout(scout_map: dict[str, Any], cache_key: str | None = None) -> dict[str, Any]:
    return storage().save_scout(scout_map, cache_key)


def save_image(scout_id: str, jpeg: bytes) -> None:
    storage().save_image(scout_id, jpeg)


def get_image(scout_id: str) -> bytes | None:
    return storage().get_image(scout_id)


# ---- runs, plans, events ----


def create_run(run: dict[str, Any]) -> dict[str, Any]:
    return storage().create_run(run)


def get_run(run_id: str) -> dict[str, Any] | None:
    return storage().get_run(run_id)


def update_run(run_id: str, **fields: Any) -> dict[str, Any]:
    return storage().update_run(run_id, **fields)


def latest_run(player_tag: str, kind: str, statuses: tuple[str, ...]) -> dict[str, Any] | None:
    return storage().latest_run(player_tag, kind, statuses)


def save_plan(run_id: str, round_: int, plan: dict[str, Any]) -> None:
    storage().save_plan(run_id, round_, plan)


def list_plans(run_id: str) -> list[dict[str, Any]]:
    return storage().list_plans(run_id)


def add_event(
    run_id: str, agent: str, type_: str, text: str, data: dict[str, Any]
) -> dict[str, Any]:
    return storage().add_event(run_id, agent, type_, text, data)


def list_events(run_id: str, after_id: int = 0) -> list[dict[str, Any]]:
    return storage().list_events(run_id, after_id)


# ---- village states and player profiles ----


def save_village_state(state: dict[str, Any]) -> None:
    storage().save_village_state(state)


def latest_village_state(player_tag: str) -> dict[str, Any] | None:
    return storage().latest_village_state(player_tag)


def get_profile(tag: str, max_age_seconds: float) -> dict[str, Any] | None:
    return storage().get_profile(tag, max_age_seconds)


def save_profile(tag: str, data: dict[str, Any]) -> None:
    storage().save_profile(tag, data)


# ---- model call log ----


def log_call(
    run_id: str | None, replayed: bool, input_tokens: int = 0, output_tokens: int = 0
) -> None:
    storage().log_call(run_id, replayed, input_tokens, output_tokens)


def run_usage(run_id: str) -> dict[str, Any]:
    return storage().run_usage(run_id)


def usage_totals() -> dict[str, Any]:
    return storage().usage_totals()


def calls_today() -> int:
    return storage().calls_today()


# ---- settings ----


def get_setting(key: str) -> str | None:
    return storage().get_setting(key)


def set_setting(key: str, value: str) -> None:
    storage().set_setting(key, value)

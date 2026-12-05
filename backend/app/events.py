"""Every agent step becomes an event: (run_id, agent, type, text, data). Stored so the War Room can read them."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from app import db

POLL_SECONDS = 0.3


def emit(
    run_id: str, agent: str, type_: str, text: str, data: dict[str, Any] | None = None
) -> dict[str, Any]:
    return db.add_event(run_id, agent, type_, text, data or {})


async def stream(run_id: str, disconnected: asyncio.Future[Any]) -> AsyncIterator[dict[str, Any]]:
    """Yield every past event first, then new ones as they are emitted, until `disconnected` is done.
    The graph runs in a worker thread, so we read from SQLite instead of sharing in-memory queues."""
    last_id = 0
    while not disconnected.done():
        # In a thread: with a hosted database this is a network call, and it must not block the event loop.
        for event in await asyncio.to_thread(db.list_events, run_id, last_id):
            last_id = event["id"]
            yield event
        await asyncio.wait([disconnected], timeout=POLL_SECONDS)

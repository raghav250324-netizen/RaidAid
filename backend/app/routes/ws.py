import asyncio
import re

from fastapi import APIRouter, WebSocket

from app import db
from app.config import settings
from app.events import stream
from app.security import RESOURCE_ID_PATTERN

router = APIRouter()

MAX_CLIENT_MESSAGE_BYTES = 1024  # the browser never needs to send anything; this only stops a client from flooding the server
CLOSE_BAD_REQUEST = 4400
CLOSE_FORBIDDEN = 4403
CLOSE_NOT_FOUND = 4404
CLOSE_TOO_BIG = 1009  # the standard "message too big" code


async def _watch_client(ws: WebSocket) -> None:
    """Returns when the client disconnects or sends something too large (which closes the socket).
    Small messages are ignored: the stream is one-way, server to browser."""
    while True:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            return
        size = len(message.get("text") or "") + len(message.get("bytes") or b"")
        if size > MAX_CLIENT_MESSAGE_BYTES:
            await ws.close(code=CLOSE_TOO_BIG, reason="Message too large")
            return


@router.websocket("/ws/runs/{run_id}")
async def run_events(ws: WebSocket, run_id: str):
    """Sends all past events of the run, then each new event as JSON, until the client disconnects."""
    origin = ws.headers.get("origin")  # browsers always send it; command-line clients may not
    if origin is not None and origin.rstrip("/") not in settings.allowed_origins():
        await ws.close(code=CLOSE_FORBIDDEN)  # before accept: the handshake is refused
        return
    await ws.accept()
    if not re.fullmatch(RESOURCE_ID_PATTERN, run_id):
        await ws.close(code=CLOSE_BAD_REQUEST, reason="Bad run id")
        return
    if db.get_run(run_id) is None:
        await ws.close(code=CLOSE_NOT_FOUND, reason="Run not found")
        return
    disconnected = asyncio.ensure_future(
        _watch_client(ws)
    )  # completes when the client closes or misbehaves
    try:
        async for event in stream(run_id, disconnected):
            await ws.send_json(event)
    except Exception:  # noqa: BLE001, S110 - client went away mid-send
        pass
    finally:
        disconnected.cancel()

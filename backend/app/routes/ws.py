import asyncio

from fastapi import APIRouter, WebSocket

from app import db
from app.events import stream

router = APIRouter()


@router.websocket("/ws/runs/{run_id}")
async def run_events(ws: WebSocket, run_id: str):
    """Sends all past events of the run, then each new event as JSON, until the client disconnects."""
    await ws.accept()
    if db.get_run(run_id) is None:
        await ws.close(code=4404, reason="Run not found")
        return
    disconnected = asyncio.ensure_future(ws.receive())  # completes when the client closes
    try:
        async for event in stream(run_id, disconnected):
            await ws.send_json(event)
    except Exception:
        pass  # client went away mid-send
    finally:
        disconnected.cancel()

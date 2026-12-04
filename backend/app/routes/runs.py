import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from app import db
from app.config import BACKEND_DIR
from app.council.graph import run_graph
from app.village import VillageError, fetch_village_state, normalize_tag

router = APIRouter()

STRATEGIES_FILE = BACKEND_DIR.parent / "knowledge" / "strategies.md"


class BattleRequest(BaseModel):
    scout_id: str
    player_tag: str


class HumanAnswer(BaseModel):
    decision: Literal["accept", "reject"]
    note: str = ""


@router.post("/runs/battle")
async def start_battle(body: BattleRequest, background: BackgroundTasks):
    scout_map = db.get_scout(body.scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    if scout_map["status"] != "confirmed":
        raise HTTPException(409, "Confirm the scout map first (PUT /scout/{id}).")
    try:
        village = await fetch_village_state(normalize_tag(body.player_tag))
    except VillageError as e:
        raise HTTPException(400, str(e))

    run = db.create_run(
        {"id": uuid.uuid4().hex[:12], "scout_id": body.scout_id, "player_tag": village["player_tag"], "status": "running", "round": 0}
    )
    state = {
        "run_id": run["id"],
        "scout_map": scout_map,
        "village": village,
        "strategies": STRATEGIES_FILE.read_text(encoding="utf8") if STRATEGIES_FILE.exists() else "",
        "lessons": db.last_lessons(3),
        "round": 0,
        "live_calls": 0,
        "validator_errors": [],
        "warnings": [],
        "objections": [],
    }
    background.add_task(run_graph, run["id"], state)
    return {"run_id": run["id"], "status": "running"}


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found.")
    return {**run, "plans": db.list_plans(run_id)}


@router.get("/runs/{run_id}/events")
async def get_events(run_id: str, after: int = 0):
    if db.get_run(run_id) is None:
        raise HTTPException(404, "Run not found.")
    return db.list_events(run_id, after)


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: str, body: HumanAnswer, background: BackgroundTasks):
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found.")
    if run["status"] != "awaiting_human":
        raise HTTPException(409, "This run is not waiting for a human decision.")
    db.update_run(run_id, status="running")
    background.add_task(run_graph, run_id, None, body.model_dump())
    return {"run_id": run_id, "status": "running"}

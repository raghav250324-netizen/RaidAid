from fastapi import APIRouter, HTTPException, Request

from app import db
from app.village import VillageError
from app.village_export import parse_export

router = APIRouter()

MAX_EXPORT_BYTES = 5 * 1024 * 1024


@router.post("/village/import")
async def import_village(request: Request, player_tag: str | None = None):
    """Body = the in-game village export (JSON). Gives builders, lab, hero upgrade timers and building levels that the API cannot.
    The player tag comes from the export's "tag", or from ?player_tag=."""
    raw = await request.body()
    if not raw or len(raw) > MAX_EXPORT_BYTES:
        raise HTTPException(400, "Paste the village export JSON (under 5 MB).")
    try:
        import json

        export = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "That is not valid JSON. Copy the whole export again, from the first { to the last }.")
    if isinstance(export, dict) and player_tag and not export.get("tag"):
        export["tag"] = player_tag
    try:
        state = parse_export(export, db.latest_village_state(export["tag"]) if isinstance(export, dict) and export.get("tag") else None)
    except VillageError as e:
        raise HTTPException(400, str(e))
    db.save_village_state(state)
    return {
        "player_tag": state["player_tag"], "town_hall": state["town_hall"], "source": state["source"],
        "builders": None if state["builders"] is None else len(state["builders"]), "heroes": len(state["heroes"]), "units": len(state["units"]),
        "candidates_from_buildings": len(state["buildings"]), "lab_idle": state["lab"]["busy_until"] is None,
        "unknown": [k for k in ("army_capacity", "spell_capacity", "storages", "resources") if state[k] is None],
    }

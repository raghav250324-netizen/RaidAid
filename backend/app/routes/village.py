"""POST /village/import: the in-game village export (JSON). Size, JSON depth and shape are checked before the parser sees it."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import db
from app.security import TAG_MAX_LENGTH
from app.village import VillageError
from app.village_export import parse_export

router = APIRouter()

MAX_EXPORT_BYTES = 5 * 1024 * 1024
MAX_EXPORT_ENTRIES = 20_000  # per list; a real export has a few hundred buildings
MAX_EXPORT_TIMESTAMP = (
    32_503_680_000  # Unix seconds for the year 3000: anything later is not a real export time
)
NOT_AN_EXPORT = 'That does not look like a village export. Paste the whole JSON from the in-game village export; it has a "buildings" list.'


class ExportShape(BaseModel):
    """The parts of the export we read, with their types and sizes. Anything else in the export is kept but ignored."""

    model_config = ConfigDict(extra="allow")

    tag: str | None = Field(None, max_length=TAG_MAX_LENGTH)
    timestamp: float | None = Field(None, ge=0, le=MAX_EXPORT_TIMESTAMP)
    buildings: list[dict[str, Any]] = Field(max_length=MAX_EXPORT_ENTRIES)
    heroes: list[Any] | None = Field(None, max_length=MAX_EXPORT_ENTRIES)
    equipment: list[Any] | None = Field(None, max_length=MAX_EXPORT_ENTRIES)
    resources: list[Any] | None = Field(None, max_length=MAX_EXPORT_ENTRIES)


@router.post("/village/import")
async def import_village(
    request: Request, player_tag: Annotated[str | None, Query(max_length=TAG_MAX_LENGTH)] = None
) -> dict[str, Any]:
    """Body = the in-game village export (JSON). Gives builders, lab, hero upgrade timers and building levels that the API cannot.
    The player tag comes from the export's "tag", or from ?player_tag=."""
    raw = await request.body()
    if not raw or len(raw) > MAX_EXPORT_BYTES:
        raise HTTPException(400, "Paste the village export JSON (under 5 MB).")
    try:
        export = json.loads(raw)
    except RecursionError:  # absurdly deep nesting
        raise HTTPException(400, "That JSON is nested too deeply to be a village export.") from None
    except ValueError:
        raise HTTPException(
            400,
            "That is not valid JSON. Copy the whole export again, from the first { to the last }.",
        ) from None
    if isinstance(export, dict) and export.get(
        "buildings"
    ):  # an empty or missing list gets parse_export's own message below
        try:
            ExportShape.model_validate(export)
        except ValidationError:
            raise HTTPException(400, NOT_AN_EXPORT) from None
    if isinstance(export, dict) and player_tag and not export.get("tag"):
        export["tag"] = player_tag
    try:
        state = parse_export(
            export,
            db.latest_village_state(export["tag"])
            if isinstance(export, dict) and export.get("tag")
            else None,
        )
    except VillageError as e:
        raise HTTPException(400, str(e)) from None
    db.save_village_state(state)
    return {
        "player_tag": state["player_tag"],
        "town_hall": state["town_hall"],
        "source": state["source"],
        "builders": None if state["builders"] is None else len(state["builders"]),
        "heroes": len(state["heroes"]),
        "units": len(state["units"]),
        "candidates_from_buildings": len(state["buildings"]),
        "lab_idle": state["lab"]["busy_until"] is None,
        "unknown": [
            k
            for k in ("army_capacity", "spell_capacity", "storages", "resources")
            if state[k] is None
        ]
        + (
            ["storage_capacity"]
            if any(s["capacity"] is None for s in state["storages"] or [])
            else []
        ),
    }

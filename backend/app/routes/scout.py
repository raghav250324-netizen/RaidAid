import hashlib
import io

from fastapi import APIRouter, HTTPException, Request, Response
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from app import db, llm
from app.agents.scout import ALLOWED_LABELS, run_scout, validate_weak_points
from starlette.concurrency import run_in_threadpool

from app.agents.roast import run_roast_moves
from app.checks.overlays import build_overlays
from app.checks.vulnerability import compute_vulnerability
from app.checks.scout_counts import build_scout_view

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_SIDE_PX = 1600
MIN_SIDE_PX = 200  # smaller than this cannot be a screenshot of a base


def _prepare_image(data: bytes) -> tuple[bytes, list[int]]:
    """Validate it is a real image, resize to max 1600 px, return (JPEG bytes, [width, height])."""
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "Send an image under 10 MB as the request body.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "That file is not a valid image (use PNG or JPEG).")
    if min(img.size) < MIN_SIDE_PX:
        raise HTTPException(400, f"That image is too small ({img.size[0]} x {img.size[1]} px). Use a full screenshot, at least {MIN_SIDE_PX} px on each side.")
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90)
    return out.getvalue(), list(img.size)


@router.post("/scout")
async def create_scout(request: Request, town_hall: int):
    """Body = raw image bytes. Query: town_hall."""
    if not 1 <= town_hall <= 50:
        raise HTTPException(400, "Enter the Town Hall level as a whole number (for example 14).")
    image, size = _prepare_image(await request.body())
    cache_key = f"{hashlib.sha256(image).hexdigest()}:{town_hall}"
    cached = db.get_scout_by_key(cache_key)
    if cached:
        if db.get_image(cached["id"]) is None:
            db.save_image(cached["id"], image)
        return {**cached, "cached": True}
    try:
        scout_map = run_scout(image, town_hall)
    except llm.LLMError as e:
        raise HTTPException(502, str(e))
    scout_map["image_size"] = size
    saved = db.save_scout(scout_map, cache_key)
    db.save_image(saved["id"], image)
    return {**saved, "cached": False}


@router.get("/scout/{scout_id}/image")
async def get_scout_image(scout_id: str):
    """The screenshot as it was scanned (resized JPEG)."""
    image = db.get_image(scout_id)
    if image is None:
        raise HTTPException(404, "No screenshot is stored for this scan. Scan it again.")
    return Response(image, media_type="image/jpeg")


class CorrectedItem(BaseModel):
    id: str
    label: str
    box_2d: list[float]
    confidence: float = 1.0
    level: int | None = None  # typed by the player; None = Unknown


class ScoutUpdate(BaseModel):
    items: list[CorrectedItem]


@router.put("/scout/{scout_id}")
async def confirm_scout(scout_id: str, body: ScoutUpdate, confirm: bool = True):
    """Save the player's corrections and recompute side counts and entry zones.
    confirm=false keeps the map a draft (used while the player is still editing)."""
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    view = build_scout_view([i.model_dump() for i in body.items], ALLOWED_LABELS, scout_map["town_hall"])
    scout_map.update(view)
    # Entry zones are the Scout's original weak points, kept only while they are still true for the corrected list.
    # The originals are stored once, so undoing an edit brings a dropped zone back.
    scan = scout_map.setdefault("scan_weak_points", scout_map["weak_points"])
    scout_map["weak_points"] = validate_weak_points(scan, view["items"], view["side_counts"]) if view["side_counts"] else []
    if confirm:
        scout_map["status"] = "confirmed"
    return db.save_scout(scout_map)


@router.get("/scout/labels")
async def get_labels():
    """The labels the Scout may use (ALLOWED_LABELS), so the UI never keeps its own copy."""
    return {"labels": list(ALLOWED_LABELS)}


@router.get("/scout/{scout_id}/overlays")
async def get_overlays(scout_id: str):
    """Approximate range rings and the top spell spots for the saved items. Pure code, no model call."""
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    return build_overlays(scout_map)


@router.get("/scout/{scout_id}/vulnerability")
async def get_vulnerability(scout_id: str):
    """Base Vulnerability Score for the saved items (Roast My Base). Pure code, so it can be recomputed after every edit."""
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    return compute_vulnerability(scout_map)


@router.post("/scout/{scout_id}/roast-moves")
async def roast_moves(scout_id: str):
    """The Critic suggests up to 5 defense moves, each citing box ids. One model call."""
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    if not scout_map["items"]:
        raise HTTPException(409, "There are no defenses on the map to move.")
    try:
        moves, dropped, replayed = await run_in_threadpool(run_roast_moves, scout_map)
    except llm.LLMError as e:
        raise HTTPException(502, str(e))
    return {"moves": moves, "dropped": dropped, "replayed": replayed}


@router.get("/scout/{scout_id}")
async def get_scout(scout_id: str):
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    return scout_map


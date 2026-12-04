import hashlib
import io

from fastapi import APIRouter, HTTPException, Request
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from app import db, llm
from app.agents.scout import ALLOWED_LABELS, run_scout, validate_weak_points
from app.checks.scout_counts import build_scout_view

router = APIRouter()

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_SIDE_PX = 1600


def _prepare_image(data: bytes) -> bytes:
    """Validate it is a real image, resize to max 1600 px, return JPEG bytes."""
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "Send an image under 10 MB as the request body.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "That file is not a valid image (use PNG or JPEG).")
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=90)
    return out.getvalue()


@router.post("/scout")
async def create_scout(request: Request, town_hall: int):
    """Body = raw image bytes. Query: town_hall."""
    if town_hall < 1:
        raise HTTPException(400, "town_hall must be a positive number.")
    image = _prepare_image(await request.body())
    cache_key = f"{hashlib.sha256(image).hexdigest()}:{town_hall}"
    cached = db.get_scout_by_key(cache_key)
    if cached:
        return {**cached, "cached": True}
    try:
        scout_map = run_scout(image, town_hall)
    except llm.LLMError as e:
        raise HTTPException(502, str(e))
    return {**db.save_scout(scout_map, cache_key), "cached": False}


class CorrectedItem(BaseModel):
    id: str
    label: str
    box_2d: list[float]
    confidence: float = 1.0


class ScoutUpdate(BaseModel):
    items: list[CorrectedItem]


@router.put("/scout/{scout_id}")
async def confirm_scout(scout_id: str, body: ScoutUpdate):
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    view = build_scout_view([i.model_dump() for i in body.items], ALLOWED_LABELS, scout_map["town_hall"])
    scout_map.update(view)
    # Weak points were written for the old list: keep only those still true for the corrected one.
    scout_map["weak_points"] = validate_weak_points(scout_map["weak_points"], view["items"], view["side_counts"]) if view["side_counts"] else []
    scout_map["status"] = "confirmed"
    return db.save_scout(scout_map)


@router.get("/scout/labels")
async def get_labels():
    """The labels the Scout may use (ALLOWED_LABELS), so the UI never keeps its own copy."""
    return {"labels": list(ALLOWED_LABELS)}


@router.get("/scout/{scout_id}")
async def get_scout(scout_id: str):
    scout_map = db.get_scout(scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    return scout_map


"""Base Scout (Scout Agent): finds key defenses in a war-scout screenshot, then names weak points.
It cannot see traps, Clan Castle troops or defense levels in a scout view, and never claims to.
Code (app/checks/scout_counts.py) does the counting; the model only reads the picture and explains."""

import re
from typing import Any

from pydantic import BaseModel

from app import llm
from app.checks.scout_counts import SIDES, build_scout_view
from app.config import settings

# Edit this list. "Town Hall" must stay: it is the anchor for the side grouping.
ALLOWED_LABELS = (
    "Town Hall",
    "Cannon",
    "Archer Tower",
    "Mortar",
    "Air Defense",
    "Wizard Tower",
    "Air Sweeper",
    "Bomb Tower",
    "X-Bow",
    "Inferno Tower",
    "Eagle Artillery",
    "Scattershot",
    "Spell Tower",
    "Monolith",
    "Clan Castle",  # the building only: a screenshot never shows the troops inside it
)

# The Scout must never claim to see these in a screenshot.
FORBIDDEN = re.compile(
    r"\btraps?\b|\bclan castle\b|\bcc\b|\blevels?\b|\blvl\b|\bupgraded\b|\bmaxed\b", re.IGNORECASE
)


class DetectedItem(BaseModel):
    id: str
    label: str
    box_2d: list[int]  # [ymin, xmin, ymax, xmax], 0-1000
    confidence: float


class Detection(BaseModel):
    items: list[DetectedItem]


class SideCount(BaseModel):
    side: str  # 12, 3, 6 or 9
    total: int


class WeakPoint(BaseModel):
    title: str
    entry_zone: str  # one of 12, 3, 6, 9
    reason: str
    box_ids: list[str]
    cited_counts: list[SideCount]  # per-side totals you rely on, as given to you


class WeakPoints(BaseModel):
    weak_points: list[WeakPoint]


def _vision_prompt() -> str:
    return (
        "You are looking at a Clash of Clans war-scout screenshot of an enemy base.\n"
        "List ONLY these key defenses you can clearly see: " + ", ".join(ALLOWED_LABELS) + ".\n"
        "For each give: id (short unique string), label (exactly one of the list), "
        "box_2d as [ymin, xmin, ymax, xmax] on a 0-1000 scale relative to the whole image, and confidence 0-1.\n"
        "Include the Town Hall. Do not list walls, traps, resource buildings or anything not in the list. The Clan Castle may be listed as a building only: never say anything about the troops inside it. "
        "Do not guess levels. If unsure, leave it out."
    )


def _text_prompt(items: list[dict[str, Any]], side_counts: dict[str, Any]) -> str:
    lines = [f"{i['id']}: {i['label']} on side {i['side']}" for i in items if i["side"]]
    counts = {s: side_counts[s]["total"] for s in SIDES}
    return (
        "You are the Base Scout. Below are key defenses found in an enemy base screenshot, grouped by side of the Town Hall "
        "(12 = top of the screenshot, 3 = right, 6 = bottom, 9 = left).\n"
        + "\n".join(lines)
        + f"\nKey-defense totals per side: {counts}\n\n"
        "Name up to 3 weak points or possible entry zones, usually sides with few defenses or gaps between them. "
        "Each must have: title, entry_zone (12, 3, 6 or 9), a one or two sentence reason, box_ids (ids from the list above that "
        "support it), and cited_counts (a list of {side, total}: copy the totals per side that you rely on, exactly as given).\n"
        "Rules: use only the information above. Never claim to see traps, Clan Castle troops, or defense levels; "
        "do not mention them at all. Never invent defenses."
    )


def validate_weak_points(
    weak_points: list[dict[str, Any]], items: list[dict[str, Any]], side_counts: dict[str, Any]
) -> list[dict[str, Any]]:
    """Code check: keep a weak point only if its citations match the real data."""
    ids = {i["id"] for i in items}
    kept = []
    for wp in weak_points:
        counts_ok = bool(wp["cited_counts"]) and all(
            c["side"] in SIDES and side_counts[c["side"]]["total"] == c["total"]
            for c in wp["cited_counts"]
        )
        ids_ok = bool(wp["box_ids"]) and all(b in ids for b in wp["box_ids"])
        text_ok = not FORBIDDEN.search(wp["title"] + " " + wp["reason"])
        if wp["entry_zone"] in SIDES and counts_ok and ids_ok and text_ok:
            kept.append(wp)
    return kept[:3]


def run_scout(image_jpeg: bytes, town_hall: int) -> dict[str, Any]:
    """Two model calls around a code-only step. Returns a draft ScoutMap (without id)."""
    detection, replayed1 = llm.generate(
        model=settings.vision_model, prompt=_vision_prompt(), schema=Detection, image=image_jpeg
    )
    view = build_scout_view([i.model_dump() for i in detection.items], ALLOWED_LABELS, town_hall)

    weak_points, replayed2 = [], True
    if view["side_counts"]:
        result, replayed2 = llm.generate(
            model=settings.text_model,
            prompt=_text_prompt(view["items"], view["side_counts"]),
            schema=WeakPoints,
        )
        weak_points = validate_weak_points(
            [w.model_dump() for w in result.weak_points], view["items"], view["side_counts"]
        )

    return {
        "status": "draft",
        "town_hall": town_hall,
        "weak_points": weak_points,
        "replayed": replayed1 and replayed2,
        **view,
    }

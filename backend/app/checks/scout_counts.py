"""Pure code, no LLM: cleans what the Base Scout returned (drops unknown labels and bad boxes), flags suspicious counts,
and groups the defenses by side of the Town Hall. The model reads the picture; this module does all the counting."""

import math
import re
from collections import Counter
from typing import Any

from app.game_data import max_count

SIDES = ("12", "3", "6", "9")
# Item ids are quoted in every agent prompt, so they may only be short plain tokens. Anything else (spaces, punctuation,
# a sentence the model or a request tried to slip in) is replaced by a generated id.
ITEM_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
# Each side is the 90-degree arc centred on its clock direction, in degrees clockwise from straight up.
FULL_TURN = 360
RIGHT_FROM, BOTTOM_FROM, LEFT_FROM, TOP_FROM = 45, 135, 225, 315


MAX_LEVEL = 100


def _clean_level(value: Any) -> int | None:
    """A level the player typed, or None (= Unknown)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        return None
    return int(value) if 1 <= value <= MAX_LEVEL else None


def clean_items(
    raw_items: list[dict[str, Any]], allowed_labels: tuple[str, ...]
) -> list[dict[str, Any]]:
    """Drop unknown labels and bad boxes, clamp boxes to 0-1000, make ids unique."""
    by_lower = {label.lower(): label for label in allowed_labels}
    items: list[dict[str, Any]] = []
    used_ids: set[Any] = set()
    for raw in raw_items:
        label = by_lower.get(str(raw.get("label", "")).strip().lower())
        try:
            y1, x1, y2, x2 = (min(1000.0, max(0.0, float(v))) for v in raw["box_2d"])
            confidence = min(1.0, max(0.0, float(raw.get("confidence", 0))))
        except (KeyError, TypeError, ValueError):
            continue
        y1, y2, x1, x2 = min(y1, y2), max(y1, y2), min(x1, x2), max(x1, x2)
        if label is None or y2 - y1 < 1 or x2 - x1 < 1:
            continue
        item_id = str(raw.get("id") or "").strip()
        if not ITEM_ID.fullmatch(item_id) or item_id in used_ids:
            n = len(items) + 1
            while f"d{n}" in used_ids:
                n += 1
            item_id = f"d{n}"
        used_ids.add(item_id)
        items.append(
            {
                "id": item_id,
                "label": label,
                "box_2d": [round(v) for v in (y1, x1, y2, x2)],
                "confidence": round(confidence, 2),
                "level": _clean_level(
                    raw.get("level")
                ),  # only ever typed by the player: a screenshot cannot show it
            }
        )
    return items


def count_flags(items: list[dict[str, Any]], town_hall: int) -> list[dict[str, Any]]:
    """Flag labels whose count is above the Town Hall limit. Unknown limit = no flag."""
    flags = []
    for label, count in Counter(i["label"] for i in items).items():
        limit = max_count(label, town_hall)
        if limit is not None and count > limit:
            flags.append(
                {"type": "count_above_limit", "label": label, "count": count, "limit": limit}
            )
    return flags


def find_town_hall(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    halls = [i for i in items if i["label"] == "Town Hall"]
    return max(halls, key=lambda i: i["confidence"]) if halls else None


def _center(item: dict[str, Any]) -> tuple[float, float]:
    y1, x1, y2, x2 = item["box_2d"]
    return (x1 + x2) / 2, (y1 + y2) / 2


def side_of(item: dict[str, Any], town_hall: dict[str, Any]) -> str:
    """Clock side of the item as seen from the Town Hall (12 = top of the screenshot)."""
    tx, ty = _center(town_hall)
    x, y = _center(item)
    angle = math.degrees(math.atan2(x - tx, ty - y)) % FULL_TURN  # 0 = up, clockwise
    if angle >= TOP_FROM or angle < RIGHT_FROM:
        return "12"
    if angle < BOTTOM_FROM:
        return "3"
    if angle < LEFT_FROM:
        return "6"
    return "9"


def group_by_side(
    items: list[dict[str, Any]],
) -> tuple[dict[str, str], dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Returns (item id -> side, per-side counts, flags). Town Hall itself is not a key defense."""
    hall = find_town_hall(items)
    if hall is None:
        return (
            {},
            {},
            [
                {
                    "type": "no_town_hall",
                    "message": "Town Hall not found, so sides cannot be computed.",
                }
            ],
        )
    sides: dict[str, str] = {}
    counts: dict[str, dict[str, Any]] = {s: {"total": 0, "by_label": {}} for s in SIDES}
    for item in items:
        if item["label"] == "Town Hall":
            continue
        side = side_of(item, hall)
        sides[item["id"]] = side
        counts[side]["total"] += 1
        counts[side]["by_label"][item["label"]] = counts[side]["by_label"].get(item["label"], 0) + 1
    flags = []
    if sum(1 for i in items if i["label"] == "Town Hall") > 1:
        flags.append(
            {
                "type": "multiple_town_halls",
                "message": "More than one Town Hall found; using the most confident one.",
            }
        )
    return sides, counts, flags


def build_scout_view(
    items: list[dict[str, Any]], allowed_labels: tuple[str, ...], town_hall_level: int
) -> dict[str, Any]:
    """Everything derived from the item list, in one place (used by POST and PUT)."""
    items = clean_items(items, allowed_labels)
    sides, side_counts, side_flags = group_by_side(items)
    for item in items:
        item["side"] = sides.get(item["id"])
    return {
        "items": items,
        "side_counts": side_counts,
        "flags": count_flags(items, town_hall_level) + side_flags,
    }

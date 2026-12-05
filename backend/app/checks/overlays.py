"""Pure code, no LLM: range rings and spell spots drawn over a scout screenshot. Everything here is approximate.

Scale: the Town Hall box width in pixels divided by the Town Hall footprint in tiles = pixels per tile.
All distances are measured in pixels (the 0-1000 box scale is stretched to the image size first), so circles stay circles."""

import math
import re
from pathlib import Path
from typing import Any

from app import game_data
from app.checks.scout_counts import find_town_hall
from app.config import STRATEGIES_FILE

SPELLS = ("Lightning Spell", "Earthquake Spell")
THREAT_LABELS = (
    "Scattershot",
    "Inferno Tower",
    "Air Defense",
    "Clan Castle",
)  # the defenses the player most needs to see
TOP_SPOTS = 3
GRID_STEP_TILES = 0.5  # candidate centres are tested every half tile


def load_spell_priority(path: Path = STRATEGIES_FILE) -> list[str]:
    """Tie-break order from knowledge/strategies.md: a line like "Spell priority: Inferno Tower, Eagle Artillery, X-Bow".
    Returns [] if the file or the line is missing (ties are then broken by position only)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    match = re.search(r"^\s*spell priority\s*:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    return [p.strip() for p in match.group(1).split(",") if p.strip()] if match else []


def _px_box(item: dict[str, Any], width: float, height: float) -> tuple[float, float, float]:
    """(center x, center y, box width) in pixels."""
    y1, x1, y2, x2 = item["box_2d"]
    return (x1 + x2) / 2000 * width, (y1 + y2) / 2000 * height, (x2 - x1) / 1000 * width


def tile_size_px(items: list[dict[str, Any]], width: float, height: float) -> float | None:
    """Pixels per tile from the Town Hall box, or None if there is no Town Hall or its footprint is unknown."""
    hall, tiles = find_town_hall(items), game_data.footprint_tiles("Town Hall")
    if hall is None or not tiles:
        return None
    return _px_box(hall, width, height)[2] / tiles


def build_rings(
    items: list[dict[str, Any]], tile_px: float | None, width: float, height: float
) -> list[dict[str, Any]]:
    """One entry per defense and target kind. status is "ok" or "range unknown" (then there is no radius to draw)."""
    rings = []
    for item in items:
        if item["label"] == "Town Hall":
            continue
        cx, cy, _ = _px_box(item, width, height)
        ranges = game_data.defense_ranges(item["label"])
        base = {"id": item["id"], "label": item["label"], "center_px": [round(cx, 1), round(cy, 1)]}
        if ranges is None or tile_px is None:
            reason = "no Town Hall scale" if tile_px is None else "range unknown"
            rings.append(
                {
                    **base,
                    "kind": None,
                    "status": "range unknown",
                    "reason": reason,
                    "radius_px": None,
                    "radius_tiles": None,
                }
            )
            continue
        for kind in ("ground", "air"):
            tiles = ranges.get(kind)
            if tiles:  # None = cannot hit that kind of target
                rings.append(
                    {
                        **base,
                        "kind": kind,
                        "status": "ok",
                        "radius_tiles": tiles,
                        "radius_px": round(tiles * tile_px, 1),
                    }
                )
    return rings


def _priority_score(labels: list[str], priority: list[str]) -> int:
    """Higher = more important. A label earlier in the priority list is worth more; labels not in it are worth 0."""
    return sum(len(priority) - priority.index(label) for label in labels if label in priority)


def best_spots(  # noqa: PLR0913 - each argument is a separate measured input; tests and callers pass them by name or position
    items: list[dict[str, Any]],
    radius_px: float,
    tile_px: float,
    width: float,
    height: float,
    priority: list[str],
    top: int = TOP_SPOTS,
) -> list[dict[str, Any]]:
    """Candidate centres on a grid; a defense is covered when its box centre is within the radius.
    Returns the top spots by (covered count, priority score). Each spot covers a different set of defenses,
    and a spot whose set is part of a better spot's set is dropped."""
    targets = [(i, *_px_box(i, width, height)[:2]) for i in items if i["label"] != "Town Hall"]
    if not targets or radius_px <= 0:
        return []
    step = max(tile_px * GRID_STEP_TILES, 1.0)
    xs, ys = [t[1] for t in targets], [t[2] for t in targets]
    best: dict[
        frozenset[str], tuple[float, float, float]
    ] = {}  # covered ids -> (centre x, centre y, distance to the group's middle)
    y = max(0.0, min(ys) - radius_px)
    while y <= min(height, max(ys) + radius_px):
        x = max(0.0, min(xs) - radius_px)
        while x <= min(width, max(xs) + radius_px):
            covered = [t for t in targets if math.hypot(t[1] - x, t[2] - y) <= radius_px]
            if covered:
                key = frozenset(t[0]["id"] for t in covered)
                mx, my = (
                    sum(t[1] for t in covered) / len(covered),
                    sum(t[2] for t in covered) / len(covered),
                )
                d = math.hypot(
                    mx - x, my - y
                )  # among centres covering the same set, prefer the one nearest the middle
                if key not in best or d < best[key][2]:
                    best[key] = (x, y, d)
            x += step
        y += step

    label_of = {t[0]["id"]: t[0]["label"] for t in targets}
    ranked = sorted(
        best.items(),
        key=lambda kv: (
            -len(kv[0]),
            -_priority_score([label_of[i] for i in kv[0]], priority),
            round(kv[1][1]),
            round(kv[1][0]),
        ),
    )
    spots: list[dict[str, Any]] = []
    for ids, (x, y, _) in ranked:
        if any(ids <= s for s in (frozenset(p["covered_ids"]) for p in spots)):
            continue
        spots.append(
            {
                "center_px": [round(x, 1), round(y, 1)],
                "radius_px": round(radius_px, 1),
                "covered_ids": sorted(ids),
                "count": len(ids),
                "priority_score": _priority_score([label_of[i] for i in ids], priority),
            }
        )
        if len(spots) == top:
            break
    return spots


def build_overlays(scout_map: dict[str, Any], priority: list[str] | None = None) -> dict[str, Any]:
    items = scout_map["items"]
    size = scout_map.get("image_size")
    width, height = size if size else (1000, 1000)
    priority = load_spell_priority() if priority is None else priority
    tile_px = tile_size_px(items, width, height)

    notes = [
        "Approximate: the scale is estimated from the Town Hall box, and a screenshot is a tilted view."
    ]
    if not size:
        notes.append("Image size was not saved for this scan, so a square image is assumed.")
    if tile_px is None:
        notes.append(
            "No Town Hall box (or Town Hall footprint is unknown), so there is no scale: rings and spell spots are unavailable."
        )
    if not priority:
        notes.append(
            "No spell priority in knowledge/strategies.md, so ties are broken by position only."
        )

    spots: dict[str, Any] = {}
    for spell in SPELLS:
        radius_tiles = game_data.spell_radius(spell)
        if tile_px is None or radius_tiles is None:
            spots[spell] = {"radius_tiles": radius_tiles, "spots": []}
            if radius_tiles is None:
                notes.append(f"{spell} radius is unknown in game data.")
            continue
        spots[spell] = {
            "radius_tiles": radius_tiles,
            "spots": best_spots(items, radius_tiles * tile_px, tile_px, width, height, priority),
        }
    return {
        "approximate": True,
        "image_size": [width, height],
        "tile_px": round(tile_px, 2) if tile_px else None,
        "rings": build_rings(items, tile_px, width, height),
        "threats": {
            label: [i["id"] for i in items if i["label"] == label] for label in THREAT_LABELS
        },
        "spell_spots": spots,
        "spell_priority": priority,
        "notes": notes,
    }

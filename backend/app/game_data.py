"""Static game facts. Never invent values: unknown stays None and is shown as "Unknown"."""

import json
from functools import lru_cache
from pathlib import Path

import coc

# Max allowed count of a building at a Town Hall level: {town_hall: {label: count}}.
# Left empty on purpose: coc.py's static data has no per-Town-Hall counts. Fill from the game
# data you trust; until then limits are "Unknown" and no count is flagged.
TOWN_HALL_LIMITS: dict[int, dict[str, int]] = {}


def max_count(label: str, town_hall: int) -> int | None:
    if label == "Town Hall":
        return 1  # a village only ever has one
    return TOWN_HALL_LIMITS.get(town_hall, {}).get(label)


# ---- upgrade costs and times, read from coc.py's bundled game data (never typed in) ----

_SECTION = {"troop": "troops", "spell": "spells", "hero": "heroes", "equipment": "equipment", "building": "buildings"}


@lru_cache(maxsize=1)
def _static() -> dict:
    path = Path(coc.__file__).parent / "static" / "static_data.json"
    return json.loads(path.read_text(encoding="utf8"))


@lru_cache(maxsize=None)
def _definition(kind: str, name: str) -> dict | None:
    for entry in _static()[_SECTION[kind]]:
        if entry["name"] == name and entry.get("village", "home") == "home":
            return entry
    return None


def next_level_info(kind: str, name: str, level: int) -> dict | None:
    """The upgrade from `level` to `level + 1`, or None if the item is unknown or already max.
    kind: troop (includes siege) | spell | hero | equipment | building.
    Returns {to_level, hours, cost, resource, required_townhall, required_lab_level}; hours is None when the game data has no timer."""
    entry = _definition(kind, name)
    if entry is None:
        return None
    for lv in entry["levels"]:
        if lv["level"] == level + 1:
            seconds = lv.get("build_time" if kind == "building" else "upgrade_time")
            cost = lv.get("build_cost" if kind == "building" else "upgrade_cost")
            return {
                "to_level": lv["level"],
                "hours": None if seconds is None or kind == "equipment" else seconds / 3600,
                "cost": cost,  # a number, or {"shiny_ore", "glowy_ore", "starry_ore"} for equipment
                "resource": "Ore" if kind == "equipment" else entry.get("upgrade_resource"),
                "required_townhall": lv.get("required_townhall"),
                "required_lab_level": lv.get("required_lab_level"),
            }
    return None

"""Static game facts. Never invent values: unknown stays None and is shown as "Unknown"."""

import json
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

import coc

# Max allowed count of a building at a Town Hall level: {town_hall: {label: count}}.
# Left empty on purpose: coc.py's static data has no per-Town-Hall counts. Fill from the game
# data you trust; until then limits are "Unknown" and no count is flagged.
TOWN_HALL_LIMITS: dict[int, dict[str, int]] = {}


# Attack range in tiles per defense: {label: {"ground": tiles or None, "air": tiles or None}}.
# Left empty on purpose: coc.py's static data has no ranges, and ranges must never be guessed.
# Fill from game data you trust (None = that defense cannot hit that kind of target). Until then rings show "range unknown".
DEFENSE_RANGES: dict[str, dict[str, float | None]] = {}


def defense_ranges(label: str) -> dict[str, float | None] | None:
    return DEFENSE_RANGES.get(label)


# The resource each storage building holds (its name says so in the game).
STORAGE_RESOURCE = {
    "Gold Storage": "Gold",
    "Elixir Storage": "Elixir",
    "Dark Elixir Storage": "Dark Elixir",
}

# How much one storage holds at each level: {storage name: {level: amount}}.
# Left empty on purpose: coc.py's static data has no storage capacities (its storage levels only list cost, time,
# hitpoints and dps), and capacities must never be guessed. Fill from game data you trust; until then every
# storage capacity is "Unknown" and near-full storage is not checked.
STORAGE_CAPACITY: dict[str, dict[int, int]] = {}


def storage_capacity(name: str, level: int) -> int | None:
    """Capacity of one storage building at this level, or None (= Unknown)."""
    return STORAGE_CAPACITY.get(name, {}).get(level)


def max_count(label: str, town_hall: int) -> int | None:
    if label == "Town Hall":
        return 1  # a village only ever has one
    return TOWN_HALL_LIMITS.get(town_hall, {}).get(label)


# ---- upgrade costs and times, read from coc.py's bundled game data (never typed in) ----

_SECTION = {
    "troop": "troops",
    "spell": "spells",
    "hero": "heroes",
    "equipment": "equipment",
    "building": "buildings",
}


@lru_cache(maxsize=1)
def _static() -> dict[str, Any]:
    path = Path(coc.__file__).parent / "static" / "static_data.json"
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


@cache
def _definition(kind: str, name: str) -> dict[str, Any] | None:
    for entry in _static()[_SECTION[kind]]:
        if entry["name"] == name and entry.get("village", "home") == "home":
            found: dict[str, Any] = entry
            return found
    return None


def footprint_tiles(label: str) -> int | None:
    """Width of a building in tiles (its footprint is a square of this size), or None if unknown."""
    entry = _definition("building", label)
    return entry.get("width") if entry else None


def spell_radius(name: str) -> float | None:
    """Radius in tiles at the spell's lowest level (the level is not known from a screenshot), or None if unknown."""
    entry = _definition("spell", name)
    return entry["levels"][0].get("radius") if entry and entry["levels"] else None


def building_type(name: str) -> str | None:
    """The game-data type of a building (Defense, Resource, Army, ...), or None if unknown."""
    entry = _definition("building", name)
    return entry.get("type") if entry else None


def is_flying(troop_name: str) -> bool | None:
    """Whether a troop is an air unit, from game data. None if the troop is unknown."""
    entry = _definition("troop", troop_name)
    return None if entry is None else bool(entry.get("is_flying"))


def max_hero_level(name: str, town_hall: int) -> int | None:
    """Highest level the hero can have at this Town Hall, or None if the hero does not exist or is not unlocked there yet."""
    entry = _definition("hero", name)
    if entry is None:
        return None
    levels = [
        lv["level"]
        for lv in entry["levels"]
        if lv.get("required_townhall") is not None and lv["required_townhall"] <= town_hall
    ]
    return max(levels) if levels else None


def home_hero_names() -> list[str]:
    return [e["name"] for e in _static()["heroes"] if e.get("village", "home") == "home"]


def next_level_info(kind: str, name: str, level: int) -> dict[str, Any] | None:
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

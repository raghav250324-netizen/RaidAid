"""Reads the in-game village export (JSON) into a VillageState. Pure code, no LLM.

Names come from the ids in coc.py's bundled game data. Timers are seconds remaining when the export was made.
Anything the export does not contain stays None (= Unknown): army and spell capacity, resources (unless the export lists
them by name). Storage buildings are read with their levels; their capacity comes from game_data (Unknown until filled)."""

from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Any

from app import game_data
from app.village import VillageError, normalize_tag

RESOURCE_NAMES = ("Gold", "Elixir", "Dark Elixir")
BUILDER_HUT = "Builder's Hut"
SKIP_TYPES = {"Wall", "Helper", "Worker", "Worker2"}  # not upgrade candidates
MIN_UNIX_TIMESTAMP = 1e9  # September 2001: anything smaller is not an export time in Unix seconds


@cache
def _by_id(section: str) -> dict[int, dict[str, Any]]:
    return {e["_id"]: e for e in game_data._static()[section] if e.get("village", "home") == "home"}


def _entries(export: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = export.get(key) or []
    return [e for e in value if isinstance(e, dict) and isinstance(e.get("data"), int)]


def _busy(timer: object, base: datetime, now: datetime) -> str | None:
    """When a timer ends, or None when there is no timer or it already ended (the slot is free now)."""
    if not isinstance(timer, (int, float)) or timer <= 0:
        return None
    end = base + timedelta(seconds=timer)
    return end.isoformat() if end > now else None


def _check_shape(export: Any) -> list[dict[str, Any]]:
    """The recognised building entries. Raises VillageError when the JSON is not a village export."""
    if (
        not isinstance(export, dict)
        or not isinstance(export.get("buildings"), list)
        or not export["buildings"]
    ):
        raise VillageError(
            'That does not look like a village export. Paste the whole JSON from the in-game village export; it has a "buildings" list.'
        )
    buildings = _entries(export, "buildings")
    if not buildings:
        raise VillageError(
            'The export\'s "buildings" list is empty or in a format that is not recognised.'
        )
    return buildings


def _player_tag(export: dict[str, Any], previous: dict[str, Any] | None) -> str:
    tag = export.get("tag") or (previous or {}).get("player_tag")
    if not tag:
        raise VillageError(
            'The export has no player tag. Add your tag as "tag" in the JSON, or load your player from the API first.'
        )
    return normalize_tag(str(tag))


def _export_time(export: dict[str, Any], now: datetime) -> datetime:
    """When the export was made (its timers count down from then), or now when it has no usable timestamp."""
    stamp = export.get("timestamp")
    if isinstance(stamp, (int, float)) and stamp > MIN_UNIX_TIMESTAMP:
        return datetime.fromtimestamp(stamp, UTC)
    return now


def _named(buildings: list[dict[str, Any]], name: str) -> list[dict[str, Any]]:
    names = _by_id("buildings")
    return [e for e in buildings if names.get(e["data"], {}).get("name") == name]


def _town_hall(buildings: list[dict[str, Any]]) -> int:
    town_hall = next((e.get("lvl") for e in _named(buildings, "Town Hall")), None)
    if not isinstance(town_hall, int):
        raise VillageError("The export has no Town Hall, so the village cannot be read.")
    return town_hall


def _building_rows(
    buildings: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[tuple[float, str]]]:
    """(upgrade candidates, one row per building copy; (seconds left, name) for each building being upgraded now)."""
    names = _by_id("buildings")
    upgrading: list[tuple[float, str]] = []
    rows: list[dict[str, Any]] = []
    for e in buildings:
        meta = names.get(e["data"])
        if (
            meta is None
            or meta["name"] == BUILDER_HUT
            or meta.get("type") in SKIP_TYPES
            or not isinstance(e.get("lvl"), int)
        ):
            continue
        if isinstance(e.get("timer"), (int, float)) and e["timer"] > 0:
            upgrading.append((e["timer"], meta["name"]))
            continue  # it is being upgraded now: not a candidate
        for _i in range(max(1, int(e.get("cnt", 1)))):
            rows.append({"id": f"{e['data']}-{len(rows)}", "name": meta["name"], "level": e["lvl"]})
    upgrading.sort()
    return rows, upgrading


def _builders(
    buildings: list[dict[str, Any]],
    upgrading: list[tuple[float, str]],
    base: datetime,
    now: datetime,
) -> list[dict[str, str | None]] | None:
    """One entry per Builder's Hut; the busiest builders take the running upgrades, shortest first. None without huts."""
    huts = sum(e.get("cnt", 1) for e in _named(buildings, BUILDER_HUT))
    if not huts:
        return None
    return [
        {"busy_until": _busy(upgrading[i][0], base, now) if i < len(upgrading) else None}
        for i in range(huts)
    ]


def _units(export: dict[str, Any]) -> tuple[list[dict[str, Any]], list[float]]:
    """(troops, siege machines and spells with their levels; the lab timers of any being researched)."""
    troop_ids, spell_ids = _by_id("troops"), _by_id("spells")
    units, lab_timers = [], []
    for key, kind, table in (
        ("units", "troop", troop_ids),
        ("siege_machines", "siege", troop_ids),
        ("spells", "spell", spell_ids),
    ):
        for e in _entries(export, key):
            meta = table.get(e["data"])
            if meta is None or not isinstance(e.get("lvl"), int):
                continue
            if isinstance(e.get("timer"), (int, float)) and e["timer"] > 0:
                lab_timers.append(e["timer"])
            units.append(
                {
                    "name": meta["name"],
                    "kind": kind,
                    "level": e["lvl"],
                    "housing_space": meta.get("housing_space"),
                }
            )
    return units, lab_timers


def _heroes(export: dict[str, Any], base: datetime, now: datetime) -> list[dict[str, Any]]:
    hero_ids = _by_id("heroes")
    heroes = []
    for e in _entries(export, "heroes"):
        meta = hero_ids.get(e["data"])
        if meta is None or not isinstance(e.get("lvl"), int):
            continue
        end = _busy(e.get("timer"), base, now)
        heroes.append(
            {
                "name": meta["name"],
                "level": e["lvl"],
                "upgrading": end is not None,
                "upgrade_ends": end,
                "equipment": None,
            }
        )
    return heroes


def _equipment(export: dict[str, Any]) -> list[dict[str, Any]]:
    gear_ids = _by_id("equipment")
    return [
        {"name": meta["name"], "level": e["lvl"], "hero": meta.get("hero")}
        for e in _entries(export, "equipment")
        if (meta := gear_ids.get(e["data"])) is not None and isinstance(e.get("lvl"), int)
    ]


def _lab_level(buildings: list[dict[str, Any]]) -> int | None:
    return next(
        (e["lvl"] for e in _named(buildings, "Laboratory") if isinstance(e.get("lvl"), int)),
        None,
    )


def _resources(export: dict[str, Any]) -> dict[str, float]:
    """Only resources the export names; ids are never guessed."""
    resources = {}
    for r in export.get("resources") or []:
        if isinstance(r, dict):
            name, amount = (
                r.get("name") or r.get("type"),
                r.get("amount", r.get("count", r.get("cnt"))),
            )
            if name in RESOURCE_NAMES and isinstance(amount, (int, float)) and amount >= 0:
                resources[name] = amount
    return resources


def _storages(
    buildings: list[dict[str, Any]], resources: dict[str, float]
) -> list[dict[str, Any]] | None:
    """The storage buildings the export lists, one entry per resource: how many, their levels, the total capacity
    from game data (None = Unknown when any level's capacity is unknown) and the amount stored when the export names
    it (None = Unknown; the player can type it on the Village page). None when the export lists no storage."""
    names = _by_id("buildings")
    levels: dict[str, list[int]] = {}
    for e in buildings:
        name = names.get(e["data"], {}).get("name")
        if name in game_data.STORAGE_RESOURCE and isinstance(e.get("lvl"), int):
            levels.setdefault(name, []).extend([e["lvl"]] * max(1, int(e.get("cnt", 1))))
    if not levels:
        return None
    out = []
    for kind, lv in levels.items():
        caps = [game_data.storage_capacity(kind, level) for level in lv]
        resource = game_data.STORAGE_RESOURCE[kind]
        out.append(
            {
                "kind": kind,
                "resource": resource,
                "count": len(lv),
                "levels": sorted(lv, reverse=True),
                "capacity": None if None in caps else sum(c for c in caps if c is not None),
                "current": resources.get(resource),
            }
        )
    return out


def parse_export(
    export: Any, previous: dict[str, Any] | None = None, now: datetime | None = None
) -> dict[str, Any]:
    """Returns a VillageState. Raises VillageError with a message the player can act on."""
    now = now or datetime.now(UTC)
    buildings = _check_shape(export)
    tag = _player_tag(export, previous)
    base = _export_time(export, now)
    town_hall = _town_hall(buildings)
    rows, upgrading = _building_rows(buildings)
    units, lab_timers = _units(export)
    resources = _resources(export)
    return {
        "player_tag": tag,
        "name": (previous or {}).get("name") or "Unknown",
        "town_hall": town_hall,
        "units": units,
        "heroes": _heroes(export, base, now),
        "equipment": _equipment(export),
        "army_capacity": None,
        "spell_capacity": None,  # not in the export
        "builders": _builders(buildings, upgrading, base, now),
        "lab": {"busy_until": _busy(max(lab_timers), base, now) if lab_timers else None},
        "lab_level": _lab_level(buildings),
        "resources": resources or None,
        "storages": _storages(buildings, resources),
        "buildings": rows,
        "source": "export",
        "export_time": base.isoformat(),
    }

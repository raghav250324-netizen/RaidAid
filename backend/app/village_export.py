"""Reads the in-game village export (JSON) into a VillageState. Pure code, no LLM.

Names come from the ids in coc.py's bundled game data. Timers are seconds remaining when the export was made.
Anything the export does not contain stays None (= Unknown): army and spell capacity, storages, resources (unless the export lists them by name)."""

from datetime import UTC, datetime, timedelta
from functools import cache
from typing import Any

from app import game_data
from app.village import VillageError, normalize_tag

RESOURCE_NAMES = ("Gold", "Elixir", "Dark Elixir")
BUILDER_HUT = "Builder's Hut"
SKIP_TYPES = {"Wall", "Helper", "Worker", "Worker2"}  # not upgrade candidates


@cache
def _by_id(section: str) -> dict[int, dict]:
    return {e["_id"]: e for e in game_data._static()[section] if e.get("village", "home") == "home"}


def _entries(export: dict, key: str) -> list[dict]:
    value = export.get(key) or []
    return [e for e in value if isinstance(e, dict) and isinstance(e.get("data"), int)]


def _busy(timer, base: datetime, now: datetime) -> str | None:
    """When a timer ends, or None when there is no timer or it already ended (the slot is free now)."""
    if not isinstance(timer, (int, float)) or timer <= 0:
        return None
    end = base + timedelta(seconds=timer)
    return end.isoformat() if end > now else None


def parse_export(export, previous: dict | None = None, now: datetime | None = None) -> dict:
    """Returns a VillageState. Raises VillageError with a message the player can act on."""
    now = now or datetime.now(UTC)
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
    tag = export.get("tag") or (previous or {}).get("player_tag")
    if not tag:
        raise VillageError(
            'The export has no player tag. Add your tag as "tag" in the JSON, or load your player from the API first.'
        )
    tag = normalize_tag(str(tag))
    stamp = export.get("timestamp")
    base = (
        datetime.fromtimestamp(stamp, UTC)
        if isinstance(stamp, (int, float)) and stamp > 1e9
        else now
    )
    names = _by_id("buildings")

    town_hall = next(
        (e.get("lvl") for e in buildings if names.get(e["data"], {}).get("name") == "Town Hall"),
        None,
    )
    if not isinstance(town_hall, int):
        raise VillageError("The export has no Town Hall, so the village cannot be read.")

    huts = sum(
        e.get("cnt", 1) for e in buildings if names.get(e["data"], {}).get("name") == BUILDER_HUT
    )
    upgrading = []  # (seconds left, building name) for every building that is being upgraded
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
    builders = (
        [
            {"busy_until": _busy(upgrading[i][0], base, now) if i < len(upgrading) else None}
            for i in range(huts)
        ]
        if huts
        else None
    )

    troop_ids, spell_ids, hero_ids, gear_ids = (
        _by_id("troops"),
        _by_id("spells"),
        _by_id("heroes"),
        _by_id("equipment"),
    )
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

    equipment = []
    for e in _entries(export, "equipment"):
        meta = gear_ids.get(e["data"])
        if meta is not None and isinstance(e.get("lvl"), int):
            equipment.append({"name": meta["name"], "level": e["lvl"], "hero": meta.get("hero")})

    lab_level = next(
        (
            e["lvl"]
            for e in buildings
            if names.get(e["data"], {}).get("name") == "Laboratory"
            and isinstance(e.get("lvl"), int)
        ),
        None,
    )
    lab_end = _busy(max(lab_timers), base, now) if lab_timers else None

    resources = {}
    for r in (
        export.get("resources") or []
    ):  # only if the export names the resource; ids are never guessed
        if isinstance(r, dict):
            name, amount = (
                r.get("name") or r.get("type"),
                r.get("amount", r.get("count", r.get("cnt"))),
            )
            if name in RESOURCE_NAMES and isinstance(amount, (int, float)) and amount >= 0:
                resources[name] = amount

    return {
        "player_tag": tag,
        "name": (previous or {}).get("name") or "Unknown",
        "town_hall": town_hall,
        "units": units,
        "heroes": heroes,
        "equipment": equipment,
        "army_capacity": None,
        "spell_capacity": None,  # not in the export
        "builders": builders,
        "lab": {"busy_until": lab_end},
        "lab_level": lab_level,
        "resources": resources or None,
        "storages": None,
        "buildings": rows,
        "source": "export",
        "export_time": base.isoformat(),
    }

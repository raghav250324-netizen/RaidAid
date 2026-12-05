"""A typed army, for when there is no player tag (or the Clash of Clans API cannot be reached).

The player types their Town Hall level, troops and spells with counts, heroes (a level each if they know it) and a siege
machine. Every name is checked against coc.py's bundled lists and game data, and against what that Town Hall unlocks
(the level of the building that makes the troop, or the hero's first level). Nothing the player did not type is filled
in: troop and spell levels stay None (= Unknown). The result has the same shape as fetch_village_state(), so the
planner, the validators and the Critic work unchanged; `source` is "typed" so the UI can say where it came from."""

from typing import Annotated, Any

import coc
from pydantic import BaseModel, Field

from app import game_data
from app.village import EXPORT_KEYS

NAME_MAX_LENGTH = 40
MAX_COUNT = 500  # sanity bound per troop or spell; army camp capacity is not in the game data, so it is not checked
MAX_KINDS = 40  # different troops (or spells) in one army
MAX_HERO_LEVEL = 200  # sanity bound; the real limit per Town Hall comes from the game data
TYPED_SOURCE = "typed"

# coc.py's own lists of what a home village can train (super troops and event troops are not in them).
TROOPS = (*coc.ELIXIR_TROOP_ORDER, *coc.DARK_ELIXIR_TROOP_ORDER)
SIEGES = tuple(coc.SIEGE_MACHINE_ORDER)
SPELLS = tuple(coc.SPELL_ORDER)
HEROES = tuple(coc.HOME_BASE_HERO_ORDER)

Name = Annotated[str, Field(min_length=1, max_length=NAME_MAX_LENGTH)]


class TypedUnit(BaseModel):
    name: Name
    count: int = Field(ge=1, le=MAX_COUNT)


class TypedHero(BaseModel):
    name: Name
    level: int | None = Field(None, ge=1, le=MAX_HERO_LEVEL)  # None = Unknown


class ManualArmy(BaseModel):
    town_hall: int = Field(ge=1, le=50)
    troops: list[TypedUnit] = Field([], max_length=MAX_KINDS)
    spells: list[TypedUnit] = Field([], max_length=MAX_KINDS)
    heroes: list[TypedHero] = Field([], max_length=len(HEROES))
    siege_machine: Annotated[str, Field(max_length=NAME_MAX_LENGTH)] = ""  # empty = none


class ArmyError(ValueError):
    """The typed army does not fit the game data. Message is safe to show and says what to change."""


def _home(section: str, name: str) -> dict[str, Any] | None:
    """The game-data entry for a home-village troop, spell or hero. The entry made by a building wins over event copies."""
    entries = [
        e
        for e in game_data._static()[section]
        if e["name"] == name and e.get("village", "home") == "home"
    ]
    entries.sort(key=lambda e: e.get("production_building_level") or 0, reverse=True)
    return entries[0] if entries else None


def unlock_town_hall(section: str, name: str) -> int | None:
    """The lowest Town Hall level that unlocks it, from the game data, or None when the data cannot tell."""
    entry = _home(section, name)
    if entry is None:
        return None
    if section == "heroes":
        found: int | None = entry["levels"][0].get("required_townhall")
        return found
    building = game_data._definition("building", entry.get("production_building") or "")
    level = entry.get("production_building_level")
    if building is None or not level:
        return None
    row = next((lv for lv in building["levels"] if lv["level"] == level), None)
    return None if row is None else row.get("required_townhall")


def max_town_hall() -> int:
    """The highest Town Hall level in the game data."""
    hall = game_data._definition("building", "Town Hall")
    return len(hall["levels"]) if hall else 0


def _available(section: str, names: tuple[str, ...], town_hall: int) -> list[dict[str, Any]]:
    out = []
    for name in names:
        unlock = unlock_town_hall(section, name)
        if unlock is not None and unlock <= town_hall:
            entry = _home(section, name) or {}
            out.append(
                {
                    "name": name,
                    "housing_space": entry.get("housing_space"),
                    "unlock_town_hall": unlock,
                }
            )
    return out


def army_options(town_hall: int) -> dict[str, Any]:
    """What a player at this Town Hall can put in a typed army, from the game data only."""
    heroes = [
        {"name": h["name"], "max_level": game_data.max_hero_level(h["name"], town_hall)}
        for h in _available("heroes", HEROES, town_hall)
    ]
    return {
        "town_hall": town_hall,
        "max_town_hall": max_town_hall(),
        "troops": _available("troops", tuple(n for n in TROOPS if n not in SIEGES), town_hall),
        "sieges": _available("troops", SIEGES, town_hall),
        "spells": _available("spells", SPELLS, town_hall),
        "heroes": heroes,
        "army_capacity": None,  # army camp capacity is not in the bundled game data: Unknown, never guessed
        "spell_capacity": None,
        "notes": [
            "Army camp and spell capacity are not in the game data, so housing space is not checked.",
            "Super troops are not offered: the game data does not say from which Town Hall they can be boosted.",
        ],
    }


def _check_units(
    typed: list[TypedUnit], section: str, allowed: tuple[str, ...], town_hall: int
) -> list[str]:
    problems = []
    seen: set[str] = set()
    for u in typed:
        unlock = unlock_town_hall(section, u.name) if u.name in allowed else None
        if u.name not in allowed or unlock is None:
            problems.append(f'"{u.name}" is not a {section[:-1]} the game data knows')
        elif unlock > town_hall:
            problems.append(f"{u.name} is unlocked at Town Hall {unlock}, not {town_hall}")
        if u.name in seen:
            problems.append(f"{u.name} is listed twice")
        seen.add(u.name)
    return problems


def _check_heroes(heroes: list[TypedHero], town_hall: int) -> list[str]:
    problems = []
    for h in heroes:
        top = game_data.max_hero_level(h.name, town_hall) if h.name in HEROES else None
        if h.name not in HEROES:
            problems.append(f'"{h.name}" is not a hero the game data knows')
        elif top is None:
            problems.append(f"{h.name} is not unlocked at Town Hall {town_hall}")
        elif h.level is not None and h.level > top:
            problems.append(
                f"{h.name} goes up to level {top} at Town Hall {town_hall}, not {h.level}"
            )
    if len({h.name for h in heroes}) != len(heroes):
        problems.append("a hero is listed twice")
    return problems


def _check_siege(name: str, town_hall: int) -> list[str]:
    if not name:
        return []
    unlock = unlock_town_hall("troops", name) if name in SIEGES else None
    if unlock is None:
        return [f'"{name}" is not a siege machine the game data knows']
    if unlock > town_hall:
        return [f"{name} is unlocked at Town Hall {unlock}, not {town_hall}"]
    return []


def validate_army(army: ManualArmy) -> list[str]:
    """Problems with the typed army, as plain sentences ([] = it fits the game data)."""
    top = max_town_hall()
    if army.town_hall > top:
        return [f"Town Hall levels go up to {top} in the game data"]
    problems = (
        _check_units(army.troops, "troops", TROOPS, army.town_hall)
        + _check_units(army.spells, "spells", SPELLS, army.town_hall)
        + _check_heroes(army.heroes, army.town_hall)
        + _check_siege(army.siege_machine, army.town_hall)
    )
    if not army.troops:
        problems.append("add at least one troop")
    return problems


def _unit(name: str, kind: str, count: int, section: str) -> dict[str, Any]:
    entry = _home(section, name) or {}
    return {
        "name": name,
        "kind": kind,
        "level": None,  # not typed: Unknown
        "housing_space": entry.get("housing_space"),
        "count": count,  # what the player brings; the plan may not use more (checks/army.py)
    }


def village_from_army(army: ManualArmy) -> dict[str, Any]:
    """The typed army as a VillageState. Raises ArmyError listing every problem."""
    problems = validate_army(army)
    if problems:
        raise ArmyError("Check your army: " + "; ".join(problems) + ".")
    units = [_unit(u.name, "troop", u.count, "troops") for u in army.troops]
    if army.siege_machine:
        units.append(_unit(army.siege_machine, "siege", 1, "troops"))
    units += [_unit(s.name, "spell", s.count, "spells") for s in army.spells]
    return {
        "player_tag": None,
        "name": "Typed army",
        "town_hall": army.town_hall,
        "units": units,
        "heroes": [
            # The player put the hero in this attack, so it is not upgrading; its level stays Unknown unless typed.
            {"name": h.name, "level": h.level, "upgrading": False, "equipment": None}
            for h in army.heroes
        ],
        "equipment": [],
        **{key: None for key in EXPORT_KEYS},
        "source": TYPED_SOURCE,
    }

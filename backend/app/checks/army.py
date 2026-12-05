"""Pure code, no LLM: can this plan actually be executed by this player on this scouted base?
It checks that every unit, spell, hero and siege machine is owned and unlocked, that the army fits, and that every box id
and the entry side exist on the map. Its errors go to the Battle Strategist to fix and to the Critic as hard facts."""

from typing import Any

from app.checks.scout_counts import SIDES


def _err(field: str, text: str) -> dict[str, Any]:
    return {"field": field, "text": text}


def _check_units(
    entries: list[dict[str, Any]],
    kind: str,
    field: str,
    village: dict[str, Any],
    errors: list[dict[str, Any]],
) -> int:
    """Check each unit is unlocked (in the village) and the right kind. Returns total housing space."""
    owned = {u["name"]: u for u in village["units"] if u["kind"] == kind}
    total = 0
    for e in entries:
        unit = owned.get(e["unit"])
        if unit is None:
            errors.append(
                _err(
                    field,
                    f'"{e["unit"]}" is not unlocked in this village (not a {kind} the player has).',
                )
            )
        elif e["count"] < 1:
            errors.append(_err(field, f'"{e["unit"]}" has count {e["count"]}; use at least 1.'))
        elif unit.get("count") is not None and e["count"] > unit["count"]:
            # A typed army says how many of each unit the player brings; the plan may not use more.
            errors.append(
                _err(
                    field,
                    f"The plan uses {e['count']} {e['unit']} but the typed army has {unit['count']}.",
                )
            )
        else:
            total += unit["housing_space"] * e["count"]
    return total


Errors = list[dict[str, Any]]


def _check_capacity(
    plan: dict[str, Any], village: dict[str, Any], errors: Errors, warnings: list[str]
) -> None:
    """Every army and spell unit is unlocked, and together they fit the housing space (when it is known)."""
    army_space = _check_units(plan["army"], "troop", "army", village, errors)
    spell_space = _check_units(plan["spells"], "spell", "spells", village, errors)
    for field, used, cap in (
        ("army", army_space, village.get("army_capacity")),
        ("spells", spell_space, village.get("spell_capacity")),
    ):
        if cap is None:
            warnings.append(
                f"{field} capacity is Unknown (no village export), so housing space was not checked."
            )
        elif used > cap:
            errors.append(_err(field, f"{field} uses {used} housing space but capacity is {cap}."))


def _check_siege_and_castle(plan: dict[str, Any], village: dict[str, Any], errors: Errors) -> None:
    siege = plan["siege_machine"]
    if siege and siege not in {u["name"] for u in village["units"] if u["kind"] == "siege"}:
        errors.append(_err("siege_machine", f'"{siege}" is not an unlocked siege machine.'))
    for e in plan["clan_castle_request"]:
        if e["count"] < 1:
            errors.append(
                _err(
                    "clan_castle_request", f'"{e["unit"]}" has count {e["count"]}; use at least 1.'
                )
            )


def _check_heroes(
    plan: dict[str, Any], village: dict[str, Any], errors: Errors, warnings: list[str]
) -> None:
    heroes = {h["name"]: h for h in village["heroes"]}
    for ht in plan["hero_timing"]:
        hero = heroes.get(ht["hero"])
        if hero is None:
            errors.append(_err("hero_timing", f'Hero "{ht["hero"]}" is not unlocked.'))
        elif hero["upgrading"] is True:
            errors.append(
                _err("hero_timing", f'Hero "{ht["hero"]}" is upgrading and cannot attack.')
            )
        elif hero["upgrading"] is None:
            warnings.append(f"Whether {ht['hero']} is upgrading is Unknown (no village export).")
        if ht["ability_second"] < 0:
            errors.append(_err("hero_timing", f"{ht['hero']} ability second is negative."))


def _check_targets(plan: dict[str, Any], scout_map: dict[str, Any], errors: Errors) -> None:
    """Every box the plan points at is on the confirmed map, and every placed spell is in the plan's spell list."""
    box_ids = {i["id"] for i in scout_map["items"]}
    refs = (
        [("funnel_targets", t["box_id"]) for t in plan["funnel_targets"]]
        + [("spell_placements", p["box_id"]) for p in plan["spell_placements"]]
        + [("steps", s["box_id"]) for s in plan["steps"] if s["box_id"]]
    )
    for field, box_id in refs:
        if box_id not in box_ids:
            errors.append(
                _err(field, f'Target "{box_id}" does not exist on the confirmed scout map.')
            )
    planned_spells = {s["unit"] for s in plan["spells"]}
    for p in plan["spell_placements"]:
        if p["spell"] not in planned_spells:
            errors.append(
                _err(
                    "spell_placements",
                    f'Spell "{p["spell"]}" is placed but not in the plan\'s spell list.',
                )
            )


def _check_entry_side(plan: dict[str, Any], scout_map: dict[str, Any], errors: Errors) -> None:
    zones = [wp["entry_zone"] for wp in scout_map.get("weak_points", [])]
    if plan["entry_side"] not in SIDES:
        errors.append(_err("entry_side", "Entry side must be 12, 3, 6 or 9."))
    elif not zones:
        errors.append(
            _err(
                "entry_side",
                "The Scout gave no entry zones, so no entry side can be chosen from them.",
            )
        )
    elif plan["entry_side"] not in zones:
        errors.append(
            _err(
                "entry_side",
                f"Entry side {plan['entry_side']} is not one of the Scout's entry zones {sorted(set(zones))}.",
            )
        )


def _check_steps(plan: dict[str, Any], errors: Errors) -> None:
    seconds = [s["second"] for s in plan["steps"]]
    if not seconds:
        errors.append(_err("steps", "The plan has no steps."))
    elif seconds[0] < 0 or seconds != sorted(seconds):
        errors.append(_err("steps", "Steps must start at 0 or later and be in time order."))


def validate_plan(
    plan: dict[str, Any], village: dict[str, Any], scout_map: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Returns (errors, warnings). Errors force a revision; warnings mean something could not be checked."""
    errors: Errors = []
    warnings: list[str] = []
    _check_capacity(plan, village, errors, warnings)
    _check_siege_and_castle(plan, village, errors)
    _check_heroes(plan, village, errors, warnings)
    _check_targets(plan, scout_map, errors)
    _check_entry_side(plan, scout_map, errors)
    _check_steps(plan, errors)
    return errors, warnings

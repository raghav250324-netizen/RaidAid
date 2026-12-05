"""Pure code, no LLM: a transparent risk score for a battle plan. A heuristic, NOT a win probability.

Five factors, each worth 0 (good), 1 (some risk) or 2 (risky) points, so the maximum is 10.
Low: 0-3 points, Medium: 4-6, High: 7-10. Anything the data cannot tell is marked Unknown and counted as 1 point."""

import math
from typing import Any, NamedTuple

from app import game_data
from app.checks.overlays import tile_size_px
from app.checks.scout_counts import SIDES

DISCLAIMER = "Heuristic score, not a win probability"
MAX_PER_FACTOR = 2
LOW_MAX, MEDIUM_MAX = 3, 6
HALF_COVERED = (
    0.5  # spell coverage: at least this share of targets covered scores 1 point instead of 2
)


class _Spec(NamedTuple):
    """What a factor is: its id, its label in the UI and the rule that turns the data into points."""

    id: str
    label: str
    rule: str


ENTRY_SIDE = _Spec(
    "entry_side",
    "Key defenses on the entry side",
    "0 if the entry side has the fewest key defenses of the four sides (ties count as fewest), 2 if it has the most, otherwise 1.",
)
SPELL_COVERAGE = _Spec(
    "spell_coverage",
    "Target defenses covered by spells",
    "Share of the planned target defenses within a placed spell's radius: all covered = 0, at least half = 1, less = 2.",
)
HEROES = _Spec(
    "heroes",
    "Heroes available",
    "0 if every unlocked hero is known to be available, 1 if any hero's status is Unknown, 2 if a hero is upgrading or no hero is unlocked.",
)
VALIDATOR = _Spec(
    "validator",
    "Army validator",
    "0 if the army validator reports nothing, 1 if it has warnings (things it could not check), 2 if it has errors.",
)
OBJECTIONS = _Spec(
    "objections",
    "Open high-severity Critic objections",
    "0 if the Critic has no open high-severity objection, 2 if it has one or more.",
)


def _factor(
    spec: _Spec, points: int, value: str, detail: str, unknown: bool = False
) -> dict[str, Any]:
    return {
        "id": spec.id,
        "label": spec.label,
        "rule": spec.rule,
        "points": points,
        "max": MAX_PER_FACTOR,
        "value": value,
        "detail": detail,
        "unknown": unknown,
    }


def entry_side_factor(plan: dict[str, Any], scout_map: dict[str, Any]) -> dict[str, Any]:
    side, counts = plan["entry_side"], scout_map.get("side_counts") or {}
    if side not in counts:
        return _factor(ENTRY_SIDE, 1, "Unknown", "The map has no side counts.", True)
    totals = {s: counts[s]["total"] for s in SIDES if s in counts}
    mine = totals[side]
    points = 0 if mine == min(totals.values()) else 2 if mine == max(totals.values()) else 1
    return _factor(
        ENTRY_SIDE,
        points,
        str(mine),
        f"Side {side} has {mine}; all sides: "
        + ", ".join(f"{s}: {t}" for s, t in totals.items())
        + ".",
    )


def _center_px(item: dict[str, Any], width: float, height: float) -> tuple[float, float]:
    y1, x1, y2, x2 = item["box_2d"]
    return (x1 + x2) / 2000 * width, (y1 + y2) / 2000 * height


def _covered_by(
    placement: dict[str, Any],
    targets: list[str],
    items: dict[str, dict[str, Any]],
    size: tuple[float, float],
    tile: float,
) -> list[str]:
    """The planned targets inside one spell's radius (its own box always counts)."""
    width, height = size
    cx, cy = _center_px(items[placement["box_id"]], width, height)
    radius = game_data.spell_radius(placement["spell"])
    covered = []
    for t in targets:
        if t not in items:
            continue
        tx, ty = _center_px(items[t], width, height)
        if t == placement["box_id"] or (
            radius is not None and math.hypot(tx - cx, ty - cy) <= radius * tile
        ):
            covered.append(t)
    return covered


def spell_coverage_factor(plan: dict[str, Any], scout_map: dict[str, Any]) -> dict[str, Any]:
    targets = [t["box_id"] for t in plan["funnel_targets"]]
    items = {i["id"]: i for i in scout_map["items"]}
    width, height = scout_map.get("image_size") or (1000, 1000)
    tile = tile_size_px(scout_map["items"], width, height)
    if not targets or tile is None:
        why = (
            "The plan has no target defenses."
            if not targets
            else "No Town Hall scale, so spell reach cannot be measured."
        )
        return _factor(SPELL_COVERAGE, 1, "Unknown", why, True)
    covered, notes = set(), []
    for p in plan["spell_placements"]:
        if p["box_id"] not in items:
            continue
        if game_data.spell_radius(p["spell"]) is None:
            notes.append(f"{p['spell']} radius is Unknown: only its own box counted.")
        covered.update(_covered_by(p, targets, items, (width, height), tile))
    share = len(covered) / len(targets)
    points = 0 if share == 1 else 1 if share >= HALF_COVERED else 2
    return _factor(
        SPELL_COVERAGE,
        points,
        f"{len(covered)} of {len(targets)}",
        " ".join(notes) or "Radius from game data at the lowest spell level; approximate.",
    )


def heroes_factor(village: dict[str, Any]) -> dict[str, Any]:
    heroes = village.get("heroes") or []
    upgrading = [h["name"] for h in heroes if h.get("upgrading") is True]
    unknown = [h["name"] for h in heroes if h.get("upgrading") is None]
    if not heroes:
        return _factor(HEROES, 2, "0 heroes", "No hero is unlocked in this village.")
    if upgrading:
        return _factor(
            HEROES,
            2,
            f"{len(heroes) - len(upgrading)} of {len(heroes)}",
            "Upgrading: " + ", ".join(upgrading) + ".",
        )
    if unknown:
        return _factor(
            HEROES,
            1,
            "Unknown",
            "Whether these are upgrading is Unknown (no village export): "
            + ", ".join(unknown)
            + ".",
            True,
        )
    return _factor(
        HEROES, 0, f"{len(heroes)} of {len(heroes)}", "All unlocked heroes are available."
    )


def validator_factor(errors: list[dict[str, Any]], warnings: list[str]) -> dict[str, Any]:
    points = 2 if errors else 1 if warnings else 0
    return _factor(
        VALIDATOR,
        points,
        f"{len(errors)} errors, {len(warnings)} warnings",
        "; ".join(warnings[:2]) or "Nothing to report.",
    )


def objections_factor(objections: list[dict[str, Any]]) -> dict[str, Any]:
    high = [o for o in objections if o["severity"] == "high"]
    medium = sum(1 for o in objections if o["severity"] == "medium")
    return _factor(
        OBJECTIONS,
        2 if high else 0,
        str(len(high)),
        f"{medium} medium objection(s) are also open, not scored."
        if medium
        else "No other objections are open.",
    )


def compute_risk(  # noqa: PLR0913 - six distinct inputs of one pure computation; tests pass them by position
    plan: dict[str, Any],
    scout_map: dict[str, Any],
    village: dict[str, Any],
    validator_errors: list[dict[str, Any]],
    warnings: list[str],
    objections: list[dict[str, Any]],
) -> dict[str, Any]:
    factors = [
        entry_side_factor(plan, scout_map),
        spell_coverage_factor(plan, scout_map),
        heroes_factor(village),
        validator_factor(validator_errors, warnings),
        objections_factor(objections),
    ]
    points, maximum = sum(f["points"] for f in factors), sum(f["max"] for f in factors)
    return {
        "level": "Low" if points <= LOW_MAX else "Medium" if points <= MEDIUM_MAX else "High",
        "points": points,
        "max_points": maximum,
        "bands": {
            "Low": f"0-{LOW_MAX}",
            "Medium": f"{LOW_MAX + 1}-{MEDIUM_MAX}",
            "High": f"{MEDIUM_MAX + 1}-{maximum}",
        },
        "factors": factors,
        "disclaimer": DISCLAIMER,
    }

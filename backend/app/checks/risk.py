"""Pure code, no LLM: a transparent risk score for a battle plan. A heuristic, NOT a win probability.

Five factors, each worth 0 (good), 1 (some risk) or 2 (risky) points, so the maximum is 10.
Low: 0-3 points, Medium: 4-6, High: 7-10. Anything the data cannot tell is marked Unknown and counted as 1 point."""

import math
from typing import Any

from app import game_data
from app.checks.overlays import tile_size_px
from app.checks.scout_counts import SIDES

DISCLAIMER = "Heuristic score, not a win probability"
MAX_PER_FACTOR = 2
LOW_MAX, MEDIUM_MAX = 3, 6


def _factor(
    fid: str, label: str, rule: str, points: int, value: str, detail: str, unknown: bool = False
) -> dict[str, Any]:
    return {
        "id": fid,
        "label": label,
        "rule": rule,
        "points": points,
        "max": MAX_PER_FACTOR,
        "value": value,
        "detail": detail,
        "unknown": unknown,
    }


def entry_side_factor(plan: dict[str, Any], scout_map: dict[str, Any]) -> dict[str, Any]:
    rule = "0 if the entry side has the fewest key defenses of the four sides (ties count as fewest), 2 if it has the most, otherwise 1."
    side, counts = plan["entry_side"], scout_map.get("side_counts") or {}
    if side not in counts:
        return _factor(
            "entry_side",
            "Key defenses on the entry side",
            rule,
            1,
            "Unknown",
            "The map has no side counts.",
            True,
        )
    totals = {s: counts[s]["total"] for s in SIDES if s in counts}
    mine = totals[side]
    points = 0 if mine == min(totals.values()) else 2 if mine == max(totals.values()) else 1
    return _factor(
        "entry_side",
        "Key defenses on the entry side",
        rule,
        points,
        str(mine),
        f"Side {side} has {mine}; all sides: "
        + ", ".join(f"{s}: {t}" for s, t in totals.items())
        + ".",
    )


def _center_px(item: dict[str, Any], width: float, height: float) -> tuple[float, float]:
    y1, x1, y2, x2 = item["box_2d"]
    return (x1 + x2) / 2000 * width, (y1 + y2) / 2000 * height


def spell_coverage_factor(plan: dict[str, Any], scout_map: dict[str, Any]) -> dict[str, Any]:
    rule = "Share of the planned target defenses within a placed spell's radius: all covered = 0, at least half = 1, less = 2."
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
        return _factor(
            "spell_coverage", "Target defenses covered by spells", rule, 1, "Unknown", why, True
        )
    covered, notes = set(), []
    for p in plan["spell_placements"]:
        center = items.get(p["box_id"])
        if center is None:
            continue
        radius = game_data.spell_radius(p["spell"])
        if radius is None:
            notes.append(f"{p['spell']} radius is Unknown: only its own box counted.")
        cx, cy = _center_px(center, width, height)
        for t in targets:
            if t in items and (
                t == p["box_id"]
                or (
                    radius is not None
                    and math.hypot(
                        _center_px(items[t], width, height)[0] - cx,
                        _center_px(items[t], width, height)[1] - cy,
                    )
                    <= radius * tile
                )
            ):
                covered.add(t)
    share = len(covered) / len(targets)
    points = 0 if share == 1 else 1 if share >= 0.5 else 2
    return _factor(
        "spell_coverage",
        "Target defenses covered by spells",
        rule,
        points,
        f"{len(covered)} of {len(targets)}",
        " ".join(notes) or "Radius from game data at the lowest spell level; approximate.",
    )


def heroes_factor(village: dict[str, Any]) -> dict[str, Any]:
    rule = "0 if every unlocked hero is known to be available, 1 if any hero's status is Unknown, 2 if a hero is upgrading or no hero is unlocked."
    heroes = village.get("heroes") or []
    upgrading = [h["name"] for h in heroes if h.get("upgrading") is True]
    unknown = [h["name"] for h in heroes if h.get("upgrading") is None]
    if not heroes:
        return _factor(
            "heroes",
            "Heroes available",
            rule,
            2,
            "0 heroes",
            "No hero is unlocked in this village.",
        )
    if upgrading:
        return _factor(
            "heroes",
            "Heroes available",
            rule,
            2,
            f"{len(heroes) - len(upgrading)} of {len(heroes)}",
            "Upgrading: " + ", ".join(upgrading) + ".",
        )
    if unknown:
        return _factor(
            "heroes",
            "Heroes available",
            rule,
            1,
            "Unknown",
            "Whether these are upgrading is Unknown (no village export): "
            + ", ".join(unknown)
            + ".",
            True,
        )
    return _factor(
        "heroes",
        "Heroes available",
        rule,
        0,
        f"{len(heroes)} of {len(heroes)}",
        "All unlocked heroes are available.",
    )


def validator_factor(errors: list[dict[str, Any]], warnings: list[str]) -> dict[str, Any]:
    rule = "0 if the army validator reports nothing, 1 if it has warnings (things it could not check), 2 if it has errors."
    points = 2 if errors else 1 if warnings else 0
    return _factor(
        "validator",
        "Army validator",
        rule,
        points,
        f"{len(errors)} errors, {len(warnings)} warnings",
        "; ".join(warnings[:2]) or "Nothing to report.",
    )


def objections_factor(objections: list[dict[str, Any]]) -> dict[str, Any]:
    rule = "0 if the Critic has no open high-severity objection, 2 if it has one or more."
    high = [o for o in objections if o["severity"] == "high"]
    medium = sum(1 for o in objections if o["severity"] == "medium")
    return _factor(
        "objections",
        "Open high-severity Critic objections",
        rule,
        2 if high else 0,
        str(len(high)),
        f"{medium} medium objection(s) are also open, not scored."
        if medium
        else "No other objections are open.",
    )


def compute_risk(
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

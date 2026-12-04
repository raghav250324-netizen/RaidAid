"""Deterministic scheduler: no LLM. Given what the player has, the war windows, the rules and a ranked
list of items, it fills each builder, the lab and each hero with upgrades, and checks the rules.

Honesty: costs and times come from game_data. Anything the API cannot tell us (builders, lab status,
resources, storages) comes from the village export; when missing it is reported as Unknown or as an assumption."""

import heapq
import itertools
from datetime import datetime, timedelta
from typing import Any

from app.game_data import next_level_info

# VillageState unit kind -> game_data kind
UNIT_KINDS = {"troop": "troop", "siege": "troop", "spell": "spell"}


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def build_candidates(village: dict[str, Any]) -> list[dict[str, Any]]:
    """Every item that has a next level in the game data.
    key = hero:<name> | lab:<name> | building:<id> | equipment:<name>. Buildings need the village export."""
    out = []

    def add(key: str, lane: str, kind: str, name: str, level: int) -> None:
        info = next_level_info(kind, name, level)
        if info is None or (info["required_townhall"] or 0) > village["town_hall"]:
            return
        cost = (
            None if info["cost"] is None else {"resource": info["resource"], "amount": info["cost"]}
        )
        unknown = [
            f
            for f, v in (("cost", cost), ("duration", info["hours"]))
            if v is None and lane != "equipment"
        ]
        out.append(
            {
                "key": key,
                "lane": lane,
                "name": name,
                "kind": kind,
                "level": level,
                "to_level": info["to_level"],
                "hours": info["hours"],
                "cost": cost,
                "unknown": unknown,
            }
        )

    for h in village["heroes"]:
        add(f"hero:{h['name']}", "hero", "hero", h["name"], h["level"])
    for u in village["units"]:
        if u["kind"] in UNIT_KINDS:
            add(f"lab:{u['name']}", "lab", UNIT_KINDS[u["kind"]], u["name"], u["level"])
    for e in village.get("equipment") or []:
        add(f"equipment:{e['name']}", "equipment", "equipment", e["name"], e["level"])
    for b in village.get("buildings") or []:  # export only
        add(f"building:{b['id']}", "builder", "building", b["name"], b["level"])
    return out


def match_priority(names: list[str], candidates: list[dict[str, Any]]) -> list[str]:
    """The player's priority names -> candidate keys, in the player's order (a building name matches every building with it)."""
    keys = []
    for name in names:
        for c in candidates:
            if c["name"] == name and c["key"] not in keys:
                keys.append(c["key"])
    return keys


def _lock_violation(
    start: datetime, end: datetime, wars: list[dict[str, Any]], hours: float
) -> dict[str, Any] | None:
    """A hero upgrade is not allowed if it would still be running within `hours` before a war start."""
    for w in wars:
        w_start = _dt(w["start"])
        if start < w_start and end > w_start - timedelta(hours=hours):
            return w
    return None


def build_schedule(
    village: dict[str, Any],
    wars: list[dict[str, Any]],
    rules: dict[str, Any],
    ranked_keys: list[str],
    candidates: list[dict[str, Any]],
    now: datetime,
) -> dict[str, Any]:
    horizon_end = now + timedelta(days=rules["horizon_days"])
    lock_h = rules["heroes_ready_hours_before_war"]
    by_key = {c["key"]: c for c in candidates}
    level = {c["key"]: c["level"] for c in candidates}
    busy_until: dict[str, datetime] = {}  # an item cannot be upgraded twice at once
    resources = dict(village.get("resources") or {})
    assumptions, unknowns = [], []

    # ---- lanes ----
    lanes = []

    def add_lane(id_: str, kind: str, name: str, free_at: Any, keys: list[str]) -> None:
        lanes.append(
            {
                "id": id_,
                "kind": kind,
                "name": name,
                "free_at": free_at,
                "keys": keys,
                "jobs": [],
                "idle_gaps": [],
            }
        )

    ranked = [k for k in ranked_keys if k in by_key and by_key[k]["lane"] != "equipment"]
    for key in [k for k in ranked if by_key[k]["lane"] == "hero"]:
        hero = next(h for h in village["heroes"] if f"hero:{h['name']}" == key)
        free_at = now
        if hero.get("upgrading") is None:
            assumptions.append(
                f"{hero['name']}: whether it is upgrading is Unknown; assumed free now."
            )
        elif hero["upgrading"]:
            ends = hero.get("upgrade_ends")
            free_at = _dt(ends) if ends else horizon_end
            if not ends:
                unknowns.append(
                    f"{hero['name']} is upgrading but the end time is Unknown; no new upgrade is planned for it."
                )
        add_lane(key, "hero", hero["name"], free_at, [key])
        if hero.get("upgrading") and hero.get("upgrade_ends"):
            lanes[-1]["jobs"].append(
                {
                    "key": key,
                    "item": hero["name"],
                    "from_level": hero["level"],
                    "to_level": hero["level"] + 1,
                    "start": _iso(now),
                    "end": hero["upgrade_ends"],
                    "hours": None,
                    "cost": None,
                    "existing": True,
                }
            )
            level[key] = hero["level"] + 1
            busy_until[key] = free_at
    lab_keys = [k for k in ranked if by_key[k]["lane"] == "lab"]
    if lab_keys:
        lab = village.get("lab")
        if lab is None:
            assumptions.append(
                "Laboratory: its status is Unknown (needs the village export); assumed free now."
            )
        add_lane(
            "lab",
            "lab",
            "Laboratory",
            _dt(lab["busy_until"]) if lab and lab.get("busy_until") else now,
            lab_keys,
        )
    building_keys = [k for k in ranked if by_key[k]["lane"] == "builder"]
    builders = village.get("builders")
    if builders is None:
        unknowns.append(
            "Builder count and status are Unknown (needs the village export), so there are no builder lanes."
        )
    else:
        for i, b in enumerate(builders, 1):
            add_lane(
                f"builder-{i}",
                "builder",
                f"Builder {i}",
                _dt(b["busy_until"]) if b.get("busy_until") else now,
                building_keys,
            )
    if not resources:
        unknowns.append(
            "Resources are Unknown (needs the village export), so affordability is not checked and spending is not tracked."
        )
    if village.get("storages") is None:
        unknowns.append(
            "Storages are Unknown (needs the village export), so near-full storage was not checked."
        )
    if not village.get("lab_level"):
        unknowns.append("Laboratory level is Unknown, so lab level requirements are not checked.")

    # ---- simulate: always advance the lane that frees up first ----
    heap = [(ln["free_at"], i) for i, ln in enumerate(lanes)]
    heapq.heapify(heap)
    skipped: dict[str, str] = {}
    while heap:
        t, i = heapq.heappop(heap)
        ln = lanes[i]
        if t >= horizon_end:
            continue
        pick, reasons, wake_candidates = None, {}, []
        for key in ln["keys"]:
            c = by_key[key]
            info = next_level_info(c["kind"], c["name"], level[key])
            if info is None:
                reasons[key] = "max level or no game data"
                continue
            if key in busy_until and busy_until[key] > t:
                reasons[key] = "already being upgraded"
                wake_candidates.append(busy_until[key])
                continue
            if (info["required_townhall"] or 0) > village["town_hall"]:
                reasons[key] = "needs a higher Town Hall"
                continue
            lab_level = village.get("lab_level")
            if lab_level and info["required_lab_level"] and info["required_lab_level"] > lab_level:
                reasons[key] = "needs a higher Laboratory level"
                continue
            if info["hours"] is None or info["cost"] is None:
                reasons[key] = "duration or cost Unknown"
                continue
            end = t + timedelta(hours=info["hours"])
            if ln["kind"] == "hero":
                war = _lock_violation(t, end, wars, lock_h)
                if war:
                    reasons[key] = f"would still be running {lock_h} h before the war starts"
                    wake_candidates.append(_dt(war["start"]))
                    continue
            if (
                resources
                and info["resource"] in resources
                and resources[info["resource"]] < info["cost"]
            ):
                reasons[key] = f"not enough {info['resource']}"
                continue
            pick = (key, info, end)
            break
        if pick:
            key, info, end = pick
            if resources and info["resource"] in resources:
                resources[info["resource"]] -= info["cost"]
            ln["jobs"].append(
                {
                    "key": key,
                    "item": by_key[key]["name"],
                    "from_level": level[key],
                    "to_level": info["to_level"],
                    "start": _iso(t),
                    "end": _iso(end),
                    "hours": round(info["hours"], 2),
                    "cost": {"resource": info["resource"], "amount": info["cost"]},
                    "existing": False,
                }
            )
            level[key] = info["to_level"]
            busy_until[key] = end
            heapq.heappush(heap, (end, i))
        else:
            wake = min([w for w in wake_candidates if w > t], default=horizon_end)
            why = (
                "; ".join(f"{by_key[k]['name']}: {r}" for k, r in reasons.items())
                or "nothing left in the priority list"
            )
            ln["idle_gaps"].append(
                {"start": _iso(t), "end": _iso(min(wake, horizon_end)), "reason": why}
            )
            if wake < horizon_end:
                heapq.heappush(heap, (wake, i))
            for k, r in reasons.items():
                skipped.setdefault(k, r)

    for ln in lanes:
        ln["idle_hours"] = round(
            sum((_dt(g["end"]) - _dt(g["start"])).total_seconds() for g in ln["idle_gaps"]) / 3600,
            2,
        )
        del ln["free_at"], ln["keys"]

    result = {
        "now": _iso(now),
        "horizon_end": _iso(horizon_end),
        "war_windows": wars,
        "assumptions": assumptions,
        "unknowns": unknowns,
        "lanes": lanes,
        "skipped": [{"item": by_key[k]["name"], "reason": r} for k, r in skipped.items()],
        "storage_flags": storage_flags(village, rules),
    }
    result["rule_checks"] = check_rules(
        result, rules, resources_known=bool(village.get("resources"))
    )
    return result


def storage_flags(village: dict[str, Any], rules: dict[str, Any]) -> list[dict[str, Any]]:
    """Storages near full. Empty when the export has no storages (build_schedule reports that as Unknown)."""
    limit = rules["storage_near_full_pct"]
    return [
        {
            "storage": s["kind"],
            "percent": round(100 * s["current"] / s["capacity"]),
            "limit_percent": limit,
        }
        for s in village.get("storages") or []
        if s["capacity"] and 100 * s["current"] / s["capacity"] >= limit
    ]


def check_rules(
    schedule: dict[str, Any], rules: dict[str, Any], resources_known: bool
) -> list[dict[str, Any]]:
    """Independent re-check of the finished schedule (it does not trust the scheduler's own decisions)."""
    wars, lock_h = schedule["war_windows"], rules["heroes_ready_hours_before_war"]
    lock_bad = [
        f"{j['item']} {j['start']}"
        for ln in schedule["lanes"]
        if ln["kind"] == "hero"
        for j in ln["jobs"]
        if not j["existing"] and _lock_violation(_dt(j["start"]), _dt(j["end"]), wars, lock_h)
    ]
    overlap_bad = []
    for ln in schedule["lanes"]:
        jobs = sorted(ln["jobs"], key=lambda j: j["start"])
        overlap_bad += [
            f"{ln['name']}: {a['item']} / {b['item']}"
            for a, b in itertools.pairwise(jobs)
            if _dt(a["end"]) > _dt(b["start"])
        ]
    return [
        {
            "rule": "hero_lock",
            "ok": not lock_bad,
            "detail": f"No hero upgrade running within {lock_h} h before a war start."
            if not lock_bad
            else "Violations: " + ", ".join(lock_bad),
        },
        {
            "rule": "no_overlap",
            "ok": not overlap_bad,
            "detail": "Each lane does one upgrade at a time."
            if not overlap_bad
            else "Overlaps: " + ", ".join(overlap_bad),
        },
        {
            "rule": "war_schedule_known",
            "ok": True if wars else None,
            "detail": f"{len(wars)} war window(s) applied."
            if wars
            else "No war in the schedule: the hero lock could not be applied.",
        },
        {
            "rule": "affordable",
            "ok": True if resources_known else None,
            "detail": "Every job was affordable when it started (no income modeled)."
            if resources_known
            else "Resources Unknown: affordability was not checked.",
        },
    ]


def validate_ranking(
    ranking: list[dict[str, Any]], candidates: list[dict[str, Any]], pinned: list[str] | None = None
) -> list[dict[str, Any]]:
    """Code check of the Optimizer's output. Returns errors [{field, text}]."""
    by_key = {c["key"]: c for c in candidates}
    errors, seen = [], set()
    for r in ranking:
        c = by_key.get(r["key"])
        if c is None:
            errors.append({"field": "ranking", "text": f'"{r["key"]}" is not a candidate.'})
            continue
        if r["key"] in seen:
            errors.append({"field": "ranking", "text": f'"{r["key"]}" appears more than once.'})
        seen.add(r["key"])
        if not r["reason"].strip() or "\n" in r["reason"].strip():
            errors.append({"field": r["key"], "text": "The reason must be one non-empty line."})
        if c["unknown"] and "unknown" not in r["reason"].lower():
            errors.append(
                {
                    "field": r["key"],
                    "text": f'The {" and ".join(c["unknown"])} of {c["name"]} is Unknown in the game data; the reason must say "Unknown".',
                }
            )
    if not ranking:
        errors.append({"field": "ranking", "text": "The ranking is empty."})
    pins = [k for k in pinned or [] if k in by_key]
    if pins and [r["key"] for r in ranking][: len(pins)] != pins:
        errors.append(
            {
                "field": "ranking",
                "text": "The player pinned these items: they must come first, in this order: "
                + ", ".join(pins)
                + ".",
            }
        )
    return errors

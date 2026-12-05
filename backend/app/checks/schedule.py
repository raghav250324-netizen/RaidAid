"""Deterministic scheduler: no LLM. Given what the player has, the war windows, the rules and a ranked
list of items, it fills each builder, the lab and each hero with upgrades, and checks the rules.

Honesty: costs and times come from game_data. Anything the API cannot tell us (builders, lab status,
resources, storages) comes from the village export; when missing it is reported as Unknown or as an assumption."""

import heapq
import itertools
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.game_data import STORAGE_RESOURCE, next_level_info

# VillageState unit kind -> game_data kind
UNIT_KINDS = {"troop": "troop", "siege": "troop", "spell": "spell"}
PERCENT = 100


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


SECONDS_PER_HOUR = 3600
HOURS_DECIMALS = 2  # hours are shown with two decimals
# A job the scheduler can start: (candidate key, next-level info from game_data, end time).
Job = tuple[str, dict[str, Any], datetime]


def _lane(id_: str, kind: str, name: str, free_at: datetime, keys: list[str]) -> dict[str, Any]:
    """A builder, the lab or a hero: free from `free_at`, allowed to work on `keys` (best first)."""
    return {
        "id": id_,
        "kind": kind,
        "name": name,
        "free_at": free_at,
        "keys": keys,
        "jobs": [],
        "idle_gaps": [],
    }


@dataclass
class _Scheduler:
    """One scheduling pass. build_schedule adds the lanes, runs the simulation and reports the result."""

    village: dict[str, Any]
    wars: list[dict[str, Any]]
    rules: dict[str, Any]
    candidates: list[dict[str, Any]]
    now: datetime
    horizon_end: datetime = field(init=False)
    lock_h: float = field(init=False)
    by_key: dict[str, dict[str, Any]] = field(init=False)
    level: dict[str, int] = field(init=False)
    busy_until: dict[str, datetime] = field(
        init=False, default_factory=dict
    )  # an item cannot be upgraded twice at once
    resources: dict[str, float] = field(init=False)
    assumptions: list[str] = field(init=False, default_factory=list)
    unknowns: list[str] = field(init=False, default_factory=list)
    lanes: list[dict[str, Any]] = field(init=False, default_factory=list)
    skipped: dict[str, str] = field(init=False, default_factory=dict)

    def __post_init__(self) -> None:
        self.horizon_end = self.now + timedelta(days=self.rules["horizon_days"])
        self.lock_h = self.rules["heroes_ready_hours_before_war"]
        self.by_key = {c["key"]: c for c in self.candidates}
        self.level = {c["key"]: c["level"] for c in self.candidates}
        self.resources = dict(self.village.get("resources") or {})

    # ---- lanes ----

    def _hero_free_at(self, hero: dict[str, Any]) -> datetime:
        if hero.get("upgrading") is None:
            self.assumptions.append(
                f"{hero['name']}: whether it is upgrading is Unknown; assumed free now."
            )
            return self.now
        if not hero["upgrading"]:
            return self.now
        ends = hero.get("upgrade_ends")
        if not ends:
            self.unknowns.append(
                f"{hero['name']} is upgrading but the end time is Unknown; no new upgrade is planned for it."
            )
            return self.horizon_end
        return _dt(ends)

    def _add_running_hero_job(self, key: str, hero: dict[str, Any], free_at: datetime) -> None:
        """The upgrade already in progress (from the export) is shown on the hero's lane."""
        self.lanes[-1]["jobs"].append(
            {
                "key": key,
                "item": hero["name"],
                "from_level": hero["level"],
                "to_level": hero["level"] + 1,
                "start": _iso(self.now),
                "end": hero["upgrade_ends"],
                "hours": None,
                "cost": None,
                "existing": True,
            }
        )
        self.level[key] = hero["level"] + 1
        self.busy_until[key] = free_at

    def add_hero_lanes(self, ranked: list[str]) -> None:
        for key in [k for k in ranked if self.by_key[k]["lane"] == "hero"]:
            hero = next(h for h in self.village["heroes"] if f"hero:{h['name']}" == key)
            free_at = self._hero_free_at(hero)
            self.lanes.append(_lane(key, "hero", hero["name"], free_at, [key]))
            if hero.get("upgrading") and hero.get("upgrade_ends"):
                self._add_running_hero_job(key, hero, free_at)

    def add_lab_lane(self, ranked: list[str]) -> None:
        lab_keys = [k for k in ranked if self.by_key[k]["lane"] == "lab"]
        if not lab_keys:
            return
        lab = self.village.get("lab")
        if lab is None:
            self.assumptions.append(
                "Laboratory: its status is Unknown (needs the village export); assumed free now."
            )
        free_at = _dt(lab["busy_until"]) if lab and lab.get("busy_until") else self.now
        self.lanes.append(_lane("lab", "lab", "Laboratory", free_at, lab_keys))

    def add_builder_lanes(self, ranked: list[str]) -> None:
        building_keys = [k for k in ranked if self.by_key[k]["lane"] == "builder"]
        builders = self.village.get("builders")
        if builders is None:
            self.unknowns.append(
                "Builder count and status are Unknown (needs the village export), so there are no builder lanes."
            )
            return
        for i, b in enumerate(builders, 1):
            free_at = _dt(b["busy_until"]) if b.get("busy_until") else self.now
            self.lanes.append(
                _lane(f"builder-{i}", "builder", f"Builder {i}", free_at, building_keys)
            )

    def note_missing_data(self) -> None:
        if not self.resources:
            self.unknowns.append(
                "Resources are Unknown (needs the village export), so affordability is not checked and spending is not tracked."
            )
        storages = self.village.get("storages")
        if storages is None:
            self.unknowns.append(
                "Storages are Unknown (needs the village export), so near-full storage was not checked."
            )
        elif any(s.get("capacity") is None for s in storages):
            self.unknowns.append(
                "Storage capacity is Unknown (the bundled game data has no storage capacities), "
                "so near-full storage was not checked."
            )
        if not self.village.get("lab_level"):
            self.unknowns.append(
                "Laboratory level is Unknown, so lab level requirements are not checked."
            )

    # ---- choosing the next job of a lane ----

    def _out_of_reach(self, key: str, info: dict[str, Any], t: datetime) -> str | None:
        """Why the item cannot be upgraded at time t whatever the rules say, or None."""
        if key in self.busy_until and self.busy_until[key] > t:
            return "already being upgraded"
        if (info["required_townhall"] or 0) > self.village["town_hall"]:
            return "needs a higher Town Hall"
        lab_level = self.village.get("lab_level")
        if lab_level and info["required_lab_level"] and info["required_lab_level"] > lab_level:
            return "needs a higher Laboratory level"
        if info["hours"] is None or info["cost"] is None:
            return "duration or cost Unknown"
        return None

    def _breaks_a_rule(
        self, lane_kind: str, info: dict[str, Any], t: datetime
    ) -> tuple[str | None, datetime | None]:
        """(why the job would break the hero lock or overspend, when to look again) or (None, None)."""
        end = t + timedelta(hours=info["hours"])
        if lane_kind == "hero":
            war = _lock_violation(t, end, self.wars, self.lock_h)
            if war:
                return f"would still be running {self.lock_h} h before the war starts", _dt(
                    war["start"]
                )
        resource = info["resource"]
        if (
            self.resources
            and resource in self.resources
            and self.resources[resource] < info["cost"]
        ):
            return f"not enough {resource}", None
        return None, None

    def _pick(
        self, lane: dict[str, Any], t: datetime
    ) -> tuple[Job | None, dict[str, str], list[datetime]]:
        """The lane's best startable job at time t, the reason each better item was passed over, and wake-up times."""
        reasons: dict[str, str] = {}
        wake: list[datetime] = []
        for key in lane["keys"]:
            c = self.by_key[key]
            info = next_level_info(c["kind"], c["name"], self.level[key])
            if info is None:
                reasons[key] = "max level or no game data"
                continue
            reason = self._out_of_reach(key, info, t)
            if reason == "already being upgraded":
                wake.append(self.busy_until[key])
            if reason is None:
                reason, wake_at = self._breaks_a_rule(lane["kind"], info, t)
                if wake_at is not None:
                    wake.append(wake_at)
            if reason is not None:
                reasons[key] = reason
                continue
            return (key, info, t + timedelta(hours=info["hours"])), reasons, wake
        return None, reasons, wake

    def _start(self, lane: dict[str, Any], t: datetime, job: Job) -> None:
        key, info, end = job
        if self.resources and info["resource"] in self.resources:
            self.resources[info["resource"]] -= info["cost"]
        lane["jobs"].append(
            {
                "key": key,
                "item": self.by_key[key]["name"],
                "from_level": self.level[key],
                "to_level": info["to_level"],
                "start": _iso(t),
                "end": _iso(end),
                "hours": round(info["hours"], HOURS_DECIMALS),
                "cost": {"resource": info["resource"], "amount": info["cost"]},
                "existing": False,
            }
        )
        self.level[key] = info["to_level"]
        self.busy_until[key] = end

    def _idle(
        self, lane: dict[str, Any], t: datetime, reasons: dict[str, str], wake: list[datetime]
    ) -> datetime | None:
        """Nothing can start: record the idle gap and why. Returns when to look again, or None (horizon reached)."""
        wake_at = min([w for w in wake if w > t], default=self.horizon_end)
        why = (
            "; ".join(f"{self.by_key[k]['name']}: {r}" for k, r in reasons.items())
            or "nothing left in the priority list"
        )
        lane["idle_gaps"].append(
            {"start": _iso(t), "end": _iso(min(wake_at, self.horizon_end)), "reason": why}
        )
        for k, r in reasons.items():
            self.skipped.setdefault(k, r)
        return wake_at if wake_at < self.horizon_end else None

    def run(self) -> None:
        """Simulate: always advance the lane that frees up first."""
        heap = [(ln["free_at"], i) for i, ln in enumerate(self.lanes)]
        heapq.heapify(heap)
        while heap:
            t, i = heapq.heappop(heap)
            if t >= self.horizon_end:
                continue
            lane = self.lanes[i]
            job, reasons, wake = self._pick(lane, t)
            if job is not None:
                self._start(lane, t, job)
                heapq.heappush(heap, (job[2], i))
                continue
            wake_at = self._idle(lane, t, reasons, wake)
            if wake_at is not None:
                heapq.heappush(heap, (wake_at, i))

    def report(self) -> dict[str, Any]:
        for ln in self.lanes:
            idle_seconds = sum(
                (_dt(g["end"]) - _dt(g["start"])).total_seconds() for g in ln["idle_gaps"]
            )
            ln["idle_hours"] = round(idle_seconds / SECONDS_PER_HOUR, HOURS_DECIMALS)
            del ln["free_at"], ln["keys"]
        result = {
            "now": _iso(self.now),
            "horizon_end": _iso(self.horizon_end),
            "war_windows": self.wars,
            "assumptions": self.assumptions,
            "unknowns": self.unknowns,
            "lanes": self.lanes,
            "skipped": [
                {"item": self.by_key[k]["name"], "reason": r} for k, r in self.skipped.items()
            ],
            "storage_flags": storage_flags(self.village, self.rules),
        }
        result["rule_checks"] = check_rules(
            result, self.rules, resources_known=bool(self.village.get("resources"))
        )
        return result


def build_schedule(  # noqa: PLR0913 - six distinct inputs of one pure computation; tests pass them by position
    village: dict[str, Any],
    wars: list[dict[str, Any]],
    rules: dict[str, Any],
    ranked_keys: list[str],
    candidates: list[dict[str, Any]],
    now: datetime,
) -> dict[str, Any]:
    """Fill every builder, the lab and each hero with upgrades in `ranked_keys` order, within the rules."""
    s = _Scheduler(village, wars, rules, candidates, now)
    ranked = [k for k in ranked_keys if k in s.by_key and s.by_key[k]["lane"] != "equipment"]
    s.add_hero_lanes(ranked)
    s.add_lab_lane(ranked)
    s.add_builder_lanes(ranked)
    s.note_missing_data()
    s.run()
    return s.report()


def known_storages(village: dict[str, Any]) -> list[dict[str, Any]]:
    """The storages whose fill level can be measured: capacity known (game data) and amount known (the export,
    or the amount the player typed). Each as {kind, resource, current, capacity, percent}."""
    resources = village.get("resources") or {}
    out = []
    for s in village.get("storages") or []:
        resource = s.get("resource") or STORAGE_RESOURCE.get(s["kind"])
        current = s.get("current")
        if current is None:
            current = resources.get(resource)
        if s.get("capacity") and current is not None:
            percent = PERCENT * current / s["capacity"]
            out.append({**s, "resource": resource, "current": current, "percent": percent})
    return out


def storage_flags(village: dict[str, Any], rules: dict[str, Any]) -> list[dict[str, Any]]:
    """Storages near full. Empty when no storage can be measured (build_schedule says why under unknowns)."""
    limit = rules["storage_near_full_pct"]
    return [
        {"storage": s["kind"], "percent": round(s["percent"]), "limit_percent": limit}
        for s in known_storages(village)
        if s["percent"] >= limit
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

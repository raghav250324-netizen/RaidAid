"""Pure code, no LLM: the things a player should notice first, and the plain-English progression briefing.
Every number comes from the village state, the schedule or the war windows; anything unknown is said to be Unknown."""

from datetime import datetime, timedelta
from typing import Any

SOON_HOURS = 3  # "finishing soon"
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
PERCENT = 100
STORAGE_RESOURCE = {
    "Gold Storage": "Gold",
    "Elixir Storage": "Elixir",
    "Dark Elixir Storage": "Dark Elixir",
}


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _left(delta: timedelta) -> str:
    minutes = max(0, int(delta.total_seconds() // SECONDS_PER_MINUTE))
    if minutes < MINUTES_PER_HOUR:
        return f"{minutes} min"
    return f"{minutes // MINUTES_PER_HOUR} h {minutes % MINUTES_PER_HOUR} min"


def _item(kind: str, severity: str, text: str) -> dict[str, Any]:
    return {"kind": kind, "severity": severity, "text": text}


def _soon(busy_until: str, now: datetime) -> bool:
    return _dt(busy_until) - now <= timedelta(hours=SOON_HOURS)


def _builder_callouts(village: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    builders = village.get("builders")
    if builders is None:
        return [
            _item("builders", "unknown", "Builder status is Unknown (it needs the village export).")
        ]
    out = []
    for i, b in enumerate(builders, 1):
        if b.get("busy_until") and _soon(b["busy_until"], now):
            left = _left(_dt(b["busy_until"]) - now)
            out.append(_item("builders_soon", "info", f"Builder {i} finishes in {left}."))
        elif not b.get("busy_until"):
            out.append(_item("builder_idle", "warning", f"Builder {i} is idle."))
    return out


def _lab_callouts(village: dict[str, Any], now: datetime) -> list[dict[str, Any]]:
    lab = village.get("lab")
    if lab is None:
        return [
            _item("lab", "unknown", "Laboratory status is Unknown (it needs the village export).")
        ]
    if not lab.get("busy_until"):
        return [_item("lab_idle", "warning", "The Laboratory is idle.")]
    if _soon(lab["busy_until"], now):
        left = _left(_dt(lab["busy_until"]) - now)
        return [_item("lab_soon", "info", f"The Laboratory finishes in {left}.")]
    return []


def _hero_war_callouts(
    village: dict[str, Any], schedule: dict[str, Any], lock: float, now: datetime
) -> list[dict[str, Any]]:
    """A hero whose running upgrade ends inside the lock window before a coming war."""
    out = []
    for w in schedule.get("war_windows", []):
        start = _dt(w["start"])
        if start <= now:
            continue
        for h in village.get("heroes", []):
            ends = h.get("upgrade_ends")
            if h.get("upgrading") and ends and _dt(ends) > start - timedelta(hours=lock):
                out.append(
                    _item(
                        "hero_war",
                        "warning",
                        f"{h['name']} is still upgrading {lock} h before the war starts ({start:%Y-%m-%d %H:%M} UTC).",
                    )
                )
    return out


def _storage_callout(storage: dict[str, Any], schedule: dict[str, Any]) -> dict[str, Any]:
    """A near-full storage: when the plan first spends that resource, or a warning that it will overflow."""
    resource = STORAGE_RESOURCE.get(storage["kind"])
    spend = [
        j
        for ln in schedule.get("lanes", [])
        for j in ln["jobs"]
        if not j["existing"] and j.get("cost") and j["cost"]["resource"] == resource
    ]
    pct = round(PERCENT * storage["current"] / storage["capacity"])
    if not spend:
        return _item(
            "storage",
            "warning",
            f"{storage['kind']} is {pct}% full and no planned upgrade spends {resource}: it will overflow.",
        )
    first = min(spend, key=lambda j: j["start"])
    total = sum(j["cost"]["amount"] for j in spend)
    return _item(
        "storage",
        "warning",
        f"{storage['kind']} is {pct}% full. The plan spends {total:,} {resource} on {len(spend)} upgrade(s), the first ({first['item']}) at {_dt(first['start']):%Y-%m-%d %H:%M} UTC.",
    )


def _storage_callouts(
    village: dict[str, Any], schedule: dict[str, Any], near_full_pct: float
) -> list[dict[str, Any]]:
    return [
        _storage_callout(s, schedule)
        for s in village.get("storages") or []
        if s.get("capacity") and PERCENT * s["current"] / s["capacity"] >= near_full_pct
    ]


def _idle_lane_callouts(schedule: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        _item("idle", "info", f"{ln['name']} sits idle for {ln['idle_hours']:g} h in the plan.")
        for ln in schedule.get("lanes", [])
        if ln["idle_hours"] > 0 and ln["kind"] != "hero"
    ]


def economy_callouts(
    village: dict[str, Any], schedule: dict[str, Any], rules: dict[str, Any], now: datetime
) -> list[dict[str, Any]]:
    """The things to notice first, in this order: builders, lab, heroes before war, full storages, idle lanes."""
    return (
        _builder_callouts(village, now)
        + _lab_callouts(village, now)
        + _hero_war_callouts(village, schedule, rules["heroes_ready_hours_before_war"], now)
        + _storage_callouts(village, schedule, rules["storage_near_full_pct"])
        + _idle_lane_callouts(schedule)
    )


def progression_briefing(
    village: dict[str, Any],
    schedule: dict[str, Any],
    callouts: list[dict[str, Any]],
    war_source: str | None,
) -> list[str]:
    """A short plain-English summary written by code from the schedule (no model call)."""
    lines = []
    wars = schedule.get("war_windows", [])
    if wars:
        w = wars[0]
        lines.append(
            f"War: {war_source or 'current war'}, {w['state']}: starts {_dt(w['start']):%Y-%m-%d %H:%M} UTC, ends {_dt(w['end']):%Y-%m-%d %H:%M} UTC."
        )
    else:
        lines.append("War: no war schedule is known, so the hero lock could not be applied.")
    starting = sorted(
        (j for ln in schedule.get("lanes", []) for j in ln["jobs"] if not j["existing"]),
        key=lambda j: j["start"],
    )[:3]
    if starting:
        lines.append(
            "First upgrades: "
            + "; ".join(
                f"{j['item']} to level {j['to_level']} ({j['hours']:g} h, {j['cost']['amount']:,} {j['cost']['resource']})"
                for j in starting
            )
            + "."
        )
    else:
        lines.append("No upgrade could be scheduled yet; see the skipped items for why.")
    lines += [c["text"] for c in callouts if c["severity"] in ("warning", "info")][:3]
    unknown = schedule.get("unknowns", [])
    if unknown:
        lines.append(
            f"Unknown: {unknown[0]}"
            + (f" (and {len(unknown) - 1} more)." if len(unknown) > 1 else "")
        )
    return lines

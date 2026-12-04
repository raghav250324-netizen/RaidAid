"""Pure code, no LLM: the things a player should notice first, and the plain-English progression briefing.
Every number comes from the village state, the schedule or the war windows; anything unknown is said to be Unknown."""

from datetime import datetime, timedelta
from typing import Any

SOON_HOURS = 3  # "finishing soon"
STORAGE_RESOURCE = {
    "Gold Storage": "Gold",
    "Elixir Storage": "Elixir",
    "Dark Elixir Storage": "Dark Elixir",
}


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _left(delta: timedelta) -> str:
    minutes = max(0, int(delta.total_seconds() // 60))
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"


def _item(kind: str, severity: str, text: str) -> dict[str, Any]:
    return {"kind": kind, "severity": severity, "text": text}


def economy_callouts(
    village: dict[str, Any], schedule: dict[str, Any], rules: dict[str, Any], now: datetime
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    builders = village.get("builders")
    if builders is None:
        out.append(
            _item("builders", "unknown", "Builder status is Unknown (it needs the village export).")
        )
    else:
        for i, b in enumerate(builders, 1):
            if b.get("busy_until") and _dt(b["busy_until"]) - now <= timedelta(hours=SOON_HOURS):
                out.append(
                    _item(
                        "builders_soon",
                        "info",
                        f"Builder {i} finishes in {_left(_dt(b['busy_until']) - now)}.",
                    )
                )
            elif not b.get("busy_until"):
                out.append(_item("builder_idle", "warning", f"Builder {i} is idle."))

    lab = village.get("lab")
    if lab is None:
        out.append(
            _item("lab", "unknown", "Laboratory status is Unknown (it needs the village export).")
        )
    elif not lab.get("busy_until"):
        out.append(_item("lab_idle", "warning", "The Laboratory is idle."))
    elif _dt(lab["busy_until"]) - now <= timedelta(hours=SOON_HOURS):
        out.append(
            _item(
                "lab_soon",
                "info",
                f"The Laboratory finishes in {_left(_dt(lab['busy_until']) - now)}.",
            )
        )

    lock = rules["heroes_ready_hours_before_war"]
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

    for s in village.get("storages") or []:
        if (
            s.get("capacity")
            and 100 * s["current"] / s["capacity"] >= rules["storage_near_full_pct"]
        ):
            resource = STORAGE_RESOURCE.get(s["kind"])
            spend = [
                j
                for ln in schedule.get("lanes", [])
                for j in ln["jobs"]
                if not j["existing"] and j.get("cost") and j["cost"]["resource"] == resource
            ]
            pct = round(100 * s["current"] / s["capacity"])
            if spend:
                first = min(spend, key=lambda j: j["start"])
                out.append(
                    _item(
                        "storage",
                        "warning",
                        f"{s['kind']} is {pct}% full. The plan spends {sum(j['cost']['amount'] for j in spend):,} {resource} on {len(spend)} upgrade(s), the first ({first['item']}) at {_dt(first['start']):%Y-%m-%d %H:%M} UTC.",
                    )
                )
            else:
                out.append(
                    _item(
                        "storage",
                        "warning",
                        f"{s['kind']} is {pct}% full and no planned upgrade spends {resource}: it will overflow.",
                    )
                )

    for ln in schedule.get("lanes", []):
        if ln["idle_hours"] > 0 and ln["kind"] != "hero":
            out.append(
                _item(
                    "idle",
                    "info",
                    f"{ln['name']} sits idle for {ln['idle_hours']:g} h in the plan.",
                )
            )
    return out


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

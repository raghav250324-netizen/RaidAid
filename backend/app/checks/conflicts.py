"""Pure code, no LLM: does the village (upgrade) plan collide with the battle plan for the same player?
For example, a hero or unit that the Village Optimizer schedules to upgrade during the war while the Battle Strategist's plan uses it.
The results are shown as conflict cards so the player can decide which plan gives way."""

from datetime import datetime
from typing import Any


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def find_conflicts(
    battle_plan: dict[str, Any], schedule: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """A hero or unit the battle plan uses must not be busy upgrading during the war the attack happens in.
    Returns (conflicts, notes). With no known war the attack time is Unknown, so nothing can be compared."""
    wars = schedule["war_windows"]
    if not wars:
        return [], [
            "No war time is known, so the battle plan and the upgrade schedule could not be compared."
        ]

    used = {h["hero"]: "hero_timing" for h in battle_plan["hero_timing"]}
    used.update({u["unit"]: "army" for u in battle_plan["army"]})
    used.update({u["unit"]: "spells" for u in battle_plan["spells"]})
    if battle_plan["siege_machine"]:
        used[battle_plan["siege_machine"]] = "siege_machine"

    conflicts: list[dict[str, Any]] = []
    for lane in schedule["lanes"]:
        for job in lane["jobs"]:
            field = used.get(job["item"])
            if field is None:
                continue
            for war in wars:
                # busy at any moment between war start and war end -> unavailable for the attack
                if _dt(job["start"]) < _dt(war["end"]) and _dt(job["end"]) > _dt(war["start"]):
                    conflicts.append(
                        {
                            "id": f"c{len(conflicts) + 1}",
                            "type": "hero_upgrading_during_war"
                            if lane["kind"] == "hero"
                            else "unit_upgrading_during_war",
                            "item": job["item"],
                            "battle_plan_field": field,
                            "lane": lane["name"],
                            "upgrade_start": job["start"],
                            "upgrade_end": job["end"],
                            "war_start": war["start"],
                            "war_end": war["end"],
                            "detail": f"{job['item']} is used in the battle plan ({field}) but is upgrading from {job['start']} to {job['end']}, which overlaps the war.",
                        }
                    )
    return conflicts, []

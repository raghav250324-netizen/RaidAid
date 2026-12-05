"""Village Optimizer (Upgrade & Economy Agent): ranks the player's upgrade candidates by their priority and the war calendar.
It only ranks and explains; code (app/checks/schedule.py) assigns builders, lab and heroes, applies the costs and times
from game_data, and checks the player's rules. The Critic reviews the result before it is shown."""

import json
from typing import Any

from app import llm
from app.agents.strategist import load_prompt
from app.config import settings
from app.council.state import VillageRanking, VillageRunState


def run_optimizer(state: VillageRunState) -> tuple[dict[str, Any], bool]:
    """Returns ({"ranking": [...], "answers": [...]}, replayed). Revises when a previous ranking is in the state."""
    data = {
        "candidates": state["candidates"],
        "priority": state["rules"]["priority"],
        "rules": {k: v for k, v in state["rules"].items() if k != "priority"},
        "war_windows": state["war_windows"],
        "village": {
            "town_hall": state["village"]["town_hall"],
            "heroes": state["village"]["heroes"],
        },
        "lessons": state["lessons"],
    }
    if state.get("constraints"):
        data["constraints"] = state[
            "constraints"
        ]  # the player pinned and vetoed items on the timeline
    if state.get("ranking"):
        data.update(
            previous_ranking=state["ranking"],
            validator_errors=state["validator_errors"],
            objections=state["objections"],
            schedule_summary=_summary(state["schedule"]),
        )
    prompt = load_prompt("village_optimizer") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    result, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=VillageRanking)
    return result.model_dump(), replayed


def _summary(schedule: dict[str, Any]) -> dict[str, Any]:
    return {
        "lanes": [
            {
                "name": ln["name"],
                "jobs": [(j["item"], j["start"], j["end"]) for j in ln["jobs"]],
                "idle_hours": ln["idle_hours"],
            }
            for ln in schedule["lanes"]
        ],
        "rule_checks": schedule["rule_checks"],
    }

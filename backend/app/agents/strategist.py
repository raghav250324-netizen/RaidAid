"""Battle Strategist (Battle Tactician): drafts the attack plan (army, spells, entry side, funnel, steps) for a scouted base,
and revises it when the code checks or the Critic object, answering each objection by id.
It may only use units the player owns; code (app/checks/army.py) validates the plan, so nothing here is trusted blindly."""

import json
from pathlib import Path
from typing import Any

from app import llm
from app.config import PROMPTS_DIR, STRATEGIES_FILE, settings
from app.council.state import Plan, RunState
from app.security import safe_join

PLAYER_NAME_MAX_LENGTH = 32  # in-game names are much shorter; anything longer is cut


def load_prompt(name: str) -> str:
    return safe_join(PROMPTS_DIR, f"{name}.md").read_text(encoding="utf-8")


def load_strategies(path: Path = STRATEGIES_FILE) -> str:
    """knowledge/strategies.md, the attack strategies the Strategist may draw on; empty when the file is missing."""
    return path.read_text(encoding="utf-8") if path.exists() else ""


def scout_view(scout_map: dict[str, Any]) -> dict[str, Any]:
    """What the agents are allowed to see of the map (no raw image data)."""
    return {
        "items": [
            {"id": i["id"], "label": i["label"], "side": i["side"]} for i in scout_map["items"]
        ],
        "side_counts": {s: c["total"] for s, c in scout_map["side_counts"].items()},
        "weak_points": scout_map["weak_points"],
    }


def village_view(village: dict[str, Any]) -> dict[str, Any]:
    """The village as the agents see it. The player's in-game name is text the player chose, so it is fenced as player text."""
    return {
        **village,
        "name": llm.player_text(str(village.get("name") or ""), PLAYER_NAME_MAX_LENGTH),
    }


def run_strategist(state: RunState) -> tuple[dict[str, Any], bool]:
    """Returns (plan dict, replayed). Revises when a previous plan is in the state."""
    data: dict[str, Any] = {
        "scout": scout_view(state["scout_map"]),
        "village": village_view(state["village"]),
        "strategies": state["strategies"],
        "lessons": state["lessons"],
    }
    if state.get("plan"):
        data.update(
            previous_plan=state["plan"],
            validator_errors=state["validator_errors"],
            objections=state["objections"],
        )
    prompt = load_prompt("strategist") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    plan, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Plan)
    return plan.model_dump(), replayed

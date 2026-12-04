"""Battle Strategist: drafts and revises the attack Plan. Code (app/checks/army.py) validates it."""
import json
from pathlib import Path

from app import llm
from app.config import settings
from app.council.state import Plan, RunState

PROMPTS_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf8")


def scout_view(scout_map: dict) -> dict:
    """What the agents are allowed to see of the map (no raw image data)."""
    return {
        "items": [{"id": i["id"], "label": i["label"], "side": i["side"]} for i in scout_map["items"]],
        "side_counts": {s: c["total"] for s, c in scout_map["side_counts"].items()},
        "weak_points": scout_map["weak_points"],
    }


def run_strategist(state: RunState) -> tuple[dict, bool]:
    """Returns (plan dict, replayed). Revises when a previous plan is in the state."""
    data = {
        "scout": scout_view(state["scout_map"]),
        "village": state["village"],
        "strategies": state["strategies"],
        "lessons": state["lessons"],
    }
    if state.get("plan"):
        data.update(previous_plan=state["plan"], validator_errors=state["validator_errors"], objections=state["objections"])
    prompt = load_prompt("strategist") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    plan, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Plan)
    return plan.model_dump(), replayed

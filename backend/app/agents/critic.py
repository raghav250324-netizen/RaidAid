"""Critic / Verification: finds weaknesses in the plan, then writes the 5-line briefing."""
import json

from app import llm
from app.agents.strategist import load_prompt, scout_view
from app.config import settings
from app.council.state import Briefing, Critique, RunState


def run_critic(state: RunState) -> tuple[dict, bool]:
    """Returns ({"objections": [...], "verdict": str}, replayed). Code gives each objection a unique id."""
    data = {
        "scout": scout_view(state["scout_map"]),
        "village": state["village"],
        "plan": state["plan"],
        "validator_errors": state["validator_errors"],
        "warnings": state["warnings"],
    }
    if state.get("objections"):
        data["previous_objections"] = state["objections"]
    prompt = load_prompt("critic") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    critique, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Critique)

    round_ = state.get("round", 0)
    objections = [{**o.model_dump(), "id": f"r{round_}-{n}"} for n, o in enumerate(critique.objections, 1)]
    verdict = critique.verdict
    blocking = state["validator_errors"] or any(o["severity"] in ("high", "medium") for o in objections)
    if verdict == "approve" and blocking:
        verdict = "revise"  # code decides: a model cannot approve past a validator error or a serious objection
    return {"objections": objections, "verdict": verdict}, replayed


def run_briefing(state: RunState, unresolved: list[str]) -> tuple[list[str], bool]:
    data = {
        "scout": scout_view(state["scout_map"]),
        "plan": state["plan"],
        "unresolved": unresolved,
        "human_note": state.get("human", {}).get("note", ""),
    }
    prompt = load_prompt("briefing") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    briefing, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Briefing)
    return briefing.lines, replayed

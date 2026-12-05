"""Critic / Chief Reviewer: challenges every plan before it is shown. It returns objections with a severity and the plan
field they target, and a verdict (approve, revise or needs_human). Once a plan is accepted it also writes the 5-line briefing.
It only reads and judges; code decides what is possible (app/checks) and the Strategist or Optimizer does the revising."""

import json
import re
from collections.abc import Mapping
from typing import Any

from app import llm
from app.agents.strategist import load_prompt, scout_view, village_view
from app.config import settings
from app.council.state import Briefing, ConflictNotes, Critique, Lesson, RunState, VillageRunState


def run_critic(state: RunState) -> tuple[dict[str, Any], bool]:
    """Returns ({"objections": [...], "verdict": str}, replayed). Code gives each objection a unique id."""
    data = {
        "scout": scout_view(state["scout_map"]),
        "village": village_view(state["village"]),
        "plan": state["plan"],
        "validator_errors": state["validator_errors"],
        "warnings": state["warnings"],
    }
    return _review("critic", data, state)


def run_critic_village(state: VillageRunState) -> tuple[dict[str, Any], bool]:
    """Same objection format and rules as run_critic, applied to the village schedule."""
    data = {
        "priority": state["rules"]["priority"],
        "rules": {k: v for k, v in state["rules"].items() if k != "priority"},
        "ranking": state["ranking"],
        "schedule": state["schedule"],
        "validator_errors": state["validator_errors"],
        "warnings": state["warnings"],
    }
    return _review("critic_village", data, state)


def _review(
    prompt_name: str, data: dict[str, Any], state: Mapping[str, Any]
) -> tuple[dict[str, Any], bool]:
    if state.get("objections"):
        data["previous_objections"] = state["objections"]
    prompt = load_prompt(prompt_name) + "\n\nDATA:\n" + json.dumps(data, indent=1)
    critique, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Critique)

    round_ = state.get("round", 0)
    objections = [
        {**o.model_dump(), "id": f"r{round_}-{n}"} for n, o in enumerate(critique.objections, 1)
    ]
    verdict = critique.verdict
    blocking = state["validator_errors"] or any(
        o["severity"] in ("high", "medium") for o in objections
    )
    if verdict == "approve" and blocking:
        verdict = "revise"  # code decides: a model cannot approve past a validator error or a serious objection
    return {
        "objections": objections,
        "verdict": verdict,
        "rationale": critique.rationale.strip(),
    }, replayed


def run_briefing(state: RunState, unresolved: list[str]) -> tuple[list[str], bool]:
    data = {
        "scout": scout_view(state["scout_map"]),
        "plan": state["plan"],
        "unresolved": unresolved,
        "human_note": llm.player_text(str(state.get("human", {}).get("note", ""))),
    }
    prompt = load_prompt("briefing") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    briefing, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Briefing)
    return briefing.lines, replayed


def run_conflict_notes(state: VillageRunState) -> tuple[list[dict[str, Any]], bool]:
    """The Critic explains each code-found conflict and says which plan should change. Notes for unknown conflict ids are dropped."""
    data = {
        "conflicts": state["conflicts"],
        "priority": state["rules"]["priority"],
        "battle_plan": state["battle_plan"],
    }
    prompt = load_prompt("conflict_notes") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    result, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=ConflictNotes)
    known = {c["id"] for c in state["conflicts"]}
    notes, seen = [], set()
    for n in result.notes:
        if n.conflict_id in known and n.conflict_id not in seen:
            seen.add(n.conflict_id)
            notes.append(n.model_dump())
    return notes, replayed


FORBIDDEN = re.compile(r"\btraps?\b|\bclan castle\b|\bcc\b|\blevels?\b|\blvl\b", re.IGNORECASE)
LESSON_MAX_LENGTH = 300  # a lesson is one line; anything longer falls back to the code-written line


def run_lesson(
    run: dict[str, Any], scout_map: dict[str, Any] | None, outcome: dict[str, Any]
) -> tuple[str, bool]:
    """The Critic writes ONE line about what this attack teaches. Falls back to a plain code-written line if the model
    returns something multi-line or claims things a screenshot cannot show."""
    data = {
        "town_hall": run["town_hall"],
        "plan": run["plan"],
        "scout": scout_view(scout_map) if scout_map else None,
        "unresolved_at_approval": run.get("validator_errors", [])
        + [o for o in run.get("objections", []) if o["severity"] in ("high", "medium")],
        "outcome": outcome,
    }
    prompt = load_prompt("lesson") + "\n\nDATA:\n" + json.dumps(data, indent=1)
    lesson, replayed = llm.generate(model=settings.text_model, prompt=prompt, schema=Lesson)
    text = " ".join(lesson.text.split())
    if not text or len(text) > LESSON_MAX_LENGTH or FORBIDDEN.search(text):
        text = f"Attack at Town Hall {run['town_hall']} scored {outcome['stars']} star(s), {outcome['destruction']:g}% destruction; the cause is Unknown."
    return text, replayed

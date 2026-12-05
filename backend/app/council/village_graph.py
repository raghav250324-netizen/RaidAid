"""The village-upgrade council as a LangGraph graph:

optimizer -> schedule + validate (code) -> critic -> [revise | finalize | ask human]

Same shape and same max-2-round revise loop as the battle graph; escalate / ask_human / rejected are shared.
The Village Optimizer (Upgrade & Economy Agent) ranks, code schedules, and the Critic / Chief Reviewer checks before anything is shown."""

from datetime import datetime
from typing import Any

from langgraph.graph import END, START, StateGraph

from app import db
from app.agents.critic import run_conflict_notes, run_critic_village
from app.agents.village_optimizer import run_optimizer
from app.checks.callouts import economy_callouts, progression_briefing
from app.checks.conflicts import find_conflicts
from app.checks.schedule import build_schedule, validate_ranking
from app.council.graph import (
    CODE,
    CRITIC,
    MAX_ROUNDS,
    Checkpointer,
    Graph,
    Update,
    _blocking,
    _live,
    _unresolved,
    as_node,
    ask_human_node,
    escalate_node,
    pausable,
    rejected_node,
)
from app.council.state import VillageRunState
from app.events import emit

OPTIMIZER = "Village Optimizer"


def optimizer_node(state: VillageRunState) -> Update:
    run_id, revising = state["run_id"], bool(state.get("ranking"))
    round_ = state["round"] + 1 if revising else 0
    emit(
        run_id,
        OPTIMIZER,
        "revise" if revising else "draft",
        "Revising the ranking..." if revising else "Ranking upgrade candidates...",
        {"round": round_},
    )
    result, replayed = run_optimizer(state)
    live = _live(state, replayed)
    ranking = [{"key": r["key"], "reason": r["reason"].strip()} for r in result["ranking"]]
    emit(
        run_id,
        OPTIMIZER,
        "ranking",
        f"Ranked {len(ranking)} candidates.",
        {"round": round_, "ranking": ranking, "rationale": result.get("rationale", "").strip()},
    )
    return {"ranking": ranking, "answers": result["answers"], "round": round_, "live_calls": live}


def schedule_node(state: VillageRunState) -> Update:
    run_id = state["run_id"]
    errors = validate_ranking(
        state["ranking"], state["candidates"], (state.get("constraints") or {}).get("pin")
    )
    valid = {c["key"] for c in state["candidates"]}
    schedule = build_schedule(
        state["village"],
        state["war_windows"],
        state["rules"],
        [r["key"] for r in state["ranking"] if r["key"] in valid],
        state["candidates"],
        datetime.fromisoformat(state["now"]),
    )
    errors += [
        {"field": "schedule", "text": f'Rule "{c["rule"]}" failed: {c["detail"]}'}
        for c in schedule["rule_checks"]
        if c["ok"] is False
    ]
    unanswered: list[str] = []
    if (
        state["round"] > 0
    ):  # a revision must answer every objection by id, including ones skipped earlier
        required = set(state.get("unanswered", [])) | {o["id"] for o in state["objections"]}
        unanswered = sorted(required - {a["objection_id"] for a in state["answers"]})
        errors += [
            {"field": "answers", "text": f"Objection {oid} was not answered."} for oid in unanswered
        ]
    warnings = schedule["assumptions"] + schedule["unknowns"]
    db.save_plan(run_id, state["round"], {"ranking": state["ranking"], "schedule": schedule})
    db.update_run(
        run_id,
        status="running",
        round=state["round"],
        ranking=state["ranking"],
        schedule=schedule,
        validator_errors=errors,
        warnings=warnings,
    )
    idle = sum(ln["idle_hours"] for ln in schedule["lanes"])
    text = f"Schedule built: {len(schedule['lanes'])} lanes, {idle:g} idle hours. " + (
        "Code checks passed." if not errors else f"{len(errors)} problem(s) found."
    )
    emit(
        run_id, CODE, "validation", text, {"errors": errors, "rule_checks": schedule["rule_checks"]}
    )
    return {
        "schedule": schedule,
        "validator_errors": errors,
        "warnings": warnings,
        "unanswered": unanswered,
    }


def critic_node(state: VillageRunState) -> Update:
    run_id = state["run_id"]
    emit(run_id, CRITIC, "review", "Reviewing the schedule...", {"round": state["round"]})
    result, replayed = run_critic_village(state)
    live = _live(state, replayed)
    db.update_run(run_id, objections=result["objections"], verdict=result["verdict"])
    n = len(result["objections"])
    emit(
        run_id,
        CRITIC,
        "verdict",
        f"Verdict: {result['verdict']} ({n} objection{'s' if n != 1 else ''}).",
        result,
    )
    return {**result, "live_calls": live}


def after_critic(state: VillageRunState) -> str:
    if state["verdict"] == "needs_human":
        return "escalate"
    if _blocking(state):
        return "optimizer" if state["round"] < MAX_ROUNDS else "escalate"
    return "finalize"


def after_human(state: VillageRunState) -> str:
    return "finalize" if state["human"]["decision"] == "accept" else "rejected"


def finalize_node(state: VillageRunState) -> Update:
    run_id = state["run_id"]
    conflicts: list[dict[str, Any]] = []
    notes_missing: list[str] = []
    notes: list[dict[str, Any]] = []
    live = state.get("live_calls", 0)
    battle_plan = state.get("battle_plan")
    if battle_plan:
        conflicts, notes_missing = find_conflicts(battle_plan, state["schedule"])
    else:
        notes_missing = [
            "No finished battle plan exists for this player, so no conflicts were checked."
        ]
    if conflicts:
        notes, replayed = run_conflict_notes({**state, "conflicts": conflicts})
        live = _live(state, replayed)
    callouts = economy_callouts(
        state["village"], state["schedule"], state["rules"], datetime.fromisoformat(state["now"])
    )
    run = db.get_run(run_id) or {}
    briefing = progression_briefing(
        state["village"], state["schedule"], callouts, run.get("war_source")
    )
    unresolved = _unresolved(state)
    status = "accepted_with_issues" if unresolved else "approved"
    equipment = [r for r in state["ranking"] if r["key"].startswith("equipment:")]
    db.update_run(
        run_id,
        callouts=callouts,
        progression_briefing=briefing,
        status=status,
        conflicts=conflicts,
        conflict_notes=notes,
        conflict_notes_info=notes_missing,
        equipment_queue=equipment,
        pending_question=None,
        replayed=live == 0,
    )
    emit(
        run_id,
        CRITIC,
        "conflicts",
        f"{len(conflicts)} conflict(s) with the battle plan."
        if conflicts
        else (notes_missing[0] if notes_missing else "No conflicts with the battle plan."),
        {"conflicts": conflicts, "notes": notes},
    )
    emit(run_id, OPTIMIZER, "done", f"Village plan {status.replace('_', ' ')}.", {"status": status})
    return {"conflicts": conflicts, "conflict_notes": notes, "live_calls": live}


def build_village_graph(checkpointer: Checkpointer) -> Graph:
    g = StateGraph(VillageRunState)
    g.add_node("optimizer", as_node(pausable(optimizer_node)))
    g.add_node("schedule", as_node(pausable(schedule_node)))
    g.add_node("critic", as_node(pausable(critic_node)))
    g.add_node("escalate", as_node(escalate_node))
    g.add_node("ask_human", as_node(ask_human_node))
    g.add_node("finalize", as_node(pausable(finalize_node)))
    g.add_node("rejected", as_node(rejected_node))
    g.add_edge(START, "optimizer")
    g.add_edge("optimizer", "schedule")
    g.add_edge("schedule", "critic")
    g.add_conditional_edges("critic", after_critic, ["optimizer", "escalate", "finalize"])
    g.add_edge("escalate", "ask_human")
    g.add_conditional_edges("ask_human", after_human, ["finalize", "rejected"])
    g.add_edge("finalize", END)
    g.add_edge("rejected", END)
    return g.compile(checkpointer=checkpointer)

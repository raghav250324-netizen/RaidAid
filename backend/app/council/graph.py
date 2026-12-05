"""The battle-planning council as a LangGraph graph:

strategist -> validate (code) -> critic -> [revise | briefing | ask human] -> end

Code decides what is possible (validate, routing); agents decide what is best (Battle Strategist, Critic / Chief Reviewer).
Max two revision rounds, then a human accepts or rejects. A run can be paused before any node, and every step emits an event."""

import functools
import logging
from collections.abc import Callable, Mapping
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from app import db, llm
from app.agents.critic import run_briefing, run_critic
from app.agents.strategist import run_strategist
from app.checks.army import validate_plan
from app.checks.risk import compute_risk
from app.council.state import RunState
from app.events import emit

logger = logging.getLogger("war_council")

MAX_ROUNDS = 2  # the Strategist may revise at most twice
STRATEGIST, CRITIC, CODE = "Battle Strategist", "Critic", "Validator"

Update = dict[str, Any]  # what a node returns: the state fields it changed
Graph = CompiledStateGraph[Any, Any, Any, Any]
Checkpointer = BaseCheckpointSaver[Any]


def as_node(fn: Callable[..., Update]) -> Any:
    """Hand a node function to StateGraph.add_node. LangGraph's add_node overloads cannot express a total=False
    TypedDict state (mypy infers Never), so the node is passed untyped here; the functions themselves stay fully typed."""
    return fn


def pausable[S: Mapping[str, Any]](node: Callable[[S], Update]) -> Callable[[S], Update]:
    """Wrap a node so the run stops before it when a pause was requested (POST /runs/{id}/pause).
    The pause is an interrupt(); /resume continues from the same node."""

    @functools.wraps(node)
    def wrapper(state: S) -> Update:
        run_id = state["run_id"]
        run = db.get_run(run_id) or {}
        if run.get("pause_requested"):
            if (
                run.get("status") != "paused"
            ):  # first time here; on resume the node restarts and skips this
                db.update_run(run_id, status="paused")
                emit(
                    run_id,
                    "System",
                    "paused",
                    "Run paused. It continues when you resume.",
                    {"before": node.__name__},
                )
            interrupt({"paused": True})
            db.update_run(run_id, pause_requested=False, status="running")
            emit(run_id, "System", "resumed", "Run resumed.", {})
        return node(state)

    return wrapper


def _blocking(state: Mapping[str, Any]) -> bool:
    return bool(state["validator_errors"]) or any(
        o["severity"] in ("high", "medium") for o in state["objections"]
    )


def _unresolved(state: Mapping[str, Any]) -> list[str]:
    items = [f"{e['field']}: {e['text']}" for e in state["validator_errors"]]
    items += [
        f"{o['target_field']} ({o['severity']}): {o['text']}"
        for o in state["objections"]
        if o["severity"] in ("high", "medium")
    ]
    return items


def _live(state: Mapping[str, Any], replayed: bool) -> int:
    return int(state.get("live_calls", 0)) + (0 if replayed else 1)


def strategist_node(state: RunState) -> Update:
    run_id, revising = state["run_id"], bool(state.get("plan"))
    round_ = state["round"] + 1 if revising else 0
    emit(
        run_id,
        STRATEGIST,
        "revise" if revising else "draft",
        "Revising the plan..." if revising else "Drafting the attack plan...",
        {"round": round_},
    )
    plan, replayed = run_strategist(state)
    db.save_plan(run_id, round_, plan)
    live = _live(state, replayed)
    db.update_run(run_id, status="running", round=round_, plan=plan, replayed=live == 0)
    emit(
        run_id,
        STRATEGIST,
        "plan",
        f"Plan ready: enter at {plan['entry_side']} o'clock, {len(plan['steps'])} steps.",
        {"round": round_, "plan": plan},
    )
    return {"plan": plan, "round": round_, "live_calls": live}


def validate_node(state: RunState) -> Update:
    run_id, plan = state["run_id"], state["plan"]
    errors, warnings = validate_plan(plan, state["village"], state["scout_map"])
    unanswered: list[str] = []
    if (
        state["round"] > 0
    ):  # a revision must answer every objection by id, including ones skipped earlier
        required = set(state.get("unanswered", [])) | {o["id"] for o in state["objections"]}
        answered = {a["objection_id"] for a in plan["answers"]}
        unanswered = sorted(required - answered)
        errors += [
            {"field": "answers", "text": f"Objection {oid} was not answered."} for oid in unanswered
        ]
    db.update_run(run_id, validator_errors=errors, warnings=warnings)
    text = (
        "Plan passed all code checks."
        if not errors
        else f"{len(errors)} problem(s) found by the code checks."
    )
    emit(run_id, CODE, "validation", text, {"errors": errors, "warnings": warnings})
    return {"validator_errors": errors, "warnings": warnings, "unanswered": unanswered}


def critic_node(state: RunState) -> Update:
    run_id = state["run_id"]
    emit(run_id, CRITIC, "review", "Reviewing the plan...", {"round": state["round"]})
    result, replayed = run_critic(state)
    live = _live(state, replayed)
    risk = compute_risk(
        state["plan"],
        state["scout_map"],
        state["village"],
        state["validator_errors"],
        state["warnings"],
        result["objections"],
    )
    db.update_run(
        run_id,
        objections=result["objections"],
        verdict=result["verdict"],
        replayed=live == 0,
        risk=risk,
    )
    n = len(result["objections"])
    emit(
        run_id,
        CRITIC,
        "verdict",
        f"Verdict: {result['verdict']} ({n} objection{'s' if n != 1 else ''}).",
        result,
    )
    return {**result, "live_calls": live}


def after_critic(state: RunState) -> str:
    if state["verdict"] == "needs_human":
        return "escalate"
    if _blocking(state):
        return "strategist" if state["round"] < MAX_ROUNDS else "escalate"
    return "briefing"


def escalate_node(state: Mapping[str, Any]) -> Update:
    question = {
        "message": "The council could not settle this plan. Accept it as is, or reject it?",
        "unresolved": _unresolved(state) or ["The Critic asked for a human decision."],
        "plan": state.get("plan", state.get("schedule")),
    }
    db.update_run(state["run_id"], status="awaiting_human", pending_question=question)
    emit(
        state["run_id"],
        CRITIC,
        "needs_human",
        "Waiting for you: some problems are unresolved.",
        question,
    )
    return {}


def ask_human_node(state: Mapping[str, Any]) -> Update:
    # Nothing with side effects before interrupt(): this node restarts from the top on resume.
    answer = interrupt(
        {"unresolved": _unresolved(state), "plan": state.get("plan", state.get("schedule"))}
    )
    emit(state["run_id"], "Human", "human", f"Human decision: {answer['decision']}.", answer)
    return {"human": answer}


def after_human(state: RunState) -> str:
    return "briefing" if state["human"]["decision"] == "accept" else "rejected"


def briefing_node(state: RunState) -> Update:
    run_id = state["run_id"]
    unresolved = _unresolved(state)
    lines, replayed = run_briefing(state, unresolved)
    live = _live(state, replayed)
    status = "accepted_with_issues" if unresolved else "approved"
    db.update_run(run_id, status=status, briefing=lines, pending_question=None, replayed=live == 0)
    emit(run_id, CRITIC, "briefing", "Briefing ready.", {"lines": lines, "status": status})
    return {"briefing": lines, "live_calls": live}


def rejected_node(state: Mapping[str, Any]) -> Update:
    db.update_run(state["run_id"], status="rejected", pending_question=None)
    emit(state["run_id"], "Human", "rejected", "Plan rejected by the human.", {})
    return {}


def build_graph(checkpointer: Checkpointer) -> Graph:
    g = StateGraph(RunState)
    g.add_node("strategist", as_node(pausable(strategist_node)))
    g.add_node("validate", as_node(pausable(validate_node)))
    g.add_node("critic", as_node(pausable(critic_node)))
    g.add_node("escalate", as_node(escalate_node))
    g.add_node("ask_human", as_node(ask_human_node))
    g.add_node("briefing", as_node(pausable(briefing_node)))
    g.add_node("rejected", as_node(rejected_node))
    g.add_edge(START, "strategist")
    g.add_edge("strategist", "validate")
    g.add_edge("validate", "critic")
    g.add_conditional_edges("critic", after_critic, ["strategist", "escalate", "briefing"])
    g.add_edge("escalate", "ask_human")
    g.add_conditional_edges("ask_human", after_human, ["briefing", "rejected"])
    g.add_edge("briefing", END)
    g.add_edge("rejected", END)
    return g.compile(checkpointer=checkpointer)


_graphs: dict[tuple[str, str], Graph] = {}  # (database, run kind) -> compiled graph


def get_graph(kind: str = "battle") -> Graph:
    """One compiled graph per database and run kind, using the checkpointer of the storage in use."""
    from app.council.village_graph import (
        build_village_graph,
    )  # imported here: village_graph imports this module

    key = (db.storage().cache_key(), kind)
    if key not in _graphs:
        saver = db.storage().checkpointer()
        _graphs[key] = build_village_graph(saver) if kind == "village" else build_graph(saver)
    return _graphs[key]


def run_graph(
    run_id: str,
    start: dict[str, Any] | None = None,
    resume: dict[str, Any] | None = None,
    fork: tuple[dict[str, Any], str] | None = None,
) -> None:
    """Start a run (start=initial state), resume an interrupted one (resume=answer), or fork it (fork=(new values, as_node)):
    a fork writes the values as if `as_node` had just produced them, then continues with the node after it. Runs in a worker thread."""
    config: RunnableConfig = {"configurable": {"thread_id": run_id}}
    try:
        graph = get_graph((db.get_run(run_id) or {}).get("kind", "battle"))
        with llm.run_context(run_id):
            if fork is not None:
                graph.update_state(config, fork[0], as_node=fork[1])
                graph.invoke(None, config=config)
            else:
                graph.invoke(Command(resume=resume) if resume is not None else start, config=config)
    except llm.BudgetError as e:  # a budget cap stopped the run: say which one
        db.update_run(
            run_id, status="failed", error=str(e), budget_stop={"kind": e.kind, "message": str(e)}
        )
        emit(run_id, "System", "budget_stop", str(e), {"kind": e.kind})
    except llm.LLMError as e:
        db.update_run(run_id, status="failed", error=str(e))
        emit(run_id, "System", "error", str(e), {})
    except Exception:
        logger.exception("run %s failed", run_id)
        db.update_run(
            run_id, status="failed", error="Something went wrong while planning. Please try again."
        )
        emit(
            run_id, "System", "error", "Something went wrong while planning. Please try again.", {}
        )

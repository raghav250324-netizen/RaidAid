import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import AfterValidator, BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app import db, llm, memory
from app import rules as player_rules
from app.agents.critic import run_lesson
from app.agents.script import run_attack_script
from app.agents.strategist import load_strategies
from app.checks.rules_check import check_run
from app.checks.schedule import build_candidates
from app.council.graph import MAX_ROUNDS, run_graph
from app.council.state import Plan, RankedItem
from app.events import emit
from app.manual_army import ArmyError, ManualArmy, village_from_army
from app.replan import ReplanError, ReplanRequest, build_replan
from app.security import NOTE_MAX_LENGTH, RESOURCE_ID_PATTERN, ResourceId, TagField
from app.village import (
    VillageError,
    fetch_player_attack,
    fetch_village_state,
    fetch_war_windows,
    load_rules,
    normalize_tag,
    village_for_run,
)

router = APIRouter()

FINISHED = ("approved", "accepted_with_issues")
MAX_CONSTRAINTS = 500  # pins or vetoes in one request; a village has far fewer upgrade candidates
CONSTRAINT_KEY_MAX_LENGTH = (
    200  # an upgrade key such as "building:Cannon:3"; each is checked against the candidates
)
MAX_TYPED_LOOT = 1_000_000_000  # far above any storage; only rejects nonsense
FIELD_MAX_LENGTH = 64  # a Plan field name
MAX_OVERRIDE_JSON_CHARS = 200_000  # a whole ranking of a big village fits easily
MAX_EVENT_ID = 2**53  # event ids are database row ids; larger values cannot be one


class BattleRequest(BaseModel):
    scout_id: Annotated[str, Field(pattern=RESOURCE_ID_PATTERN)]
    # One of the two: a player tag (the army is read from the Clash of Clans API) or an army the player typed.
    player_tag: TagField | None = None
    army: ManualArmy | None = None
    roast: bool = False  # Roast My Base: the map is the player's own base, the plan is the strongest attack against it
    auto_script: bool = False  # write the attack script as soon as the council accepts the plan


async def _battle_village(body: BattleRequest) -> dict[str, Any]:
    """The attacker's village: read for the tag, or built from the typed army. HTTP 400 says what to change."""
    if (body.player_tag is None) == (body.army is None):
        raise HTTPException(400, "Give your player tag, or type your army.")
    try:
        if body.army is not None:
            return village_from_army(body.army)
        return await fetch_village_state(normalize_tag(body.player_tag or ""))
    except (VillageError, ArmyError) as e:
        raise HTTPException(400, str(e)) from None


def _council_then_script(
    run_id: str, start: dict[str, Any] | None = None, resume: dict[str, Any] | None = None
) -> None:
    """Run (or resume) the battle council. When it ends with an accepted plan, write the attack script straight away,
    so the player goes from the debate to a playable attack plan without another click."""
    run_graph(run_id, start, resume)
    run = db.get_run(run_id)
    if (
        run
        and run.get("status") in FINISHED
        and not run.get("script")
        and run.get("script_status") != "running"
    ):
        db.update_run(run_id, script_status="running", script_error=None)
        run_attack_script(run_id)


class Loot(BaseModel):
    """Current amounts the player typed in. Used only for the resources the village export did not give."""

    gold: int | None = Field(None, ge=0, le=MAX_TYPED_LOOT)
    elixir: int | None = Field(None, ge=0, le=MAX_TYPED_LOOT)
    dark_elixir: int | None = Field(None, ge=0, le=MAX_TYPED_LOOT)


class VillageRequest(BaseModel):
    player_tag: TagField
    clan_tag: TagField
    loot: Loot | None = None


ConstraintKey = Annotated[str, Field(max_length=CONSTRAINT_KEY_MAX_LENGTH)]


class ConstraintsRequest(BaseModel):
    pin: list[ConstraintKey] = Field(
        [], max_length=MAX_CONSTRAINTS
    )  # upgrade keys that must be ranked first, in this order
    veto: list[ConstraintKey] = Field(
        [], max_length=MAX_CONSTRAINTS
    )  # upgrade keys that must not be planned


class HumanAnswer(BaseModel):
    decision: Literal["accept", "reject"]
    note: str = Field("", max_length=NOTE_MAX_LENGTH)


def _clean_strings(value: Any) -> Any:
    """Every string inside an override is player text: control characters removed and each one capped."""
    if isinstance(value, str):
        return llm.clean_player_text(value, NOTE_MAX_LENGTH)
    if isinstance(value, list):
        return [_clean_strings(v) for v in value]
    if isinstance(value, dict):
        return {str(k)[:FIELD_MAX_LENGTH]: _clean_strings(v) for k, v in value.items()}
    return value


def _checked_override_value(value: Any) -> Any:
    """An override value may be any JSON (the plan field or ranking decides its shape), so its total size is capped
    here and its strings are cleaned before anything else reads it. Its shape is checked against Plan or RankedItem later."""
    try:
        size = len(json.dumps(value))
        cleaned = _clean_strings(value)
    except (RecursionError, TypeError, ValueError):
        raise ValueError("That value cannot be read.") from None
    if size > MAX_OVERRIDE_JSON_CHARS:
        raise ValueError(
            f"That value is too large (the limit is {MAX_OVERRIDE_JSON_CHARS:,} characters)."
        )
    return cleaned


class OverrideRequest(BaseModel):
    field: str = Field(
        max_length=FIELD_MAX_LENGTH
    )  # a Plan field (battle run) or "ranking" (village run)
    value: Annotated[Any, AfterValidator(_checked_override_value)]
    note: str = Field("", max_length=NOTE_MAX_LENGTH)


class OutcomeRequest(BaseModel):
    stars: int | None = Field(None, ge=0, le=3)
    destruction: float | None = Field(None, ge=0, le=100)
    from_war: bool = False  # read the player's attack from the clan's current war instead
    clan_tag: TagField | None = None


def _announce_memory(run_id: str, lessons: list[dict[str, Any]]) -> None:
    """Say in the feed which lessons from earlier runs this run is using."""
    if lessons:
        ids = ", ".join(f"#{x['id']}" for x in lessons)
        emit(
            run_id,
            "Memory",
            "memory",
            f"Using {len(lessons)} lesson(s) from earlier runs: {ids}.",
            {"lessons": lessons},
        )


def _rules_check(run: dict[str, Any]) -> dict[str, Any]:
    """Does the plan obey the player rules right now? Computed on every read, so editing the rules updates it."""
    village = village_for_run(run)
    candidates = build_candidates(village) if village and run.get("kind") == "village" else []
    return check_run(
        run, village, candidates, player_rules.load(), db.run_usage(run["id"]), db.calls_today()
    )


def _get_run_or_404(run_id: str) -> dict[str, Any]:
    run = db.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found.")
    return run


@router.post("/runs/battle")
async def start_battle(body: BattleRequest, background: BackgroundTasks) -> dict[str, Any]:
    scout_map = db.get_scout(body.scout_id)
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    if scout_map["status"] != "confirmed":
        raise HTTPException(409, "Confirm the scout map first (PUT /scout/{id}).")
    village = await _battle_village(body)
    typed = village.get("source") == "typed"

    run = db.create_run(
        {
            "id": uuid.uuid4().hex[:12],
            "scout_id": body.scout_id,
            "player_tag": village["player_tag"],
            "player_name": village["name"],
            "town_hall": village["town_hall"],
            "status": "running",
            "round": 0,
            "kind": "battle",
            "roast": body.roast,
            "data_replay": bool(village.get("replay")),
            # "api" (read for the tag) or "typed" (typed by the player)
            "army_source": village.get("source"),
            "auto_script": body.auto_script,
            **(
                {"village": village} if typed else {}
            ),  # a typed army has no tag to look it up by later
        }
    )
    lessons = memory.lessons_for(village["town_hall"])
    state = {
        "run_id": run["id"],
        "scout_map": scout_map,
        "village": village,
        "strategies": load_strategies(),
        "lessons": [x["text"] for x in lessons],
        "round": 0,
        "live_calls": 0,
        "validator_errors": [],
        "warnings": [],
        "objections": [],
    }
    _announce_memory(run["id"], lessons)
    background.add_task(_council_then_script if body.auto_script else run_graph, run["id"], state)
    return {"run_id": run["id"], "status": "running"}


@router.post("/runs/village")
async def start_village(body: VillageRequest, background: BackgroundTasks) -> dict[str, Any]:
    try:
        rules = load_rules()
        village = await fetch_village_state(normalize_tag(body.player_tag))
        war_windows, war_note = await fetch_war_windows(normalize_tag(body.clan_tag))
    except VillageError as e:
        raise HTTPException(400, str(e)) from None

    if body.loot:  # export amounts win; typed amounts fill the rest
        typed = {
            name: amount
            for name, amount in (
                ("Gold", body.loot.gold),
                ("Elixir", body.loot.elixir),
                ("Dark Elixir", body.loot.dark_elixir),
            )
            if amount is not None
        }
        village = {**village, "resources": {**typed, **(village.get("resources") or {})}}
    candidates = build_candidates(village)
    priority_source = "file" if rules["priority"] else "mode"
    if not rules[
        "priority"
    ]:  # no custom list: the Priority rule (offense / defense / balanced) chooses the order
        rules = {
            **rules,
            "priority": player_rules.priority_names(
                player_rules.load()["priority_mode"], candidates
            ),
        }
    lessons = memory.lessons_for(village["town_hall"])
    battle = db.latest_run(village["player_tag"], "battle", FINISHED)
    run = db.create_run(
        {
            "id": uuid.uuid4().hex[:12],
            "scout_id": None,
            "player_tag": village["player_tag"],
            "player_name": village["name"],
            "town_hall": village["town_hall"],
            "clan_tag": normalize_tag(body.clan_tag),
            "status": "running",
            "round": 0,
            "kind": "village",
            "data_replay": bool(village.get("replay")),
            "war_note": war_note,
            "war_source": (war_windows[0].get("source") if war_windows else None),
            "priority_source": priority_source,
            "battle_run_id": battle["id"] if battle else None,
        }
    )
    state = {
        "run_id": run["id"],
        "village": village,
        "rules": rules,
        "war_windows": war_windows,
        "candidates": candidates,
        "battle_plan": battle["plan"] if battle else None,
        "now": datetime.now(UTC).isoformat(),
        "lessons": [x["text"] for x in lessons],
        "round": 0,
        "live_calls": 0,
        "validator_errors": [],
        "warnings": [],
        "objections": [],
        "answers": [],
    }
    _announce_memory(run["id"], lessons)
    background.add_task(run_graph, run["id"], state)
    return {"run_id": run["id"], "status": "running"}


@router.post("/runs/{run_id}/constraints")
async def set_constraints(
    run_id: ResourceId, body: ConstraintsRequest, background: BackgroundTasks
) -> dict[str, Any]:
    """The player pins or vetoes upgrades on the timeline. The Village Optimizer re-plans, the code checks and the Critic re-check."""
    run = _get_run_or_404(run_id)
    if run.get("kind") != "village":
        raise HTTPException(409, "Pins and vetoes are for village runs.")
    if run["status"] == "running":
        raise HTTPException(409, "Pause the run or wait for it to stop before changing the plan.")
    village = db.latest_village_state(run["player_tag"])
    if village is None:
        raise HTTPException(409, "The village data is missing. Start a new village run.")
    candidates = build_candidates(village)
    keys = {c["key"] for c in candidates}
    unknown = [k for k in body.pin + body.veto if k not in keys]
    if unknown:
        raise HTTPException(400, "Not an upgrade candidate: " + ", ".join(unknown))
    if set(body.pin) & set(body.veto):
        raise HTTPException(400, "An upgrade cannot be both pinned and vetoed.")
    constraints = {"pin": body.pin, "veto": body.veto}
    values = {
        "constraints": constraints,
        "candidates": [c for c in candidates if c["key"] not in body.veto],
        "ranking": [],
        "round": 0,
        "objections": [],
        "unanswered": [],
        "validator_errors": [],
        "answers": [],
        "verdict": "",
    }
    db.update_run(
        run_id,
        status="running",
        constraints=constraints,
        pending_question=None,
        pause_requested=False,
        round=0,
    )
    emit(
        run_id,
        "Human",
        "constraints",
        f"You pinned {len(body.pin)} and vetoed {len(body.veto)} upgrade(s). Re-planning...",
        constraints,
    )
    background.add_task(run_graph, run_id, None, None, (values, "__start__"))
    return {"run_id": run_id, "status": "running"}


@router.get("/runs/{run_id}")
async def get_run(run_id: ResourceId) -> dict[str, Any]:
    run = _get_run_or_404(run_id)
    return {
        **run,
        "plans": db.list_plans(run_id),
        "outcome": memory.get_outcome(run_id),
        "usage": db.run_usage(run_id),
        "rules_check": _rules_check(run),
    }


@router.get("/runs/{run_id}/events")
async def get_events(
    run_id: ResourceId, after: int = Query(0, ge=0, le=MAX_EVENT_ID)
) -> list[dict[str, Any]]:
    _get_run_or_404(run_id)
    return db.list_events(run_id, after)


@router.post("/runs/{run_id}/pause")
async def pause_run(run_id: ResourceId) -> dict[str, Any]:
    """Stops the run before its next step. Resume with POST /runs/{id}/resume."""
    run = _get_run_or_404(run_id)
    if run["status"] != "running":
        raise HTTPException(409, "Only a running run can be paused.")
    db.update_run(run_id, pause_requested=True)
    return {"run_id": run_id, "status": "pausing"}


@router.post("/runs/{run_id}/resume")
async def resume_run(
    run_id: ResourceId, background: BackgroundTasks, body: HumanAnswer | None = None
) -> dict[str, Any]:
    """Continues a paused run (no body), or answers a run that is waiting for a human decision (body required)."""
    run = _get_run_or_404(run_id)
    if run["status"] == "paused":
        background.add_task(run_graph, run_id, None, {"paused": False})
    elif run["status"] == "awaiting_human":
        if body is None:
            raise HTTPException(422, 'Send {"decision": "accept" | "reject", "note": ""}.')
        db.update_run(run_id, status="running")
        task = _council_then_script if run.get("auto_script") else run_graph
        background.add_task(task, run_id, None, body.model_dump())
    else:
        raise HTTPException(409, "This run is neither paused nor waiting for a human decision.")
    return {"run_id": run_id, "status": "running"}


@router.post("/runs/{run_id}/override")
async def override_run(
    run_id: ResourceId, body: OverrideRequest, background: BackgroundTasks
) -> dict[str, Any]:
    """The human edits one field of the plan. It goes back through the code checks and the Critic.
    The Strategist/Optimizer does not get to rewrite it: anything still blocking goes back to the human."""
    run = _get_run_or_404(run_id)
    if run["status"] == "running":
        raise HTTPException(409, "Pause the run or wait for it to stop before overriding.")
    reset: dict[str, Any] = {
        "round": MAX_ROUNDS,
        "objections": [],
        "unanswered": [],
        "validator_errors": [],
    }

    if run.get("kind", "battle") == "village":
        if body.field != "ranking":
            raise HTTPException(400, 'On a village run you can only override "ranking".')
        try:
            ranking = [RankedItem.model_validate(item).model_dump() for item in body.value]
        except (ValidationError, TypeError):
            raise HTTPException(
                400, 'ranking must be a list of {"key": ..., "reason": ...}.'
            ) from None
        values: dict[str, Any]
        changes: dict[str, Any]
        values, as_node, changes = (
            {**reset, "ranking": ranking, "answers": []},
            "optimizer",
            {"ranking": ranking},
        )
    else:
        if not run.get("plan"):
            raise HTTPException(409, "This run has no plan yet.")
        if body.field not in Plan.model_fields or body.field == "answers":
            raise HTTPException(400, f'Unknown plan field "{body.field}".')
        try:
            plan = Plan.model_validate(
                {**run["plan"], body.field: body.value, "answers": []}
            ).model_dump()
        except ValidationError:
            raise HTTPException(
                400, f'"{body.value!r}" is not a valid value for {body.field}.'
            ) from None
        db.save_plan(run_id, MAX_ROUNDS, plan)
        values, as_node, changes = {**reset, "plan": plan}, "strategist", {"plan": plan}

    # What-if: keep the risk of the plan as it was, so the UI can show before -> after for each factor.
    db.update_run(
        run_id,
        status="running",
        pending_question=None,
        pause_requested=False,
        briefing=None,
        round=MAX_ROUNDS,
        risk_before=run.get("risk"),
        what_if={"field": body.field, "value": body.value},
        **changes,
    )
    emit(
        run_id,
        "Human",
        "override",
        f"You changed {body.field}. Re-checking...",
        {"field": body.field, "value": body.value, "note": body.note},
    )
    background.add_task(run_graph, run_id, None, None, (values, as_node))
    return {"run_id": run_id, "status": "running"}


@router.post("/runs/{run_id}/script")
async def start_script(run_id: ResourceId, background: BackgroundTasks) -> dict[str, Any]:
    """Turn the approved battle plan into a timed Attack Script (waves, spells, heroes, trap zones). Poll GET /runs/{id} for `script`."""
    run = _get_run_or_404(run_id)
    if (
        run.get("kind", "battle") != "battle"
        or not run.get("plan")
        or run["status"] not in FINISHED
    ):
        raise HTTPException(409, "The attack script is written from an approved battle plan.")
    if run.get("script_status") == "running":
        raise HTTPException(409, "The attack script is already being written.")
    if db.get_scout(run["scout_id"]) is None or village_for_run(run) is None:
        raise HTTPException(
            409, "The scout map or the village data is missing. Start a new battle run."
        )
    db.update_run(run_id, script_status="running", script_error=None)
    background.add_task(run_attack_script, run_id)
    return {"run_id": run_id, "script_status": "running"}


@router.post("/runs/{run_id}/replan")
async def replan_run(run_id: ResourceId, body: ReplanRequest) -> dict[str, Any]:
    """Something went wrong mid-raid. The Strategist suggests what to do with the remaining spells and heroes,
    code checks the suggestion, the Critic reviews it. It is added to the feed as two short cards."""
    run = _get_run_or_404(run_id)
    if (
        run.get("kind", "battle") != "battle"
        or not run.get("plan")
        or run["status"] not in FINISHED
    ):
        raise HTTPException(409, "Only a finished battle plan can be re-planned.")
    scout_map = db.get_scout(run["scout_id"])
    if scout_map is None:
        raise HTTPException(404, "Scout map not found.")
    strategies = load_strategies()
    try:
        with llm.run_context(run_id):
            card = await run_in_threadpool(build_replan, run, scout_map, body, strategies)
    except ReplanError as e:
        raise HTTPException(400, str(e)) from None
    except llm.LLMError as e:
        raise HTTPException(502, str(e)) from None
    emit(run_id, "Battle Strategist", "replan", card["summary"], card)
    n = len(card["objections"])
    emit(
        run_id,
        "Critic",
        "verdict",
        f"Re-plan verdict: {card['verdict']} ({n} objection{'s' if n != 1 else ''}).",
        {"objections": card["objections"], "verdict": card["verdict"]},
    )
    return card


@router.post("/runs/{run_id}/outcome")
async def record_outcome(run_id: ResourceId, body: OutcomeRequest) -> dict[str, Any]:
    """Record how the attack went (typed in, or read from the current war). The Critic writes a one-line lesson."""
    run = _get_run_or_404(run_id)
    if run.get("kind", "battle") != "battle" or run["status"] not in FINISHED:
        raise HTTPException(409, "Outcomes can only be recorded for a finished battle plan.")
    if memory.get_outcome(run_id):
        raise HTTPException(409, "This run already has an outcome.")

    if body.from_war:
        if not body.clan_tag:
            raise HTTPException(
                400, "clan_tag is required to read the attack from the current war."
            )
        if not run.get("player_tag"):
            raise HTTPException(
                400,
                "This plan was made from a typed army, so the attack cannot be read from the war. "
                "Type the stars and destruction instead.",
            )
        try:
            attack = await fetch_player_attack(normalize_tag(body.clan_tag), run["player_tag"])
        except VillageError as e:
            raise HTTPException(400, str(e)) from None
        stars, destruction, source = attack["stars"], attack["destruction"], "api"
    elif body.stars is not None and body.destruction is not None:
        stars, destruction, source = body.stars, body.destruction, "manual"
    else:
        raise HTTPException(400, "Send stars and destruction, or from_war with clan_tag.")

    outcome = {"stars": stars, "destruction": destruction, "source": source}
    try:
        text, replayed = await run_in_threadpool(
            run_lesson, run, db.get_scout(run["scout_id"]), outcome
        )
    except llm.LLMError as e:
        raise HTTPException(502, str(e)) from None
    outcome_id = memory.save_outcome(run_id, stars, destruction, source)
    memory.add_lesson(run_id, run["town_hall"], text, outcome_id)
    emit(run_id, "Critic", "lesson", text, {**outcome, "town_hall": run["town_hall"]})
    return {"outcome": {"run_id": run_id, **outcome}, "lesson": text, "replayed": replayed}

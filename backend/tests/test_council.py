import copy

import pytest
from fastapi.testclient import TestClient

from app import db, llm
from app.agents.scout import ALLOWED_LABELS
from app.checks.army import validate_plan
from app.checks.scout_counts import build_scout_view
from app.council import graph
from app.council.state import Briefing, Critique, Plan
from app.main import app
from app.routes import runs as runs_route

# ---- canned data (stand-ins for recorded model responses and a real village) ----

VILLAGE = {
    "player_tag": "#2PP",
    "name": "Tester",
    "town_hall": 10,
    "source": "api",
    "units": [
        {"name": "Barbarian", "kind": "troop", "level": 5, "housing_space": 1},
        {"name": "Archer", "kind": "troop", "level": 5, "housing_space": 1},
        {"name": "Lightning Spell", "kind": "spell", "level": 3, "housing_space": 1},
        {"name": "Wall Wrecker", "kind": "siege", "level": 2, "housing_space": 1},
    ],
    "heroes": [
        {"name": "Barbarian King", "level": 20, "upgrading": False},
        {"name": "Archer Queen", "level": 20, "upgrading": True},
    ],
    "army_capacity": 20,
    "spell_capacity": 3,
}


def make_scout_map():
    def it(id_, label, cx, cy):
        return {
            "id": id_,
            "label": label,
            "box_2d": [cy - 20, cx - 20, cy + 20, cx + 20],
            "confidence": 0.9,
        }

    items = [
        it("th", "Town Hall", 500, 500),
        it("a", "Cannon", 500, 200),
        it("b", "Mortar", 800, 500),
        it("c", "Cannon", 500, 800),
        it("d", "Cannon", 200, 500),
    ]
    view = build_scout_view(items, ALLOWED_LABELS, 10)
    weak = [
        {
            "title": "Right side",
            "entry_zone": "3",
            "reason": "Fewer defenses.",
            "box_ids": ["b"],
            "cited_counts": [{"side": "3", "total": 1}],
        }
    ]
    return {"id": "s1", "status": "confirmed", "town_hall": 10, "weak_points": weak, **view}


GOOD_PLAN = {
    "army": [{"unit": "Barbarian", "count": 10}, {"unit": "Archer", "count": 8}],
    "spells": [{"unit": "Lightning Spell", "count": 2}],
    "siege_machine": "Wall Wrecker",
    "clan_castle_request": [{"unit": "Archer", "count": 5}],
    "entry_side": "3",
    "funnel_targets": [{"box_id": "a", "note": "pull defenders to the top"}],
    "spell_placements": [{"spell": "Lightning Spell", "box_id": "b", "note": "on the mortar"}],
    "hero_timing": [
        {"hero": "Barbarian King", "ability_second": 30, "note": "when the funnel is done"}
    ],
    "steps": [
        {"second": 0, "text": "Funnel from the top", "box_id": "a"},
        {"second": 10, "text": "Send the main army to the right", "box_id": ""},
    ],
    "answers": [],
}
BAD_PLAN = {**GOOD_PLAN, "army": [{"unit": "Dragon", "count": 2}]}
FIXED_PLAN = {
    **GOOD_PLAN,
    "answers": [
        {"objection_id": "r0-1", "answer": "Removed the unit the player has not unlocked."}
    ],
}
HIGH = {
    "id": "x",
    "severity": "high",
    "text": "Uses a unit the player cannot have.",
    "target_field": "army",
}
LINES = [
    "Bring 10 Barbarians.",
    "Enter at 3 o'clock.",
    "Funnel top.",
    "King at 30 s.",
    "Risk: traps unknown.",
]


class FakeLLM:
    """Hands out canned responses per schema, in order (like replaying a recording)."""

    def __init__(self, plans, critiques):
        self.queue = {
            Plan: [Plan(**p) for p in plans],
            Critique: list(critiques),
            Briefing: [Briefing(lines=LINES)],
        }

    def __call__(self, *, model, prompt, schema, image=None):
        return self.queue[schema].pop(0), True


def critique(verdict, objections=()):
    return Critique(objections=list(objections), verdict=verdict)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(graph, "_graphs", {})


def start(plans, critiques, monkeypatch, run_id="r1"):
    monkeypatch.setattr(llm, "generate", FakeLLM(plans, critiques))
    db.create_run({"id": run_id, "status": "running", "round": 0})
    state = {
        "run_id": run_id,
        "scout_map": make_scout_map(),
        "village": VILLAGE,
        "strategies": "",
        "lessons": [],
        "round": 0,
        "live_calls": 0,
        "validator_errors": [],
        "warnings": [],
        "objections": [],
    }
    graph.run_graph(run_id, start=state)
    return run_id


# ---- code validator ----


def errors_for(**changes):
    return validate_plan({**copy.deepcopy(GOOD_PLAN), **changes}, VILLAGE, make_scout_map())[0]


def test_good_plan_has_no_errors():
    assert errors_for() == []


def test_validator_catches_each_rule():
    assert errors_for(army=[{"unit": "Dragon", "count": 1}])[0]["field"] == "army"
    assert errors_for(army=[{"unit": "Barbarian", "count": 25}])[0]["text"].startswith(
        "army uses 25"
    )
    assert errors_for(spells=[{"unit": "Lightning Spell", "count": 4}])[0]["field"] == "spells"
    assert errors_for(siege_machine="Stone Slammer")[0]["field"] == "siege_machine"
    assert (
        "upgrading"
        in errors_for(hero_timing=[{"hero": "Archer Queen", "ability_second": 5, "note": ""}])[0][
            "text"
        ]
    )
    assert (
        errors_for(funnel_targets=[{"box_id": "zzz", "note": ""}])[0]["field"] == "funnel_targets"
    )
    assert errors_for(entry_side="6")[0]["field"] == "entry_side"
    assert (
        errors_for(
            steps=[
                {"second": 9, "text": "a", "box_id": ""},
                {"second": 2, "text": "b", "box_id": ""},
            ]
        )[0]["field"]
        == "steps"
    )


def test_unknown_capacity_is_a_warning_not_an_error():
    village = {**VILLAGE, "army_capacity": None, "spell_capacity": None}
    errors, warnings = validate_plan(GOOD_PLAN, village, make_scout_map())
    assert errors == [] and any("Unknown" in w for w in warnings)


# ---- graph ----


def test_approved_first_round(env, monkeypatch):
    run_id = start([GOOD_PLAN], [critique("approve")], monkeypatch)
    run = db.get_run(run_id)
    assert run["status"] == "approved" and run["briefing"] == LINES and run["replayed"] is True
    assert [e["type"] for e in db.list_events(run_id)] == [
        "draft",
        "plan",
        "validation",
        "review",
        "verdict",
        "briefing",
    ]


def test_revision_answers_objection(env, monkeypatch):
    run_id = start(
        [BAD_PLAN, FIXED_PLAN], [critique("revise", [HIGH]), critique("approve")], monkeypatch
    )
    run = db.get_run(run_id)
    assert run["status"] == "approved" and run["round"] == 1
    assert [p["round"] for p in db.list_plans(run_id)] == [0, 1]


def test_unanswered_objection_blocks_approval(env, monkeypatch):
    # revision ignores the objection (answers empty) -> validator error even though the Critic approves
    run_id = start(
        [BAD_PLAN, GOOD_PLAN, GOOD_PLAN, GOOD_PLAN],
        [critique("revise", [HIGH]), critique("approve"), critique("approve"), critique("approve")],
        monkeypatch,
    )
    assert db.get_run(run_id)["status"] == "awaiting_human"


def test_stuck_plan_asks_human_then_accept(env, monkeypatch):
    plans = [BAD_PLAN] * 3
    run_id = start(plans, [critique("revise", [HIGH])] * 3, monkeypatch)
    run = db.get_run(run_id)
    assert run["status"] == "awaiting_human" and run["round"] == 2
    assert run["pending_question"]["unresolved"]

    graph.run_graph(run_id, resume={"decision": "accept", "note": "ok"})
    run = db.get_run(run_id)
    assert run["status"] == "accepted_with_issues" and run["briefing"] == LINES
    assert db.list_events(run_id)[-1]["type"] == "briefing"


def test_stuck_plan_reject(env, monkeypatch):
    run_id = start([BAD_PLAN] * 3, [critique("revise", [HIGH])] * 3, monkeypatch)
    graph.run_graph(run_id, resume={"decision": "reject", "note": ""})
    assert db.get_run(run_id)["status"] == "rejected"


def test_needs_human_verdict_goes_straight_to_human(env, monkeypatch):
    run_id = start([GOOD_PLAN], [critique("needs_human")], monkeypatch)
    assert db.get_run(run_id)["status"] == "awaiting_human"


def test_llm_error_marks_run_failed(env, monkeypatch):
    def boom(**kwargs):
        raise llm.LLMError("GEMINI_API_KEY is not set in backend/.env.")

    monkeypatch.setattr(llm, "generate", boom)
    db.create_run({"id": "r9", "status": "running", "round": 0})
    graph.run_graph(
        "r9",
        start={
            "run_id": "r9",
            "scout_map": make_scout_map(),
            "village": VILLAGE,
            "strategies": "",
            "lessons": [],
            "round": 0,
            "live_calls": 0,
            "validator_errors": [],
            "warnings": [],
            "objections": [],
        },
    )
    run = db.get_run("r9")
    assert run["status"] == "failed" and "GEMINI_API_KEY" in run["error"]


# ---- API ----


def test_api_flow(env, monkeypatch):
    async def fake_village(tag):
        return VILLAGE

    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    monkeypatch.setattr(llm, "generate", FakeLLM([BAD_PLAN] * 3, [critique("revise", [HIGH])] * 3))
    client = TestClient(app)

    draft = make_scout_map()
    db.save_scout({**draft, "status": "draft", "id": "s1"})
    assert (
        client.post("/runs/battle", json={"scout_id": "s1", "player_tag": "#2PP"}).status_code
        == 409
    )
    assert (
        client.post("/runs/battle", json={"scout_id": "nope", "player_tag": "#2PP"}).status_code
        == 404
    )
    db.save_scout(draft)

    r = client.post("/runs/battle", json={"scout_id": "s1", "player_tag": "#2pp"})
    run_id = r.json()["run_id"]
    assert client.get(f"/runs/{run_id}").json()["status"] == "awaiting_human"
    assert len(client.get(f"/runs/{run_id}/events").json()) > 0

    assert client.post(f"/runs/{run_id}/resume", json={"decision": "maybe"}).status_code == 422
    assert client.post(f"/runs/{run_id}/resume", json={"decision": "accept"}).status_code == 200
    body = client.get(f"/runs/{run_id}").json()
    assert body["status"] == "accepted_with_issues" and len(body["plans"]) == 3
    assert client.post(f"/runs/{run_id}/resume", json={"decision": "accept"}).status_code == 409

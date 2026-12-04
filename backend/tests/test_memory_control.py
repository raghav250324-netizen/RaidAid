import threading

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import db, events, llm, memory
from app.council import graph
from app.council.state import Briefing, Critique, Lesson, Plan, RankedItem, VillageRanking
from app.main import app
from app.routes import runs as runs_route
from tests.test_council import (
    BAD_PLAN,
    GOOD_PLAN,
    HIGH,
    LINES,
    VILLAGE,
    critique,
    make_scout_map,
    start,
)
from tests.test_village import RANK, RULES, village_state

client = TestClient(app)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(graph, "_graphs", {})


class Canned:
    """Hands out canned responses per schema, remembers every prompt it was given."""

    def __init__(self, plans=(), critiques=(), lessons=(), rankings=(), briefings=1, on_call=None):
        self.queue = {
            Plan: [Plan(**p) for p in plans],
            Critique: list(critiques),
            Lesson: [Lesson(text=t) for t in lessons],
            Briefing: [Briefing(lines=LINES) for _ in range(briefings)],
            VillageRanking: list(rankings),
        }
        self.prompts, self.on_call = [], on_call

    def __call__(self, *, model, prompt, schema, image=None):
        self.prompts.append((schema, prompt))
        if self.on_call:
            self.on_call(len(self.prompts))
        return self.queue[schema].pop(0), True


def finished_run(monkeypatch, run_id="r1", **canned):
    """A battle run that ended 'approved', with the town hall stored like the API route does."""
    fake = Canned(plans=[GOOD_PLAN], critiques=[critique("approve")], **canned)
    monkeypatch.setattr(llm, "generate", fake)
    db.save_scout(make_scout_map())
    db.create_run(
        {
            "id": run_id,
            "kind": "battle",
            "scout_id": "s1",
            "player_tag": "#2PP",
            "town_hall": 10,
            "status": "running",
            "round": 0,
        }
    )
    graph.run_graph(
        run_id,
        start={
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
        },
    )
    return fake


# ---- WebSocket ----


def test_websocket_sends_past_events_then_new_ones(env, monkeypatch):
    finished_run(monkeypatch)
    past = db.list_events("r1")
    with client.websocket_connect("/ws/runs/r1") as ws:
        assert [ws.receive_json()["id"] for _ in past] == [e["id"] for e in past]
        threading.Timer(0.1, lambda: events.emit("r1", "System", "ping", "later", {})).start()
        assert ws.receive_json()["type"] == "ping"  # arrived after the connection was open


def test_websocket_unknown_run_is_closed(env):
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws/runs/nope") as ws:
        ws.receive_json()


# ---- pause / resume ----


def test_pause_stops_before_the_next_node_and_resume_continues(env, monkeypatch):
    # the user presses pause while the Strategist's model call is running (call 1)
    fake = Canned(
        plans=[GOOD_PLAN],
        critiques=[critique("approve")],
        on_call=lambda n: n == 1 and db.update_run("r1", pause_requested=True),
    )
    monkeypatch.setattr(llm, "generate", fake)
    db.create_run({"id": "r1", "kind": "battle", "status": "running", "round": 0})
    graph.run_graph(
        "r1",
        start={
            "run_id": "r1",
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
    run = db.get_run("r1")
    assert (
        run["status"] == "paused"
        and run["plan"]
        and "validator_errors" not in run
        and "verdict" not in run
    )  # drafted, validation not started
    assert [e["type"] for e in db.list_events("r1")][-1] == "paused"

    assert (
        client.post("/runs/r1/resume").json()["status"] == "running"
    )  # no body needed for a pause
    run = db.get_run("r1")
    assert run["status"] == "approved" and run["pause_requested"] is False
    types = [e["type"] for e in db.list_events("r1")]
    assert types.count("paused") == 1 and "resumed" in types and types[-1] == "briefing"


def test_pause_only_for_running_runs(env, monkeypatch):
    finished_run(monkeypatch)
    assert client.post("/runs/r1/pause").status_code == 409
    assert client.post("/runs/nope/pause").status_code == 404
    assert client.post("/runs/r1/resume").status_code == 409
    db.update_run("r1", status="running")
    assert client.post("/runs/r1/pause").json()["status"] == "pausing"
    assert db.get_run("r1")["pause_requested"] is True


# ---- override ----


def test_override_goes_back_through_validators_and_critic(env, monkeypatch):
    finished_run(monkeypatch)
    # side 6 is not one of the Scout's entry zones -> validator error -> the human is asked, not the Strategist
    fake = Canned(critiques=[critique("approve")])
    monkeypatch.setattr(llm, "generate", fake)
    r = client.post(
        "/runs/r1/override",
        json={"field": "entry_side", "value": "6", "note": "I prefer the south"},
    )
    assert r.status_code == 200
    run = db.get_run("r1")
    assert run["plan"]["entry_side"] == "6"
    assert run["status"] == "awaiting_human"
    assert any(e["field"] == "entry_side" for e in run["validator_errors"])
    assert Plan not in [
        s for s, _ in fake.prompts
    ]  # the Strategist was not asked to rewrite the human's edit
    assert Critique in [s for s, _ in fake.prompts]
    types = [e["type"] for e in db.list_events("r1")]
    assert "override" in types and types.index("override") < len(types) - 1

    # the human can then accept it
    monkeypatch.setattr(llm, "generate", Canned())
    client.post("/runs/r1/resume", json={"decision": "accept"})
    assert db.get_run("r1")["status"] == "accepted_with_issues"


def test_valid_override_is_approved(env, monkeypatch):
    finished_run(monkeypatch)
    monkeypatch.setattr(llm, "generate", Canned(critiques=[critique("approve")]))
    steps = [{"second": 0, "text": "Go", "box_id": "a"}]
    assert (
        client.post("/runs/r1/override", json={"field": "steps", "value": steps}).status_code == 200
    )
    run = db.get_run("r1")
    assert (
        run["status"] == "approved" and run["plan"]["steps"] == steps and run["briefing"] == LINES
    )


def test_override_input_is_validated(env, monkeypatch):
    finished_run(monkeypatch)
    assert client.post("/runs/r1/override", json={"field": "color", "value": 1}).status_code == 400
    assert (
        client.post("/runs/r1/override", json={"field": "answers", "value": []}).status_code == 400
    )
    assert (
        client.post("/runs/r1/override", json={"field": "entry_side", "value": "7"}).status_code
        == 400
    )
    assert (
        client.post("/runs/nope/override", json={"field": "steps", "value": []}).status_code == 404
    )
    db.update_run("r1", status="running")
    assert client.post("/runs/r1/override", json={"field": "steps", "value": []}).status_code == 409


def test_override_on_a_run_waiting_for_the_human(env, monkeypatch):
    monkeypatch.setattr(
        llm, "generate", Canned(plans=[BAD_PLAN] * 3, critiques=[critique("revise", [HIGH])] * 3)
    )
    start([BAD_PLAN] * 3, [critique("revise", [HIGH])] * 3, monkeypatch)
    assert db.get_run("r1")["status"] == "awaiting_human"
    monkeypatch.setattr(llm, "generate", Canned(critiques=[critique("approve")]))
    client.post("/runs/r1/override", json={"field": "army", "value": GOOD_PLAN["army"]})
    assert db.get_run("r1")["status"] == "approved"


def test_village_override_rebuilds_the_schedule(env, monkeypatch):
    monkeypatch.setattr(
        llm,
        "generate",
        Canned(
            rankings=[VillageRanking(ranking=RANK, answers=[])], critiques=[critique("approve")]
        ),
    )
    db.create_run({"id": "v1", "kind": "village", "status": "running", "round": 0})
    graph.run_graph("v1", start=village_state("v1"))
    assert [ln["name"] for ln in db.get_run("v1")["schedule"]["lanes"]] == [
        "Barbarian King",
        "Laboratory",
    ]

    monkeypatch.setattr(llm, "generate", Canned(critiques=[critique("approve")]))
    only_lab = [RankedItem(key="lab:Barbarian", reason="I want the lab first.").model_dump()]
    assert (
        client.post("/runs/v1/override", json={"field": "ranking", "value": only_lab}).status_code
        == 200
    )
    run = db.get_run("v1")
    assert run["status"] == "approved" and [ln["name"] for ln in run["schedule"]["lanes"]] == [
        "Laboratory"
    ]
    assert client.post("/runs/v1/override", json={"field": "steps", "value": []}).status_code == 400


# ---- outcome, lessons, memory ----


def test_outcome_writes_a_lesson_and_memory_returns_it(env, monkeypatch):
    finished_run(monkeypatch)
    monkeypatch.setattr(
        llm,
        "generate",
        Canned(lessons=["Entering at 3 o'clock with the funnel on top gave 2 stars."]),
    )
    r = client.post("/runs/r1/outcome", json={"stars": 2, "destruction": 71.5})
    assert r.status_code == 200 and r.json()["lesson"].startswith("Entering at 3")
    assert db.list_events("r1")[-1]["type"] == "lesson"
    assert client.get("/runs/r1").json()["outcome"] == {
        "id": 1,
        "run_id": "r1",
        "stars": 2,
        "destruction": 71.5,
        "source": "manual",
    }

    lessons = client.get("/memory").json()["lessons"]
    assert [x["text"] for x in lessons] == [
        "Entering at 3 o'clock with the funnel on top gave 2 stars."
    ] and lessons[0]["town_hall"] == 10
    assert client.get("/memory?town_hall=11").json()["lessons"] == []
    assert (
        client.post("/runs/r1/outcome", json={"stars": 1, "destruction": 10}).status_code == 409
    )  # one outcome per run


def test_outcome_can_come_from_the_current_war(env, monkeypatch):
    finished_run(monkeypatch)

    async def fake_attack(clan_tag, player_tag):
        assert player_tag == "#2PP"
        return {"stars": 3, "destruction": 100.0}

    monkeypatch.setattr(runs_route, "fetch_player_attack", fake_attack)
    monkeypatch.setattr(llm, "generate", Canned(lessons=["Three stars."]))
    assert (
        client.post("/runs/r1/outcome", json={"from_war": True}).status_code == 400
    )  # needs clan_tag
    r = client.post("/runs/r1/outcome", json={"from_war": True, "clan_tag": "#8PYL"})
    assert r.status_code == 200
    assert memory.get_outcome("r1")["source"] == "api"


def test_outcome_input_and_state_are_validated(env, monkeypatch):
    finished_run(monkeypatch)
    assert client.post("/runs/r1/outcome", json={"stars": 4, "destruction": 50}).status_code == 422
    assert client.post("/runs/r1/outcome", json={"stars": 2}).status_code == 400
    db.update_run("r1", status="rejected")
    assert client.post("/runs/r1/outcome", json={"stars": 2, "destruction": 50}).status_code == 409


def test_bad_lesson_falls_back_to_a_plain_line(env, monkeypatch):
    finished_run(monkeypatch)
    monkeypatch.setattr(
        llm, "generate", Canned(lessons=["The traps on the left killed the funnel."])
    )
    text = client.post("/runs/r1/outcome", json={"stars": 1, "destruction": 40}).json()["lesson"]
    assert "traps" not in text and "Unknown" in text and "1 star" in text


def test_last_three_lessons_for_the_same_town_hall_reach_the_prompts(env, monkeypatch):
    for i, th in enumerate([10, 10, 10, 10, 11], 1):
        oid = memory.save_outcome(f"old{i}", 1, 10, "manual")
        memory.add_lesson(f"old{i}", th, f"lesson {i}", oid)
    assert memory.lesson_texts(10) == [
        "lesson 4",
        "lesson 3",
        "lesson 2",
    ]  # newest first, same Town Hall only

    async def fake_village(tag):
        return VILLAGE

    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    fake = Canned(plans=[GOOD_PLAN], critiques=[critique("approve")])
    monkeypatch.setattr(llm, "generate", fake)
    db.save_scout(make_scout_map())
    client.post("/runs/battle", json={"scout_id": "s1", "player_tag": "#2PP"})
    strategist_prompt = next(p for s, p in fake.prompts if s is Plan)
    assert "lesson 4" in strategist_prompt and "lesson 2" in strategist_prompt
    assert "lesson 1" not in strategist_prompt and "lesson 5" not in strategist_prompt

    # village runs: same lessons go to the Village Optimizer
    async def fake_wars(tag):
        return [], "none"

    monkeypatch.setattr(runs_route, "fetch_war_windows", fake_wars)
    monkeypatch.setattr(runs_route, "load_rules", lambda: RULES)
    from tests.test_village import VILLAGE as V_VILLAGE

    monkeypatch.setattr(runs_route, "fetch_village_state", lambda tag: _async(V_VILLAGE))
    fake2 = Canned(
        rankings=[VillageRanking(ranking=RANK, answers=[])], critiques=[critique("approve")]
    )
    monkeypatch.setattr(llm, "generate", fake2)
    client.post("/runs/village", json={"player_tag": "#2PP", "clan_tag": "#8PYL"})
    optimizer_prompt = next(p for s, p in fake2.prompts if s is VillageRanking)
    assert "lesson 4" not in optimizer_prompt  # village fixture is Town Hall 99: no lessons there
    memory.add_lesson("old9", 99, "lesson 9", memory.save_outcome("old9", 1, 1, "manual"))
    fake3 = Canned(
        rankings=[VillageRanking(ranking=RANK, answers=[])], critiques=[critique("approve")]
    )
    monkeypatch.setattr(llm, "generate", fake3)
    client.post("/runs/village", json={"player_tag": "#2PP", "clan_tag": "#8PYL"})
    assert "lesson 9" in next(p for s, p in fake3.prompts if s is VillageRanking)


async def _async(value):
    return value

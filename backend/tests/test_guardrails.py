import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app import db, llm, memory, rules
from app.checks.rules_check import check_run
from app.council import graph
from app.main import app
from app.routes import runs as runs_route

client = TestClient(app)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(rules, "RULES_FILE", tmp_path / "rules.json")
    monkeypatch.setattr(graph, "_graphs", {})
    for key in llm.usage:
        monkeypatch.setitem(llm.usage, key, 0)
    return tmp_path


# ---- the rules file ----


def test_rules_defaults_save_and_validate(env):
    assert rules.load() == rules.DEFAULTS  # no file yet
    saved = rules.save({**rules.DEFAULTS, "priority_mode": "offense", "max_calls_per_run": 5})
    assert (
        saved["priority_mode"] == "offense"
        and json.loads((env / "rules.json").read_text(encoding="utf-8"))["max_calls_per_run"] == 5
    )
    assert rules.load()["max_calls_per_run"] == 5
    for bad in (
        {"priority_mode": "attack"},
        {"max_calls_per_run": 0},
        {"max_calls_per_run": True},
        {"max_tokens_per_run": 5},
        {"heroes_ready_hours_before_war": 999},
        {"max_calls_per_day": "x"},
    ):
        with pytest.raises(rules.RulesError):
            rules.save({**rules.DEFAULTS, **bad})
    (env / "rules.json").write_text("{broken", encoding="utf-8")
    assert rules.load() == rules.DEFAULTS  # a broken file falls back to the defaults


def test_rules_api(env):
    body = client.get("/rules").json()
    assert (
        body["rules"] == rules.DEFAULTS
        and body["modes"] == ["offense", "defense", "balanced"]
        and body["price_table_set"] is False
    )
    new = {**rules.DEFAULTS, "priority_mode": "defense", "max_calls_per_day": 7}
    assert (
        client.put("/rules", json=new).json()["rules"]["max_calls_per_day"] == 7
        and rules.load()["priority_mode"] == "defense"
    )
    assert (
        client.put("/rules", json={**new, "priority_mode": "nope"})
        .json()["detail"]
        .startswith("Priority must be one of")
    )
    assert client.put("/rules", json={**new, "max_calls_per_run": 0}).status_code == 400


CANDS = [
    {"key": "building:1", "lane": "builder", "name": "Cannon"},
    {"key": "building:2", "lane": "builder", "name": "Gold Storage"},
    {"key": "hero:King", "lane": "hero", "name": "Barbarian King"},
    {"key": "lab:Giant", "lane": "lab", "name": "Giant"},
]


def test_priority_mode_orders_the_candidates():
    assert rules.priority_names("offense", CANDS) == [
        "Barbarian King",
        "Giant",
        "Gold Storage",
        "Cannon",
    ]  # defenses last
    assert rules.priority_names("defense", CANDS)[0] == "Cannon"
    assert rules.priority_names("balanced", CANDS) == [
        "Barbarian King",
        "Cannon",
        "Giant",
        "Gold Storage",
    ]


def test_priority_violations():
    ranking = [{"key": "building:1"}, {"key": "hero:King"}]  # a Cannon ahead of the King
    assert rules.priority_violations("offense", ranking, CANDS) == [
        "Cannon is ranked before Barbarian King"
    ]
    assert rules.priority_violations("defense", ranking, CANDS) == []


# ---- budgets, in the one place that calls the model ----


class Answer(BaseModel):
    text: str


class FakeGenai:
    """Stands in for google-genai: returns the same JSON and reports token usage."""

    def __init__(self, calls):
        self.calls = calls
        self.models = SimpleNamespace(generate_content=self.generate_content)

    def generate_content(self, **kwargs):
        self.calls.append(1)
        return SimpleNamespace(
            text='{"text": "ok"}',
            usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=40),
        )


@pytest.fixture
def live(env, monkeypatch):
    calls = []
    monkeypatch.setattr(llm, "REPLAY_DIR", env / "replay")
    monkeypatch.setattr(llm.genai, "Client", lambda api_key, http_options=None: FakeGenai(calls))
    monkeypatch.setattr(llm.settings, "gemini_api_key", "key")
    monkeypatch.setattr(llm.settings, "replay", False)
    return calls


def ask(n):
    return llm.generate(model="m", prompt=f"question {n}", schema=Answer)


def test_per_run_call_cap_stops_the_run(live):
    rules.save({**rules.DEFAULTS, "max_calls_per_run": 2})
    with llm.run_context("r1"):
        ask(1)
        ask(2)
        with pytest.raises(llm.BudgetError) as e:
            ask(3)
    assert (
        e.value.kind == "run_calls"
        and "limit of 2 model calls" in str(e.value)
        and "Rules" in str(e.value)
        and len(live) == 2
    )
    with llm.run_context("r2"):  # another run has its own count
        ask(4)


def test_per_run_token_cap(live):
    rules.save({**rules.DEFAULTS, "max_tokens_per_run": 1000})
    with llm.run_context("r1"):
        for n in range(7):  # 140 tokens per call: 7 calls = 980, still under
            ask(n)
        ask(8)  # 1120 now
        with pytest.raises(llm.BudgetError) as e:
            ask(9)
    assert (
        e.value.kind == "run_tokens"
        and db.run_usage("r1")["input_tokens"] == 800
        and db.run_usage("r1")["output_tokens"] == 320
    )


def test_per_day_cap_counts_every_run(live):
    rules.save({**rules.DEFAULTS, "max_calls_per_day": 3})
    for n, run in enumerate(("a", "b", "c")):
        with llm.run_context(run):
            ask(n)
    with llm.run_context("d"), pytest.raises(llm.BudgetError) as e:
        ask(9)
    assert e.value.kind == "day_calls" and db.calls_today() == 3


def test_replay_works_without_calls_and_does_not_count_against_caps(live):
    with llm.run_context("r1"):
        ask(1)  # recorded live
    rules.save(
        {**rules.DEFAULTS, "max_calls_per_run": 1, "max_calls_per_day": 1}
    )  # both caps are now used up
    llm.settings.replay = True
    with llm.run_context("r1"):
        parsed, replayed = ask(1)  # the recording is served: no model call, no budget error
    assert replayed is True and parsed.text == "ok" and len(live) == 1
    assert db.run_usage("r1")["replayed_calls"] == 1 and db.run_usage("r1")["live_calls"] == 1
    with pytest.raises(llm.LLMError, match="Replay mode is on and no recorded response"):
        ask(2)  # nothing recorded for this one: a friendly error, not a crash
    assert client.get("/usage").json()["blocked"] is True  # the day cap is used up


def test_a_budget_stop_shows_up_on_the_run_and_in_the_feed(env, monkeypatch):
    def over_budget(**kwargs):
        raise llm.BudgetError(
            "run_calls",
            "This run used its limit of 2 model calls. Raise the limit in Rules and start it again.",
        )

    monkeypatch.setattr(llm, "generate", over_budget)
    db.create_run(
        {
            "id": "b1",
            "kind": "battle",
            "status": "running",
            "round": 0,
            "scout_id": "s",
            "player_tag": "#P",
            "town_hall": 10,
        }
    )
    graph.run_graph(
        "b1",
        start={
            "run_id": "b1",
            "scout_map": {"items": [], "side_counts": {}, "weak_points": []},
            "village": {"units": [], "heroes": []},
            "strategies": "",
            "lessons": [],
            "round": 0,
            "live_calls": 0,
            "validator_errors": [],
            "warnings": [],
            "objections": [],
        },
    )
    run = db.get_run("b1")
    assert (
        run["status"] == "failed"
        and run["budget_stop"]["kind"] == "run_calls"
        and "Raise the limit in Rules" in run["budget_stop"]["message"]
    )
    assert [e["type"] for e in db.list_events("b1")][-1] == "budget_stop"


def test_usage_shows_cost_only_with_a_price_table(env, monkeypatch):
    llm.usage["input_tokens"], llm.usage["output_tokens"] = 2_000_000, 1_000_000
    assert client.get("/usage").json()["estimated_cost"] is None
    monkeypatch.setattr(llm.settings, "price_input_per_mtok", 1.0)
    assert client.get("/usage").json()["estimated_cost"] is None  # both prices are needed
    monkeypatch.setattr(llm.settings, "price_output_per_mtok", 3.0)
    assert client.get("/usage").json()["estimated_cost"] == {"amount": 5.0, "currency": "USD"}


# ---- memory chip ----


def test_the_feed_says_which_lessons_a_run_uses(env, monkeypatch):
    oid = memory.save_outcome("old", 2, 80.0, "manual")
    memory.add_lesson("old", 10, "Bring more Wizards to the left.", oid)

    async def fake_village(tag):
        return {"player_tag": "#2PP", "name": "T", "town_hall": 10, "units": [], "heroes": []}

    db.save_scout(
        {
            "id": "s1",
            "status": "confirmed",
            "town_hall": 10,
            "items": [],
            "side_counts": {},
            "weak_points": [],
            "flags": [],
        }
    )
    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    seen = {}
    monkeypatch.setattr(runs_route, "run_graph", lambda run_id, start=None, *a: seen.update(start))
    run_id = client.post("/runs/battle", json={"scout_id": "s1", "player_tag": "#2PP"}).json()[
        "run_id"
    ]
    memory_events = [e for e in db.list_events(run_id) if e["type"] == "memory"]
    assert len(memory_events) == 1 and memory_events[0]["data"]["lessons"] == [
        {"id": 1, "text": "Bring more Wizards to the left."}
    ]
    assert "#1" in memory_events[0]["text"] and seen["lessons"] == [
        "Bring more Wizards to the left."
    ]


# ---- rules check ----


def usage(calls=0, tokens=0):
    return {"live_calls": calls, "input_tokens": tokens, "output_tokens": 0, "replayed_calls": 0}


def test_battle_plan_rules_check(env):
    run = {"kind": "battle", "plan": {"hero_timing": [{"hero": "Barbarian King"}]}}
    ok = check_run(
        run,
        {"heroes": [{"name": "Barbarian King", "upgrading": False}]},
        [],
        rules.DEFAULTS,
        usage(),
        0,
    )
    assert ok["status"] == "passed" and {r["rule"]: r["status"] for r in ok["rules"]} == {
        "priority": "na",
        "heroes": "passed",
        "calls_run": "passed",
        "tokens_run": "passed",
        "calls_day": "passed",
    }
    blocked = check_run(
        run,
        {"heroes": [{"name": "Barbarian King", "upgrading": True}]},
        [],
        rules.DEFAULTS,
        usage(),
        0,
    )
    assert (
        blocked["status"] == "blocked"
        and "Upgrading: Barbarian King"
        in next(r for r in blocked["rules"] if r["rule"] == "heroes")["detail"]
    )
    unknown = check_run(
        run,
        {"heroes": [{"name": "Barbarian King", "upgrading": None}]},
        [],
        rules.DEFAULTS,
        usage(),
        0,
    )
    assert unknown["status"] == "unknown"


def test_budget_rules_turn_blocked_when_used_up():
    r = {**rules.DEFAULTS, "max_calls_per_run": 3}
    out = check_run(
        {"kind": "battle", "plan": {"hero_timing": []}}, {"heroes": []}, [], r, usage(calls=3), 0
    )
    assert (
        out["status"] == "blocked"
        and next(x for x in out["rules"] if x["rule"] == "calls_run")["detail"]
        == "3 of 3 calls used."
    )


def test_village_plan_rules_check_uses_the_scheduler_and_the_priority_mode():
    schedule = {
        "rule_checks": [
            {
                "rule": "hero_lock",
                "ok": True,
                "detail": "No hero upgrade running within 12 h before a war start.",
            }
        ]
    }
    bad = {
        "kind": "village",
        "ranking": [{"key": "building:1"}, {"key": "hero:King"}],
        "schedule": schedule,
        "priority_source": "mode",
    }
    out = check_run(bad, None, CANDS, {**rules.DEFAULTS, "priority_mode": "offense"}, usage(), 0)
    by = {r["rule"]: r for r in out["rules"]}
    assert (
        by["priority"]["status"] == "blocked"
        and by["heroes"]["status"] == "passed"
        and out["status"] == "blocked"
    )
    file_list = check_run(
        {**bad, "priority_source": "file"}, None, CANDS, rules.DEFAULTS, usage(), 0
    )
    assert next(r for r in file_list["rules"] if r["rule"] == "priority")["status"] == "na"


def test_run_payload_carries_the_rules_check_and_usage(env):
    db.create_run(
        {
            "id": "b1",
            "kind": "battle",
            "status": "approved",
            "round": 0,
            "player_tag": "#P",
            "plan": {"hero_timing": []},
        }
    )
    db.log_call("b1", False, 10, 5)
    body = client.get("/runs/b1").json()
    assert body["usage"] == {
        "live_calls": 1,
        "replayed_calls": 0,
        "input_tokens": 10,
        "output_tokens": 5,
    }
    assert (
        body["rules_check"]["status"] in ("passed", "unknown")
        and len(body["rules_check"]["rules"]) == 5
    )


def test_village_run_gets_its_order_from_the_priority_mode_when_no_custom_list(env, monkeypatch):
    from tests.test_village import VILLAGE

    async def fake_village(tag):
        return VILLAGE

    async def fake_wars(tag):
        return [], "none"

    seen = {}
    rules.save({**rules.DEFAULTS, "priority_mode": "offense"})
    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    monkeypatch.setattr(runs_route, "fetch_war_windows", fake_wars)
    monkeypatch.setattr(
        runs_route,
        "load_rules",
        lambda: {
            "horizon_days": 7,
            "heroes_ready_hours_before_war": 12,
            "storage_near_full_pct": 90,
            "priority": [],
        },
    )
    monkeypatch.setattr(runs_route, "run_graph", lambda run_id, start=None, *a: seen.update(start))
    run_id = client.post("/runs/village", json={"player_tag": "#2PP", "clan_tag": "#8PYL"}).json()[
        "run_id"
    ]
    assert (
        seen["rules"]["priority"][0] == "Barbarian King"
        and db.get_run(run_id)["priority_source"] == "mode"
    )

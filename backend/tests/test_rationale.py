"""Every model step in the live feed carries a short plain-English rationale, as a field the agent fills in."""

import pytest

from app import db, llm
from app.agents.script import build_attack_script
from app.agents.scout import ALLOWED_LABELS
from app.checks.scout_counts import build_scout_view
from app.council import graph
from app.council.state import Critique, Plan, VillageRanking
from tests import test_benchmark as bench
from tests import test_script as scripts
from tests.test_village import RANK, VILLAGE, village_state


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(graph, "_graphs", {})


def test_battle_events_carry_the_rationale(env, monkeypatch):
    def fake(*, model, prompt, schema, image=None):
        out, replayed = bench.fake_generate(model=model, prompt=prompt, schema=schema, image=image)
        if schema is Plan:
            out = out.model_copy(update={"rationale": "The bottom has the fewest defenses."})
        if schema is Critique:
            out = out.model_copy(update={"rationale": "The plan fits the scout counts."})
        return out, replayed

    monkeypatch.setattr(llm, "generate", fake)
    scout = {"id": "s", "items": [], "side_counts": {}, "weak_points": []}
    db.create_run(
        {
            "id": "b1",
            "kind": "battle",
            "status": "running",
            "round": 0,
            "player_tag": "#P",
            "town_hall": 10,
            "scout_id": "s",
        }
    )
    # a tiny real map so the validators have something to check
    view = build_scout_view([i.model_dump() for i in (bench.TH, bench.CANNON)], ALLOWED_LABELS, 10)
    wp = {
        "title": "Open",
        "entry_zone": "3",
        "reason": "none",
        "box_ids": ["a"],
        "cited_counts": [{"side": "3", "total": 0}],
    }
    scout = {"id": "s", **view, "weak_points": [wp], "status": "confirmed"}
    graph.run_graph(
        "b1",
        start={
            "run_id": "b1",
            "scout_map": scout,
            "village": bench.VILLAGE,
            "strategies": "",
            "lessons": [],
            "round": 0,
            "live_calls": 0,
            "validator_errors": [],
            "warnings": [],
            "objections": [],
        },
    )
    events = db.list_events("b1")
    plans = [e for e in events if e["type"] == "plan"]
    verdicts = [e for e in events if e["type"] == "verdict"]
    assert plans and plans[0]["data"]["plan"]["rationale"] == "The bottom has the fewest defenses."
    assert verdicts and verdicts[-1]["data"]["rationale"] == "The plan fits the scout counts."


def test_village_ranking_event_carries_the_rationale(env, monkeypatch):
    queue = {
        VillageRanking: [
            VillageRanking(
                ranking=RANK, answers=[], rationale="Your priority list puts the King first."
            )
        ],
        Critique: [
            Critique(
                objections=[], verdict="approve", rationale="No war is known, so nothing conflicts."
            )
        ],
    }
    monkeypatch.setattr(
        llm, "generate", lambda *, model, prompt, schema, image=None: (queue[schema].pop(0), True)
    )
    db.save_village_state(VILLAGE)
    db.create_run(
        {"id": "v1", "kind": "village", "status": "running", "round": 0, "player_tag": "#2PP"}
    )
    graph.run_graph("v1", start=village_state("v1"))
    events = db.list_events("v1")
    assert (
        next(e for e in events if e["type"] == "ranking")["data"]["rationale"]
        == "Your priority list puts the King first."
    )
    assert (
        next(e for e in events if e["type"] == "verdict")["data"]["rationale"]
        == "No war is known, so nothing conflicts."
    )


def test_script_events_carry_the_rationale(tmp_path, monkeypatch):
    scripts.setup_run(tmp_path, monkeypatch)
    d = scripts.draft().model_copy(update={"rationale": "Funnel first, then the push."})

    def fake(*, model, prompt, schema, image=None):
        if schema is scripts.ScriptDraft:
            return d, False
        return Critique(
            objections=[], verdict="approve", rationale="Timing and pathing look sound."
        ), False

    monkeypatch.setattr(llm, "generate", fake)
    build_attack_script("r1")
    events = db.list_events("r1")
    assert (
        next(e for e in events if e["type"] == "verdict")["data"]["rationale"]
        == "Timing and pathing look sound."
    )
    assert (
        next(e for e in events if e["type"] == "script")["data"]["rationale"]
        == "Funnel first, then the push."
    )


def test_prompts_ask_for_the_rationale():
    from app.agents.strategist import load_prompt

    for name in (
        "strategist",
        "critic",
        "village_optimizer",
        "critic_village",
        "strategist_script",
        "critic_script",
    ):
        assert '"rationale"' in load_prompt(
            name
        ) and "not your step-by-step thinking" in load_prompt(name)

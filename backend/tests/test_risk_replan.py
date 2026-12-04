"""Risk factors and the re-planner on a synthetic 1000 x 1000 px map: Town Hall 80 px wide / 4 tiles = 20 px per tile,
Lightning radius 2 tiles = 40 px."""

import pytest
from fastapi.testclient import TestClient

from app import db, llm
from app.checks.risk import (
    compute_risk,
    entry_side_factor,
    heroes_factor,
    objections_factor,
    spell_coverage_factor,
    validator_factor,
)
from app.council.state import Critique, Objection
from app.main import app
from app.replan import Replan, ReplanAction, UsedSoFar, remaining, validate_replan
from app.routes import runs as runs_route

client = TestClient(app)


def item(item_id, label, cx, cy, size=20):
    h = size / 2
    return {
        "id": item_id,
        "label": label,
        "box_2d": [cy - h, cx - h, cy + h, cx + h],
        "confidence": 0.9,
        "side": None,
    }


def scout(counts=(1, 0, 3, 2)):
    items = [
        item("th", "Town Hall", 500, 500, 80),
        item("a", "Cannon", 100, 100),
        item("b", "Mortar", 120, 100),
        item("c", "Cannon", 800, 800),
    ]
    return {
        "id": "s1",
        "items": items,
        "image_size": [1000, 1000],
        "weak_points": [{"entry_zone": "3"}],
        "side_counts": {
            s: {"total": n, "by_label": {}}
            for s, n in zip(("12", "3", "6", "9"), counts, strict=False)
        },
    }


def plan(**over):
    base = {
        "army": [{"unit": "Barbarian", "count": 1}],
        "spells": [
            {"unit": "Lightning Spell", "count": 2},
            {"unit": "Earthquake Spell", "count": 1},
        ],
        "siege_machine": "",
        "clan_castle_request": [],
        "entry_side": "3",
        "funnel_targets": [{"box_id": "a", "note": ""}, {"box_id": "b", "note": ""}],
        "spell_placements": [{"spell": "Lightning Spell", "box_id": "a", "note": ""}],
        "hero_timing": [{"hero": "Barbarian King", "ability_second": 10, "note": ""}],
        "steps": [{"second": 0, "text": "go", "box_id": "a"}],
        "answers": [],
    }
    return {**base, **over}


# ---- risk factors ----


def test_entry_side_factor_ranks_the_side_against_the_others():
    assert (
        entry_side_factor(plan(entry_side="3"), scout())["points"] == 0
    )  # 3 o'clock has 0: the fewest
    assert (
        entry_side_factor(plan(entry_side="6"), scout())["points"] == 2
    )  # 6 o'clock has 3: the most
    f = entry_side_factor(plan(entry_side="9"), scout())
    assert f["points"] == 1 and f["value"] == "2"
    assert entry_side_factor(plan(), {"side_counts": {}})["unknown"] is True


def test_spell_coverage_counts_targets_inside_the_spell_radius():
    both = spell_coverage_factor(
        plan(), scout()
    )  # Lightning on a covers b (20 px away, radius 40) too
    assert both["value"] == "2 of 2" and both["points"] == 0
    half = spell_coverage_factor(
        plan(funnel_targets=[{"box_id": "a", "note": ""}, {"box_id": "c", "note": ""}]), scout()
    )
    assert half["value"] == "1 of 2" and half["points"] == 1
    none = spell_coverage_factor(plan(funnel_targets=[{"box_id": "c", "note": ""}]), scout())
    assert none["value"] == "0 of 1" and none["points"] == 2
    assert spell_coverage_factor(plan(funnel_targets=[]), scout())["unknown"] is True


def test_spell_with_unknown_radius_only_covers_its_own_box():
    f = spell_coverage_factor(
        plan(spell_placements=[{"spell": "Mystery Spell", "box_id": "a", "note": ""}]), scout()
    )
    assert f["value"] == "1 of 2" and "Unknown" in f["detail"]


def test_heroes_factor():
    ok = [{"name": "Barbarian King", "upgrading": False}]
    assert heroes_factor({"heroes": ok})["points"] == 0
    assert (
        heroes_factor({"heroes": [*ok, {"name": "Archer Queen", "upgrading": None}]})["points"] == 1
    )
    assert (
        heroes_factor({"heroes": [*ok, {"name": "Archer Queen", "upgrading": True}]})["points"] == 2
    )
    assert heroes_factor({"heroes": []})["points"] == 2


def test_validator_and_objection_factors():
    assert validator_factor([], [])["points"] == 0
    assert validator_factor([], ["capacity Unknown"])["points"] == 1
    assert validator_factor([{"field": "army", "text": "x"}], [])["points"] == 2
    assert (
        objections_factor([{"severity": "medium"}, {"severity": "low"}])["points"] == 0
    )  # only high counts
    assert objections_factor([{"severity": "high"}])["points"] == 2


def test_total_level_and_disclaimer():
    village = {"heroes": [{"name": "Barbarian King", "upgrading": False}]}
    calm = compute_risk(plan(), scout(), village, [], [], [])
    assert calm["points"] == 0 and calm["level"] == "Low" and calm["max_points"] == 10
    assert calm["disclaimer"] == "Heuristic score, not a win probability"
    bad = compute_risk(
        plan(entry_side="6", funnel_targets=[{"box_id": "c", "note": ""}]),
        scout(),
        {"heroes": []},
        [{"field": "army", "text": "x"}],
        [],
        [{"severity": "high"}],
    )
    assert bad["points"] == 10 and bad["level"] == "High"
    assert all(f["rule"] for f in bad["factors"])  # every factor states its rule


def test_what_if_changes_the_entry_side_factor():
    village = {"heroes": [{"name": "Barbarian King", "upgrading": False}]}
    before = compute_risk(plan(entry_side="3"), scout(), village, [], [], [])
    after = compute_risk(plan(entry_side="6"), scout(), village, [], [], [])
    changed = {
        a["id"]: (b["points"], a["points"])
        for b, a in zip(before["factors"], after["factors"], strict=False)
        if b["points"] != a["points"]
    }
    assert changed == {"entry_side": (0, 2)}


def test_override_keeps_the_risk_before(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(
        runs_route, "run_graph", lambda *a, **k: None
    )  # the re-check itself is covered by the council tests
    risk = {"level": "Low", "points": 0, "factors": []}
    db.create_run(
        {
            "id": "r1",
            "scout_id": "s1",
            "player_tag": "#P",
            "town_hall": 10,
            "status": "approved",
            "round": 0,
            "kind": "battle",
            "plan": plan(),
            "risk": risk,
        }
    )
    assert (
        client.post("/runs/r1/override", json={"field": "entry_side", "value": "6"}).status_code
        == 200
    )
    run = db.get_run("r1")
    assert (
        run["risk_before"] == risk
        and run["what_if"] == {"field": "entry_side", "value": "6"}
        and run["plan"]["entry_side"] == "6"
    )


# ---- re-planner ----


def test_remaining_spells_and_heroes():
    spells, heroes = remaining(
        plan(), UsedSoFar(spells=[{"unit": "Lightning Spell", "count": 1}], heroes_dead=[])
    )
    assert spells == {"Lightning Spell": 1, "Earthquake Spell": 1} and heroes == ["Barbarian King"]
    spells, heroes = remaining(
        plan(),
        UsedSoFar(
            spells=[{"unit": "Earthquake Spell", "count": 1}], heroes_dead=["Barbarian King"]
        ),
    )
    assert spells == {"Lightning Spell": 2} and heroes == []
    from app.replan import ReplanError

    for bad in (
        UsedSoFar(spells=[{"unit": "Freeze Spell", "count": 1}]),
        UsedSoFar(spells=[{"unit": "Lightning Spell", "count": 3}]),
        UsedSoFar(heroes_dead=["Grand Warden"]),
    ):
        with pytest.raises(ReplanError):
            remaining(plan(), bad)


def test_validate_replan_enforces_what_is_left():
    ok = Replan(
        summary="s", actions=[ReplanAction(text="cast", spell="Lightning Spell", box_id="a")]
    )
    assert validate_replan(ok, {"Lightning Spell": 1}, ["Barbarian King"], {"a"}) == []
    bad = Replan(
        summary="s",
        actions=[
            ReplanAction(text="x", spell="Lightning Spell"),
            ReplanAction(text="y", spell="Lightning Spell"),  # 2 cast, 1 left
            ReplanAction(text="z", spell="Freeze Spell"),
            ReplanAction(text="h", hero="Archer Queen"),
            ReplanAction(text="t", box_id="zzz"),
        ],
    )
    texts = " | ".join(
        e["text"] for e in validate_replan(bad, {"Lightning Spell": 1}, ["Barbarian King"], {"a"})
    )
    assert (
        "2 Lightning Spell cast, but only 1 left" in texts
        and "Freeze Spell" in texts
        and "Archer Queen" in texts
        and '"zzz"' in texts
    )


def make_fake(calls):
    def fake(*, model, prompt, schema, image=None):
        calls.append(schema.__name__)
        if schema is Replan:
            if (
                '"previous_suggestion":' not in prompt
            ):  # first try breaks a rule: a spell that is not left
                return Replan(
                    summary="try", actions=[ReplanAction(text="cast", spell="Freeze Spell")]
                ), False
            return Replan(
                summary="Hold the Earthquake for the new defense.",
                actions=[
                    ReplanAction(text="Cast Earthquake here", spell="Earthquake Spell", box_id="c")
                ],
            ), False
        if schema is Critique:
            return Critique(
                objections=[Objection(id="x", severity="low", text="ok", target_field="actions")],
                verdict="approve",
            ), False
        raise AssertionError(schema)

    return fake


def test_replan_route_retries_once_then_shows_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    calls = []
    monkeypatch.setattr(llm, "generate", make_fake(calls))
    db.save_scout(scout())
    db.create_run(
        {
            "id": "r1",
            "scout_id": "s1",
            "player_tag": "#P",
            "town_hall": 10,
            "status": "approved",
            "round": 0,
            "kind": "battle",
            "plan": plan(),
        }
    )
    body = {
        "surprise": "hidden_teslas",
        "used_so_far": {"spells": [{"unit": "Lightning Spell", "count": 2}]},
    }
    r = client.post("/runs/r1/replan", json=body)
    assert r.status_code == 200, r.text
    card = r.json()
    assert calls == [
        "Replan",
        "Replan",
        "Critique",
    ]  # one retry after the code check failed, then the Critic
    assert card["validator_errors"] == [] and card["verdict"] == "approve"
    assert card["remaining_spells"] == [{"unit": "Earthquake Spell", "count": 1}] and card[
        "remaining_heroes"
    ] == ["Barbarian King"]
    events = db.list_events("r1")
    assert [(e["agent"], e["type"]) for e in events] == [
        ("Battle Strategist", "replan"),
        ("Critic", "verdict"),
    ]


def test_replan_rejects_bad_requests(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(llm, "generate", make_fake([]))
    db.save_scout(scout())
    db.create_run(
        {
            "id": "run",
            "scout_id": "s1",
            "player_tag": "#P",
            "town_hall": 10,
            "status": "running",
            "round": 0,
            "kind": "battle",
            "plan": plan(),
        }
    )
    db.create_run(
        {
            "id": "done",
            "scout_id": "s1",
            "player_tag": "#P",
            "town_hall": 10,
            "status": "approved",
            "round": 0,
            "kind": "battle",
            "plan": plan(),
        }
    )
    assert client.post("/runs/run/replan", json={"surprise": "tornado_trap"}).status_code == 409
    assert client.post("/runs/nope/replan", json={"surprise": "tornado_trap"}).status_code == 404
    assert (
        client.post("/runs/done/replan", json={"surprise": "hero_died_early"}).json()["detail"]
        == "Say which hero died."
    )
    assert client.post("/runs/done/replan", json={"surprise": "custom"}).status_code == 400
    assert client.post("/runs/done/replan", json={"surprise": "nonsense"}).status_code == 422
    assert (
        client.post(
            "/runs/done/replan",
            json={
                "surprise": "tornado_trap",
                "used_so_far": {"spells": [{"unit": "Freeze Spell", "count": 1}]},
            },
        ).status_code
        == 400
    )

"""A typed army: plan an attack without a player tag. Every name is checked against the bundled game data and what the
Town Hall unlocks; nothing that was not typed is filled in."""

import pytest
from fastapi.testclient import TestClient

from app import db, llm
from app.checks.army import validate_plan
from app.config import Settings, settings
from app.main import app
from app.manual_army import (
    ArmyError,
    ManualArmy,
    army_options,
    max_town_hall,
    unlock_town_hall,
    validate_army,
    village_from_army,
)
from app.routes import runs as runs_route
from app.village import village_for_run
from tests.test_roast import TH, box, put, save_map

client = TestClient(app)


def army(**over):
    base = {
        "town_hall": 10,
        "troops": [{"name": "Giant", "count": 8}, {"name": "Wizard", "count": 10}],
        "spells": [{"name": "Lightning Spell", "count": 3}],
        "heroes": [{"name": "Barbarian King", "level": 30}, {"name": "Archer Queen"}],
        "siege_machine": "",
    }
    return {**base, **over}


def problems(**over):
    return validate_army(ManualArmy.model_validate(army(**over)))


# ---- what a Town Hall unlocks (from the game data) ----


def test_options_list_only_what_the_town_hall_unlocks():
    opts = army_options(10)
    troops = {t["name"] for t in opts["troops"]}
    spells = {s["name"] for s in opts["spells"]}
    heroes = {h["name"]: h["max_level"] for h in opts["heroes"]}
    assert {"Barbarian", "Giant", "Miner", "Bowler"} <= troops
    assert "Yeti" not in troops and "Electro Titan" not in troops  # need a higher Town Hall
    assert not troops & {"Super Barbarian", "Sneaky Goblin"}  # super troops are not offered
    assert "Clone Spell" in spells and "Invisibility Spell" not in spells
    assert "Royal Champion" not in heroes and heroes["Barbarian King"] >= 1
    assert opts["sieges"] == []  # siege machines come later
    assert opts["army_capacity"] is None  # not in the game data: Unknown
    giant = next(t for t in opts["troops"] if t["name"] == "Giant")
    assert giant["housing_space"] == 5 and giant["unlock_town_hall"] <= 10


def test_unlock_levels_come_from_the_game_data():
    assert unlock_town_hall("troops", "Barbarian") == 1
    wrecker = unlock_town_hall("troops", "Wall Wrecker")
    assert wrecker is not None and 1 < wrecker <= max_town_hall()
    sieges = lambda th: {s["name"] for s in army_options(th)["sieges"]}  # noqa: E731
    assert "Wall Wrecker" not in sieges(wrecker - 1) and "Wall Wrecker" in sieges(wrecker)
    assert unlock_town_hall("heroes", "Barbarian King") is not None
    assert unlock_town_hall("troops", "Not A Troop") is None


# ---- validation ----


def test_a_valid_army_has_no_problems():
    assert problems() == []


@pytest.mark.parametrize(
    ("over", "words"),
    [
        ({"troops": [{"name": "Dragon Knight", "count": 1}]}, '"Dragon Knight" is not a troop'),
        (
            {"troops": [{"name": "Electro Titan", "count": 1}]},
            "Electro Titan is unlocked at Town Hall",
        ),
        (
            {"troops": [{"name": "Giant", "count": 1}, {"name": "Giant", "count": 2}]},
            "listed twice",
        ),
        ({"troops": []}, "add at least one troop"),
        ({"spells": [{"name": "Totem Spell", "count": 1}]}, "Totem Spell is unlocked at Town Hall"),
        (
            {"heroes": [{"name": "Royal Champion"}]},
            "Royal Champion is not unlocked at Town Hall 10",
        ),
        ({"heroes": [{"name": "Barbarian King", "level": 199}]}, "Barbarian King goes up to level"),
        ({"heroes": [{"name": "Prince Charming"}]}, '"Prince Charming" is not a hero'),
        ({"siege_machine": "Wall Wrecker"}, "Wall Wrecker is unlocked at Town Hall"),
        ({"siege_machine": "Party Bus"}, '"Party Bus" is not a siege machine'),
        ({"town_hall": 49}, "Town Hall levels go up to"),
    ],
)
def test_problems_say_what_to_change(over, words):
    assert any(words in p for p in problems(**over)), problems(**over)


def test_the_typed_army_becomes_a_village_state_without_invented_levels():
    v = village_from_army(ManualArmy.model_validate(army(siege_machine="")))
    assert v["player_tag"] is None and v["source"] == "typed" and v["town_hall"] == 10
    giant = next(u for u in v["units"] if u["name"] == "Giant")
    assert giant == {
        "name": "Giant",
        "kind": "troop",
        "level": None,
        "housing_space": 5,
        "count": 8,
    }
    assert next(u for u in v["units"] if u["name"] == "Lightning Spell")["kind"] == "spell"
    king, queen = v["heroes"]
    assert king["level"] == 30 and queen["level"] is None  # only what was typed
    assert king["upgrading"] is False  # the player put it in this attack
    assert v["army_capacity"] is None and v["spell_capacity"] is None
    with pytest.raises(ArmyError, match="Check your army"):
        village_from_army(ManualArmy.model_validate(army(troops=[])))


def test_a_siege_machine_is_one_unit_of_kind_siege():
    v = village_from_army(
        ManualArmy.model_validate(army(town_hall=13, siege_machine="Wall Wrecker"))
    )
    assert {"name": "Wall Wrecker", "kind": "siege", "count": 1}.items() <= next(
        u for u in v["units"] if u["kind"] == "siege"
    ).items()


def test_the_plan_may_not_use_more_than_the_typed_army():
    v = village_from_army(ManualArmy.model_validate(army()))
    scout_map = {"items": [{"id": "a"}], "weak_points": [{"entry_zone": "6"}]}
    plan = {
        "army": [{"unit": "Giant", "count": 12}],
        "spells": [{"unit": "Lightning Spell", "count": 3}],
        "siege_machine": "",
        "clan_castle_request": [],
        "hero_timing": [],
        "funnel_targets": [],
        "spell_placements": [],
        "steps": [{"second": 0, "text": "go", "box_id": ""}],
        "entry_side": "6",
    }
    errors, _ = validate_plan(plan, v, scout_map)
    assert [e["text"] for e in errors] == ["The plan uses 12 Giant but the typed army has 8."]
    plan["army"] = [{"unit": "Giant", "count": 8}]
    assert validate_plan(plan, v, scout_map)[0] == []


# ---- the battle route without a tag ----


@pytest.fixture
def confirmed_map(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    sid = save_map()
    put(sid, [box("a", "Cannon", 100, 100)])
    client.put(f"/scout/{sid}", json={"items": [TH, box("a", "Cannon", 100, 100)]})
    started = []
    monkeypatch.setattr(runs_route, "run_graph", lambda *a, **k: started.append(("graph", a)))
    return sid, started


def test_a_battle_starts_from_a_typed_army_without_a_tag(confirmed_map):
    sid, started = confirmed_map
    r = client.post("/runs/battle", json={"scout_id": sid, "army": army(), "auto_script": True})
    assert r.status_code == 200, r.text
    run = db.get_run(r.json()["run_id"])
    assert run["player_tag"] is None and run["army_source"] == "typed" and run["auto_script"]
    assert (
        village_for_run(run)["units"][0]["name"] == "Giant"
    )  # stored on the run: no tag to look it up by
    assert started and started[0][1][1]["village"]["source"] == "typed"


@pytest.mark.parametrize(
    ("body", "words"),
    [
        ({}, "Give your player tag, or type your army"),
        ({"player_tag": "#2PP", "army": army()}, "Give your player tag, or type your army"),
        ({"army": army(troops=[{"name": "Yeti", "count": 2}])}, "Yeti is unlocked at Town Hall"),
    ],
)
def test_the_battle_route_says_what_is_missing(confirmed_map, body, words):
    sid, _ = confirmed_map
    r = client.post("/runs/battle", json={"scout_id": sid, **body})
    assert r.status_code == 400 and words in r.json()["detail"]


def test_a_failed_tag_lookup_says_why(confirmed_map, monkeypatch):
    sid, _ = confirmed_map

    async def down(tag):
        raise runs_route.VillageError("Could not reach the Clash of Clans API. Try again.")

    monkeypatch.setattr(runs_route, "fetch_village_state", down)
    r = client.post("/runs/battle", json={"scout_id": sid, "player_tag": "#2PP"})
    assert r.status_code == 400 and "Could not reach" in r.json()["detail"]


def test_typed_runs_cannot_read_the_outcome_from_a_war(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.create_run({"id": "r1", "kind": "battle", "status": "approved", "player_tag": None})
    r = client.post("/runs/r1/outcome", json={"from_war": True, "clan_tag": "#8PYL"})
    assert r.status_code == 400 and "typed army" in r.json()["detail"]


def test_the_script_can_start_for_a_typed_run(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    sid = save_map()
    village = village_from_army(ManualArmy.model_validate(army()))
    db.create_run(
        {
            "id": "r2",
            "kind": "battle",
            "status": "approved",
            "scout_id": sid,
            "plan": {"x": 1},
            "player_tag": None,
            "village": village,
        }
    )
    monkeypatch.setattr(runs_route, "run_attack_script", lambda run_id: None)
    assert client.post("/runs/r2/script").status_code == 200


# ---- writing the script straight after the council ----


def test_the_script_is_written_once_the_council_accepts(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    written = []
    monkeypatch.setattr(runs_route, "run_attack_script", written.append)
    for run_id, status in (
        ("ok", "approved"),
        ("human", "awaiting_human"),
        ("issues", "accepted_with_issues"),
    ):
        db.create_run({"id": run_id, "kind": "battle", "status": "running"})
        monkeypatch.setattr(
            runs_route, "run_graph", lambda rid, *a, s=status: db.update_run(rid, status=s)
        )
        runs_route._council_then_script(run_id, {"run_id": run_id})
    assert written == ["ok", "issues"]  # waiting for a human: not yet
    assert db.get_run("ok")["script_status"] == "running"


def test_resuming_an_auto_script_run_also_writes_the_script(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    calls = []
    monkeypatch.setattr(runs_route, "_council_then_script", lambda *a: calls.append(a))
    db.create_run({"id": "r3", "kind": "battle", "status": "awaiting_human", "auto_script": True})
    r = client.post("/runs/r3/resume", json={"decision": "accept", "note": ""})
    assert r.status_code == 200 and calls and calls[0][0] == "r3"


# ---- the options endpoint and the model-call cap ----


def test_the_options_endpoint(tmp_path, monkeypatch):
    assert client.get("/army/options", params={"town_hall": 12}).json()["town_hall"] == 12
    assert client.get("/army/options", params={"town_hall": 49}).status_code == 400
    assert client.get("/army/options", params={"town_hall": 0}).status_code == 422


def test_the_server_call_cap_comes_from_llm_max_calls(monkeypatch):
    monkeypatch.setenv("LLM_MAX_CALLS", "7")
    assert Settings().llm_max_calls == 7
    monkeypatch.delenv("LLM_MAX_CALLS")
    assert Settings.model_fields["llm_max_calls"].default == 50
    monkeypatch.setenv("LLM_MAX_CALLS", "0")
    with pytest.raises(ValueError):
        Settings()


def test_usage_shows_the_calls_left(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(llm, "MAX_CALLS", 7)
    monkeypatch.setitem(llm.usage, "live_calls", 5)
    body = client.get("/usage").json()
    assert body["max_live_calls"] == 7 and body["remaining_live_calls"] == 2
    assert (
        body["remaining_calls_today"]
        == body["budget"]["max_calls_per_day"] - body["budget"]["calls_today"]
    )
    monkeypatch.setitem(llm.usage, "live_calls", 9)
    body = client.get("/usage").json()
    assert (
        body["remaining_live_calls"] == 0
        and body["blocked"]
        and "LLM_MAX_CALLS" in body["blocked_reason"]
    )
    assert settings.llm_max_calls >= 1

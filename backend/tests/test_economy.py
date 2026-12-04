from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import db, game_data, llm
from app.checks.callouts import economy_callouts, progression_briefing
from app.checks.schedule import build_candidates, validate_ranking
from app.council import graph
from app.council.state import ObjectionAnswer, RankedItem
from app.main import app
from app.routes import runs as runs_route
from app.village import VillageError, fetch_war_windows
from app.village_export import parse_export
from tests.test_council import HIGH
from tests.test_village import RANK, RULES, VILLAGE, FakeLLM, critique, village_state

client = TestClient(app)
NOW = datetime(2030, 1, 1, 12, tzinfo=UTC)
STAMP = NOW.timestamp()


def gid(section, name):
    """The game-data id of a named thing, so the tests never type ids."""
    return next(
        e["_id"]
        for e in game_data._static()[section]
        if e["name"] == name and e.get("village", "home") == "home"
    )


def export(**over):
    base = {
        "tag": "#2PP",
        "timestamp": STAMP,
        "buildings": [
            {"data": gid("buildings", "Town Hall"), "lvl": 14, "cnt": 1},
            {"data": gid("buildings", "Builder's Hut"), "lvl": 1, "cnt": 5},
            {"data": gid("buildings", "Laboratory"), "lvl": 9, "cnt": 1},
            {
                "data": gid("buildings", "Cannon"),
                "lvl": 10,
                "cnt": 1,
                "timer": 3600,
            },  # being upgraded: ends in 1 h
            {"data": gid("buildings", "Mortar"), "lvl": 10, "cnt": 1, "timer": 20 * 3600},
            {"data": gid("buildings", "Archer Tower"), "lvl": 12, "cnt": 2},
            {"data": gid("buildings", "Wall"), "lvl": 5, "cnt": 100},
        ],
        "units": [{"data": gid("troops", "Barbarian"), "lvl": 8, "cnt": 0}],
        "spells": [{"data": gid("spells", "Lightning Spell"), "lvl": 7, "cnt": 0}],
        "heroes": [
            {"data": gid("heroes", "Barbarian King"), "lvl": 50, "timer": 7200},
            {"data": gid("heroes", "Archer Queen"), "lvl": 48},
        ],
        "equipment": [{"data": gid("equipment", "Barbarian Puppet"), "lvl": 3}],
    }
    return {**base, **over}


# ---- export import ----


def test_export_gives_builders_lab_heroes_and_buildings():
    s = parse_export(export(), None, NOW)
    assert (
        s["player_tag"] == "#2PP"
        and s["town_hall"] == 14
        and s["source"] == "export"
        and s["name"] == "Unknown"
    )
    assert len(s["builders"]) == 5  # five Builder's Huts
    ends = sorted(b["busy_until"] for b in s["builders"] if b["busy_until"])
    assert ends == [
        (NOW + timedelta(hours=1)).isoformat(),
        (NOW + timedelta(hours=20)).isoformat(),
    ]  # the Cannon and the Mortar are being upgraded
    assert sum(1 for b in s["builders"] if b["busy_until"] is None) == 3  # three builders idle
    assert (
        s["lab"] == {"busy_until": None} and s["lab_level"] == 9
    )  # no unit has a timer: the lab is idle
    king = next(h for h in s["heroes"] if h["name"] == "Barbarian King")
    assert (
        king["upgrading"] is True and king["upgrade_ends"] == (NOW + timedelta(hours=2)).isoformat()
    )
    assert next(h for h in s["heroes"] if h["name"] == "Archer Queen")["upgrading"] is False
    names = [b["name"] for b in s["buildings"]]
    assert (
        names.count("Archer Tower") == 2
        and "Wall" not in names
        and "Cannon" not in names
        and "Mortar" not in names
    )  # walls and buildings under upgrade are not candidates
    assert s["equipment"] == [{"name": "Barbarian Puppet", "level": 3, "hero": "Barbarian King"}]
    assert (
        s["army_capacity"] is None and s["storages"] is None and s["resources"] is None
    )  # not in the export: Unknown, never guessed
    assert {u["name"] for u in s["units"]} == {"Barbarian", "Lightning Spell"}


def test_export_lab_timer_and_ended_timers():
    troop_timer = export(units=[{"data": gid("troops", "Barbarian"), "lvl": 8, "timer": 5 * 3600}])
    s = parse_export(troop_timer, None, NOW)
    assert s["lab"]["busy_until"] == (NOW + timedelta(hours=5)).isoformat()
    old = export(timestamp=STAMP - 100 * 3600)  # an old export: every timer has ended by now
    s = parse_export(old, None, NOW)
    assert all(b["busy_until"] is None for b in s["builders"]) and all(
        not h["upgrading"] for h in s["heroes"]
    )


def test_export_resources_only_when_named():
    named = export(
        resources=[
            {"name": "Gold", "amount": 1000},
            {"name": "Elixir", "amount": 5},
            {"type": "Unknown thing", "amount": 9},
        ]
    )
    assert parse_export(named, None, NOW)["resources"] == {"Gold": 1000, "Elixir": 5}
    assert (
        parse_export(export(resources=[{"data": 3000001, "cnt": 5}]), None, NOW)["resources"]
        is None
    )  # ids are never guessed


def test_export_errors_say_what_to_do():
    for bad, words in (
        (["not", "a", "dict"], "village export"),
        ({"buildings": []}, "village export"),
        ({"buildings": [{"foo": 1}]}, "not recognised"),
    ):
        with pytest.raises(VillageError, match=words):
            parse_export(bad, None, NOW)
    with pytest.raises(VillageError, match="no player tag"):
        parse_export(export(tag=None), None, NOW)
    with pytest.raises(VillageError, match="tag does not look right"):
        parse_export(export(tag="nope!"), None, NOW)
    no_th = export(buildings=[{"data": gid("buildings", "Cannon"), "lvl": 3}])
    with pytest.raises(VillageError, match="no Town Hall"):
        parse_export(no_th, None, NOW)


def test_import_route(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    import json

    r = client.post("/village/import", content=json.dumps(export()))
    assert r.status_code == 200
    body = r.json()
    assert (
        body["builders"] == 5
        and body["town_hall"] == 14
        and body["lab_idle"] is True
        and "storages" in body["unknown"]
    )
    assert db.latest_village_state("#2PP")["source"] == "export"
    assert (
        client.post("/village/import", content="{broken")
        .json()["detail"]
        .startswith("That is not valid JSON")
    )
    assert client.post("/village/import", content=b"").status_code == 400
    assert client.post("/village/import", content='{"buildings": []}').status_code == 400
    no_tag = export()
    no_tag.pop("tag")
    assert (
        client.post("/village/import?player_tag=%232PP", content=json.dumps(no_tag)).status_code
        == 200
    )  # tag from the query


# ---- callouts and briefing ----


def schedule(wars=(), lanes=()):
    return {
        "war_windows": list(wars),
        "lanes": list(lanes),
        "unknowns": ["Storages are Unknown."],
        "assumptions": [],
    }


RULES_X = {"heroes_ready_hours_before_war": 12, "storage_near_full_pct": 90}


def test_builders_finishing_within_three_hours_and_idle_lab():
    v = {
        "builders": [
            {"busy_until": (NOW + timedelta(hours=2, minutes=30)).isoformat()},
            {"busy_until": (NOW + timedelta(hours=9)).isoformat()},
            {"busy_until": None},
        ],
        "lab": {"busy_until": None},
        "heroes": [],
        "storages": None,
    }
    texts = [c["text"] for c in economy_callouts(v, schedule(), RULES_X, NOW)]
    assert (
        "Builder 1 finishes in 2 h 30 min." in texts
        and "The Laboratory is idle." in texts
        and "Builder 3 is idle." in texts
    )
    assert not any("Builder 2" in t for t in texts)  # 9 hours away: not "soon"


def test_unknown_statuses_are_called_out_as_unknown():
    kinds = {
        c["kind"]: c["severity"]
        for c in economy_callouts(
            {"builders": None, "lab": None, "heroes": []}, schedule(), RULES_X, NOW
        )
    }
    assert kinds == {"builders": "unknown", "lab": "unknown"}


def test_hero_still_upgrading_when_the_war_starts():
    start = NOW + timedelta(hours=10)
    v = {
        "builders": [],
        "lab": {"busy_until": (NOW + timedelta(hours=9)).isoformat()},
        "storages": None,
        "heroes": [
            {
                "name": "Barbarian King",
                "upgrading": True,
                "upgrade_ends": (NOW + timedelta(hours=5)).isoformat(),
            }
        ],
    }
    war = [
        {
            "start": start.isoformat(),
            "end": (start + timedelta(hours=24)).isoformat(),
            "state": "preparation",
        }
    ]
    texts = [c["text"] for c in economy_callouts(v, schedule(war), RULES_X, NOW)]
    assert any("Barbarian King is still upgrading 12 h before the war starts" in t for t in texts)


def test_storage_near_full_says_what_the_plan_spends_before_overflow():
    v = {
        "builders": [],
        "lab": {"busy_until": (NOW + timedelta(hours=9)).isoformat()},
        "heroes": [],
        "storages": [
            {"kind": "Gold Storage", "current": 95, "capacity": 100},
            {"kind": "Elixir Storage", "current": 96, "capacity": 100},
        ],
    }
    lanes = [
        {
            "name": "Builder 1",
            "kind": "builder",
            "idle_hours": 0,
            "jobs": [
                {
                    "item": "Cannon",
                    "existing": False,
                    "start": NOW.isoformat(),
                    "cost": {"resource": "Gold", "amount": 120000},
                }
            ],
        }
    ]
    texts = [c["text"] for c in economy_callouts(v, schedule(lanes=lanes), RULES_X, NOW)]
    assert any(
        "Gold Storage is 95% full. The plan spends 120,000 Gold on 1 upgrade(s), the first (Cannon)"
        in t
        for t in texts
    )
    assert any(
        "Elixir Storage is 96% full and no planned upgrade spends Elixir" in t for t in texts
    )


def test_progression_briefing_is_plain_text_from_the_schedule():
    start = NOW + timedelta(hours=10)
    lanes = [
        {
            "name": "Builder 1",
            "kind": "builder",
            "idle_hours": 0,
            "jobs": [
                {
                    "item": "Cannon",
                    "to_level": 11,
                    "hours": 12.5,
                    "existing": False,
                    "start": NOW.isoformat(),
                    "cost": {"resource": "Gold", "amount": 5000},
                }
            ],
        }
    ]
    sch = schedule(
        [
            {
                "start": start.isoformat(),
                "end": (start + timedelta(hours=24)).isoformat(),
                "state": "preparation",
            }
        ],
        lanes,
    )
    lines = progression_briefing(
        {},
        sch,
        [{"severity": "warning", "text": "The Laboratory is idle."}],
        "Clan War League (current round; the round number is Unknown)",
    )
    assert lines[0].startswith(
        "War: Clan War League (current round; the round number is Unknown), preparation"
    )
    assert (
        "Cannon to level 11 (12.5 h, 5,000 Gold)" in lines[1]
        and "The Laboratory is idle." in lines
        and lines[-1].startswith("Unknown:")
    )
    assert progression_briefing({}, schedule(), [], None)[0].startswith(
        "War: no war schedule is known"
    )


# ---- war source ----


def test_war_window_says_where_it_came_from(monkeypatch, tmp_path):
    from app import village

    def war(is_cwl):
        def t(h):
            return SimpleNamespace(time=datetime(2030, 1, 1, h))

        return SimpleNamespace(state="inWar", is_cwl=is_cwl, start_time=t(1), end_time=t(2))

    def login_with(w):
        async def _login():
            async def current(tag):
                return w

            async def close():
                pass

            return SimpleNamespace(get_current_war=current, close=close)

        return _login

    import asyncio

    monkeypatch.setattr(
        village, "REPLAY_WARS", tmp_path / "wars"
    )  # the live read saves its result for Replay: keep it out of demo_pack
    monkeypatch.setattr(
        village.settings, "replay", False
    )  # this test exercises the live read with a fake API client, so it must pass under REPLAY=1 (CI) too
    monkeypatch.setattr(village, "_login", login_with(war(True)))
    windows, note = asyncio.run(fetch_war_windows("#C"))
    assert (
        windows[0]["source"].startswith("Clan War League")
        and "round number is Unknown" in windows[0]["source"]
        and note.startswith("Clan War League")
    )
    monkeypatch.setattr(village, "_login", login_with(war(False)))
    assert asyncio.run(fetch_war_windows("#C"))[0][0]["source"] == "Regular clan war"


# ---- loot ----


def test_typed_loot_fills_only_what_the_export_did_not_give(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    seen = {}

    async def fake_village(tag):
        return {**VILLAGE, "resources": {"Gold": 111}}

    async def fake_wars(tag):
        return [], "none"

    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    monkeypatch.setattr(runs_route, "fetch_war_windows", fake_wars)
    monkeypatch.setattr(runs_route, "load_rules", lambda: RULES)
    monkeypatch.setattr(runs_route, "run_graph", lambda run_id, start=None, *a: seen.update(start))
    r = client.post(
        "/runs/village",
        json={
            "player_tag": "#2PP",
            "clan_tag": "#8PYL",
            "loot": {"gold": 999, "elixir": 50, "dark_elixir": 7},
        },
    )
    assert r.status_code == 200 and seen["village"]["resources"] == {
        "Gold": 111,
        "Elixir": 50,
        "Dark Elixir": 7,
    }  # the export's Gold wins
    assert (
        client.post(
            "/runs/village", json={"player_tag": "#2PP", "clan_tag": "#8PYL", "loot": {"gold": -1}}
        ).status_code
        == 422
    )


# ---- pin and veto ----


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(graph, "_graphs", {})


def test_pin_and_veto_replan_with_the_critic_rechecking(env, monkeypatch):
    db.save_village_state(VILLAGE)
    db.create_run(
        {
            "id": "v1",
            "kind": "village",
            "status": "running",
            "round": 0,
            "player_tag": "#2PP",
            "scout_id": None,
        }
    )
    monkeypatch.setattr(llm, "generate", FakeLLM([(RANK, [])], [critique("approve")]))
    graph.run_graph("v1", start=village_state("v1"))
    assert db.get_run("v1")["status"] == "approved"

    # Pin the lab item and veto the hero. First try ignores the pin, the code sends it back, the second try obeys.
    answer = [ObjectionAnswer(objection_id="r0-1", answer="Moved the pinned item first.")]
    only_lab = [RankedItem(key="lab:Barbarian", reason="Pinned by the player.")]
    fake = FakeLLM(
        [(RANK, []), (only_lab, answer)], [critique("revise", [HIGH]), critique("approve")], []
    )
    monkeypatch.setattr(llm, "generate", fake)
    r = client.post(
        "/runs/v1/constraints", json={"pin": ["lab:Barbarian"], "veto": ["hero:Barbarian King"]}
    )
    assert r.status_code == 200
    run = db.get_run("v1")
    assert run["status"] == "approved" and [x["key"] for x in run["ranking"]] == ["lab:Barbarian"]
    assert run["constraints"] == {"pin": ["lab:Barbarian"], "veto": ["hero:Barbarian King"]}
    events = db.list_events("v1")
    assert any(e["type"] == "constraints" for e in events)
    validation = [e for e in events if e["type"] == "validation"]
    assert any(
        "pinned" in x["text"] for e in validation for x in e["data"]["errors"]
    )  # the first retry was caught by code
    assert [lane["name"] for lane in run["schedule"]["lanes"]] == [
        "Laboratory"
    ]  # the vetoed hero is not scheduled
    assert (
        run["progression_briefing"] and run["callouts"] is not None
    )  # the Critic-approved plan has its briefing


def test_constraint_requests_are_validated(env, monkeypatch):
    db.save_village_state(VILLAGE)
    db.create_run(
        {"id": "v1", "kind": "village", "status": "approved", "round": 0, "player_tag": "#2PP"}
    )
    db.create_run(
        {"id": "b1", "kind": "battle", "status": "approved", "round": 0, "player_tag": "#2PP"}
    )
    db.create_run(
        {"id": "v2", "kind": "village", "status": "running", "round": 0, "player_tag": "#2PP"}
    )
    assert client.post("/runs/v1/constraints", json={"pin": ["hero:Nobody"]}).status_code == 400
    assert (
        client.post(
            "/runs/v1/constraints", json={"pin": ["lab:Barbarian"], "veto": ["lab:Barbarian"]}
        ).json()["detail"]
        == "An upgrade cannot be both pinned and vetoed."
    )
    assert client.post("/runs/b1/constraints", json={}).status_code == 409
    assert client.post("/runs/v2/constraints", json={}).status_code == 409
    assert client.post("/runs/nope/constraints", json={}).status_code == 404


def test_validate_ranking_pins():
    cands = build_candidates(VILLAGE)
    both = [{"key": "hero:Barbarian King", "reason": "a"}, {"key": "lab:Barbarian", "reason": "b"}]
    assert validate_ranking(both, cands, ["hero:Barbarian King"]) == []
    assert "must come first" in validate_ranking(both, cands, ["lab:Barbarian"])[0]["text"]
    assert (
        validate_ranking(both, cands, ["hero:Nobody"]) == []
    )  # a pin that is not a candidate is ignored here (the API rejects it earlier)

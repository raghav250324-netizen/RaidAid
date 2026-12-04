from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import db, llm
from app.checks.conflicts import find_conflicts
from app.checks.schedule import build_candidates, build_schedule, match_priority, validate_ranking
from app.council import graph
from app.council.state import (
    ConflictNote,
    ConflictNotes,
    Critique,
    ObjectionAnswer,
    RankedItem,
    VillageRanking,
)
from app.game_data import next_level_info
from app.main import app
from app.routes import runs as runs_route
from tests.test_council import HIGH

NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)
RULES = {
    "horizon_days": 7,
    "heroes_ready_hours_before_war": 12,
    "storage_near_full_pct": 90,
    "priority": ["Barbarian King", "Barbarian"],
}
VILLAGE = {
    "player_tag": "#2PP",
    "name": "Tester",
    "town_hall": 99,  # 99: no Town Hall gating in these tests
    "units": [{"name": "Barbarian", "kind": "troop", "level": 3, "housing_space": 1}],
    "heroes": [{"name": "Barbarian King", "level": 10, "upgrading": False}],
    "equipment": [{"name": "Barbarian Puppet", "level": 1, "hero": "Barbarian King"}],
    "army_capacity": None,
    "spell_capacity": None,
    "builders": None,
    "lab": None,
    "lab_level": None,
    "resources": None,
    "storages": None,
    "buildings": None,
    "source": "api",
}
KING_HOURS = next_level_info("hero", "Barbarian King", 10)["hours"]  # from game data, not typed in


def war(start_hours, length_hours=24):
    start = NOW + timedelta(hours=start_hours)
    return {
        "start": start.isoformat(),
        "end": (start + timedelta(hours=length_hours)).isoformat(),
        "state": "preparation",
    }


def schedule_for(village=VILLAGE, wars=(), rules=RULES, priority=None):
    cands = build_candidates(village)
    keys = match_priority(priority or rules["priority"], cands)
    return build_schedule(village, list(wars), rules, keys, cands, NOW)


def lane(schedule, name):
    return next(ln for ln in schedule["lanes"] if ln["name"] == name)


# ---- hero lock ----


def test_hero_upgrade_is_not_started_if_it_would_run_into_the_lock_window():
    war_start = (
        KING_HOURS / 2
    )  # an upgrade starting now would still be running 12 h before this war
    s = schedule_for(wars=[war(war_start)])
    king = lane(s, "Barbarian King")
    assert (
        king["jobs"][0]["start"] >= war(war_start)["start"]
    )  # first job waits until the war has started
    gap = king["idle_gaps"][0]
    assert gap["start"] == NOW.isoformat() and gap["end"] == war(war_start)["start"]
    assert "before the war starts" in gap["reason"]
    assert next(c for c in s["rule_checks"] if c["rule"] == "hero_lock")["ok"] is True


def test_hero_upgrade_runs_now_when_the_war_is_far_away_and_never_enters_a_lock_window():
    s = schedule_for(wars=[war(24 * 5)])
    king = lane(s, "Barbarian King")
    assert king["jobs"][0]["start"] == NOW.isoformat()
    w_start = datetime.fromisoformat(war(24 * 5)["start"])
    for job in king["jobs"]:
        start, end = datetime.fromisoformat(job["start"]), datetime.fromisoformat(job["end"])
        assert not (start < w_start and end > w_start - timedelta(hours=12))


def test_lock_check_catches_a_bad_schedule():
    s = schedule_for(wars=[war(24 * 5)])
    s["lanes"][0]["jobs"].append(
        {
            "item": "Barbarian King",
            "start": war(24 * 5 - 6)["start"],
            "end": war(24 * 5 + 1)["start"],
            "existing": False,
        }
    )
    from app.checks.schedule import check_rules

    assert next(c for c in check_rules(s, RULES, False) if c["rule"] == "hero_lock")["ok"] is False


# ---- idle gaps ----


def test_idle_gap_when_a_builder_has_nothing_to_do():
    village = {
        **VILLAGE,
        "builders": [{"busy_until": None}, {"busy_until": None}],
        "buildings": [{"id": "b1", "name": "Laboratory", "level": 3}],
    }
    s = schedule_for(village, rules={**RULES, "priority": ["Laboratory"]})
    second = lane(s, "Builder 2")
    assert second["idle_gaps"][0]["start"] == NOW.isoformat()
    assert "already being upgraded" in second["idle_gaps"][0]["reason"]
    assert second["idle_hours"] > 0
    assert lane(s, "Builder 1")["jobs"][0]["start"] == NOW.isoformat()


def test_unaffordable_upgrade_leaves_the_lab_idle():
    village = {**VILLAGE, "resources": {"Elixir": 0}}
    s = schedule_for(village, priority=["Barbarian"])
    assert lane(s, "Laboratory")["jobs"] == []
    assert "not enough Elixir" in lane(s, "Laboratory")["idle_gaps"][0]["reason"]


def test_missing_export_data_is_reported_unknown_not_guessed():
    s = schedule_for()
    assert not any(ln["kind"] == "builder" for ln in s["lanes"])
    assert any("Builder count" in u for u in s["unknowns"])
    assert any("Resources are Unknown" in u for u in s["unknowns"])
    assert next(c for c in s["rule_checks"] if c["rule"] == "affordable")["ok"] is None


def test_storage_near_full_is_flagged_only_with_export_data():
    village = {
        **VILLAGE,
        "storages": [
            {"kind": "Gold Storage", "current": 95, "capacity": 100},
            {"kind": "Elixir Storage", "current": 10, "capacity": 100},
        ],
    }
    assert [f["storage"] for f in schedule_for(village)["storage_flags"]] == ["Gold Storage"]


# ---- hero conflict ----

BATTLE_PLAN = {
    "hero_timing": [{"hero": "Barbarian King", "ability_second": 30, "note": ""}],
    "army": [{"unit": "Barbarian", "count": 5}],
    "spells": [],
    "siege_machine": "",
}


def test_hero_the_battle_plan_uses_is_upgrading_during_the_war():
    s = schedule_for(
        wars=[war(KING_HOURS / 2)]
    )  # lock delays the upgrade to the war start, so it runs during the war
    conflicts, notes = find_conflicts(BATTLE_PLAN, s)
    assert notes == []
    hero = [c for c in conflicts if c["item"] == "Barbarian King"]
    assert (
        hero
        and hero[0]["type"] == "hero_upgrading_during_war"
        and hero[0]["battle_plan_field"] == "hero_timing"
    )


def test_no_conflict_for_a_hero_the_battle_plan_does_not_use():
    s = schedule_for(wars=[war(KING_HOURS / 2)])
    plan = {
        **BATTLE_PLAN,
        "hero_timing": [{"hero": "Archer Queen", "ability_second": 30, "note": ""}],
        "army": [],
    }
    assert find_conflicts(plan, s)[0] == []


def test_conflicts_cannot_be_checked_without_a_war_time():
    conflicts, notes = find_conflicts(BATTLE_PLAN, schedule_for())
    assert conflicts == [] and "could not be compared" in notes[0]


# ---- ranking validator ----


def test_ranking_validator():
    cands = build_candidates(VILLAGE)
    ok = [{"key": "hero:Barbarian King", "reason": "Top priority."}]
    assert validate_ranking(ok, cands) == []
    assert validate_ranking([{"key": "hero:Nobody", "reason": "x"}], cands)[0]["text"].endswith(
        "is not a candidate."
    )
    assert validate_ranking(ok + ok, cands)[0]["text"].endswith("more than once.")
    assert (
        validate_ranking([{"key": "hero:Barbarian King", "reason": "a\nb"}], cands)[0]["field"]
        == "hero:Barbarian King"
    )
    assert validate_ranking([], cands)[0]["text"] == "The ranking is empty."


# ---- graph + API (canned model responses) ----

RANK = [
    RankedItem(key="hero:Barbarian King", reason="Top of your priority list."),
    RankedItem(key="lab:Barbarian", reason="Next in your priority list."),
]


class FakeLLM:
    def __init__(self, rankings, critiques, notes=()):
        self.queue = {
            VillageRanking: [VillageRanking(ranking=r, answers=a) for r, a in rankings],
            Critique: list(critiques),
            ConflictNotes: list(notes),
        }

    def __call__(self, *, model, prompt, schema, image=None):
        return self.queue[schema].pop(0), True


def village_state(run_id, wars=(), battle_plan=None):
    return {
        "run_id": run_id,
        "village": VILLAGE,
        "rules": RULES,
        "war_windows": list(wars),
        "candidates": build_candidates(VILLAGE),
        "battle_plan": battle_plan,
        "lessons": [],
        "now": NOW.isoformat(),
        "round": 0,
        "live_calls": 0,
        "validator_errors": [],
        "warnings": [],
        "objections": [],
        "answers": [],
    }


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(graph, "_graphs", {})


def run_village(monkeypatch, fake, wars=(), battle_plan=None):
    monkeypatch.setattr(llm, "generate", fake)
    db.create_run({"id": "v1", "kind": "village", "status": "running", "round": 0})
    graph.run_graph("v1", start=village_state("v1", wars, battle_plan))
    return db.get_run("v1")


def critique(verdict, objections=()):
    return Critique(objections=list(objections), verdict=verdict)


def test_village_run_approved_without_battle_plan(env, monkeypatch):
    run = run_village(monkeypatch, FakeLLM([(RANK, [])], [critique("approve")]))
    assert run["status"] == "approved" and run["replayed"] is True
    assert [ln["name"] for ln in run["schedule"]["lanes"]] == ["Barbarian King", "Laboratory"]
    assert run["conflict_notes_info"] and run["conflicts"] == []
    assert run["equipment_queue"] == []  # equipment was not ranked
    assert [e["type"] for e in db.list_events("v1")] == [
        "draft",
        "ranking",
        "validation",
        "review",
        "verdict",
        "conflicts",
        "done",
    ]


def test_village_revision_loop_and_conflict_notes(env, monkeypatch):
    bad = [RankedItem(key="hero:Nobody", reason="x")]
    answer = [ObjectionAnswer(objection_id="r0-1", answer="Fixed the key.")]
    notes = ConflictNotes(
        notes=[
            ConflictNote(
                conflict_id="c1",
                explanation="The King upgrades during the war.",
                change="village_plan",
                suggestion="Delay the upgrade.",
            ),
            ConflictNote(
                conflict_id="c99", explanation="invented", change="battle_plan", suggestion="-"
            ),
        ]
    )
    fake = FakeLLM(
        [(bad, []), (RANK, answer)], [critique("revise", [HIGH]), critique("approve")], [notes]
    )
    run = run_village(monkeypatch, fake, wars=[war(KING_HOURS / 2)], battle_plan=BATTLE_PLAN)
    assert run["status"] == "approved" and run["round"] == 1
    assert [p["round"] for p in db.list_plans("v1")] == [0, 1]
    assert [c["id"] for c in run["conflicts"]][:1] == ["c1"]
    assert [n["conflict_id"] for n in run["conflict_notes"]] == [
        "c1"
    ]  # the invented id was dropped
    assert run["conflict_notes"][0]["change"] == "village_plan"


def test_village_stuck_asks_human(env, monkeypatch):
    bad = [RankedItem(key="hero:Nobody", reason="x")]
    run = run_village(monkeypatch, FakeLLM([(bad, [])] * 3, [critique("revise", [HIGH])] * 3))
    assert run["status"] == "awaiting_human" and run["round"] == 2
    graph.run_graph("v1", resume={"decision": "reject", "note": ""})
    assert db.get_run("v1")["status"] == "rejected"


def test_village_api(env, monkeypatch):
    async def fake_village(tag):
        return VILLAGE

    async def fake_wars(tag):
        return [war(KING_HOURS / 2)], "Only the current war is known."

    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    monkeypatch.setattr(runs_route, "fetch_war_windows", fake_wars)
    monkeypatch.setattr(runs_route, "load_rules", lambda: RULES)
    monkeypatch.setattr(llm, "generate", FakeLLM([(RANK, [])], [critique("approve")]))
    client = TestClient(app)
    r = client.post("/runs/village", json={"player_tag": "#2pp", "clan_tag": "#8PYL"})
    assert r.status_code == 200
    body = client.get(f"/runs/{r.json()['run_id']}").json()
    assert body["kind"] == "village" and body["status"] == "approved" and body["war_note"]
    assert (
        client.post(
            "/runs/village", json={"player_tag": "bad tag!", "clan_tag": "#8PYL"}
        ).status_code
        == 400
    )

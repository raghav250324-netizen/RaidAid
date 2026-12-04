"""Attack Script on a synthetic 1000 x 1000 px map: Town Hall 80 px / 4 tiles = 20 px per tile (Lightning radius 2 tiles = 40 px)."""

from fastapi.testclient import TestClient

from app import db, llm
from app.agents.script import build_attack_script
from app.checks.geometry import convex_hull, point_in_polygon
from app.checks.script import (
    HeroScript,
    Pt,
    Release,
    ScriptDraft,
    SpellCast,
    Trigger,
    Wave,
    derive_script,
    side_scores,
    validate_script,
)
from app.checks.traps import LABEL, trap_zones
from app.council.state import Critique, UnitCount
from app.main import app
from tests.test_scout_api import fake_generate as scout_fake
from tests.test_scout_api import png_bytes

client = TestClient(app)


def item(item_id, label, cx, cy, size=20, side=None):
    h = size / 2
    return {
        "id": item_id,
        "label": label,
        "box_2d": [cy - h, cx - h, cy + h, cx + h],
        "confidence": 0.9,
        "side": side,
    }


def scout(extra=None):
    items = [
        item("th", "Town Hall", 500, 500, 80),
        item("a", "Cannon", 400, 400, side="9"),
        item("b", "Mortar", 600, 400, side="3"),
        item("c", "Air Defense", 600, 600, side="3"),
    ]
    return {
        "id": "s1",
        "items": items + (extra or []),
        "image_size": [1000, 1000],
        "weak_points": [{"entry_zone": "6"}],
        "side_counts": {
            "12": {"total": 2, "by_label": {}},
            "3": {"total": 2, "by_label": {}},
            "6": {"total": 0, "by_label": {}},
            "9": {"total": 1, "by_label": {}},
        },
    }


def village(spell_capacity=None, extra_units=()):
    return {
        "player_tag": "#P",
        "name": "Tester",
        "town_hall": 10,
        "spell_capacity": spell_capacity,
        "army_capacity": None,
        "units": [
            {"name": "Giant", "kind": "troop", "level": 8, "housing_space": 5},
            {"name": "Lightning Spell", "kind": "spell", "level": 5, "housing_space": 1},
            *extra_units,
        ],
        "heroes": [
            {
                "name": "Barbarian King",
                "level": 40,
                "upgrading": False,
                "equipment": [{"name": "Giant Gauntlet", "level": 3}],
            },
            {"name": "Archer Queen", "level": 38, "upgrading": True, "equipment": None},
        ],
    }


def plan(**over):
    base = {
        "army": [{"unit": "Giant", "count": 10}],
        "spells": [{"unit": "Lightning Spell", "count": 2}],
        "siege_machine": "",
        "clan_castle_request": [],
        "entry_side": "6",
        "funnel_targets": [],
        "spell_placements": [],
        "hero_timing": [],
        "steps": [],
        "answers": [],
    }
    return {**base, **over}


def draft(**over):
    d = ScriptDraft(
        entry_reason="Nothing defends the bottom.",
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=4)],
                deploy_points=[Pt(x=480, y=900)],
                target_box_ids=["a"],
                purpose="funnel",
                reason="Pull the Cannon.",
            ),
            Wave(
                second=8,
                units=[UnitCount(unit="Giant", count=6)],
                deploy_points=[Pt(x=520, y=900)],
                target_box_ids=["b"],
                purpose="main_push",
                reason="Push through.",
            ),
        ],
        spells=[
            SpellCast(
                spell="Lightning Spell",
                target_point=Pt(x=400, y=420),
                trigger=Trigger(
                    at_second=10, when="when the Giants reach the Cannon", when_box_id="a"
                ),
                reason="Finish it.",
            )
        ],
        heroes=[
            HeroScript(
                hero="Barbarian King",
                deploy_second=0,
                deploy_point=Pt(x=470, y=900),
                target_box_ids=["a", "b"],
                ability=Trigger(at_second=12),
                ability_reason="Tank the Mortar.",
            )
        ],
        answers=[],
    )
    return d.model_copy(update=over)


def errors_of(d, v=None, p=None, s=None, prev=frozenset()):
    return validate_script(d, p or plan(), v or village(), s or scout(), set(prev))


def texts(errors):
    return " | ".join(e["text"] for e in errors)


# ---- validators ----


def test_a_valid_script_has_no_errors_and_warns_about_unknowns():
    errors, warnings = errors_of(draft())
    assert errors == []
    assert any("Spell capacity is Unknown" in w for w in warnings)


def test_targets_must_exist_and_times_only_go_forward():
    bad = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=1)],
                deploy_points=[Pt(x=480, y=900)],
                target_box_ids=["zzz"],
                purpose="funnel",
                reason="x",
            ),
            Wave(
                second=8,
                units=[UnitCount(unit="Giant", count=1)],
                deploy_points=[Pt(x=480, y=900)],
                target_box_ids=["a"],
                purpose="core",
                reason="x",
            ),
            Wave(
                second=4,
                units=[UnitCount(unit="Giant", count=1)],
                deploy_points=[Pt(x=480, y=900)],
                target_box_ids=["a"],
                purpose="cleanup",
                reason="x",
            ),
        ]
    )
    t = texts(errors_of(bad)[0])
    assert '"zzz" does not exist' in t and "only go forward" in t
    late_ability = draft(
        heroes=[
            HeroScript(
                hero="Barbarian King",
                deploy_second=10,
                deploy_point=Pt(x=470, y=900),
                target_box_ids=["a"],
                ability=Trigger(at_second=5),
                ability_reason="x",
            )
        ]
    )
    assert "times must go forward" in texts(errors_of(late_ability)[0])


def test_deploy_points_must_be_outside_the_base():
    inside = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=1)],
                deploy_points=[Pt(x=500, y=500)],
                target_box_ids=["a"],
                purpose="funnel",
                reason="x",
            )
        ]
    )
    assert "is inside the base" in texts(errors_of(inside)[0])
    off = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=1)],
                deploy_points=[Pt(x=1200, y=500)],
                target_box_ids=["a"],
                purpose="funnel",
                reason="x",
            )
        ]
    )
    assert "outside the screenshot" in texts(errors_of(off)[0])


def test_units_and_spells_must_fit_the_plan_and_the_capacity():
    many = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=11)],
                deploy_points=[Pt(x=480, y=900)],
                target_box_ids=["a"],
                purpose="funnel",
                reason="x",
            )
        ]
    )
    assert "use 11 Giant but the plan has 10" in texts(errors_of(many)[0]).replace("The waves ", "")

    def cast():
        return SpellCast(
            spell="Lightning Spell",
            target_point=Pt(x=400, y=420),
            trigger=Trigger(at_second=10),
            reason="x",
        )

    three = draft(spells=[cast(), cast(), cast()])
    assert "3 Lightning Spell cast but the plan has 2" in texts(errors_of(three)[0])
    two = draft(spells=[cast(), cast()])
    assert "housing space but capacity is 1" in texts(
        errors_of(two, v=village(spell_capacity=1))[0]
    )
    assert errors_of(two, v=village(spell_capacity=2))[0] == []
    unknown = draft(
        spells=[
            SpellCast(
                spell="Rage Spell",
                target_point=Pt(x=1, y=1),
                trigger=Trigger(at_second=1),
                reason="x",
            )
        ]
    )
    assert "not an unlocked spell" in texts(errors_of(unknown)[0])


def test_heroes_must_be_available_and_all_listed():
    queen = draft(
        heroes=[
            draft().heroes[0],
            HeroScript(
                hero="Archer Queen",
                deploy_second=0,
                deploy_point=Pt(x=470, y=900),
                target_box_ids=["a"],
                ability=Trigger(at_second=3),
                ability_reason="x",
            ),
        ]
    )
    assert "Archer Queen" in texts(errors_of(queen)[0]) and "is upgrading" in texts(
        errors_of(queen)[0]
    )
    assert 'Hero "Barbarian King" is available but has no entry' in texts(
        errors_of(draft(heroes=[]))[0]
    )


def test_siege_and_clan_castle_follow_the_plan():
    assert "say when and where to release" in texts(
        errors_of(draft(), p=plan(siege_machine="Wall Wrecker"))[0]
    )
    assert "nothing to release" in texts(
        errors_of(draft(siege=Release(second=0, point=Pt(x=480, y=900), reason="x")))[0]
    )
    assert "Clan Castle" in texts(
        errors_of(draft(), p=plan(clan_castle_request=[{"unit": "Giant", "count": 1}]))[0]
    )


def test_a_revision_must_answer_every_objection():
    assert "Objection s0-1 was not answered" in texts(errors_of(draft(), prev={"s0-1"})[0])


# ---- derived facts ----


def test_side_scores_come_from_the_side_counts():
    scores = {s["side"]: s["score"] for s in side_scores(scout())}
    assert scores == {
        "12": 0,
        "3": 0,
        "6": 100,
        "9": 50,
    }  # the most defended side scores 0, the empty side 100


def test_derived_script_uses_real_facts_not_model_guesses():
    out = derive_script(draft(), plan(), village(), scout())
    assert out["entry"]["side"] == "6" and out["entry"]["reason"] and out["entry"]["rule"]
    spell = out["spells"][0]
    assert (
        spell["radius_tiles"] == 2.0 and spell["radius_px"] == 40.0
    )  # from game data and the Town Hall scale
    hero = out["heroes"][0]
    assert hero["level"] == 40 and hero["equipment"] == [{"name": "Giant Gauntlet", "level": 3}]
    assert hero["path"] == [
        [470, 900],
        [400, 400],
        [600, 400],
    ]  # deploy point, then the target boxes' centres
    assert out["waves"][0]["units"][0]["level"] == 8
    times = [e["second"] for e in out["timeline"]]
    assert times == sorted(times) and out["duration_s"] == 12
    assert [e["kind"] for e in out["timeline"]][:3] == ["troop", "hero", "troop"]
    cast = next(e for e in out["timeline"] if e["kind"] == "spell")
    assert cast["estimated"] is True and "when the Giants reach the Cannon" in cast["text"]
    unknown_gear = derive_script(
        draft(
            heroes=[
                HeroScript(
                    hero="Archer Queen",
                    deploy_second=0,
                    deploy_point=Pt(x=1, y=1),
                    target_box_ids=[],
                    ability=Trigger(at_second=0),
                    ability_reason="x",
                )
            ]
        ),
        plan(),
        village(),
        scout(),
    )
    assert unknown_gear["heroes"][0]["equipment"] is None  # shown as Unknown, never invented


# ---- trap zones ----


def test_trap_zones_are_estimated_polygons_computed_in_code():
    s = scout()
    path = [[480, 950], [400, 400]]  # a long walk over open ground
    funnel = [[400, 950], [600, 950], [400, 400]]
    zones = trap_zones(s["items"], 1000, 1000, 20, [path], funnel, air_army=False)
    kinds = {z["kind"] for z in zones}
    assert {"gap", "town_hall", "funnel"} <= kinds and "air_ring" not in kinds
    for z in zones:
        assert z["label"] == LABEL == "Estimated - traps are invisible in scout view" and z["guess"]
        assert len(z["polygon"]) >= 3 and all(0 <= v <= 1000 for p in z["polygon"] for v in p)
    gap = next(z for z in zones if z["kind"] == "gap")
    assert point_in_polygon(
        (470, 750), [tuple(p) for p in gap["polygon"]]
    )  # covers the open ground on the path
    th = next(z for z in zones if z["kind"] == "town_hall")
    assert th["hole"] and point_in_polygon((500, 440), [tuple(p) for p in th["polygon"]])


def test_air_ring_only_for_an_air_army_and_no_scale_means_no_zones():
    s = scout()
    ring = [
        z
        for z in trap_zones(s["items"], 1000, 1000, 20, [], [], air_army=True)
        if z["kind"] == "air_ring"
    ]
    assert len(ring) == 1 and ring[0]["hole"]  # one Air Defense on the map
    assert not any(
        z["kind"] == "air_ring"
        for z in trap_zones(s["items"], 1000, 1000, 20, [], [], air_army=False)
    )
    assert trap_zones(s["items"], 1000, 1000, None, [], [], air_army=True) == []


def test_air_army_detected_from_game_data():
    air = derive_script(
        draft(
            waves=[
                Wave(
                    second=0,
                    units=[UnitCount(unit="Balloon", count=5)],
                    deploy_points=[Pt(x=480, y=900)],
                    target_box_ids=["c"],
                    purpose="main_push",
                    reason="x",
                )
            ]
        ),
        plan(),
        village(),
        scout(),
    )
    assert air["air_army"] is True and any(z["kind"] == "air_ring" for z in air["trap_zones"])
    assert derive_script(draft(), plan(), village(), scout())["air_army"] is False


def test_hull_helper():
    assert sorted(convex_hull([(0, 0), (10, 0), (10, 10), (0, 10), (5, 5)])) == [
        (0, 0),
        (0, 10),
        (10, 0),
        (10, 10),
    ]


# ---- the loop and the endpoints ----


def setup_run(tmp_path, monkeypatch, status="approved"):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.save_scout(scout())
    db.save_village_state(village())
    db.create_run(
        {
            "id": "r1",
            "scout_id": "s1",
            "player_tag": "#P",
            "player_name": "Tester",
            "town_hall": 10,
            "status": status,
            "round": 0,
            "kind": "battle",
            "plan": plan(),
        }
    )


def test_script_loop_repairs_a_bad_draft_then_stores_the_script(tmp_path, monkeypatch):
    setup_run(tmp_path, monkeypatch)
    inside = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=4)],
                deploy_points=[Pt(x=500, y=500)],
                target_box_ids=["a"],
                purpose="funnel",
                reason="x",
            )
        ]
    )

    def fake(*, model, prompt, schema, image=None):
        if schema is ScriptDraft:
            return (draft() if '"previous_script":' in prompt else inside), False
        assert schema is Critique
        return Critique(objections=[], verdict="approve"), False

    monkeypatch.setattr(llm, "generate", fake)
    r = client.post("/runs/r1/script")
    assert r.status_code == 200 and r.json()["script_status"] == "running"
    run = db.get_run("r1")
    assert run["script_status"] == "approved" and [x["round"] for x in run["script_rounds"]] == [
        0,
        1,
    ]
    assert (
        "is inside the base" in run["script_rounds"][0]["errors"][0]["text"]
        and run["script_rounds"][1]["errors"] == []
    )
    assert "waves" in run["script_rounds"][1]["changed_fields"]
    assert run["script"]["entry"]["side"] == "6" and run["script"]["trap_zones"]
    types = [(e["agent"], e["type"]) for e in db.list_events("r1")]
    assert (
        ("Validator", "validation") in types
        and ("Critic", "verdict") in types
        and ("Battle Strategist", "script") in types
    )


def test_script_stops_after_two_revisions_and_keeps_the_issues(tmp_path, monkeypatch):
    setup_run(tmp_path, monkeypatch)
    inside = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=4)],
                deploy_points=[Pt(x=500, y=500)],
                target_box_ids=["a"],
                purpose="funnel",
                reason="x",
            )
        ]
    )
    monkeypatch.setattr(
        llm,
        "generate",
        lambda *, model, prompt, schema, image=None: (
            (inside, False)
            if schema is ScriptDraft
            else (Critique(objections=[], verdict="approve"), False)
        ),
    )
    build_attack_script("r1")
    run = db.get_run("r1")
    assert (
        len(run["script_rounds"]) == 3
        and run["script_status"] == "accepted_with_issues"
        and run["script_errors"]
    )


def test_script_failure_is_reported_not_raised(tmp_path, monkeypatch):
    setup_run(tmp_path, monkeypatch)

    def broken(**kwargs):
        raise llm.LLMError("Model call budget reached.")

    monkeypatch.setattr(llm, "generate", broken)
    build_attack_script("r1")
    run = db.get_run("r1")
    assert run["script_status"] == "failed" and run["script_error"] == "Model call budget reached."


def test_script_endpoint_guards(tmp_path, monkeypatch):
    setup_run(tmp_path, monkeypatch, status="running")
    assert client.post("/runs/r1/script").status_code == 409  # plan not approved yet
    assert client.post("/runs/nope/script").status_code == 404
    db.update_run("r1", status="approved", script_status="running")
    assert (
        client.post("/runs/r1/script").json()["detail"]
        == "The attack script is already being written."
    )


def test_screenshot_is_stored_for_the_blueprint(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(llm, "generate", scout_fake)
    sid = client.post("/scout?town_hall=10", content=png_bytes()).json()["id"]
    r = client.get(f"/scout/{sid}/image")
    assert (
        r.status_code == 200
        and r.headers["content-type"] == "image/jpeg"
        and r.content[:2] == b"\xff\xd8"
    )
    assert client.get("/scout/nope/image").status_code == 404


# ---- pathing facts for the Critic ----


def test_path_findings_list_crossed_zones_and_nearby_defenses():
    from app.checks.script import path_findings

    s = scout()
    out = derive_script(draft(), plan(), village(), s)
    findings = {f["route"]: f for f in path_findings(out, s)}
    assert set(findings) >= {"hero:Barbarian King", "wave:0", "wave:1"}
    assert (
        "a" in findings["hero:Barbarian King"]["defenses_within_3_tiles"]
    )  # the King walks to the Cannon
    assert "Town Hall" not in str(findings)
    crossed = {z for f in findings.values() for z in f["crosses_trap_zones"]}
    assert crossed <= {z["id"] for z in out["trap_zones"]}


def test_critic_is_given_trap_zones_and_path_findings(tmp_path, monkeypatch):
    setup_run(tmp_path, monkeypatch)
    seen = []

    def fake(*, model, prompt, schema, image=None):
        if schema is ScriptDraft:
            return draft(), False
        seen.append(prompt)
        return Critique(objections=[], verdict="approve"), False

    monkeypatch.setattr(llm, "generate", fake)
    build_attack_script("r1")
    assert (
        '"path_findings"' in seen[0]
        and '"trap_zones"' in seen[0]
        and "Estimated - traps are invisible in scout view" in seen[0]
    )

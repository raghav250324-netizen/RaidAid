"""Roast My Base on a synthetic 1000 x 1000 px map (Town Hall 80 px / 4 tiles = 20 px per tile)."""

from fastapi.testclient import TestClient

from app import db, game_data, llm
from app.agents.roast import DefenseMoves, Move
from app.checks.vulnerability import compute_vulnerability
from app.main import app
from app.routes import runs as runs_route

client = TestClient(app)
RANGES = {"Cannon": {"ground": 9, "air": None}, "Mortar": {"ground": 11, "air": None}}


def box(item_id, label, cx, cy, size=20):
    h = size / 2
    return {
        "id": item_id,
        "label": label,
        "box_2d": [cy - h, cx - h, cy + h, cx + h],
        "confidence": 0.9,
    }


TH = box("th", "Town Hall", 500, 500, 80)


def save_map():
    return db.save_scout(
        {
            "status": "draft",
            "town_hall": 10,
            "items": [],
            "side_counts": {},
            "weak_points": [],
            "flags": [],
            "image_size": [1000, 1000],
        }
    )["id"]


def put(sid, items):
    return client.put(f"/scout/{sid}?confirm=false", json={"items": [TH, *items]}).json()


def test_factors_are_computed_from_the_map(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", RANGES)
    sid = save_map()
    saved = put(
        sid,
        [box("a", "Cannon", 100, 100), box("b", "Mortar", 120, 100), box("c", "Cannon", 800, 800)],
    )
    v = compute_vulnerability(saved)
    f = {x["id"]: x for x in v["factors"]}
    assert (
        f["spell_coverage"]["value"] == "2 of 3" and f["spell_coverage"]["vulnerability"] == 66.7
    )  # a and b fit in one spell
    assert (
        f["side_imbalance"]["value"] == "2 of 3" and f["side_imbalance"]["vulnerability"] == 66.7
    )  # sides: 12 has two, 6 has one, 3 and 9 have none
    assert (
        f["weakest_side_reach"]["value"] == "0 of 3"
        and f["weakest_side_reach"]["vulnerability"] == 100.0
    )  # nothing reaches the 3 o'clock entry (first empty side)
    assert (
        v["score"] == 77.8 and v["level"] == "High" and v["measured_factors"] == 3
    )  # (66.7 + 66.7 + 100) / 3
    assert "not a prediction" in v["disclaimer"]


def test_unknown_ranges_leave_that_factor_out_instead_of_guessing(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", {})
    saved = put(
        save_map(),
        [box("a", "Cannon", 100, 100), box("b", "Mortar", 120, 100), box("c", "Cannon", 800, 800)],
    )
    v = compute_vulnerability(saved)
    reach = next(f for f in v["factors"] if f["id"] == "weakest_side_reach")
    assert reach["unknown"] and "range unknown" in reach["detail"]
    assert (
        v["measured_factors"] == 2 and v["score"] == 66.7
    )  # mean of the two measured factors only


def test_no_defenses_or_no_town_hall_is_unknown():
    v = compute_vulnerability({"items": [], "side_counts": {}, "image_size": [1000, 1000]})
    assert v["score"] is None and v["level"] is None and all(f["unknown"] for f in v["factors"])


def test_dragging_a_box_recomputes_the_score(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", RANGES)
    sid = save_map()
    items = [
        box("a", "Cannon", 100, 100),
        box("b", "Mortar", 120, 100),
        box("c", "Cannon", 800, 800),
    ]
    put(sid, items)
    before = client.get(f"/scout/{sid}/vulnerability").json()
    moved = [
        items[0],
        box("b", "Mortar", 300, 300),
        items[2],
    ]  # the player drags the Mortar away from the Cannon
    put(sid, moved)
    after = client.get(f"/scout/{sid}/vulnerability").json()

    def cov(v):
        return next(f for f in v["factors"] if f["id"] == "spell_coverage")

    assert cov(before)["value"] == "2 of 3" and cov(after)["value"] == "1 of 3"
    assert cov(after)["vulnerability"] < cov(before)["vulnerability"]
    assert client.get("/scout/nope/vulnerability").status_code == 404


def test_roast_moves_keep_only_valid_moves_that_cite_real_boxes(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", RANGES)
    sid = save_map()
    put(sid, [box("a", "Cannon", 100, 100), box("b", "Mortar", 120, 100)])

    def fake(*, model, prompt, schema, image=None):
        assert schema is DefenseMoves and '"best_spell_spots"' in prompt
        return DefenseMoves(
            moves=[
                Move(
                    text="Move the Mortar away from the Cannon.",
                    box_ids=["b", "a"],
                    reason="One spell reaches both.",
                ),
                Move(text="Move this one.", box_ids=["zzz"], reason="No such box."),  # unknown id
                Move(text="Upgrade it to level 12.", box_ids=["a"], reason="x"),  # claims a level
                Move(text="Nothing cited.", box_ids=[], reason="x"),
            ]
        ), False

    monkeypatch.setattr(llm, "generate", fake)
    r = client.post(f"/scout/{sid}/roast-moves").json()
    assert [m["box_ids"] for m in r["moves"]] == [["b", "a"]] and r["dropped"] == 3
    empty = db.save_scout(
        {
            "status": "draft",
            "town_hall": 10,
            "items": [],
            "side_counts": {},
            "weak_points": [],
            "flags": [],
        }
    )["id"]
    assert client.post(f"/scout/{empty}/roast-moves").status_code == 409
    assert client.post("/scout/nope/roast-moves").status_code == 404


def test_battle_run_can_be_flagged_as_a_roast(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    sid = save_map()
    put(sid, [box("a", "Cannon", 100, 100)])
    client.put(f"/scout/{sid}", json={"items": [TH, box("a", "Cannon", 100, 100)]})  # confirm

    async def fake_village(tag):
        return {"player_tag": tag, "name": "Me", "town_hall": 10, "units": [], "heroes": []}

    monkeypatch.setattr(runs_route, "fetch_village_state", fake_village)
    monkeypatch.setattr(runs_route, "run_graph", lambda *a, **k: None)
    r = client.post("/runs/battle", json={"scout_id": sid, "player_tag": "#2PP", "roast": True})
    assert r.status_code == 200 and db.get_run(r.json()["run_id"])["roast"] is True

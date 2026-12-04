"""Coverage maths on a synthetic 1000 x 1000 px map. Town Hall is 80 px wide and 4 tiles wide, so 1 tile = 20 px:
Lightning (2 tiles) = 40 px radius, Earthquake (3.5 tiles) = 70 px radius."""

from fastapi.testclient import TestClient

from app import db, game_data
from app.checks.overlays import (
    best_spots,
    build_overlays,
    build_rings,
    load_spell_priority,
    tile_size_px,
)
from app.checks.scout_counts import clean_items
from app.main import app

client = TestClient(app)


def box(item_id, label, cx, cy, size=20, confidence=0.9):
    h = size / 2
    return {
        "id": item_id,
        "label": label,
        "box_2d": [cy - h, cx - h, cy + h, cx + h],
        "confidence": confidence,
    }


TH = box("th", "Town Hall", 500, 500, size=80)


def synthetic_map(extra):
    return {"items": [TH, *extra], "image_size": [1000, 1000]}


def test_tile_size_from_town_hall_box_and_footprint():
    assert game_data.footprint_tiles("Town Hall") == 4
    assert tile_size_px([TH], 1000, 1000) == 20
    assert (
        tile_size_px([TH], 2000, 1000) == 40
    )  # twice as many pixels across: the scale follows the image size
    assert tile_size_px([], 1000, 1000) is None


def test_best_spots_rank_by_covered_count_and_do_not_repeat_subsets():
    items = [
        box("a1", "Cannon", 100, 100),
        box("a2", "Mortar", 120, 100),
        box("a3", "Cannon", 110, 120),  # 3 within one 40 px circle
        box("b1", "Cannon", 800, 100),
        box("b2", "Cannon", 830, 100),  # 2 together
        box("c1", "Cannon", 800, 800),  # alone
    ]
    spots = best_spots(items, radius_px=40, tile_px=20, width=1000, height=1000, priority=[])
    assert [s["covered_ids"] for s in spots] == [["a1", "a2", "a3"], ["b1", "b2"], ["c1"]]
    assert [s["count"] for s in spots] == [3, 2, 1]
    # the spot really covers what it says: every covered centre is within the radius
    cx, cy = spots[0]["center_px"]
    for item in items[:3]:
        ix, iy = (
            (item["box_2d"][1] + item["box_2d"][3]) / 2,
            (item["box_2d"][0] + item["box_2d"][2]) / 2,
        )
        assert ((ix - cx) ** 2 + (iy - cy) ** 2) ** 0.5 <= 40


def test_town_hall_is_not_a_target_and_far_apart_defenses_need_separate_spots():
    items = [
        box("a", "Cannon", 480, 500),
        box("b", "Cannon", 700, 500),
    ]  # next to the Town Hall, 220 px apart
    spots = best_spots([TH, *items], 40, 20, 1000, 1000, [])
    assert [s["covered_ids"] for s in spots] == [["a"], ["b"]]


def test_a_defense_outside_the_radius_is_not_covered():
    items = [
        box("a", "Cannon", 100, 100),
        box("b", "Cannon", 100, 200),
    ]  # 100 px apart: a circle needs radius 50 to reach both
    assert [s["covered_ids"] for s in best_spots(items, 49, 20, 1000, 1000, [])] == [["a"], ["b"]]
    assert best_spots(items, 60, 20, 1000, 1000, [])[0]["covered_ids"] == [
        "a",
        "b",
    ]  # (grid step is half a tile, so not exact at the limit)


def test_ties_are_broken_by_the_priority_list():
    items = [
        box("x1", "Cannon", 100, 100),
        box("x2", "Mortar", 120, 100),  # two low-priority defenses (higher on the screen)
        box("y1", "Inferno Tower", 800, 800),
        box("y2", "Eagle Artillery", 820, 800),
    ]
    by_position = best_spots(items, 40, 20, 1000, 1000, priority=[])
    assert by_position[0]["covered_ids"] == ["x1", "x2"]  # no list: top of the screenshot first
    by_priority = best_spots(
        items, 40, 20, 1000, 1000, priority=["Inferno Tower", "Eagle Artillery"]
    )
    assert by_priority[0]["covered_ids"] == ["y1", "y2"]
    assert by_priority[0]["priority_score"] > by_priority[1]["priority_score"]


def test_more_defenses_beats_priority():
    items = [
        box("p", "Inferno Tower", 800, 800),
        box("a", "Cannon", 100, 100),
        box("b", "Cannon", 120, 100),
    ]
    assert best_spots(items, 40, 20, 1000, 1000, priority=["Inferno Tower"])[0]["covered_ids"] == [
        "a",
        "b",
    ]


def test_priority_line_is_read_from_strategies(tmp_path):
    f = tmp_path / "s.md"
    f.write_text("notes\nSpell priority: Inferno Tower, Eagle Artillery ,X-Bow\n", encoding="utf-8")
    assert load_spell_priority(f) == ["Inferno Tower", "Eagle Artillery", "X-Bow"]
    assert load_spell_priority(tmp_path / "missing.md") == []
    f.write_text("nothing here", encoding="utf-8")
    assert load_spell_priority(f) == []


def test_rings_skip_unknown_ranges_and_draw_ground_and_air(monkeypatch):
    items = [
        TH,
        box("c", "Cannon", 100, 100),
        box("m", "Mortar", 200, 200),
        box("t", "Archer Tower", 300, 300),
    ]
    monkeypatch.setattr(
        game_data,
        "DEFENSE_RANGES",
        {"Cannon": {"ground": 9, "air": None}, "Archer Tower": {"ground": 10, "air": 10}},
    )
    rings = build_rings(items, 20, 1000, 1000)
    by = {(r["id"], r["kind"]): r for r in rings}
    assert (
        by[("c", "ground")]["radius_px"] == 180 and ("c", "air") not in by
    )  # Cannon cannot hit air
    assert by[("t", "ground")]["radius_px"] == 200 and by[("t", "air")]["radius_px"] == 200
    assert by[("m", None)]["status"] == "range unknown" and by[("m", None)]["radius_px"] is None
    assert not any(r["id"] == "th" for r in rings)


def test_overlays_without_ranges_or_town_hall_say_so(monkeypatch):
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", {})
    out = build_overlays(synthetic_map([box("c", "Cannon", 100, 100)]), priority=[])
    assert out["approximate"] is True and out["tile_px"] == 20
    assert [r["status"] for r in out["rings"]] == ["range unknown"]
    assert (
        out["spell_spots"]["Lightning Spell"]["radius_tiles"] == 2.0
    )  # from game data, never typed in
    assert out["spell_spots"]["Lightning Spell"]["spots"][0]["covered_ids"] == ["c"]

    no_hall = build_overlays(
        {"items": [box("c", "Cannon", 100, 100)], "image_size": [1000, 1000]}, priority=[]
    )
    assert no_hall["tile_px"] is None and no_hall["spell_spots"]["Lightning Spell"]["spots"] == []
    assert no_hall["rings"][0]["status"] == "range unknown"


def test_levels_are_only_kept_when_valid():
    raw = [
        {"id": "a", "label": "Cannon", "box_2d": [0, 0, 10, 10], "confidence": 1, "level": 12},
        {"id": "b", "label": "Cannon", "box_2d": [20, 20, 30, 30], "confidence": 1, "level": 0},
        {"id": "c", "label": "Cannon", "box_2d": [40, 40, 50, 50], "confidence": 1, "level": "x"},
        {"id": "d", "label": "Cannon", "box_2d": [60, 60, 70, 70], "confidence": 1},
    ]
    assert [i["level"] for i in clean_items(raw, ("Cannon",))] == [12, None, None, None]


def test_overlays_endpoint_and_draft_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", {"Cannon": {"ground": 9, "air": None}})
    saved = db.save_scout(
        {
            "status": "draft",
            "town_hall": 10,
            "items": [],
            "side_counts": {},
            "weak_points": [],
            "flags": [],
            "image_size": [1000, 1000],
        }
    )
    sid = saved["id"]
    items = [
        {"id": "th", "label": "Town Hall", "box_2d": [460, 460, 540, 540], "confidence": 0.9},
        {"id": "c", "label": "Cannon", "box_2d": [90, 90, 110, 110], "confidence": 0.6, "level": 7},
    ]
    put = client.put(f"/scout/{sid}?confirm=false", json={"items": items}).json()
    assert put["status"] == "draft" and put["side_counts"]["12"]["total"] == 1
    assert [i["level"] for i in put["items"]] == [None, 7]

    out = client.get(f"/scout/{sid}/overlays").json()
    assert out["tile_px"] == 20 and out["approximate"] is True
    assert out["rings"][0]["radius_px"] == 180
    assert out["spell_spots"]["Lightning Spell"]["spots"][0]["covered_ids"] == ["c"]
    assert client.get("/scout/nope/overlays").status_code == 404


def test_threats_list_the_key_defenses_by_label(monkeypatch):
    monkeypatch.setattr(game_data, "DEFENSE_RANGES", {})
    out = build_overlays(
        synthetic_map(
            [
                box("s1", "Scattershot", 100, 100),
                box("i1", "Inferno Tower", 200, 200),
                box("i2", "Inferno Tower", 300, 300),
                box("ad", "Air Defense", 400, 100),
                box("cc", "Clan Castle", 500, 800),
            ]
        ),
        priority=[],
    )
    assert out["threats"] == {
        "Scattershot": ["s1"],
        "Inferno Tower": ["i1", "i2"],
        "Air Defense": ["ad"],
        "Clan Castle": ["cc"],
    }
    assert any(
        r["label"] == "Clan Castle" and r["status"] == "range unknown" for r in out["rings"]
    )  # no range in game data: shown as unknown, never guessed


def test_clan_castle_is_a_scout_label_for_the_building_only():
    from app.agents.scout import ALLOWED_LABELS, _vision_prompt

    assert (
        "Clan Castle" in ALLOWED_LABELS
        and "never say anything about the troops" in _vision_prompt()
    )

import json
import os

import coc

from app.agents.scout import ALLOWED_LABELS, validate_weak_points
from app.checks.scout_counts import build_scout_view, count_flags, side_of
from tests.eval_scout import compare


def box(cx, cy, size=40):
    return [cy - size // 2, cx - size // 2, cy + size // 2, cx + size // 2]


def item(id_, label, cx, cy):
    return {"id": id_, "label": label, "box_2d": box(cx, cy), "confidence": 0.9}


def test_allowed_labels_are_real_building_names():
    path = os.path.join(os.path.dirname(coc.__file__), "static", "static_data.json")
    with open(path, encoding="utf-8") as f:
        names = {b["name"] for b in json.load(f)["buildings"]}
    assert set(ALLOWED_LABELS) <= names


def test_sides_and_counts():
    items = [
        item("th", "Town Hall", 500, 500),
        item("a", "Cannon", 500, 200),  # above -> 12
        item("b", "Mortar", 800, 500),  # right -> 3
        item("c", "Cannon", 500, 800),  # below -> 6
        item("d", "Cannon", 200, 500),  # left -> 9
        item("e", "Archer Tower", 480, 100),  # above -> 12
    ]
    view = build_scout_view(items, ALLOWED_LABELS, 10)
    counts = {s: view["side_counts"][s]["total"] for s in view["side_counts"]}
    assert counts == {"12": 2, "3": 1, "6": 1, "9": 1}
    assert view["side_counts"]["12"]["by_label"] == {"Cannon": 1, "Archer Tower": 1}
    assert side_of(items[1], items[0]) == "12"


def test_unknown_labels_dropped_and_boxes_clamped():
    raw = [
        {"id": "x", "label": "Dragon Statue", "box_2d": [0, 0, 10, 10], "confidence": 1},
        {"id": "y", "label": "cannon", "box_2d": [-50, 990, 1200, 1100], "confidence": 3},
        {"id": "z", "label": "Cannon", "box_2d": [10, 10, 10, 10], "confidence": 1},
    ]
    view = build_scout_view(raw, ALLOWED_LABELS, 10)
    assert [i["label"] for i in view["items"]] == ["Cannon"]
    assert view["items"][0]["box_2d"] == [0, 990, 1000, 1000]
    assert view["items"][0]["confidence"] == 1.0


def test_no_town_hall_flagged():
    view = build_scout_view([item("a", "Cannon", 100, 100)], ALLOWED_LABELS, 10)
    assert view["side_counts"] == {}
    assert view["flags"][0]["type"] == "no_town_hall"


def test_two_town_halls_flagged_above_limit():
    items = [item("a", "Town Hall", 100, 100), item("b", "Town Hall", 700, 700)]
    assert count_flags(items, 10) == [
        {"type": "count_above_limit", "label": "Town Hall", "count": 2, "limit": 1}
    ]


def test_weak_points_must_cite_real_data():
    items = [item("th", "Town Hall", 500, 500), item("a", "Cannon", 500, 200)]
    view = build_scout_view(items, ALLOWED_LABELS, 10)
    good = {
        "title": "Quiet right side",
        "entry_zone": "3",
        "reason": "No defenses on this side.",
        "box_ids": ["a"],
        "cited_counts": [{"side": "12", "total": 1}, {"side": "3", "total": 0}],
    }
    wrong_count = {**good, "cited_counts": [{"side": "3", "total": 4}]}
    bad_id = {**good, "box_ids": ["zzz"]}
    trap = {**good, "reason": "Probably a trap here."}
    kept = validate_weak_points(
        [good, wrong_count, bad_id, trap], view["items"], view["side_counts"]
    )
    assert kept == [good]


def test_eval_compare():
    truth = [
        {"label": "Cannon", "box_2d": box(100, 100)},
        {"label": "Cannon", "box_2d": box(500, 500)},
        {"label": "Mortar", "box_2d": box(800, 800)},
    ]
    found = [
        {"label": "Cannon", "box_2d": box(105, 100)},
        {"label": "Cannon", "box_2d": box(900, 100)},
    ]
    assert compare(found, truth) == {
        "Cannon": {"found": 1, "missed": 1, "extra": 1},
        "Mortar": {"found": 0, "missed": 1, "extra": 0},
    }

import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from app import benchmark, db, llm
from app.agents.scout import DetectedItem, Detection, SideCount, WeakPoint, WeakPoints
from app.benchmark import BaselineResult, categorize_errors, detection_metrics
from app.council.state import Briefing, Critique, Plan
from app.main import app
from app.routes import benchmark as benchmark_route

VILLAGE = {
    "player_tag": "#P",
    "name": "Tester",
    "town_hall": 10,
    "units": [{"name": "Barbarian", "kind": "troop", "level": 5, "housing_space": 1}],
    "heroes": [],
    "equipment": [],
    "army_capacity": None,
    "spell_capacity": None,
}
TH = DetectedItem(id="th", label="Town Hall", box_2d=[480, 480, 520, 520], confidence=0.9)
CANNON = DetectedItem(id="a", label="Cannon", box_2d=[100, 480, 140, 520], confidence=0.8)


def plan(army_unit, target):
    return Plan(
        army=[{"unit": army_unit, "count": 1}],
        spells=[],
        siege_machine="",
        clan_castle_request=[],
        entry_side="3",
        funnel_targets=[{"box_id": target, "note": "x"}],
        spell_placements=[],
        hero_timing=[],
        steps=[{"second": 0, "text": "go", "box_id": target}],
        answers=[],
    )


def fake_generate(*, model, prompt, schema, image=None):
    llm.usage["live_calls"] += 1
    llm.usage["input_tokens"] += 10
    llm.usage["output_tokens"] += 5
    if (
        schema is BaselineResult
    ):  # one prompt: an extra Mortar, a unit the player does not own, a target that is not on the map
        return BaselineResult(
            items=[
                TH,
                CANNON,
                DetectedItem(id="m", label="Mortar", box_2d=[800, 800, 840, 840], confidence=0.5),
            ],
            plan=plan("Dragon", "zzz"),
        ), False
    if schema is Detection:
        return Detection(items=[TH, CANNON]), False
    if schema is WeakPoints:
        wp = WeakPoint(
            title="Open right",
            entry_zone="3",
            reason="Nothing on this side.",
            box_ids=["a"],
            cited_counts=[SideCount(side="3", total=0), SideCount(side="12", total=1)],
        )
        return WeakPoints(weak_points=[wp]), False
    if schema is Plan:  # first draft is illegal, the revision (prompt has previous_plan) is fixed
        return (
            plan("Barbarian", "a") if '"previous_plan":' in prompt else plan("Dragon", "a")
        ), False
    if schema is Critique:
        return Critique(objections=[], verdict="approve"), False
    if schema is Briefing:
        return Briefing(lines=["1", "2", "3", "4", "5"]), False
    raise AssertionError(schema)


def test_metrics_found_missed_extra_precision_recall():
    truth = [
        {"label": "Cannon", "box_2d": [100, 480, 140, 520]},
        {"label": "Mortar", "box_2d": [10, 10, 50, 50]},
    ]
    detected = [
        {"label": "Cannon", "box_2d": [100, 480, 140, 520]},
        {"label": "Cannon", "box_2d": [600, 600, 640, 640]},
    ]
    m = detection_metrics(detected, truth)
    assert m["per_label"]["Cannon"] == {
        "found": 1,
        "missed": 0,
        "extra": 1,
        "precision": 0.5,
        "recall": 1.0,
    }
    assert m["per_label"]["Mortar"]["missed"] == 1 and m["per_label"]["Mortar"]["precision"] is None
    assert m["total"]["found"] == 1 and m["total"]["missed"] == 1 and m["total"]["extra"] == 1


def test_error_categories():
    errors = [
        {"field": "army", "text": '"Dragon" is not unlocked'},
        {"field": "hero_timing", "text": "x"},
        {
            "field": "funnel_targets",
            "text": 'Target "z" does not exist on the confirmed scout map.',
        },
        {"field": "entry_side", "text": "no zones"},
        {"field": "steps", "text": "no steps"},
    ]
    assert categorize_errors(errors) == {
        "illegal_army": 2,
        "missing_targets": 1,
        "entry_side": 1,
        "other": 1,
    }


def test_benchmark_end_to_end_with_fake_model(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "app.db")
    monkeypatch.setattr(llm, "generate", fake_generate)
    for key in llm.usage:
        monkeypatch.setitem(llm.usage, key, 0)
    pack = tmp_path / "pack"
    (pack / "screenshots").mkdir(parents=True)
    (pack / "ground_truth").mkdir()
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "green").save(buf, format="PNG")
    (pack / "screenshots" / "base1.png").write_bytes(buf.getvalue())
    (pack / "screenshots" / "no_truth.png").write_bytes(buf.getvalue())
    (pack / "ground_truth" / "base1.json").write_text(
        json.dumps(
            {
                "town_hall": 10,
                "items": [
                    {"label": "Town Hall", "box_2d": [480, 480, 520, 520]},
                    {"label": "Cannon", "box_2d": [100, 480, 140, 520]},
                ],
            }
        ),
        encoding="utf-8",
    )

    result = benchmark.run_benchmark(pack, village=VILLAGE)

    assert [s["name"] for s in result["skipped"]] == ["no_truth.png"]
    base = result["images"][0]["approaches"]["baseline"]
    pipe = result["images"][0]["approaches"]["pipeline"]
    assert (
        base["detection"]["total"]["extra"] == 1
        and base["detection"]["total"]["precision"] == 2 / 3
    )
    assert pipe["detection"]["total"] == {
        "found": 2,
        "missed": 0,
        "extra": 0,
        "precision": 1.0,
        "recall": 1.0,
    }
    # baseline made an illegal army, a missing target, and (having no Scout) no entry zones
    assert base["plan"]["by_category"] == {
        "illegal_army": 1,
        "missing_targets": 2,
        "entry_side": 1,
        "other": 0,
    }  # "zzz" is cited in funnel_targets and in a step
    assert (
        base["usage"]["live_calls"] == 1 and base["usage"]["input_tokens"] == 10
    )  # measured, not typed
    # pipeline: first draft had an illegal army, the loop repaired it
    p = pipe["plan"]
    assert (
        p["first_draft_errors"]["illegal_army"] == 1
        and p["final_errors"] == 0
        and p["validator_repairs"] == 1
    )
    assert [r["round"] for r in p["rounds"]] == [0, 1] and "army" in p["rounds"][1][
        "changed_fields"
    ]
    assert p["status"] == "approved"
    assert (
        pipe["usage"]["live_calls"] == 7 and pipe["latency_s"] > 0
    )  # scout 2 + strategist 2 + critic 2 + briefing 1
    assert (
        result["summary"]["pipeline"]["validator_errors"] == 0
        and result["summary"]["baseline"]["validator_errors"] == 4
    )
    assert (
        pack / "benchmark.json"
    ).exists() and tmp_path / "app.db" == db.DB_PATH  # app database path restored


def test_benchmark_without_village_measures_detection_only(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "generate", fake_generate)
    pack = tmp_path / "pack"
    (pack / "screenshots").mkdir(parents=True)
    (pack / "ground_truth").mkdir()
    buf = io.BytesIO()
    Image.new("RGB", (300, 300)).save(buf, format="PNG")
    (pack / "screenshots" / "b.png").write_bytes(buf.getvalue())
    (pack / "ground_truth" / "b.json").write_text(json.dumps({"items": []}), encoding="utf-8")
    r = benchmark.run_benchmark(pack, village=None)
    assert r["skipped"][0]["reason"].startswith('ground truth has no "town_hall"')
    r = benchmark.run_benchmark(pack, village=None, default_town_hall=10)
    assert r["images"][0]["approaches"]["pipeline"]["plan"] is None


def test_benchmark_endpoint(tmp_path, monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(benchmark_route, "BENCHMARK_FILE", tmp_path / "none.json")
    r = client.get("/benchmark")
    body = r.json()
    assert r.status_code == 200 and body["status"] == "not_measured"
    assert "scripts/benchmark.py" in body["command"]
    f = tmp_path / "b.json"
    f.write_text('{"mode": "replay"}', encoding="utf-8")
    monkeypatch.setattr(benchmark_route, "BENCHMARK_FILE", f)
    assert client.get("/benchmark").json() == {"mode": "replay"}

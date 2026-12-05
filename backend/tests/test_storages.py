"""Storages from the village export. The export lists storage buildings with their levels; the capacity of a storage
comes from game_data, which has none bundled, so it stays Unknown and near-full storage is not checked. Once a trusted
capacity table is filled, "storage near full" and "spend before overflow" work on the export's real storages."""

import json

from fastapi.testclient import TestClient

from app import db, game_data
from app.checks.callouts import economy_callouts
from app.checks.schedule import known_storages
from app.main import app
from app.village_export import parse_export
from tests.test_economy import NOW, RULES_X, export, gid
from tests.test_village import RULES, VILLAGE, schedule_for

client = TestClient(app)
# Test values only (not game facts): what a filled capacity table could say for the levels used below.
TEST_CAPACITY = {"Gold Storage": {11: 1000, 12: 2000}, "Elixir Storage": {12: 3000}}


def with_storages(**over):
    base = export()
    base["buildings"] += [
        {"data": gid("buildings", "Gold Storage"), "lvl": 12, "cnt": 2},
        {"data": gid("buildings", "Gold Storage"), "lvl": 11, "cnt": 1, "timer": 600},
        {"data": gid("buildings", "Elixir Storage"), "lvl": 12, "cnt": 1},
    ]
    return {**base, **over}


def test_the_bundled_game_data_has_no_storage_capacity():
    assert game_data.STORAGE_CAPACITY == {}
    assert game_data.storage_capacity("Gold Storage", 12) is None


def test_storage_buildings_are_read_from_the_export_with_capacity_unknown():
    named = [{"name": "Gold", "amount": 3500}]
    s = parse_export(with_storages(resources=named), None, NOW)
    gold, elixir = s["storages"]
    assert gold == {
        "kind": "Gold Storage",
        "resource": "Gold",
        "count": 3,  # two at level 12, one at level 11 (still a storage while it is upgraded)
        "levels": [12, 12, 11],
        "capacity": None,  # Unknown: never guessed
        "current": 3500,  # the export named it
    }
    assert elixir["count"] == 1 and elixir["capacity"] is None and elixir["current"] is None
    assert parse_export(export(), None, NOW)["storages"] is None  # no storage in the export


def test_the_import_route_says_storage_capacity_is_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    body = client.post("/village/import", content=json.dumps(with_storages())).json()
    assert "storages" not in body["unknown"] and "storage_capacity" in body["unknown"]


def test_the_schedule_explains_why_near_full_storage_was_not_checked():
    village = parse_export(with_storages(), None, NOW)
    result = schedule_for({**VILLAGE, "storages": village["storages"]}, rules=RULES)
    assert result["storage_flags"] == []
    assert any("Storage capacity is Unknown" in u for u in result["unknowns"])
    assert not any(u.startswith("Storages are Unknown") for u in result["unknowns"])


def test_with_a_capacity_table_near_full_and_overflow_use_the_export_storages(monkeypatch):
    monkeypatch.setattr(game_data, "STORAGE_CAPACITY", TEST_CAPACITY)
    village = parse_export(with_storages(), None, NOW)
    gold, elixir = village["storages"]
    assert gold["capacity"] == 2 * 2000 + 1000 and elixir["capacity"] == 3000
    # Amounts the player typed on the Village page fill the resources the export did not name.
    village = {**village, "resources": {"Gold": 4750, "Elixir": 2900}}
    assert [round(s["percent"]) for s in known_storages(village)] == [95, 97]

    result = schedule_for(
        {**VILLAGE, "storages": village["storages"], "resources": village["resources"]}
    )
    assert [f["storage"] for f in result["storage_flags"]] == ["Gold Storage", "Elixir Storage"]
    assert not any("Storage" in u for u in result["unknowns"])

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
    plan = {"war_windows": [], "lanes": lanes, "unknowns": [], "assumptions": []}
    texts = [c["text"] for c in economy_callouts({**village, "heroes": []}, plan, RULES_X, NOW)]
    assert any(
        t.startswith("Gold Storage is 95% full. The plan spends 120,000 Gold") for t in texts
    )
    assert any(
        "Elixir Storage is 97% full and no planned upgrade spends Elixir" in t for t in texts
    )


def test_a_storage_with_no_known_amount_is_not_measured(monkeypatch):
    monkeypatch.setattr(game_data, "STORAGE_CAPACITY", TEST_CAPACITY)
    village = parse_export(with_storages(), None, NOW)  # no resources named or typed
    assert known_storages(village) == []

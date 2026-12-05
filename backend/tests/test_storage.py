"""The storage interface behaves the same on SQLite and on Postgres. Every test here runs on both backends;
the Postgres one is skipped unless TEST_DATABASE_URL is set (CI sets it with a Postgres service)."""

import os
import time

import pytest

from app import db
from app.storage import PostgresStorage, SqliteStorage, Storage


@pytest.fixture(params=["sqlite", "postgres"])
def store(request, tmp_path) -> Storage:
    if request.param == "sqlite":
        return SqliteStorage(lambda: tmp_path / "s.db")
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    pg = PostgresStorage(url)
    pg.clear_for_tests()
    return pg


def test_scout_map_image_and_cache_key(store):
    saved = store.save_scout({"status": "draft", "n": 1}, cache_key="k1")
    assert store.get_scout(saved["id"])["n"] == 1
    assert store.get_scout_by_key("k1")["id"] == saved["id"]
    assert store.get_scout_by_key("nope") is None
    store.save_scout({**saved, "n": 2})  # same id: updated, not duplicated
    assert store.get_scout(saved["id"])["n"] == 2
    store.save_image(saved["id"], b"\xff\xd8jpeg")
    store.save_image(saved["id"], b"\xff\xd8second")  # replaces
    assert store.get_image(saved["id"]) == b"\xff\xd8second"
    assert store.get_image("missing") is None


def test_runs_update_merges_and_latest_run_is_newest_first(store):
    store.create_run({"id": "a", "player_tag": "#P", "kind": "battle", "status": "approved"})
    store.create_run({"id": "b", "player_tag": "#P", "kind": "battle", "status": "approved"})
    store.create_run({"id": "c", "player_tag": "#P", "kind": "village", "status": "approved"})
    assert store.update_run("a", status="failed", error="x")["status"] == "failed"
    assert store.get_run("a")["error"] == "x" and store.get_run("a")["player_tag"] == "#P"
    assert store.get_run("zzz") is None
    assert store.latest_run("#P", "battle", ("approved",))["id"] == "b"
    assert store.latest_run("#P", "village", ("approved",))["id"] == "c"
    assert store.latest_run("#P", "battle", ("running",)) is None
    assert store.latest_run("#OTHER", "battle", ("approved",)) is None


def test_events_come_back_in_order_and_after_an_id(store):
    first = store.add_event("r", "Base Scout", "note", "one", {"k": 1})
    second = store.add_event("r", "Critic", "note", "two", {})
    store.add_event("other", "Critic", "note", "elsewhere", {})
    assert second["id"] > first["id"]
    assert [e["text"] for e in store.list_events("r")] == ["one", "two"]
    assert [e["text"] for e in store.list_events("r", first["id"])] == ["two"]
    assert store.list_events("r")[0]["data"] == {"k": 1}


def test_plans_and_village_states(store):
    store.save_plan("r", 0, {"x": 1})
    store.save_plan("r", 1, {"x": 2})
    assert [(p["round"], p["plan"]["x"]) for p in store.list_plans("r")] == [(0, 1), (1, 2)]
    store.save_village_state({"player_tag": "#P", "v": 1})
    store.save_village_state({"player_tag": "#P", "v": 2})
    assert store.latest_village_state("#P")["v"] == 2
    assert store.latest_village_state("#none") is None


def test_player_profile_cache_expires(store):
    store.save_profile("#P", {"a": 1})
    assert store.get_profile("#P", 60) == {"a": 1}
    time.sleep(0.05)
    assert store.get_profile("#P", 0.01) is None
    assert store.get_profile("#unknown", 60) is None


def test_model_call_log_counts_live_and_replayed_separately(store):
    store.log_call("r", False, 100, 40)
    store.log_call("r", False, 10, 5)
    store.log_call("r", True)
    store.log_call("other", False, 1, 1)
    assert store.run_usage("r") == {
        "live_calls": 2,
        "replayed_calls": 1,
        "input_tokens": 110,
        "output_tokens": 45,
    }
    assert store.usage_totals() == {
        "live_calls": 3,
        "replayed_calls": 1,
        "input_tokens": 111,
        "output_tokens": 46,
    }
    assert store.calls_today() == 3
    assert all(
        type(v) is int for v in store.usage_totals().values()
    )  # JSON-friendly, never Decimal


def test_memory_outcome_is_recorded_once_and_lessons_filter_by_town_hall(store):
    oid = store.save_outcome("r", 2, 81.5, "manual")
    assert isinstance(oid, int)
    assert store.save_outcome("r", 3, 100.0, "manual") is None  # one outcome per run
    assert store.get_outcome("r")["stars"] == 2 and store.get_outcome("r")["destruction"] == 81.5
    assert store.get_outcome("none") is None
    for i in range(4):
        store.add_lesson("r", 10, f"lesson {i}", oid)
    store.add_lesson("r", 14, "other town hall", oid)
    assert [x["text"] for x in store.lessons_for(10)] == ["lesson 3", "lesson 2", "lesson 1"]
    assert [x["text"] for x in store.recent_lessons(14)] == ["other town hall"]
    assert len(store.recent_lessons(None, 10)) == 5


def test_settings_are_saved_and_replaced(store):
    assert store.get_setting("rules") is None
    store.set_setting("rules", "one")
    store.set_setting("rules", "two")
    assert store.get_setting("rules") == "two"


def test_the_graph_checkpoint_survives_pause_and_resume(store, monkeypatch):
    """The real council on this storage: pause before a node, then resume from the saved checkpoint."""
    from app import llm
    from app.council import graph
    from tests.test_council import GOOD_PLAN, VILLAGE, FakeLLM, critique, make_scout_map

    monkeypatch.setattr(graph, "_graphs", {})
    previous = db.use_storage(store)
    try:
        monkeypatch.setattr(llm, "generate", FakeLLM([GOOD_PLAN], [critique("approve")]))
        db.create_run({"id": "cp1", "status": "running", "round": 0})
        graph.run_graph(
            "cp1",
            start={
                "run_id": "cp1",
                "scout_map": make_scout_map(),
                "village": VILLAGE,
                "strategies": "",
                "lessons": [],
                "round": 0,
                "live_calls": 0,
                "validator_errors": [],
                "warnings": [],
                "objections": [],
            },
        )
        assert db.get_run("cp1")["status"] in ("approved", "accepted_with_issues")
        snapshot = graph.get_graph("battle").get_state({"configurable": {"thread_id": "cp1"}})
        assert snapshot.values["run_id"] == "cp1"  # the checkpoint is in this storage
        assert [e["type"] for e in db.list_events("cp1")]  # and the events too
    finally:
        db.use_storage(previous)


def test_rules_are_kept_in_the_database_when_storage_is_not_a_file(store, monkeypatch):
    from app import rules

    if store.kind == "sqlite":
        pytest.skip("with SQLite the rules stay in knowledge/rules.json")
    previous = db.use_storage(store)
    try:
        assert rules.load()["max_calls_per_day"] == rules.DEFAULTS["max_calls_per_day"]
        saved = rules.save({**rules.DEFAULTS, "max_calls_per_day": 123})
        assert saved["max_calls_per_day"] == 123 and rules.load()["max_calls_per_day"] == 123
    finally:
        db.use_storage(previous)

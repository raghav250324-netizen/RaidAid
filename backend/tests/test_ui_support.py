from fastapi.testclient import TestClient

from app import db, llm
from app.agents.scout import ALLOWED_LABELS
from app.main import app

client = TestClient(app)


def test_usage_reports_measured_counters(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    body = client.get("/usage").json()
    assert {
        "live_calls",
        "replayed_calls",
        "input_tokens",
        "output_tokens",
        "max_live_calls",
        "replay_mode",
        "blocked",
        "budget",
    } <= set(body)
    assert body["estimated_cost"] is None  # no price table is set, so no cost is shown
    assert body["max_live_calls"] == llm.MAX_CALLS


def test_labels_come_from_the_single_constant():
    assert client.get("/scout/labels").json() == {"labels": list(ALLOWED_LABELS)}

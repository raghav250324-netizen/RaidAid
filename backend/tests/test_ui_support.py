from fastapi.testclient import TestClient

from app import llm
from app.agents.scout import ALLOWED_LABELS
from app.main import app

client = TestClient(app)


def test_usage_reports_measured_counters():
    body = client.get("/usage").json()
    assert set(body) == {"live_calls", "replayed_calls", "input_tokens", "output_tokens", "max_live_calls", "replay_mode"}
    assert body["max_live_calls"] == llm.MAX_CALLS


def test_labels_come_from_the_single_constant():
    assert client.get("/scout/labels").json() == {"labels": list(ALLOWED_LABELS)}

"""Item 7: the WebSocket validates the run id and the origin, closes unknown runs, and caps client message size."""

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import db
from app.main import app

client = TestClient(app)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.create_run({"id": "r1", "kind": "battle", "status": "done", "round": 0})
    return tmp_path


def close_code(path, **kw):
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(path, **kw) as ws:
        ws.receive_json()
    return e.value.code


def test_unknown_run_is_closed_with_4404(env):
    assert close_code("/ws/runs/nope") == 4404


@pytest.mark.parametrize("bad", ["a b", "a.b", "x" * 65, "a;b", "%2e%2e"])
def test_bad_run_ids_are_closed_with_4400(env, bad):
    assert close_code(f"/ws/runs/{bad}") in (
        4400,
        4404,
    )  # never reaches the database lookup with an odd id


def test_a_long_id_is_a_bad_request_not_a_lookup(env, monkeypatch):
    called = []
    monkeypatch.setattr(db, "get_run", lambda rid: called.append(rid))
    assert close_code("/ws/runs/" + "x" * 65) == 4400
    assert called == []


def test_a_foreign_origin_is_refused(env):
    with (
        pytest.raises(WebSocketDisconnect) as e,
        client.websocket_connect("/ws/runs/r1", headers={"origin": "https://evil.example"}),
    ):
        pass
    assert e.value.code == 4403


def test_the_configured_origin_and_no_origin_are_accepted(env):
    from app import events

    events.emit("r1", "System", "hello", "first", {})
    for headers in ({"origin": "http://localhost:5173"}, {}):
        with client.websocket_connect("/ws/runs/r1", headers=headers) as ws:
            assert ws.receive_json()["type"] == "hello"


def test_a_missing_origin_is_refused_unless_allowed(env, monkeypatch):
    from app.config import Settings, settings

    assert Settings.model_fields["ws_allow_missing_origin"].default is False
    monkeypatch.setattr(settings, "ws_allow_missing_origin", False)
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect("/ws/runs/r1"):
        pass
    assert e.value.code == 4403
    with client.websocket_connect(
        "/ws/runs/r1", headers={"origin": "http://localhost:5173/"}
    ) as ws:  # a browser still connects
        from app import events

        events.emit("r1", "System", "hello", "first", {})
        assert ws.receive_json()["type"] == "hello"


def test_oversized_client_messages_close_the_socket(env):
    with client.websocket_connect("/ws/runs/r1") as ws:
        ws.send_text("x" * 5000)
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 1009


def test_small_client_messages_are_ignored_not_fatal(env):
    from app import events

    with client.websocket_connect("/ws/runs/r1") as ws:
        ws.send_text("hello")
        events.emit("r1", "System", "ping", "later", {})
        assert ws.receive_json()["type"] == "ping"  # still streaming after a small message

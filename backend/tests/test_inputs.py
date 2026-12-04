"""Judges will try bad input. Every input is checked, and the message says what to do next. Replay still works without the API."""

import asyncio
import io
import json

import coc
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db, llm, village
from app.config import settings
from app.main import app
from app.village import VillageError, fetch_village_state, fetch_war_windows

client = TestClient(app)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(village, "REPLAY_PLAYERS", tmp_path / "players")
    monkeypatch.setattr(village, "REPLAY_WARS", tmp_path / "wars")
    return tmp_path


def png(size):
    buf = io.BytesIO()
    Image.new("RGB", size, "green").save(buf, format="PNG")
    return buf.getvalue()


# ---- tags ----


@pytest.mark.parametrize("bad", ["bad tag!", "", "#", "12", "#ZZZZ", "<script>"])
def test_bad_player_tags_get_a_friendly_message(env, bad):
    r = client.post("/runs/village", json={"player_tag": bad, "clan_tag": "#8PYL"})
    assert (
        r.status_code == 400
        and r.json()["detail"] == "That player tag does not look right. Example: #2PP"
    )
    assert client.get("/health/coc", params={"tag": bad}).status_code == 400


def test_bad_clan_tags_and_battle_tags(env):
    assert client.get("/clan/!!!/war/targets").status_code == 400
    assert (
        client.post("/runs/village", json={"player_tag": "#2PP", "clan_tag": "nope!"}).status_code
        == 400
    )
    db.save_scout(
        {
            "id": "s1",
            "status": "confirmed",
            "town_hall": 10,
            "items": [],
            "side_counts": {},
            "weak_points": [],
            "flags": [],
        }
    )
    r = client.post("/runs/battle", json={"scout_id": "s1", "player_tag": "bad tag!"})
    assert r.status_code == 400 and "Example: #2PP" in r.json()["detail"]
    assert (
        client.post("/runs/battle", json={"scout_id": "nope", "player_tag": "#2PP"}).status_code
        == 404
    )
    assert (
        client.post("/runs/battle", json={"player_tag": "#2PP"}).status_code == 422
    )  # missing field: validation error, not a crash


# ---- images and Town Hall ----


def test_bad_images_are_rejected_with_a_fix(env):
    for content, words in (
        (b"", "image under 10 MB"),
        (b"not an image", "not a valid image"),
        (b"x" * (10 * 1024 * 1024 + 1), "image under 10 MB"),
        (png((100, 80)), "too small (100 x 80 px)"),
        (png((2000, 150)), "too small (2000 x 150 px)"),
    ):
        r = client.post("/scout?town_hall=10", content=content)
        assert r.status_code == 400 and words in r.json()["detail"], (words, r.text)
    assert client.post("/scout?town_hall=0", content=png((400, 300))).status_code == 400
    assert (
        client.post("/scout?town_hall=51", content=png((400, 300)))
        .json()["detail"]
        .startswith("Enter the Town Hall level")
    )
    assert client.post("/scout?town_hall=abc", content=png((400, 300))).status_code == 422


def test_scout_without_a_model_key_says_how_to_fix_it(env, monkeypatch):
    monkeypatch.setattr(llm.settings, "vision_model", "")
    r = client.post("/scout?town_hall=10", content=png((400, 300)))
    assert (
        r.status_code == 502
        and "VISION_MODEL" in r.json()["detail"]
        and "backend/.env" in r.json()["detail"]
    )
    monkeypatch.setattr(llm.settings, "vision_model", "m")
    monkeypatch.setattr(llm.settings, "gemini_api_key", "")
    monkeypatch.setattr(llm.settings, "replay", False)
    assert (
        "GEMINI_API_KEY"
        in client.post("/scout?town_hall=10", content=png((401, 300))).json()["detail"]
    )


# ---- the village export ----


def test_bad_exports_are_rejected_with_a_fix(env):
    for body, words in (
        (b"", "Paste the village export"),
        (b"{nope", "not valid JSON"),
        (b"[1, 2]", "village export"),
        (b'{"buildings": []}', "village export"),
        (b'"text"', "village export"),
    ):
        r = client.post("/village/import", content=body)
        assert r.status_code == 400 and words in r.json()["detail"], (body, r.text)


# ---- Replay without the API ----

RAW = {
    "tag": "#2PP",
    "name": "Saved Player",
    "townHallLevel": 12,
    "heroes": [{"name": "Barbarian King", "level": 20, "maxLevel": 40, "village": "home"}],
    "troops": [{"name": "Barbarian", "level": 5, "maxLevel": 10, "village": "home"}],
    "spells": [],
}


def test_player_replay_serves_saved_data_and_says_what_is_missing(env, monkeypatch):
    monkeypatch.setattr(settings, "replay", True)
    with pytest.raises(
        VillageError,
        match=r"Replay mode is on and no saved data exists for this player\. Set REPLAY=0",
    ):
        asyncio.run(fetch_village_state("#2PP"))
    (env / "players").mkdir()
    (env / "players" / "2PP.json").write_text(json.dumps(RAW), encoding="utf-8")
    state = asyncio.run(fetch_village_state("#2pp"))
    assert state["name"] == "Saved Player" and state["town_hall"] == 12 and state["replay"] is True
    assert [h["name"] for h in state["heroes"]] == ["Barbarian King"]


def test_a_live_read_saves_the_raw_response_for_replay(env, monkeypatch):
    monkeypatch.setattr(settings, "replay", False)

    async def fake_login():
        client = coc.Client(raw_attribute=True)  # built inside the loop, as the real client is
        client._load_static()
        player = coc.Player(data=RAW, client=client, load_game_data=True)

        async def get_player(tag):
            return player

        async def close():
            pass

        return type(
            "C", (), {"get_player": staticmethod(get_player), "close": staticmethod(close)}
        )()

    monkeypatch.setattr(village, "_login", fake_login)
    state = asyncio.run(fetch_village_state("#2PP"))
    assert (
        state["name"] == "Saved Player"
        and json.loads((env / "players" / "2PP.json").read_text(encoding="utf-8"))["name"]
        == "Saved Player"
    )
    monkeypatch.setattr(
        settings, "replay", True
    )  # now the same player works with no network and no login
    monkeypatch.setattr(village, "_login", None)
    assert asyncio.run(fetch_village_state("#2PP"))["name"] == "Saved Player"


def test_war_replay_round_trip(env, monkeypatch):
    async def live(tag):
        return [
            {
                "start": "2030-01-01T00:00:00+00:00",
                "end": "2030-01-02T00:00:00+00:00",
                "state": "inWar",
                "source": "Regular clan war",
            }
        ], "Regular clan war. Only the current war is known."

    monkeypatch.setattr(village, "_fetch_war_windows_live", live)
    monkeypatch.setattr(settings, "replay", False)
    first = asyncio.run(fetch_war_windows("#8PYL"))
    monkeypatch.setattr(settings, "replay", True)
    windows, note = asyncio.run(fetch_war_windows("#8PYL"))
    assert windows == first[0] and note.startswith("Replay: Regular clan war")
    with pytest.raises(VillageError, match="no saved war data"):
        asyncio.run(fetch_war_windows("#OTHER"))


def test_rules_files_with_a_windows_byte_order_mark_still_load(env, monkeypatch):
    """knowledge/village_rules.json in this repo starts with a BOM: it must load, or no village run could ever start."""
    f = env / "village_rules.json"
    f.write_bytes(
        b"\xef\xbb\xbf"
        + json.dumps(
            {
                "horizon_days": 7,
                "heroes_ready_hours_before_war": 12,
                "storage_near_full_pct": 90,
                "priority": [],
            }
        ).encode()
    )
    monkeypatch.setattr(village, "RULES_FILE", f)
    assert village.load_rules()["horizon_days"] == 7
    real = (
        village.RULES_FILE.__class__(__file__).resolve().parents[2]
        / "knowledge"
        / "village_rules.json"
    )
    monkeypatch.setattr(village, "RULES_FILE", real)
    assert village.load_rules()["storage_near_full_pct"] == 90  # the real file in the repo

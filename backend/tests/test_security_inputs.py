"""Item 3: every endpoint rejects oversized, malformed and out-of-range input with a friendly message, and never crashes."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db, village
from app.main import app

client = TestClient(app)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(village, "REPLAY_PLAYERS", tmp_path / "players")
    monkeypatch.setattr(village, "REPLAY_WARS", tmp_path / "wars")
    return tmp_path


def image_bytes(size, fmt="PNG", mode="RGB"):
    buf = io.BytesIO()
    Image.new(mode, size, 0 if mode in ("1", "L") else "green").save(buf, format=fmt)
    return buf.getvalue()


# ---- tags ----


@pytest.mark.parametrize(
    "tag", ["#" + "2" * 40, "A" * 500, "#2PP/../../x", "..\\..\\x", "#2PP;DROP"]
)
def test_long_or_odd_tags_are_rejected(env, tag):
    r = client.post("/runs/village", json={"player_tag": tag, "clan_tag": "#8PYL"})
    assert r.status_code in (400, 422)
    assert client.get("/health/coc", params={"tag": tag}).status_code in (400, 422)


@pytest.mark.parametrize("tag", ["#2PP\n#2PP", "#2PP%00", " #8pyl ", "#2o2", "2PP"])
def test_whatever_normalize_tag_accepts_is_a_safe_file_name(tag):
    """coc's own clean-up strips illegal characters; what is left can only contain the characters real tags use."""
    import re

    assert re.fullmatch(r"#[0289PYLQGRJCUV]{1,14}", village.normalize_tag(tag))


def test_a_normal_tag_still_works(env):
    assert village.normalize_tag("#2pp") == "#2PP"
    assert village.normalize_tag(" 8pyl ") == "#8PYL"


# ---- ids in the URL ----


@pytest.mark.parametrize("bad", ["a b", "a.b", "x" * 65, "a;b", "%2e%2e"])
def test_ids_in_the_path_only_allow_safe_characters(env, bad):
    assert client.get(f"/runs/{bad}").status_code in (404, 422)
    assert client.get(f"/scout/{bad}").status_code in (404, 422)


def test_a_normal_id_is_a_plain_404_when_missing(env):
    assert client.get("/runs/abc123").status_code == 404
    assert client.get("/scout/abc-123_x").status_code == 404


def test_numeric_ranges(env):
    assert client.get("/runs/r1/events", params={"after": -1}).status_code == 422
    assert client.get("/memory", params={"town_hall": -3}).status_code == 422
    assert client.get("/memory", params={"limit": 9999}).status_code == 200  # clamped, as before


# ---- JSON bodies ----


def test_text_fields_and_lists_have_size_limits(env):
    assert (
        client.post(
            "/runs/r1/override", json={"field": "entry_side", "value": "6", "note": "x" * 1001}
        ).status_code
        == 422
    )
    assert (
        client.post("/runs/r1/constraints", json={"pin": ["k"] * 501, "veto": []}).status_code
        == 422
    )
    assert (
        client.post("/runs/r1/constraints", json={"pin": ["k" * 201], "veto": []}).status_code
        == 422
    )
    assert (
        client.put(
            "/scout/s1",
            json={"items": [{"id": "d1", "label": "Inferno Tower", "box_2d": [1, 2, 3, 4, 5]}]},
        ).status_code
        == 422
    )
    assert (
        client.put(
            "/scout/s1", json={"items": [{"id": "d1", "label": "x" * 65, "box_2d": [1, 2, 3, 4]}]}
        ).status_code
        == 422
    )


def test_oversized_json_bodies_get_413(env):
    big = json.dumps({"priority_mode": "balanced", "pad": "x" * (1024 * 1024 + 10)})
    r = client.put("/rules", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413 and "too large" in r.json()["detail"]


def test_chunked_bodies_without_content_length_are_limited_too(env):
    def chunks():
        for _ in range(40):
            yield b"x" * 65536  # 2.5 MB in total, no Content-Length header

    r = client.put("/rules", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


# ---- uploads ----


def test_image_type_is_decided_by_content_not_by_name_or_header(env):
    gif = image_bytes((400, 300), "GIF", "P")
    r = client.post("/scout?town_hall=10", content=gif, headers={"content-type": "image/png"})
    assert r.status_code == 400 and "not a valid image" in r.json()["detail"]
    fake_png = b"\x89PNG\r\n\x1a\n" + b"not really a png" * 50
    assert client.post("/scout?town_hall=10", content=fake_png).status_code == 400


def test_truncated_images_are_rejected(env):
    data = image_bytes((600, 600))
    r = client.post("/scout?town_hall=10", content=data[: len(data) // 2])
    assert r.status_code == 400 and "not a valid image" in r.json()["detail"]


def test_decompression_bombs_are_rejected_by_pixel_count(env):
    bomb = image_bytes((7000, 7000), "PNG", "1")  # tiny file, 49 million pixels
    assert len(bomb) < 1024 * 1024
    r = client.post("/scout?town_hall=10", content=bomb)
    assert (
        r.status_code == 400
        and "too large" in r.json()["detail"]
        and "megapixels" in r.json()["detail"]
    )


def test_a_real_screenshot_still_passes_the_checks(env, monkeypatch):
    from app.routes.scout import _prepare_image

    for fmt in ("PNG", "JPEG", "WEBP"):
        jpeg, size = _prepare_image(image_bytes((800, 600), fmt))
        assert size == [800, 600] and jpeg[:2] == b"\xff\xd8"


def test_upload_limits(env):
    assert (
        client.post("/scout?town_hall=10", content=b"x" * (10 * 1024 * 1024 + 1)).status_code == 400
    )  # the route's own friendly limit
    assert (
        client.post("/scout?town_hall=10", content=b"x" * (11 * 1024 * 1024)).status_code == 413
    )  # the body limit, before buffering


# ---- village export ----


def test_export_json_size_depth_and_shape(env):
    r = client.post("/village/import", content=b"[" * 200000)
    assert r.status_code == 400 and "nested too deeply" in r.json()["detail"]
    assert client.post("/village/import", content=b"x" * (5 * 1024 * 1024 + 1)).status_code == 400
    r = client.post(
        "/village/import", content=json.dumps({"tag": "#" + "2" * 99, "buildings": [{"data": 1}]})
    )
    assert r.status_code == 400 and "village export" in r.json()["detail"]
    r = client.post("/village/import", content=json.dumps({"buildings": ["not an object"]}))
    assert r.status_code == 400 and "village export" in r.json()["detail"]
    r = client.post(
        "/village/import",
        content=json.dumps({"timestamp": "yesterday", "buildings": [{"data": 1}]}),
    )
    assert r.status_code == 400
    too_many = {"buildings": [{"data": 1}] * 20001}
    assert client.post("/village/import", content=json.dumps(too_many)).status_code == 400

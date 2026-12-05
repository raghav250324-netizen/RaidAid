"""Item 3: every endpoint rejects oversized, malformed and out-of-range input with a friendly message, and never crashes."""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import db, village
from app.main import app
from app.rules import DEFAULTS as RULE_DEFAULTS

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


def item_body(**over):
    return {"items": [{"id": "d1", "label": "Cannon", "box_2d": [1, 2, 3, 4], **over}]}


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        # free text
        ("post", "/runs/r1/replan", {"surprise": "custom", "custom_text": "x" * 301}),
        ("post", "/runs/r1/resume", {"decision": "accept", "note": "x" * 1001}),
        ("post", "/runs/r1/override", {"field": "x" * 65, "value": "6"}),
        ("post", "/runs/r1/override", {"field": "steps", "value": ["x" * 200_001]}),
        ("put", "/rules", {**RULE_DEFAULTS, "priority_mode": "x" * 17}),
        ("put", "/scout/s1", item_body(id="x" * 33)),
        # lists
        (
            "post",
            "/runs/r1/replan",
            {"surprise": "hero_died_early", "used_so_far": {"heroes_dead": ["King"] * 21}},
        ),
        (
            "post",
            "/runs/r1/replan",
            {
                "surprise": "custom",
                "used_so_far": {"spells": [{"unit": "Rage Spell", "count": 1}] * 21},
            },
        ),
        ("put", "/scout/s1", {"items": [item_body()["items"][0]] * 501}),
        # numbers
        (
            "post",
            "/runs/r1/replan",
            {"surprise": "custom", "used_so_far": {"seconds_elapsed": 601}},
        ),
        (
            "post",
            "/runs/r1/replan",
            {
                "surprise": "custom",
                "used_so_far": {"spells": [{"unit": "Rage Spell", "count": 1001}]},
            },
        ),
        (
            "post",
            "/runs/r1/replan",
            {"surprise": "custom", "used_so_far": {"spells": [{"unit": "R", "count": -1}]}},
        ),
        (
            "post",
            "/runs/village",
            {"player_tag": "#2PP", "clan_tag": "#8PYL", "loot": {"elixir": 10**12}},
        ),
        ("post", "/runs/r1/outcome", {"stars": 4, "destruction": 50}),
        ("post", "/runs/r1/outcome", {"stars": 1, "destruction": 100.5}),
        ("put", "/scout/s1", item_body(box_2d=[-1, 2, 3, 4])),
        ("put", "/scout/s1", item_body(box_2d=[1, 2, 3, 1001])),
        ("put", "/scout/s1", item_body(confidence=1.5)),
        ("put", "/scout/s1", item_body(level=1001)),
    ],
)
def test_out_of_bounds_request_fields_get_422(env, method, path, body):
    r = getattr(client, method)(path, json=body)
    assert r.status_code == 422, (path, body, r.status_code)


def test_rule_numbers_have_a_sanity_bound_and_keep_their_friendly_message(env, monkeypatch):
    from app import rules

    monkeypatch.setattr(rules, "RULES_FILE", env / "rules.json")
    good = {**rules.DEFAULTS}
    assert client.put("/rules", json={**good, "max_calls_per_day": -1}).status_code == 422
    assert client.put("/rules", json={**good, "max_tokens_per_run": 10**9}).status_code == 422
    r = client.put("/rules", json={**good, "max_calls_per_run": 0})  # inside the sanity bound
    assert r.status_code == 400 and "from 1 to 1,000" in r.json()["detail"]


def test_query_numbers_are_bounded(env):
    assert client.get("/runs/r1/events", params={"after": 2**60}).status_code == 422
    assert client.get("/memory", params={"limit": 10_001}).status_code == 422
    assert client.get("/memory", params={"limit": -1}).status_code == 422


def test_override_strings_are_cleaned_before_anything_reads_them():
    from app.routes.runs import OverrideRequest

    body = OverrideRequest(
        field="steps", value=[{"second": 1, "text": " go\x00 now‮ ", "box_id": "a"}]
    )
    assert body.value == [{"second": 1, "text": "go now", "box_id": "a"}]
    with pytest.raises(ValueError, match="too large"):
        OverrideRequest(field="steps", value="x" * 200_001)


def test_an_export_with_an_impossible_timestamp_is_refused(env):
    r = client.post(
        "/village/import", content=json.dumps({"timestamp": 10**15, "buildings": [{"data": 1}]})
    )
    assert r.status_code == 400 and "village export" in r.json()["detail"]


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

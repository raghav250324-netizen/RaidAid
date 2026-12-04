import io

from fastapi.testclient import TestClient
from PIL import Image

from app import db, llm
from app.agents.scout import DetectedItem, Detection, SideCount, WeakPoint, WeakPoints
from app.main import app

client = TestClient(app)


def png_bytes(size=(2400, 1200)):
    buf = io.BytesIO()
    Image.new("RGB", size, "green").save(buf, format="PNG")
    return buf.getvalue()


def fake_generate(*, model, prompt, schema, image=None):
    if schema is Detection:
        items = [
            DetectedItem(id="th", label="Town Hall", box_2d=[480, 480, 520, 520], confidence=0.9),
            DetectedItem(id="a", label="Cannon", box_2d=[100, 480, 140, 520], confidence=0.8),
            DetectedItem(id="b", label="Gold Mine", box_2d=[0, 0, 50, 50], confidence=0.8),
        ]
        return Detection(items=items), False
    wp = WeakPoint(
        title="Open right side",
        entry_zone="3",
        reason="No key defenses on this side.",
        box_ids=["a"],
        cited_counts=[SideCount(side="3", total=0), SideCount(side="12", total=1)],
    )
    return WeakPoints(weak_points=[wp]), False


def test_scout_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(llm, "generate", fake_generate)

    r = client.post("/scout?town_hall=10", content=png_bytes())
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "draft" and not body["cached"]
    assert [i["label"] for i in body["items"]] == ["Town Hall", "Cannon"]  # Gold Mine dropped
    assert body["side_counts"]["12"]["total"] == 1
    assert len(body["weak_points"]) == 1

    again = client.post("/scout?town_hall=10", content=png_bytes()).json()
    assert again["cached"] and again["id"] == body["id"]

    corrected = [i for i in body["items"] if i["label"] == "Town Hall"] + [
        {"id": "m", "label": "Mortar", "box_2d": [480, 800, 520, 840], "confidence": 1}
    ]
    put = client.put(f"/scout/{body['id']}", json={"items": corrected}).json()
    assert put["status"] == "confirmed"
    assert put["side_counts"]["3"]["total"] == 1 and put["side_counts"]["12"]["total"] == 0
    assert put["weak_points"] == []  # cited cannon "a" and 12-side count no longer true


def test_bad_input(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    assert client.post("/scout?town_hall=10", content=b"not an image").status_code == 400
    assert client.post("/scout?town_hall=0", content=png_bytes()).status_code == 400
    assert client.put("/scout/nope", json={"items": []}).status_code == 404

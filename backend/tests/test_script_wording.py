"""The Attack Script timeline is read by a player: plain directions and defense names, plural troop names, a level only
when it is known, and no pixel coordinates (those stay in `coords`, shown in the Judge view)."""

import re

from app.checks.script import Pt, Release, SpellCast, Trigger, Wave, derive_script
from app.council.state import UnitCount
from tests.test_script import draft, plan, scout, village

COORDINATES = re.compile(r"\(\d+(\.\d+)?, \d+(\.\d+)?\)")


def timeline(d=None, v=None, p=None):
    return derive_script(d or draft(), p or plan(), v or village(), scout())["timeline"]


def test_no_coordinates_and_no_unknown_level_in_any_step():
    unknown_levels = village()
    unknown_levels["units"][0]["level"] = None
    for steps in (timeline(), timeline(v=unknown_levels)):
        for step in steps:
            assert not COORDINATES.search(step["text"]), step["text"]
            assert "Unknown" not in step["text"], step["text"]


def test_troops_are_counted_in_plural_with_a_known_level_and_an_edge():
    steps = timeline()
    assert steps[0]["text"] == "Deploy 4 Giants (level 8) on the bottom edge."
    assert steps[0]["coords"] == "(480, 900)"  # the exact point is kept for the Judge view
    single = draft(
        waves=[
            Wave(
                second=0,
                units=[UnitCount(unit="Giant", count=1), UnitCount(unit="Witch", count=2)],
                deploy_points=[Pt(x=100, y=500), Pt(x=150, y=900)],
                target_box_ids=[],
                purpose="core",
                reason="Test.",
            )
        ]
    )
    no_levels = village()
    no_levels["units"][0]["level"] = None
    text = timeline(d=single, v=no_levels)[0]["text"]
    assert text == "Deploy 1 Giant and 2 Witches on the left and bottom-left edges."


def test_heroes_use_their_level_only_when_known():
    texts = [s["text"] for s in timeline() if s["kind"] == "hero"]
    assert texts == ["Deploy the Barbarian King (level 40) on the bottom edge."]
    unknown = village()
    unknown["heroes"][0]["level"] = None
    texts = [s["text"] for s in timeline(v=unknown) if s["kind"] == "hero"]
    assert texts == ["Deploy the Barbarian King on the bottom edge."]


def test_spells_name_the_defense_they_hit():
    spell = next(s for s in timeline() if s["kind"] == "spell")
    assert spell["text"].startswith("Cast the Lightning Spell next to the Cannon (a).")
    assert spell["coords"] == "(400, 420)"
    on_boxes = draft(
        spells=[
            SpellCast(
                spell="Lightning Spell",
                target_box_ids=["a", "b"],
                trigger=Trigger(at_second=10),
                reason="Both.",
            )
        ]
    )
    spell = next(s for s in timeline(d=on_boxes) if s["kind"] == "spell")
    assert spell["text"] == "Cast the Lightning Spell on the Cannon (a) and the Mortar (b)."


def test_releases_name_the_edge_and_the_troops():
    d = draft(
        siege=Release(second=3, point=Pt(x=500, y=950), reason="Open the core."),
        clan_castle=Release(second=5, point=Pt(x=950, y=500), reason="Clean up."),
    )
    p = plan(siege_machine="Wall Wrecker", clan_castle_request=[{"unit": "Balloon", "count": 3}])
    texts = {s["kind"]: s["text"] for s in timeline(d=d, p=p)}
    assert texts["siege"] == "Release the Wall Wrecker on the bottom edge."
    assert texts["castle"] == "Release the Clan Castle troops (3 Balloons) on the right edge."

"""Seeds a QA fixture database for the visual QA screenshots. NOT real data.

The base is a synthetic picture, the model is stubbed, and the player is called "QA fixture". Everything else
(scout counts, validators, council loop, risk score, script derivation, trap zones) is the real code.
Usage (from backend/):  uv run python ../scripts/seed_qa.py        -> writes ../qa/qa.db and prints the run id"""
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
(ROOT / "qa").mkdir(exist_ok=True)
os.environ.setdefault("WAR_COUNCIL_DB", str(ROOT / "qa" / "qa.db"))  # profile_run.py points this at a temp file
sys.path.insert(0, str(ROOT / "backend"))

from PIL import Image, ImageDraw  # noqa: E402

from app import db, llm  # noqa: E402
from app.agents.script import build_attack_script  # noqa: E402
from app.agents.scout import Detection, DetectedItem, SideCount, WeakPoint, WeakPoints, run_scout  # noqa: E402
from app.checks.scout_counts import build_scout_view  # noqa: E402
from app.checks.script import Pt, Release, ScriptDraft, SpellCast, Trigger, HeroScript, Wave  # noqa: E402
from app.agents.scout import ALLOWED_LABELS  # noqa: E402
from app.council.graph import run_graph  # noqa: E402
from app.council.state import Briefing, Critique, Objection, Plan, UnitCount, VillageRanking  # noqa: E402

VILLAGE_RANKING: list = []  # filled before the village run

if db.DB_PATH.exists():
    db.DB_PATH.unlink()

W, H = 1200, 900
LAYOUT = [  # id, label, x, y on the 0-1000 scale
    ("th", "Town Hall", 500, 500), ("c1", "Cannon", 330, 250), ("a1", "Archer Tower", 500, 200), ("m1", "Mortar", 670, 260),
    ("w1", "Wizard Tower", 770, 400), ("ad1", "Air Defense", 810, 540), ("x1", "X-Bow", 740, 660),
    ("e1", "Eagle Artillery", 240, 420), ("i1", "Inferno Tower", 205, 570), ("b1", "Bomb Tower", 300, 700), ("c2", "Cannon", 500, 770),
]


def synthetic_png() -> bytes:
    img = Image.new("RGB", (W, H), (58, 92, 52))
    d = ImageDraw.Draw(img)
    for _id, _label, x, y in LAYOUT:
        s = 44 if _id == "th" else 24
        cx, cy = x / 1000 * W, y / 1000 * H
        d.rectangle([cx - s, cy - s, cx + s, cy + s], fill=(150, 130, 100), outline=(30, 30, 30), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def box(x, y, size):
    h = size / 2
    return [y - h, x - h, y + h, x + h]


def items():
    return [DetectedItem(id=i, label=l, box_2d=[round(v) for v in box(x, y, 80 if i == "th" else 44)], confidence=0.62 if i == "x1" else 0.93) for i, l, x, y in LAYOUT]


VILLAGE = {
    "player_tag": "#QAFIXTURE", "name": "QA fixture (not real data)", "town_hall": 14, "army_capacity": None, "spell_capacity": None,
    "units": [{"name": n, "kind": k, "level": None, "housing_space": s} for n, k, s in
              (("Giant", "troop", 5), ("Wizard", "troop", 4), ("Lightning Spell", "spell", 1), ("Earthquake Spell", "spell", 1))],
    "heroes": [{"name": "Barbarian King", "level": None, "upgrading": False, "equipment": None}, {"name": "Archer Queen", "level": None, "upgrading": False, "equipment": None}],
    "equipment": [], "builders": None, "lab": None, "lab_level": None, "resources": None, "storages": None, "buildings": None, "source": "qa-fixture",
}

PLAN = Plan(
    army=[UnitCount(unit="Giant", count=10), UnitCount(unit="Wizard", count=8)], spells=[UnitCount(unit="Lightning Spell", count=2), UnitCount(unit="Earthquake Spell", count=1)],
    siege_machine="", clan_castle_request=[UnitCount(unit="Wizard", count=2)], entry_side="6",
    funnel_targets=[{"box_id": "c2", "note": "Open the bottom"}, {"box_id": "b1", "note": "Pull the left"}],
    spell_placements=[{"spell": "Lightning Spell", "box_id": "c2", "note": "Finish the Cannon"}],
    hero_timing=[{"hero": "Barbarian King", "ability_second": 14, "note": "When he reaches the Cannon"}, {"hero": "Archer Queen", "ability_second": 16, "note": "Behind the Giants"}],
    steps=[{"second": 0, "text": "Giants enter at the bottom", "box_id": "c2"}, {"second": 8, "text": "Wizards follow the Giants", "box_id": "b1"}], answers=[],
    rationale="Only one key defense guards the bottom, so Giants can tank there while the Wizards clear behind them.",
)

P = lambda x, y: Pt(x=x, y=y)  # noqa: E731
DRAFT = ScriptDraft(
    entry_reason="The bottom has the fewest key defenses.",
    waves=[
        Wave(second=0, units=[UnitCount(unit="Giant", count=4)], deploy_points=[P(470, 880), P(530, 880)], target_box_ids=["c2", "b1"], purpose="funnel", reason="Pull the Cannon and the Bomb Tower so the sides are clear."),
        Wave(second=6, units=[UnitCount(unit="Giant", count=6)], deploy_points=[P(500, 900)], target_box_ids=["c2", "x1", "w1"], purpose="main_push", reason="Tanks lead the push up the right side."),
        Wave(second=10, units=[UnitCount(unit="Wizard", count=8)], deploy_points=[P(480, 910)], target_box_ids=["x1", "ad1"], purpose="core", reason="Wizards clear behind the Giants."),
    ],
    spells=[
        SpellCast(spell="Lightning Spell", target_box_ids=["c2"], trigger=Trigger(at_second=4), reason="Remove the Cannon before the Giants arrive."),
        SpellCast(spell="Earthquake Spell", target_point=P(760, 600), trigger=Trigger(at_second=16, when="when the Giants reach the X-Bow", when_box_id="x1"), reason="Open the wall line at the X-Bow."),
    ],
    heroes=[
        HeroScript(hero="Barbarian King", deploy_second=2, deploy_point=P(450, 890), target_box_ids=["c2", "b1", "e1"], ability=Trigger(at_second=14, when="when he reaches the Bomb Tower", when_box_id="b1"), ability_reason="Keep him alive through the left side."),
        HeroScript(hero="Archer Queen", deploy_second=8, deploy_point=P(520, 895), target_box_ids=["x1", "ad1"], ability=Trigger(at_second=18), ability_reason="Shield the Wizards while they clear."),
    ],
    clan_castle=Release(second=12, point=P(500, 905), reason="Support the Wizards."), answers=[],
    rationale="Funnel first so the main push meets no side defenses, then the Wizards clear the core.",
)


def fake_generate(*, model, prompt, schema, image=None):
    if schema is Detection:
        return Detection(items=items()), False
    if schema is WeakPoints:
        view = build_scout_view([i.model_dump() for i in items()], ALLOWED_LABELS, 14)
        counts = {s: view["side_counts"][s]["total"] for s in view["side_counts"]}
        wp = WeakPoint(title="Open bottom", entry_zone="6", reason="Only one defense on this side.", box_ids=["c2"], cited_counts=[SideCount(side="6", total=counts["6"])])
        return WeakPoints(weak_points=[wp]), False
    if schema is Plan:
        return PLAN, False
    if schema is ScriptDraft:
        return DRAFT, False
    if schema is VillageRanking:
        return VillageRanking(ranking=VILLAGE_RANKING, answers=[], rationale="Heroes first as your priority says; the laboratory item is free now, so it starts at once."), False
    if schema is Critique and VILLAGE_RANKING:
        return Critique(objections=[], verdict="approve", rationale="No upgrade runs into the war window, and every unknown value is marked as Unknown."), False
    if schema is Critique:
        return Critique(objections=[Objection(id="x", severity="low", text="Check the Queen's timing once the Giants are in.", target_field="steps")], verdict="approve", rationale="The entry side matches the scout counts and every unit is one the player has."), False
    if schema is Briefing:
        return Briefing(lines=["Enter at the bottom.", "Funnel with four Giants.", "Lightning the Cannon at 0:04.", "Earthquake the X-Bow line.", "Heroes follow the Giants."]), False
    raise AssertionError(schema)


llm.generate = fake_generate  # the only stub: everything downstream is the real code
buf = io.BytesIO()
Image.open(io.BytesIO(synthetic_png())).convert("RGB").save(buf, format="JPEG", quality=90)
jpeg = buf.getvalue()
scout_map = run_scout(jpeg, 14)
scout_map.update({"image_size": [W, H], "status": "confirmed"})
scout_map = db.save_scout(scout_map)
db.save_image(scout_map["id"], jpeg)
db.save_village_state(VILLAGE)

from app import memory  # noqa: E402
from app.routes.runs import _announce_memory  # noqa: E402

lesson_id = memory.save_outcome("qaold", 2, 78.0, "manual")
memory.add_lesson("qaold", 14, "QA fixture lesson: send the Wizards after the Giants, not with them.", lesson_id)

run = db.create_run({"id": "qafixture01", "scout_id": scout_map["id"], "player_tag": VILLAGE["player_tag"], "player_name": VILLAGE["name"], "town_hall": 14,
                     "status": "running", "round": 0, "kind": "battle"})
_announce_memory(run["id"], memory.lessons_for(14))
run_graph(run["id"], {"run_id": run["id"], "scout_map": scout_map, "village": VILLAGE, "strategies": "", "lessons": [l["text"] for l in memory.lessons_for(14)], "round": 0, "live_calls": 0,
                      "validator_errors": [], "warnings": [], "objections": []})
build_attack_script(run["id"])
final = db.get_run(run["id"])
print(f'run {run["id"]}: status {final["status"]}, script {final.get("script_status")}, scout {scout_map["id"]}')


# ---- a village run: the export is parsed by the real importer, the schedule and callouts are real code ----
from datetime import datetime, timedelta, timezone  # noqa: E402

from app import game_data, rules as player_rules  # noqa: E402
from app.checks.schedule import build_candidates  # noqa: E402
from app.council.state import RankedItem  # noqa: E402
from app.village import load_rules  # noqa: E402
from app.village_export import parse_export  # noqa: E402


def gid(section, name):
    return next(e["_id"] for e in game_data._static()[section] if e["name"] == name and e.get("village", "home") == "home")


now = datetime.now(timezone.utc)
export = {
    "tag": "#2PQ", "timestamp": now.timestamp(),
    "buildings": [
        {"data": gid("buildings", "Town Hall"), "lvl": 14, "cnt": 1}, {"data": gid("buildings", "Builder's Hut"), "lvl": 1, "cnt": 5},
        {"data": gid("buildings", "Laboratory"), "lvl": 9, "cnt": 1}, {"data": gid("buildings", "Cannon"), "lvl": 10, "cnt": 1, "timer": 2 * 3600},
        {"data": gid("buildings", "Archer Tower"), "lvl": 12, "cnt": 2}, {"data": gid("buildings", "Gold Storage"), "lvl": 11, "cnt": 1},
    ],
    "units": [{"data": gid("troops", "Barbarian"), "lvl": 8}, {"data": gid("troops", "Giant"), "lvl": 8}],
    "spells": [{"data": gid("spells", "Lightning Spell"), "lvl": 5}],
    "heroes": [{"data": gid("heroes", "Barbarian King"), "lvl": 30}, {"data": gid("heroes", "Archer Queen"), "lvl": 30, "timer": 20 * 3600}],
    "equipment": [],
}
vstate = parse_export(export, {"name": "QA fixture village (not real data)"}, now)
db.save_village_state(vstate)
vcands = build_candidates(vstate)
vrules = load_rules()  # the real knowledge/village_rules.json
vrules["priority"] = player_rules.priority_names(player_rules.load()["priority_mode"], vcands)
unknown_ok = lambda c: ("Unknown " + " and ".join(c["unknown"]) + " in the game data.") if c["unknown"] else "Next in your priority order."  # noqa: E731
VILLAGE_RANKING[:] = [RankedItem(key=c["key"], reason=unknown_ok(c)) for c in sorted(vcands, key=lambda c: vrules["priority"].index(c["name"]))[:10]]
war = [{"start": (now + timedelta(hours=30)).isoformat(), "end": (now + timedelta(hours=54)).isoformat(), "state": "preparation", "source": "Regular clan war (QA fixture)"}]
vrun = db.create_run({"id": "qavillage01", "scout_id": None, "player_tag": vstate["player_tag"], "player_name": vstate["name"], "town_hall": 14, "clan_tag": "#8PYL",
                      "status": "running", "round": 0, "kind": "village", "war_note": "QA fixture war window.", "war_source": war[0]["source"], "priority_source": "mode"})
run_graph("qavillage01", {"run_id": "qavillage01", "village": vstate, "rules": vrules, "war_windows": war, "candidates": vcands, "battle_plan": None,
                          "now": now.isoformat(), "lessons": [], "round": 0, "live_calls": 0, "validator_errors": [], "warnings": [], "objections": [], "answers": []})
vfinal = db.get_run("qavillage01")
print(f'village run qavillage01: status {vfinal["status"]}, {len(vfinal.get("callouts", []))} callouts, lanes {[l["name"] for l in vfinal["schedule"]["lanes"]]}')

import json  # noqa: E402

(ROOT / "qa" / "export.json").write_text(json.dumps(export), encoding="utf-8")  # a village export to paste in the Village page

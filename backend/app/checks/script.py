"""The timed Attack Script. The Strategist chooses (ScriptDraft); code checks it, fills in everything that is a fact
(unit levels, spell radii, hero equipment, side scores, hero paths, trap zones) and builds the timeline the UI plays.
All coordinates are on the scout's 0-1000 scale."""

from typing import Any, Literal

from pydantic import BaseModel

from app import game_data
from app.checks.geometry import convex_hull, dist_to_box, point_in_polygon, sample_polyline
from app.checks.overlays import tile_size_px
from app.checks.scout_counts import SIDES
from app.checks.traps import trap_zones
from app.council.state import ObjectionAnswer, UnitCount

PURPOSES = ("funnel", "main_push", "core", "cleanup")
SIDE_RULE = "Score = 100 x (most key defenses on any side - defenses on this side) / (most key defenses on any side). 100 = fewest defenses, 0 = the most."


class Pt(BaseModel):
    x: float
    y: float


class Trigger(BaseModel):
    at_second: int  # seconds from the first deploy; when `when` is set this is the estimate
    when: str = (
        ""  # a condition, e.g. "when the Archer Queen reaches box d14". Empty = a plain time.
    )
    when_box_id: str = ""  # the box id the condition mentions, if any


class Wave(BaseModel):
    second: int
    units: list[UnitCount]
    deploy_points: list[Pt]
    target_box_ids: list[str]
    purpose: Literal["funnel", "main_push", "core", "cleanup"]
    reason: str


class SpellCast(BaseModel):
    spell: str
    target_point: Pt | None = None
    target_box_ids: list[str] = []
    trigger: Trigger
    reason: str


class HeroScript(BaseModel):
    hero: str
    deploy_second: int
    deploy_point: Pt
    target_box_ids: list[str]  # the boxes it is meant to walk through, in order
    ability: Trigger
    ability_reason: str


class Release(BaseModel):
    second: int
    point: Pt
    reason: str


class ScriptDraft(BaseModel):
    entry_reason: str
    waves: list[Wave]
    spells: list[SpellCast]
    heroes: list[HeroScript]
    siege: Release | None = None  # only if the plan has a siege machine
    clan_castle: Release | None = None  # only if the plan requests Clan Castle troops
    answers: list[ObjectionAnswer]  # on a revision: one answer per objection id; first draft: empty
    rationale: str = ""  # one or two plain-English sentences saying why; shown to the player (reasons, not hidden thinking)


def _err(field: str, text: str) -> dict[str, Any]:
    return {"field": field, "text": text}


def _centre(item: dict[str, Any]) -> tuple[float, float]:
    y1, x1, y2, x2 = item["box_2d"]
    return (x1 + x2) / 2, (y1 + y2) / 2


def base_hull(scout_map: dict[str, Any]) -> list[tuple[float, float]]:
    return convex_hull(
        [
            (x, y)
            for i in scout_map["items"]
            for y, x in (
                (i["box_2d"][0], i["box_2d"][1]),
                (i["box_2d"][0], i["box_2d"][3]),
                (i["box_2d"][2], i["box_2d"][1]),
                (i["box_2d"][2], i["box_2d"][3]),
            )
        ]
    )


def validate_script(
    draft: ScriptDraft,
    plan: dict[str, Any],
    village: dict[str, Any],
    scout_map: dict[str, Any],
    previous_objection_ids: set[str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Returns (errors, warnings). Errors force a revision."""
    errors, warnings = [], []
    ids = {i["id"] for i in scout_map["items"]}
    hull = base_hull(scout_map)

    def point_ok(field: str, p: Pt, deploy: bool) -> None:
        if not (0 <= p.x <= 1000 and 0 <= p.y <= 1000):
            errors.append(
                _err(field, f"Point ({p.x:g}, {p.y:g}) is outside the screenshot (0-1000).")
            )
        elif deploy and point_in_polygon((p.x, p.y), hull):
            errors.append(
                _err(
                    field,
                    f"Deploy point ({p.x:g}, {p.y:g}) is inside the base. Deploy outside the buildings.",
                )
            )

    def boxes_ok(field: str, box_ids: list[str]) -> None:
        errors.extend(
            _err(field, f'Target "{b}" does not exist on the confirmed scout map.')
            for b in box_ids
            if b not in ids
        )

    # waves
    if not draft.waves:
        errors.append(_err("waves", "The script has no waves."))
    seconds = [w.second for w in draft.waves]
    if seconds and (seconds[0] != 0 or seconds != sorted(seconds)):
        errors.append(
            _err(
                "waves",
                "Waves must start at second 0 (the first deploy) and only go forward in time.",
            )
        )
    owned = {u["name"]: u for u in village["units"] if u["kind"] == "troop"}
    planned = {u["unit"]: u["count"] for u in plan["army"]}
    used: dict[str, int] = {}
    for n, w in enumerate(draft.waves, 1):
        if not w.units or not w.deploy_points:
            errors.append(_err("waves", f"Wave {n} needs units and at least one deploy point."))
        for u in w.units:
            if u.unit not in owned:
                errors.append(
                    _err("waves", f'"{u.unit}" is not an unlocked troop in this village.')
                )
            used[u.unit] = used.get(u.unit, 0) + max(u.count, 0)
            if u.count < 1:
                errors.append(_err("waves", f'"{u.unit}" has count {u.count}; use at least 1.'))
        for p in w.deploy_points:
            point_ok("waves", p, True)
        boxes_ok("waves", w.target_box_ids)
    for unit, n in used.items():
        if unit in owned and n > planned.get(unit, 0):
            errors.append(
                _err("waves", f"The waves use {n} {unit} but the plan has {planned.get(unit, 0)}.")
            )

    # spells
    spells_owned = {u["name"]: u for u in village["units"] if u["kind"] == "spell"}
    planned_spells = {u["unit"]: u["count"] for u in plan["spells"]}
    cast: dict[str, int] = {}
    for s in draft.spells:
        cast[s.spell] = cast.get(s.spell, 0) + 1
        if s.spell not in spells_owned:
            errors.append(_err("spells", f'"{s.spell}" is not an unlocked spell in this village.'))
        if s.target_point is None and not s.target_box_ids:
            errors.append(_err("spells", f"{s.spell} needs a target point or target boxes."))
        if s.target_point is not None:
            point_ok("spells", s.target_point, False)
        boxes_ok("spells", s.target_box_ids)
        if s.trigger.when_box_id and s.trigger.when_box_id not in ids:
            errors.append(
                _err(
                    "spells",
                    f'Trigger box "{s.trigger.when_box_id}" does not exist on the confirmed scout map.',
                )
            )
        if s.trigger.at_second < 0:
            errors.append(_err("spells", f"{s.spell} is cast before the attack starts."))
    for spell, n in cast.items():
        if spell in spells_owned and n > planned_spells.get(spell, 0):
            errors.append(
                _err("spells", f"{n} {spell} cast but the plan has {planned_spells.get(spell, 0)}.")
            )
    capacity = village.get("spell_capacity")
    space = sum(spells_owned[s]["housing_space"] * n for s, n in cast.items() if s in spells_owned)
    if capacity is None:
        warnings.append(
            "Spell capacity is Unknown (no village export), so spell space was not checked."
        )
    elif space > capacity:
        errors.append(
            _err("spells", f"The spells use {space} housing space but capacity is {capacity}.")
        )

    # heroes
    village_heroes = {h["name"]: h for h in village["heroes"]}
    listed = [h.hero for h in draft.heroes]
    for h in draft.heroes:
        info = village_heroes.get(h.hero)
        if info is None:
            errors.append(_err("heroes", f'Hero "{h.hero}" is not unlocked.'))
        elif info["upgrading"] is True:
            errors.append(_err("heroes", f'Hero "{h.hero}" is upgrading and cannot attack.'))
        elif info["upgrading"] is None:
            warnings.append(f"Whether {h.hero} is upgrading is Unknown (no village export).")
        if listed.count(h.hero) > 1:
            errors.append(_err("heroes", f'Hero "{h.hero}" is listed twice.'))
        point_ok("heroes", h.deploy_point, True)
        boxes_ok("heroes", h.target_box_ids)
        if h.deploy_second < 0 or h.ability.at_second < h.deploy_second:
            errors.append(
                _err("heroes", f"{h.hero}: times must go forward (deploy, then ability).")
            )
        if h.ability.when_box_id and h.ability.when_box_id not in ids:
            errors.append(
                _err(
                    "heroes",
                    f'Trigger box "{h.ability.when_box_id}" does not exist on the confirmed scout map.',
                )
            )
    for name, info in village_heroes.items():
        if info["upgrading"] is not True and name not in listed:
            errors.append(
                _err("heroes", f'Hero "{name}" is available but has no entry in the script.')
            )

    # siege machine and Clan Castle
    if plan["siege_machine"] and draft.siege is None:
        errors.append(
            _err(
                "siege",
                f"The plan has a {plan['siege_machine']}: say when and where to release it.",
            )
        )
    if not plan["siege_machine"] and draft.siege is not None:
        errors.append(
            _err("siege", "The plan has no siege machine, so there is nothing to release.")
        )
    if plan["clan_castle_request"] and draft.clan_castle is None:
        errors.append(
            _err(
                "clan_castle",
                "The plan requests Clan Castle troops: say when and where to release them.",
            )
        )
    if not plan["clan_castle_request"] and draft.clan_castle is not None:
        errors.append(
            _err(
                "clan_castle",
                "The plan requests no Clan Castle troops, so there is nothing to release.",
            )
        )
    for field, r in (("siege", draft.siege), ("clan_castle", draft.clan_castle)):
        if r is not None:
            point_ok(field, r.point, True)
            if r.second < 0:
                errors.append(_err(field, "Release time must be 0 or later."))

    if previous_objection_ids:  # a revision must answer every objection by id
        answered = {a.objection_id for a in draft.answers}
        errors += [
            _err("answers", f"Objection {oid} was not answered.")
            for oid in sorted(previous_objection_ids - answered)
        ]
    return errors, warnings


def side_scores(scout_map: dict[str, Any]) -> list[dict[str, Any]]:
    counts = {
        s: scout_map["side_counts"][s]["total"]
        for s in SIDES
        if s in (scout_map.get("side_counts") or {})
    }
    top = max(counts.values(), default=0)
    return [
        {"side": s, "total": n, "score": round(100 * (top - n) / top) if top else 100}
        for s, n in counts.items()
    ]


def _label(unit_count: UnitCount, levels: dict[str, int | None]) -> str:
    level = levels.get(unit_count.unit)
    return f"{unit_count.count} {unit_count.unit}" + (
        f" (level {level})" if level else " (level Unknown)"
    )


def _pt(p: Pt | dict[str, Any]) -> str:
    x, y = (p.x, p.y) if isinstance(p, Pt) else (p["x"], p["y"])
    return f"({x:g}, {y:g})"


def derive_script(
    draft: ScriptDraft, plan: dict[str, Any], village: dict[str, Any], scout_map: dict[str, Any]
) -> dict[str, Any]:
    """Everything the UI needs, computed from the validated draft plus facts. Nothing here comes from the model except its choices."""
    items = {i["id"]: i for i in scout_map["items"]}
    width, height = scout_map.get("image_size") or (1000, 1000)
    tile = tile_size_px(scout_map["items"], width, height)
    levels = {u["name"]: u.get("level") for u in village["units"]}
    notes = ["Estimated: times, paths and trap zones are planning aids, not a simulation."]
    if tile is None:
        notes.append("No Town Hall scale, so spell radii and trap zones are unavailable.")

    waves = [
        {
            **w.model_dump(),
            "id": f"wave:{n}",
            "units": [{**u.model_dump(), "level": levels.get(u.unit)} for u in w.units],
        }
        for n, w in enumerate(draft.waves)
    ]

    spells = []
    for n, s in enumerate(draft.spells):
        radius = game_data.spell_radius(s.spell)
        spells.append(
            {
                **s.model_dump(),
                "id": f"spell:{n}",
                "radius_tiles": radius,
                "radius_px": round(radius * tile, 1) if radius and tile else None,
                "level": levels.get(s.spell),
            }
        )

    heroes = []
    for h in draft.heroes:
        info: dict[str, Any] = next((x for x in village["heroes"] if x["name"] == h.hero), {})
        path = [[h.deploy_point.x, h.deploy_point.y]] + [
            list(_centre(items[b])) for b in h.target_box_ids if b in items
        ]
        heroes.append(
            {
                **h.model_dump(),
                "id": f"hero:{h.hero}",
                "level": info.get("level"),
                "equipment": info.get("equipment"),
                "path": path,
            }
        )  # equipment None = Unknown

    siege = None
    if draft.siege is not None:
        siege = {
            **draft.siege.model_dump(),
            "id": "siege",
            "machine": plan["siege_machine"],
            "level": levels.get(plan["siege_machine"]),
        }
    castle = None
    if draft.clan_castle is not None:
        castle = {
            **draft.clan_castle.model_dump(),
            "id": "castle",
            "request": plan["clan_castle_request"],
        }

    # trap zones, from code only
    air = any(game_data.is_flying(u.unit) for w in draft.waves for u in w.units)
    paths = [h["path"] for h in heroes]
    for w in draft.waves:  # a wave's route: its deploy point, then its targets
        route = (
            [[w.deploy_points[0].x, w.deploy_points[0].y]]
            + [list(_centre(items[b])) for b in w.target_box_ids if b in items]
            if w.deploy_points
            else []
        )
        paths.append(route)
    funnel = [[p.x, p.y] for w in draft.waves if w.purpose == "funnel" for p in w.deploy_points] + [
        list(_centre(items[b]))
        for w in draft.waves
        if w.purpose == "funnel"
        for b in w.target_box_ids
        if b in items
    ]
    zones = trap_zones(scout_map["items"], width, height, tile, paths, funnel, bool(air))

    timeline: list[dict[str, Any]] = []

    def add(
        second: int,
        kind: str,
        text: str,
        why: str,
        ref: str,
        box_ids: list[str],
        estimated: bool = False,
    ) -> None:
        timeline.append(
            {
                "second": second,
                "kind": kind,
                "text": text,
                "why": why,
                "ref": ref,
                "box_ids": box_ids,
                "estimated": estimated,
            }
        )

    for wv in waves:
        add(
            wv["second"],
            "troop",
            "Deploy "
            + ", ".join(_label(UnitCount(**u), levels) for u in wv["units"])
            + " at "
            + " and ".join(_pt(p) for p in wv["deploy_points"])
            + ".",
            f"{wv['purpose'].replace('_', ' ').capitalize()}: {wv['reason']}",
            wv["id"],
            wv["target_box_ids"],
        )
    for sp in spells:
        where = (
            _pt(sp["target_point"])
            if sp["target_point"]
            else "box " + ", ".join(sp["target_box_ids"])
        )
        cond = f" {sp['trigger']['when']}" if sp["trigger"]["when"] else ""
        add(
            sp["trigger"]["at_second"],
            "spell",
            f"Cast {sp['spell']} at {where}." + (f" Trigger:{cond}" if cond else ""),
            sp["reason"],
            sp["id"],
            sp["target_box_ids"],
            bool(cond),
        )
    for hr in heroes:
        lvl = f"level {hr['level']}" if hr["level"] else "level Unknown"
        add(
            hr["deploy_second"],
            "hero",
            f"Deploy {hr['hero']} ({lvl}) at {_pt(hr['deploy_point'])}.",
            "Path: " + (" > ".join(hr["target_box_ids"]) or "no target boxes"),
            hr["id"],
            hr["target_box_ids"],
        )
        cond = f" {hr['ability']['when']}" if hr["ability"]["when"] else ""
        add(
            hr["ability"]["at_second"],
            "ability",
            f"Use the {hr['hero']} ability." + (f" Trigger:{cond}" if cond else ""),
            hr["ability_reason"],
            hr["id"],
            [hr["ability"]["when_box_id"]] if hr["ability"]["when_box_id"] else [],
            bool(cond),
        )
    if siege:
        add(
            siege["second"],
            "siege",
            f"Release the {siege['machine']} at {_pt(siege['point'])}.",
            siege["reason"],
            "siege",
            [],
        )
    if castle:
        add(
            castle["second"],
            "castle",
            "Release the Clan Castle troops ("
            + ", ".join(f"{u['count']} {u['unit']}" for u in castle["request"])
            + f") at {_pt(castle['point'])}.",
            castle["reason"],
            "castle",
            [],
        )
    order = {"troop": 0, "hero": 1, "siege": 2, "castle": 3, "spell": 4, "ability": 5}
    timeline.sort(key=lambda e: (e["second"], order[e["kind"]]))

    return {
        "entry": {
            "side": plan["entry_side"],
            "reason": draft.entry_reason,
            "scores": side_scores(scout_map),
            "rule": SIDE_RULE,
        },
        "waves": waves,
        "spells": spells,
        "heroes": heroes,
        "siege": siege,
        "clan_castle": castle,
        "trap_zones": zones,
        "timeline": timeline,
        "duration_s": max((e["second"] for e in timeline), default=0),
        "image_size": [width, height],
        "tile_px": round(tile, 2) if tile else None,
        "air_army": bool(air),
        "notes": notes,
    }


def path_findings(script: dict[str, Any], scout_map: dict[str, Any]) -> list[dict[str, Any]]:
    """Pathing check in code, for the Critic: for every hero path and wave route, which estimated trap zones it crosses
    and which defenses sit within 3 tiles of it. Pure geometry on the derived script."""
    width, height = script["image_size"]
    tile = script["tile_px"]
    items = {i["id"]: i for i in scout_map["items"]}
    routes = [(h["id"], h["path"]) for h in script["heroes"]]
    for w in script["waves"]:
        centres = [list(_centre(items[b])) for b in w["target_box_ids"] if b in items]
        if w["deploy_points"]:
            routes.append(
                (w["id"], [[w["deploy_points"][0]["x"], w["deploy_points"][0]["y"]], *centres])
            )
    boxes = {
        i: (
            it["box_2d"][1] / 1000 * width,
            it["box_2d"][0] / 1000 * height,
            it["box_2d"][3] / 1000 * width,
            it["box_2d"][2] / 1000 * height,
        )
        for i, it in items.items()
        if it["label"] != "Town Hall"
    }
    out = []
    for route_id, path in routes:
        if len(path) < 2:
            continue
        samples = sample_polyline(
            [(x, y) for x, y in path], 10
        )  # every 10 units of the 0-1000 scale
        crossed = [
            z["id"]
            for z in script["trap_zones"]
            if any(
                point_in_polygon(p, [tuple(v) for v in z["polygon"]])
                and not (z["hole"] and point_in_polygon(p, [tuple(v) for v in z["hole"]]))
                for p in samples
            )
        ]
        near = []
        if tile:
            px = [(x / 1000 * width, y / 1000 * height) for x, y in samples]
            near = [
                b for b, box in boxes.items() if any(dist_to_box(p, box) <= 3 * tile for p in px)
            ]
        out.append(
            {"route": route_id, "crosses_trap_zones": crossed, "defenses_within_3_tiles": near}
        )
    return out

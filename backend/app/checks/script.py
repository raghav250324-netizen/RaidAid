"""The timed Attack Script. The Strategist chooses (ScriptDraft); code checks it, fills in everything that is a fact
(unit levels, spell radii, hero equipment, side scores, hero paths, trap zones) and builds the timeline the UI plays.
All coordinates are on the scout's 0-1000 scale."""

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

from app import game_data
from app.checks.geometry import convex_hull, dist_to_box, point_in_polygon, sample_polyline
from app.checks.overlays import tile_size_px
from app.checks.scout_counts import SIDES
from app.checks.traps import trap_zones
from app.council.state import ObjectionAnswer, UnitCount

SCALE = 1000  # every coordinate is on the scout's 0-1000 scale
MIN_PATH_POINTS = 2  # a route needs a start and at least one more point to be walked
NEAR_TILES = 3  # a defense this close to a route is reported to the Critic
PATH_SAMPLE_STEP = 10  # routes are sampled every 10 units of the 0-1000 scale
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


@dataclass
class _Findings:
    """What validate_script found so far, plus the point and box checks every part of the script shares."""

    ids: set[str]  # the box ids on the confirmed scout map
    hull: list[tuple[float, float]]  # the outline of the base; deploying inside it is not allowed
    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def error(self, section: str, text: str) -> None:
        self.errors.append(_err(section, text))

    def point(self, section: str, p: Pt, deploy: bool) -> None:
        if not (0 <= p.x <= SCALE and 0 <= p.y <= SCALE):
            self.error(section, f"Point ({p.x:g}, {p.y:g}) is outside the screenshot (0-1000).")
        elif deploy and point_in_polygon((p.x, p.y), self.hull):
            self.error(
                section,
                f"Deploy point ({p.x:g}, {p.y:g}) is inside the base. Deploy outside the buildings.",
            )

    def boxes(self, section: str, box_ids: list[str]) -> None:
        for b in box_ids:
            if b not in self.ids:
                self.error(section, f'Target "{b}" does not exist on the confirmed scout map.')

    def trigger_box(self, section: str, box_id: str) -> None:
        if box_id and box_id not in self.ids:
            self.error(
                section, f'Trigger box "{box_id}" does not exist on the confirmed scout map.'
            )


def _owned(village: dict[str, Any], kind: str) -> dict[str, dict[str, Any]]:
    return {u["name"]: u for u in village["units"] if u["kind"] == kind}


def _check_wave_order(draft: ScriptDraft, f: _Findings) -> None:
    if not draft.waves:
        f.error("waves", "The script has no waves.")
    seconds = [w.second for w in draft.waves]
    if seconds and (seconds[0] != 0 or seconds != sorted(seconds)):
        f.error(
            "waves", "Waves must start at second 0 (the first deploy) and only go forward in time."
        )


def _check_wave(
    n: int, wave: Wave, owned: dict[str, dict[str, Any]], used: dict[str, int], f: _Findings
) -> None:
    """One wave: its units are unlocked troops with a real count, its points and targets exist. Adds to `used`."""
    if not wave.units or not wave.deploy_points:
        f.error("waves", f"Wave {n} needs units and at least one deploy point.")
    for u in wave.units:
        if u.unit not in owned:
            f.error("waves", f'"{u.unit}" is not an unlocked troop in this village.')
        used[u.unit] = used.get(u.unit, 0) + max(u.count, 0)
        if u.count < 1:
            f.error("waves", f'"{u.unit}" has count {u.count}; use at least 1.')
    for p in wave.deploy_points:
        f.point("waves", p, True)
    f.boxes("waves", wave.target_box_ids)


def _check_waves(
    draft: ScriptDraft, plan: dict[str, Any], village: dict[str, Any], f: _Findings
) -> None:
    _check_wave_order(draft, f)
    owned = _owned(village, "troop")
    planned = {u["unit"]: u["count"] for u in plan["army"]}
    used: dict[str, int] = {}
    for n, wave in enumerate(draft.waves, 1):
        _check_wave(n, wave, owned, used, f)
    for unit, count in used.items():
        if unit in owned and count > planned.get(unit, 0):
            f.error(
                "waves", f"The waves use {count} {unit} but the plan has {planned.get(unit, 0)}."
            )


def _check_spell(cast: SpellCast, owned: dict[str, dict[str, Any]], f: _Findings) -> None:
    if cast.spell not in owned:
        f.error("spells", f'"{cast.spell}" is not an unlocked spell in this village.')
    if cast.target_point is None and not cast.target_box_ids:
        f.error("spells", f"{cast.spell} needs a target point or target boxes.")
    if cast.target_point is not None:
        f.point("spells", cast.target_point, False)
    f.boxes("spells", cast.target_box_ids)
    f.trigger_box("spells", cast.trigger.when_box_id)
    if cast.trigger.at_second < 0:
        f.error("spells", f"{cast.spell} is cast before the attack starts.")


def _check_spell_space(
    counts: dict[str, int],
    owned: dict[str, dict[str, Any]],
    capacity: int | None,
    f: _Findings,
) -> None:
    space = sum(owned[s]["housing_space"] * n for s, n in counts.items() if s in owned)
    if capacity is None:
        f.warnings.append(
            "Spell capacity is Unknown (no village export), so spell space was not checked."
        )
    elif space > capacity:
        f.error("spells", f"The spells use {space} housing space but capacity is {capacity}.")


def _check_spells(
    draft: ScriptDraft, plan: dict[str, Any], village: dict[str, Any], f: _Findings
) -> None:
    owned = _owned(village, "spell")
    planned = {u["unit"]: u["count"] for u in plan["spells"]}
    counts: dict[str, int] = {}
    for cast in draft.spells:
        counts[cast.spell] = counts.get(cast.spell, 0) + 1
        _check_spell(cast, owned, f)
    for spell, n in counts.items():
        if spell in owned and n > planned.get(spell, 0):
            f.error("spells", f"{n} {spell} cast but the plan has {planned.get(spell, 0)}.")
    _check_spell_space(counts, owned, village.get("spell_capacity"), f)


def _check_hero_status(name: str, info: dict[str, Any] | None, f: _Findings) -> None:
    if info is None:
        f.error("heroes", f'Hero "{name}" is not unlocked.')
    elif info["upgrading"] is True:
        f.error("heroes", f'Hero "{name}" is upgrading and cannot attack.')
    elif info["upgrading"] is None:
        f.warnings.append(f"Whether {name} is upgrading is Unknown (no village export).")


def _check_hero(
    hero: HeroScript, village_heroes: dict[str, dict[str, Any]], listed: list[str], f: _Findings
) -> None:
    _check_hero_status(hero.hero, village_heroes.get(hero.hero), f)
    if listed.count(hero.hero) > 1:
        f.error("heroes", f'Hero "{hero.hero}" is listed twice.')
    f.point("heroes", hero.deploy_point, True)
    f.boxes("heroes", hero.target_box_ids)
    if hero.deploy_second < 0 or hero.ability.at_second < hero.deploy_second:
        f.error("heroes", f"{hero.hero}: times must go forward (deploy, then ability).")
    f.trigger_box("heroes", hero.ability.when_box_id)


def _check_heroes(draft: ScriptDraft, village: dict[str, Any], f: _Findings) -> None:
    village_heroes = {h["name"]: h for h in village["heroes"]}
    listed = [h.hero for h in draft.heroes]
    for hero in draft.heroes:
        _check_hero(hero, village_heroes, listed, f)
    for name, info in village_heroes.items():
        if info["upgrading"] is not True and name not in listed:
            f.error("heroes", f'Hero "{name}" is available but has no entry in the script.')


def _check_releases(draft: ScriptDraft, plan: dict[str, Any], f: _Findings) -> None:
    """The siege machine and the Clan Castle troops: released exactly when the plan has them, at a valid time and place."""
    machine, castle_request = plan["siege_machine"], plan["clan_castle_request"]
    if machine and draft.siege is None:
        f.error("siege", f"The plan has a {machine}: say when and where to release it.")
    if not machine and draft.siege is not None:
        f.error("siege", "The plan has no siege machine, so there is nothing to release.")
    if castle_request and draft.clan_castle is None:
        f.error(
            "clan_castle",
            "The plan requests Clan Castle troops: say when and where to release them.",
        )
    if not castle_request and draft.clan_castle is not None:
        f.error(
            "clan_castle",
            "The plan requests no Clan Castle troops, so there is nothing to release.",
        )
    for section, release in (("siege", draft.siege), ("clan_castle", draft.clan_castle)):
        if release is not None:
            f.point(section, release.point, True)
            if release.second < 0:
                f.error(section, "Release time must be 0 or later.")


def _check_answers(draft: ScriptDraft, previous_objection_ids: set[str], f: _Findings) -> None:
    """A revision must answer every objection by id."""
    answered = {a.objection_id for a in draft.answers}
    for oid in sorted(previous_objection_ids - answered):
        f.error("answers", f"Objection {oid} was not answered.")


def validate_script(
    draft: ScriptDraft,
    plan: dict[str, Any],
    village: dict[str, Any],
    scout_map: dict[str, Any],
    previous_objection_ids: set[str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Returns (errors, warnings). Errors force a revision."""
    f = _Findings(ids={i["id"] for i in scout_map["items"]}, hull=base_hull(scout_map))
    _check_waves(draft, plan, village, f)
    _check_spells(draft, plan, village, f)
    _check_heroes(draft, village, f)
    _check_releases(draft, plan, f)
    _check_answers(draft, previous_objection_ids, f)
    return f.errors, f.warnings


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


def _pt(p: Pt | dict[str, Any]) -> str:
    x, y = (p.x, p.y) if isinstance(p, Pt) else (p["x"], p["y"])
    return f"({x:g}, {y:g})"


# ---- player-facing words (the timeline text): directions, defense names, plurals; coordinates stay out ----

# Eight directions around the middle of the base, clockwise from "right" (screen y grows downwards).
DIRECTIONS = (
    "right",
    "bottom-right",
    "bottom",
    "bottom-left",
    "left",
    "top-left",
    "top",
    "top-right",
)
FULL_TURN = 360
SECTOR = FULL_TURN / len(DIRECTIONS)


def _join(parts: list[str]) -> str:
    """'a', 'a and b', 'a, b and c'."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _plural(name: str, count: int) -> str:
    """The unit name for `count` of them: 1 Giant, 4 Giants, 2 Witches."""
    if count == 1:
        return name
    if name.endswith(("s", "x", "ch", "sh")):
        return name + "es"
    return name + "s"


def _with_level(text: str, level: int | None) -> str:
    """The level is added only when it is known; an unknown level is simply not mentioned."""
    return f"{text} (level {level})" if level else text


@dataclass
class _Words:
    """What the timeline text may refer to: the middle of the base and the defenses on the confirmed map."""

    centre: tuple[float, float]
    items: dict[str, dict[str, Any]]

    @staticmethod
    def of(items: list[dict[str, Any]]) -> "_Words":
        xs = [v for i in items for v in (i["box_2d"][1], i["box_2d"][3])] or [SCALE / 2]
        ys = [v for i in items for v in (i["box_2d"][0], i["box_2d"][2])] or [SCALE / 2]
        centre = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        return _Words(centre, {i["id"]: i for i in items})

    def direction(self, x: float, y: float) -> str:
        """Which way (x, y) lies from the middle of the base."""
        angle = math.degrees(math.atan2(y - self.centre[1], x - self.centre[0])) % FULL_TURN
        return DIRECTIONS[int(((angle + SECTOR / 2) % FULL_TURN) // SECTOR)]

    def edges(self, points: list[dict[str, Any]]) -> str:
        """'on the bottom-left edge' or 'on the bottom-left and bottom edges' ('' without points)."""
        names = list(dict.fromkeys(self.direction(p["x"], p["y"]) for p in points))
        if not names:
            return ""
        return f"on the {_join(names)} edge{'s' if len(names) > 1 else ''}"

    def defense(self, box_id: str) -> str:
        item = self.items.get(box_id)
        return f"the {item['label']} ({box_id})" if item else f"box {box_id}"

    def near(self, p: dict[str, Any]) -> str:
        """Where a spell lands, named after the closest defense (or the part of the base when there is none)."""
        if not self.items:
            return f"in the {self.direction(p['x'], p['y'])} part of the base"
        closest = min(self.items, key=lambda i: math.dist(_centre(self.items[i]), (p["x"], p["y"])))
        return f"next to {self.defense(closest)}"


def _sentence(*parts: str) -> str:
    return " ".join(p for p in parts if p) + "."


@dataclass
class _Step:
    """One line of the timeline the UI plays."""

    second: int
    kind: str  # troop, hero, siege, castle, spell or ability
    text: str
    why: str
    ref: str  # the id of the wave, spell or hero it belongs to
    box_ids: list[str]
    # True when the time depends on a condition ("when the Queen reaches...").
    estimated: bool = False
    # The exact points on the 0-1000 scale, for the Judge view; the text itself uses words.
    coords: str = ""


STEP_ORDER = {"troop": 0, "hero": 1, "siege": 2, "castle": 3, "spell": 4, "ability": 5}


def _derive_waves(draft: ScriptDraft, levels: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            **w.model_dump(),
            "id": f"wave:{n}",
            "units": [{**u.model_dump(), "level": levels.get(u.unit)} for u in w.units],
        }
        for n, w in enumerate(draft.waves)
    ]


def _derive_spells(
    draft: ScriptDraft, levels: dict[str, Any], tile: float | None
) -> list[dict[str, Any]]:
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
    return spells


def _derive_heroes(
    draft: ScriptDraft, village: dict[str, Any], items: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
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
                "equipment": info.get("equipment"),  # None = Unknown
                "path": path,
            }
        )
    return heroes


def _derive_releases(
    draft: ScriptDraft, plan: dict[str, Any], levels: dict[str, Any]
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(siege, castle): each None when the script releases nothing of that kind."""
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
    return siege, castle


def _trap_inputs(
    draft: ScriptDraft, heroes: list[dict[str, Any]], items: dict[str, dict[str, Any]]
) -> tuple[list[list[list[float]]], list[list[float]], bool]:
    """What the trap estimate needs: every hero path and wave route, the funnel's points, and whether the army flies."""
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
    funnel_waves = [w for w in draft.waves if w.purpose == "funnel"]
    funnel = [[p.x, p.y] for w in funnel_waves for p in w.deploy_points] + [
        list(_centre(items[b])) for w in funnel_waves for b in w.target_box_ids if b in items
    ]
    return paths, funnel, bool(air)


def _condition(trigger: dict[str, Any]) -> str:
    return f" {trigger['when']}" if trigger["when"] else ""


def _wave_steps(waves: list[dict[str, Any]], words: _Words) -> list[_Step]:
    steps = []
    for wv in waves:
        units = [
            _with_level(f"{u['count']} {_plural(u['unit'], u['count'])}", u["level"])
            for u in wv["units"]
        ]
        steps.append(
            _Step(
                second=wv["second"],
                kind="troop",
                text=_sentence(
                    "Deploy", _join(units) if units else "troops", words.edges(wv["deploy_points"])
                ),
                why=f"{wv['purpose'].replace('_', ' ').capitalize()}: {wv['reason']}",
                ref=wv["id"],
                box_ids=wv["target_box_ids"],
                coords=" and ".join(_pt(p) for p in wv["deploy_points"]),
            )
        )
    return steps


def _spell_steps(spells: list[dict[str, Any]], words: _Words) -> list[_Step]:
    steps = []
    for sp in spells:
        if sp["target_box_ids"]:
            where = "on " + _join([words.defense(b) for b in sp["target_box_ids"]])
            coords = "box " + ", ".join(sp["target_box_ids"])
        else:
            where, coords = words.near(sp["target_point"]), _pt(sp["target_point"])
        cond = _condition(sp["trigger"])
        steps.append(
            _Step(
                second=sp["trigger"]["at_second"],
                kind="spell",
                text=_sentence("Cast the", sp["spell"], where)
                + (f" Trigger:{cond}" if cond else ""),
                why=sp["reason"],
                ref=sp["id"],
                box_ids=sp["target_box_ids"],
                estimated=bool(cond),
                coords=coords,
            )
        )
    return steps


def _hero_steps(heroes: list[dict[str, Any]], words: _Words) -> list[_Step]:
    steps = []
    for hr in heroes:
        steps.append(
            _Step(
                second=hr["deploy_second"],
                kind="hero",
                text=_sentence(
                    "Deploy",
                    _with_level(f"the {hr['hero']}", hr["level"]),
                    words.edges([hr["deploy_point"]]),
                ),
                why="Path: " + (" > ".join(hr["target_box_ids"]) or "no target boxes"),
                ref=hr["id"],
                box_ids=hr["target_box_ids"],
                coords=_pt(hr["deploy_point"]),
            )
        )
        cond = _condition(hr["ability"])
        steps.append(
            _Step(
                second=hr["ability"]["at_second"],
                kind="ability",
                text=f"Use the {hr['hero']} ability." + (f" Trigger:{cond}" if cond else ""),
                why=hr["ability_reason"],
                ref=hr["id"],
                box_ids=[hr["ability"]["when_box_id"]] if hr["ability"]["when_box_id"] else [],
                estimated=bool(cond),
            )
        )
    return steps


def _release_steps(
    siege: dict[str, Any] | None, castle: dict[str, Any] | None, words: _Words
) -> list[_Step]:
    steps = []
    if siege:
        steps.append(
            _Step(
                second=siege["second"],
                kind="siege",
                text=_sentence(f"Release the {siege['machine']}", words.edges([siege["point"]])),
                why=siege["reason"],
                ref="siege",
                box_ids=[],
                coords=_pt(siege["point"]),
            )
        )
    if castle:
        troops = [f"{u['count']} {_plural(u['unit'], u['count'])}" for u in castle["request"]]
        steps.append(
            _Step(
                second=castle["second"],
                kind="castle",
                text=_sentence(
                    "Release the Clan Castle troops" + (f" ({_join(troops)})" if troops else ""),
                    words.edges([castle["point"]]),
                ),
                why=castle["reason"],
                ref="castle",
                box_ids=[],
                coords=_pt(castle["point"]),
            )
        )
    return steps


def derive_script(
    draft: ScriptDraft, plan: dict[str, Any], village: dict[str, Any], scout_map: dict[str, Any]
) -> dict[str, Any]:
    """Everything the UI needs, computed from the validated draft plus facts. Nothing here comes from the model except its choices."""
    items = {i["id"]: i for i in scout_map["items"]}
    width, height = scout_map.get("image_size") or (SCALE, SCALE)
    tile = tile_size_px(scout_map["items"], width, height)
    levels = {u["name"]: u.get("level") for u in village["units"]}
    notes = ["Estimated: times, paths and trap zones are planning aids, not a simulation."]
    if tile is None:
        notes.append("No Town Hall scale, so spell radii and trap zones are unavailable.")

    waves = _derive_waves(draft, levels)
    spells = _derive_spells(draft, levels, tile)
    heroes = _derive_heroes(draft, village, items)
    siege, castle = _derive_releases(draft, plan, levels)
    paths, funnel, air = _trap_inputs(draft, heroes, items)
    zones = trap_zones(scout_map["items"], width, height, tile, paths, funnel, air)

    words = _Words.of(scout_map["items"])
    steps = (
        _wave_steps(waves, words)
        + _spell_steps(spells, words)
        + _hero_steps(heroes, words)
        + _release_steps(siege, castle, words)
    )
    steps.sort(
        key=lambda s: (s.second, STEP_ORDER[s.kind])
    )  # stable: same-time steps keep this order
    timeline = [asdict(s) for s in steps]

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
            it["box_2d"][1] / SCALE * width,
            it["box_2d"][0] / SCALE * height,
            it["box_2d"][3] / SCALE * width,
            it["box_2d"][2] / SCALE * height,
        )
        for i, it in items.items()
        if it["label"] != "Town Hall"
    }
    out = []
    for route_id, path in routes:
        if len(path) < MIN_PATH_POINTS:
            continue
        samples = sample_polyline([(x, y) for x, y in path], PATH_SAMPLE_STEP)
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
            px = [(x / SCALE * width, y / SCALE * height) for x, y in samples]
            near = [
                b
                for b, box in boxes.items()
                if any(dist_to_box(p, box) <= NEAR_TILES * tile for p in px)
            ]
        out.append(
            {"route": route_id, "crosses_trap_zones": crossed, "defenses_within_3_tiles": near}
        )
    return out

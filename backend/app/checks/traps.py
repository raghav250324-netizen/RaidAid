"""Pure code, no LLM: where traps are LIKELY to be. A scout screenshot cannot show traps, so every zone is an estimate.

Four kinds of zone (polygons on the 0-1000 scale):
  gap       - open ground between defenses along the planned path
  air_ring  - a ring around each Air Defense, only when the army is air
  town_hall - the space next to the Town Hall
  funnel    - open tiles inside the funnel (between the funnel deploy points and the funnel targets)
The trap kind in each zone is a guess made from the zone type alone."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.checks.geometry import (
    Point,
    circle_polygon,
    clusters,
    convex_hull,
    dist_to_box,
    point_in_polygon,
    sample_polyline,
)
from app.checks.scout_counts import find_town_hall

LABEL = "Estimated - traps are invisible in scout view"
GAP_TILES = 2.5  # ground farther than this from every detected defense counts as open
MIN_RUN = 4  # an open stretch must be at least this many samples long
MAX_PER_KIND = 3

GUESS = {
    "gap": "Spring Trap or Giant Bomb",
    "air_ring": "Air Bomb or Seeking Air Mine",
    "town_hall": "Giant Bomb or Tornado Trap",
    "funnel": "Bomb or Skeleton Trap",
}
BASIS = {
    "gap": "Open ground between defenses on the planned path.",
    "air_ring": "Ring around an Air Defense (the army is air).",
    "town_hall": "Space next to the Town Hall.",
    "funnel": "Open tiles inside the funnel.",
}


SCALE = 1000  # boxes and zones are on the scout's 0-1000 scale
MIN_PATH_POINTS = 2  # a path needs at least two points to have ground along it
MIN_POLYGON_POINTS = 3
AIR_RING_OUTER_TILES, AIR_RING_INNER_TILES = 4, 2
TOWN_HALL_PAD_TILES = 2
FUNNEL_CLEARANCE_TILES = 1.5  # a funnel tile this far from every defense counts as open
FUNNEL_CLUSTER_TILES = 1.5
MIN_FUNNEL_RUN = 3
MAX_FUNNEL_ZONES = 2


def _px_box(item: dict[str, Any], w: float, h: float) -> tuple[float, float, float, float]:
    y1, x1, y2, x2 = item["box_2d"]
    return x1 / SCALE * w, y1 / SCALE * h, x2 / SCALE * w, y2 / SCALE * h


def _to_units(poly: list[Point], w: float, h: float) -> list[list[float]]:
    return [
        [
            round(min(float(SCALE), max(0.0, x / w * SCALE)), 1),
            round(min(float(SCALE), max(0.0, y / h * SCALE)), 1),
        ]
        for x, y in poly
    ]


def _blob(points: list[Point], pad: float) -> list[Point]:
    """Hull of small squares around the points: a polygon that covers a run of samples."""
    return convex_hull(
        [(x + dx, y + dy) for x, y in points for dx in (-pad, pad) for dy in (-pad, pad)]
    )


@dataclass
class _ZoneMap:
    """The pixel scale of one screenshot and the zones found on it so far."""

    width: float
    height: float
    tile: float  # pixels per tile
    boxes: list[tuple[float, float, float, float]]  # every detected defense, in pixels
    zones: list[dict[str, Any]] = field(default_factory=list)

    def px(self, pts: Iterable[Sequence[float]]) -> list[Point]:
        return [(x / SCALE * self.width, y / SCALE * self.height) for x, y in pts]

    def clearance(self, p: Point) -> float:
        """Distance from p to the nearest detected defense."""
        return min(dist_to_box(p, b) for b in self.boxes)

    def add(self, kind: str, polygon: list[Point], hole: list[Point] | None = None) -> None:
        self.zones.append(
            {
                "id": f"t{len(self.zones) + 1}",
                "kind": kind,
                "guess": GUESS[kind],
                "basis": BASIS[kind],
                "polygon": _to_units(polygon, self.width, self.height),
                "hole": _to_units(hole, self.width, self.height) if hole else None,
                "label": LABEL,
            }
        )


def _gap_zones(m: _ZoneMap, paths: list[list[list[float]]]) -> None:
    """1. Open gaps along the planned paths."""
    found = 0
    for path in paths:
        if len(path) < MIN_PATH_POINTS or found >= MAX_PER_KIND:
            continue
        samples = [
            p
            for p in sample_polyline(m.px(path), m.tile / 2)
            if m.clearance(p) > GAP_TILES * m.tile
        ]
        for run in clusters(samples, m.tile):
            if len(run) >= MIN_RUN and found < MAX_PER_KIND:
                m.add("gap", _blob(run, m.tile))
                found += 1


def _air_rings(m: _ZoneMap, items: list[dict[str, Any]]) -> None:
    """2. Rings around Air Defenses (only called for an air army)."""
    for item in [i for i in items if i["label"] == "Air Defense"][:MAX_PER_KIND]:
        x1, y1, x2, y2 = _px_box(item, m.width, m.height)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        m.add(
            "air_ring",
            circle_polygon(cx, cy, AIR_RING_OUTER_TILES * m.tile),
            circle_polygon(cx, cy, AIR_RING_INNER_TILES * m.tile),
        )


def _town_hall_zone(m: _ZoneMap, items: list[dict[str, Any]]) -> None:
    """3. The space next to the Town Hall."""
    hall = find_town_hall(items)
    if hall is None:
        return
    x1, y1, x2, y2 = _px_box(hall, m.width, m.height)
    pad = TOWN_HALL_PAD_TILES * m.tile
    m.add(
        "town_hall",
        [(x1 - pad, y1 - pad), (x2 + pad, y1 - pad), (x2 + pad, y2 + pad), (x1 - pad, y2 + pad)],
        [(x1, y1), (x2, y1), (x2, y2), (x1, y2)],
    )


def _open_tiles_inside(m: _ZoneMap, hull: list[Point]) -> list[Point]:
    """Tile-spaced points inside the hull that are well clear of every defense."""
    xs, ys = [p[0] for p in hull], [p[1] for p in hull]
    samples, y = [], min(ys)
    while y <= max(ys):
        x = min(xs)
        while x <= max(xs):
            p = (x, y)
            if point_in_polygon(p, hull) and m.clearance(p) > FUNNEL_CLEARANCE_TILES * m.tile:
                samples.append(p)
            x += m.tile
        y += m.tile
    return samples


def _funnel_zones(m: _ZoneMap, funnel_points: list[list[float]]) -> None:
    """4. Open tiles inside the funnel."""
    if len(funnel_points) < MIN_POLYGON_POINTS:
        return
    hull = convex_hull(m.px(funnel_points))
    if len(hull) < MIN_POLYGON_POINTS:
        return
    runs = sorted(
        (
            r
            for r in clusters(_open_tiles_inside(m, hull), m.tile * FUNNEL_CLUSTER_TILES)
            if len(r) >= MIN_FUNNEL_RUN
        ),
        key=len,
        reverse=True,
    )
    for run in runs[:MAX_FUNNEL_ZONES]:
        m.add("funnel", _blob(run, m.tile / 2))


def trap_zones(  # noqa: PLR0913 - seven distinct inputs of one pure computation; tests pass them by position
    items: list[dict[str, Any]],
    width: float,
    height: float,
    tile_px: float | None,
    paths: list[list[list[float]]],
    funnel_points: list[list[float]],
    air_army: bool,
) -> list[dict[str, Any]]:
    """paths: polylines on the 0-1000 scale (hero paths and wave routes). funnel_points: deploy points and target centres of funnel waves."""
    if not tile_px or not items:
        return []
    m = _ZoneMap(width, height, tile_px, [_px_box(i, width, height) for i in items])
    _gap_zones(m, paths)
    if air_army:
        _air_rings(m, items)
    _town_hall_zone(m, items)
    _funnel_zones(m, funnel_points)
    return m.zones

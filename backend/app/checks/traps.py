"""Pure code, no LLM: where traps are LIKELY to be. A scout screenshot cannot show traps, so every zone is an estimate.

Four kinds of zone (polygons on the 0-1000 scale):
  gap       - open ground between defenses along the planned path
  air_ring  - a ring around each Air Defense, only when the army is air
  town_hall - the space next to the Town Hall
  funnel    - open tiles inside the funnel (between the funnel deploy points and the funnel targets)
The trap kind in each zone is a guess made from the zone type alone."""

from collections.abc import Iterable, Sequence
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


def _px_box(item: dict[str, Any], w: float, h: float) -> tuple[float, float, float, float]:
    y1, x1, y2, x2 = item["box_2d"]
    return x1 / 1000 * w, y1 / 1000 * h, x2 / 1000 * w, y2 / 1000 * h


def _to_units(poly: list[Point], w: float, h: float) -> list[list[float]]:
    return [
        [
            round(min(1000.0, max(0.0, x / w * 1000)), 1),
            round(min(1000.0, max(0.0, y / h * 1000)), 1),
        ]
        for x, y in poly
    ]


def _blob(points: list[Point], pad: float) -> list[Point]:
    """Hull of small squares around the points: a polygon that covers a run of samples."""
    return convex_hull(
        [(x + dx, y + dy) for x, y in points for dx in (-pad, pad) for dy in (-pad, pad)]
    )


def trap_zones(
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
    boxes = [_px_box(i, width, height) for i in items]

    def px(pts: Iterable[Sequence[float]]) -> list[Point]:
        return [(x / 1000 * width, y / 1000 * height) for x, y in pts]

    zones: list[dict[str, Any]] = []

    def add(
        kind: str, polygon: list[Point], hole: list[Point] | None = None, note: str = ""
    ) -> None:
        zones.append(
            {
                "id": f"t{len(zones) + 1}",
                "kind": kind,
                "guess": GUESS[kind],
                "basis": (BASIS[kind] + " " + note).strip(),
                "polygon": _to_units(polygon, width, height),
                "hole": _to_units(hole, width, height) if hole else None,
                "label": LABEL,
            }
        )

    def open_ground(p: Point) -> bool:
        return min(dist_to_box(p, b) for b in boxes) > GAP_TILES * tile_px

    # 1. open gaps along the planned paths
    found = 0
    for path in paths:
        if len(path) < 2 or found >= MAX_PER_KIND:
            continue
        samples = [p for p in sample_polyline(px(path), tile_px / 2) if open_ground(p)]
        for run in clusters(samples, tile_px):
            if len(run) >= MIN_RUN and found < MAX_PER_KIND:
                add("gap", _blob(run, tile_px))
                found += 1

    # 2. rings around Air Defenses, only for an air army
    if air_army:
        for item in [i for i in items if i["label"] == "Air Defense"][:MAX_PER_KIND]:
            x1, y1, x2, y2 = _px_box(item, width, height)
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            add(
                "air_ring", circle_polygon(cx, cy, 4 * tile_px), circle_polygon(cx, cy, 2 * tile_px)
            )

    # 3. space next to the Town Hall
    hall = find_town_hall(items)
    if hall is not None:
        x1, y1, x2, y2 = _px_box(hall, width, height)
        pad = 2 * tile_px
        add(
            "town_hall",
            [
                (x1 - pad, y1 - pad),
                (x2 + pad, y1 - pad),
                (x2 + pad, y2 + pad),
                (x1 - pad, y2 + pad),
            ],
            [(x1, y1), (x2, y1), (x2, y2), (x1, y2)],
        )

    # 4. open tiles inside the funnel
    if len(funnel_points) >= 3:
        hull = convex_hull(px(funnel_points))
        if len(hull) >= 3:
            xs, ys = [p[0] for p in hull], [p[1] for p in hull]
            samples, y = [], min(ys)
            while y <= max(ys):
                x = min(xs)
                while x <= max(xs):
                    p = (x, y)
                    if (
                        point_in_polygon(p, hull)
                        and min(dist_to_box(p, b) for b in boxes) > 1.5 * tile_px
                    ):
                        samples.append(p)
                    x += tile_px
                y += tile_px
            runs = sorted(
                (r for r in clusters(samples, tile_px * 1.5) if len(r) >= 3), key=len, reverse=True
            )
            for run in runs[:2]:
                add("funnel", _blob(run, tile_px / 2))
    return zones

"""Small 2D helpers (pure code, no LLM): convex hulls, point-in-polygon, circle polygons, distance to a box, polylines and clusters.
Points are (x, y) tuples. Kept separate so the checks that draw on the map (range rings, trap zones, paths) share one set of geometry."""

import itertools
import math
from collections.abc import Iterable

Point = tuple[float, float]
MIN_POLYGON_POINTS = 3  # fewer points cannot enclose an area
TURN_TEST_POINTS = 2  # the hull's turn test compares a new point with the last two hull points
EPSILON = 1e-9  # tolerance for "exactly on an edge" with floating-point coordinates


def convex_hull(points: list[Point]) -> list[Point]:
    """Monotone chain. Returns the hull in order (no repeated first point); fewer than 3 distinct points are returned as they are."""
    pts = sorted(set(points))
    if len(pts) < MIN_POLYGON_POINTS:
        return pts

    def half(seq: Iterable[Point]) -> list[Point]:
        out: list[Point] = []
        for p in seq:
            while (
                len(out) >= TURN_TEST_POINTS
                and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])
                <= 0
            ):
                out.pop()
            out.append(p)
        return out

    lower, upper = half(pts), half(reversed(pts))
    return lower[:-1] + upper[:-1]


def point_in_polygon(p: Point, polygon: list[Point]) -> bool:
    """True if p is inside (points exactly on the edge count as inside). Needs at least 3 vertices."""
    if len(polygon) < MIN_POLYGON_POINTS:
        return False
    x, y = p
    inside = False
    for i, (x1, y1) in enumerate(polygon):
        x2, y2 = polygon[(i + 1) % len(polygon)]
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if (
            abs(cross) < EPSILON
            and min(x1, x2) - EPSILON <= x <= max(x1, x2) + EPSILON
            and min(y1, y2) - EPSILON <= y <= max(y1, y2) + EPSILON
        ):
            return True
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def circle_polygon(cx: float, cy: float, r: float, n: int = 24) -> list[Point]:
    return [
        (cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n))
        for i in range(n)
    ]


def dist_to_box(p: Point, box: tuple[float, float, float, float]) -> float:
    """Distance from p to the rectangle (x1, y1, x2, y2); 0 inside."""
    x1, y1, x2, y2 = box
    return math.hypot(max(x1 - p[0], 0, p[0] - x2), max(y1 - p[1], 0, p[1] - y2))


def sample_polyline(points: list[Point], step: float) -> list[Point]:
    """Points every `step` along the polyline, including its start."""
    out: list[Point] = []
    for (x1, y1), (x2, y2) in itertools.pairwise(points):
        length = math.hypot(x2 - x1, y2 - y1)
        n = max(1, int(length // step))
        out += [(x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n) for i in range(n)]
    return out + points[-1:]


def clusters(points: list[Point], gap: float) -> list[list[Point]]:
    """Group points whose neighbours are within `gap` of each other."""
    left, groups = list(points), []
    while left:
        group, queue = [], [left.pop()]
        while queue:
            p = queue.pop()
            group.append(p)
            near = [q for q in left if math.hypot(q[0] - p[0], q[1] - p[1]) <= gap]
            left = [q for q in left if q not in near]
            queue += near
        groups.append(group)
    return groups

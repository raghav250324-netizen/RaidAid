import type { ScoutItem, Side } from "./types";

// Mirror of backend/app/checks/scout_counts.py (side_of). Only used for the live preview while editing;
// the server recomputes the real counts when the map is confirmed.
export const SIDES: Side[] = ["12", "3", "6", "9"];

const center = (i: ScoutItem) => ({
  x: (i.box_2d[1] + i.box_2d[3]) / 2,
  y: (i.box_2d[0] + i.box_2d[2]) / 2,
});

export function sideOf(item: ScoutItem, townHall: ScoutItem): Side {
  const t = center(townHall);
  const c = center(item);
  const angle = ((((Math.atan2(c.x - t.x, t.y - c.y) * 180) / Math.PI) % 360) + 360) % 360; // 0 = up, clockwise
  if (angle >= 315 || angle < 45) return "12";
  if (angle < 135) return "3";
  if (angle < 225) return "6";
  return "9";
}

export function previewCounts(items: ScoutItem[]): Record<Side, number> | null {
  const halls = items.filter((i) => i.label === "Town Hall");
  if (halls.length === 0) return null;
  const hall = halls.reduce((a, b) => (b.confidence > a.confidence ? b : a));
  const counts: Record<Side, number> = { "12": 0, "3": 0, "6": 0, "9": 0 };
  for (const item of items) if (item.label !== "Town Hall") counts[sideOf(item, hall)] += 1;
  return counts;
}

export const LOW_CONFIDENCE = 0.7; // detections below this get the warning style and are listed first
export const isLow = (i: ScoutItem) => i.confidence < LOW_CONFIDENCE;

/** Same items, ignoring what the server derives (side), so edits can be compared. */
export const itemsSignature = (items: ScoutItem[]) =>
  JSON.stringify(items.map(({ side: _s, ...i }) => i));

export const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

/** Convex hull (monotone chain) of [x, y] points. */
export function convexHull(points: [number, number][]): [number, number][] {
  const pts = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (pts.length < 3) return pts;
  const cross = (o: [number, number], a: [number, number], b: [number, number]) =>
    (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (seq: [number, number][]) => {
    const out: [number, number][] = [];
    for (const p of seq) {
      while (out.length >= 2 && cross(out[out.length - 2], out[out.length - 1], p) <= 0) out.pop();
      out.push(p);
    }
    return out;
  };
  const lower = half(pts);
  const upper = half([...pts].reverse());
  return [...lower.slice(0, -1), ...upper.slice(0, -1)];
}

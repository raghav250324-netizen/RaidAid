import { clamp } from "@/lib/geometry";
import type { ScoutItem } from "@/lib/types";

export type Pt = [number, number];

/** Everything a map layer needs to place its marks: the image size, the 0-1000 to pixel conversion,
 * and what the replay clock and the hovered step say about each mark. */
export interface MapFrame {
  w: number;
  h: number;
  /** One unit of the 0-1000 scale in image pixels, for sizing markers. */
  u: number;
  /** A label's font size in image pixels: `size` units, but never under 12 screen pixels at zoom 1. */
  font: (size: number) => number;
  /** A 0-1000 point in image pixels. */
  P: (x: number, y: number) => Pt;
  /** The centre of a defense box in image pixels, or null when the id is not on the map. */
  centre: (id: string) => Pt | null;
  /** True once the replay clock has reached `second` (always true when there is no clock). */
  shown: (second: number) => boolean;
  /** Full opacity, or faded while another step is highlighted. */
  dim: (ref: string) => number;
  /** True for the highlighted step. */
  lit: (ref: string) => boolean;
}

const FADED = 0.3;
export const MIN_TEXT_PX = 12; // the smallest text the map draws, in screen pixels

/** `screenScale`: screen pixels per image pixel at zoom 1 (0 = not laid out yet: no minimum is applied). */
export function makeFrame(
  size: [number, number],
  byId: Map<string, ScoutItem>,
  time: number | null,
  highlightRef: string | null,
  screenScale = 0,
): MapFrame {
  const [w, h] = size;
  const u = Math.max(w, h) / 1000;
  const minFont = screenScale > 0 ? MIN_TEXT_PX / screenScale : 0;
  const P = (x: number, y: number): Pt => [(x / 1000) * w, (y / 1000) * h];
  return {
    w,
    h,
    u,
    font: (size) => Math.max(size * u, minFont),
    P,
    centre: (id) => {
      const i = byId.get(id);
      return i ? P((i.box_2d[1] + i.box_2d[3]) / 2, (i.box_2d[0] + i.box_2d[2]) / 2) : null;
    },
    shown: (second) => time === null || second <= time,
    dim: (ref) => (highlightRef === null || highlightRef === ref ? 1 : FADED),
    lit: (ref) => highlightRef === ref,
  };
}

/** A point part-way along a polyline given on the 0-1000 scale (result in image pixels). */
export function along(f: MapFrame, path: Pt[], fraction: number): Pt {
  const pts = path.map(([x, y]) => f.P(x, y));
  const lens = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]));
  let want = lens.reduce((a, b) => a + b, 0) * clamp(fraction, 0, 1);
  for (let i = 0; i < lens.length; i++) {
    if (want <= lens[i] || i === lens.length - 1) {
      const t = lens[i] ? want / lens[i] : 0;
      return [
        pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
        pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t,
      ];
    }
    want -= lens[i];
  }
  return pts[0];
}

/** An SVG path for a polygon given on the 0-1000 scale. */
export const polyPath = (f: MapFrame, poly: Pt[]) =>
  "M" + poly.map(([x, y]) => f.P(x, y).join(" ")).join("L") + "Z";

/** The average of a polygon's corners, in image pixels. */
export const centroid = (f: MapFrame, poly: Pt[]) =>
  f.P(
    poly.reduce((a, p) => a + p[0], 0) / poly.length,
    poly.reduce((a, p) => a + p[1], 0) / poly.length,
  );

/** Mean of some image-pixel points. */
export const mean = (pts: Pt[]): Pt => [
  pts.reduce((a, p) => a + p[0], 0) / pts.length,
  pts.reduce((a, p) => a + p[1], 0) / pts.length,
];

// Map layers that come from the scout map and the code-drawn overlays: defense boxes, range rings, spell spots, trap zones.
import type { Overlays, ScoutItem, TrapZone } from "@/lib/types";
import { centroid, polyPath } from "./mapFrame";
import type { MapFrame } from "./mapFrame";

export function BoxesLayer({
  f,
  items,
  boxIds,
}: {
  f: MapFrame;
  items: ScoutItem[];
  boxIds: string[];
}) {
  return items.map((i) => {
    const [x1, y1] = f.P(i.box_2d[1], i.box_2d[0]);
    const [x2, y2] = f.P(i.box_2d[3], i.box_2d[2]);
    const on = boxIds.includes(i.id);
    return (
      <g key={i.id}>
        <rect
          x={x1}
          y={y1}
          width={x2 - x1}
          height={y2 - y1}
          fill="none"
          strokeWidth={on ? 3 : 1.5}
          vectorEffect="non-scaling-stroke"
          style={{ stroke: on ? "var(--text)" : "var(--agent-scout)" }}
          opacity={on ? 1 : 0.7}
        />
        <text
          x={x1}
          y={y1 - 3 * f.u}
          fontSize={f.font(10)}
          fontFamily="JetBrains Mono, monospace"
          style={{ fill: "var(--text)" }}
        >
          {i.id}
        </text>
      </g>
    );
  });
}

export function RangesLayer({ overlays }: { overlays: Overlays | null }) {
  return overlays?.rings
    .filter((r) => r.radius_px)
    .map((r) => (
      <circle
        key={`${r.id}-${r.kind}`}
        cx={r.center_px[0]}
        cy={r.center_px[1]}
        r={r.radius_px ?? 0}
        fillOpacity={0.05}
        strokeWidth={1.5}
        vectorEffect="non-scaling-stroke"
        strokeDasharray={r.kind === "air" ? "3 5" : undefined}
        style={{
          fill: r.kind === "air" ? "var(--map-air)" : "var(--map-ground)",
          stroke: r.kind === "air" ? "var(--map-air)" : "var(--map-ground)",
        }}
      />
    ));
}

export function SpotsLayer({ overlays }: { overlays: Overlays | null }) {
  if (!overlays) return null;
  return Object.entries(overlays.spell_spots).flatMap(([spell, g]) =>
    g.spots.map((s, n) => (
      <circle
        key={`${spell}-${n}`}
        cx={s.center_px[0]}
        cy={s.center_px[1]}
        r={s.radius_px}
        fillOpacity={0.1}
        strokeWidth={2}
        vectorEffect="non-scaling-stroke"
        strokeDasharray={spell === "Earthquake Spell" ? "8 4" : undefined}
        style={{ fill: "var(--map-spell)", stroke: "var(--map-spell)" }}
      />
    )),
  );
}

export function TrapsLayer({ f, zones }: { f: MapFrame; zones: TrapZone[] }) {
  return zones.map((z) => {
    const [cx, cy] = centroid(f, z.polygon);
    return (
      <g key={z.id}>
        <title>{`${z.label}. Guess: ${z.guess}. ${z.basis}`}</title>
        <path
          d={polyPath(f, z.polygon) + (z.hole ? polyPath(f, z.hole) : "")}
          fillRule="evenodd"
          fillOpacity={0.35}
          style={{ fill: "url(#bp-hatch)", stroke: "var(--map-trap)" }}
          strokeWidth={2}
          strokeDasharray="6 4"
          vectorEffect="non-scaling-stroke"
        />
        <text
          x={cx}
          y={cy}
          textAnchor="middle"
          dominantBaseline="central"
          fontSize={f.font(18)}
          fontWeight={700}
          fontFamily="JetBrains Mono, monospace"
          style={{ fill: "var(--map-trap)" }}
        >
          ?
        </text>
      </g>
    );
  });
}

/** The arrowhead and the trap hatching the layers refer to by id. */
export function MapDefs({ f }: { f: MapFrame }) {
  return (
    <defs>
      <marker
        id="bp-arrow"
        viewBox="0 0 10 10"
        refX="8"
        refY="5"
        markerWidth={6}
        markerHeight={6}
        orient="auto-start-reverse"
      >
        <path d="M0 0 L10 5 L0 10 z" style={{ fill: "var(--map-entry)" }} />
      </marker>
      <pattern
        id="bp-hatch"
        patternUnits="userSpaceOnUse"
        width={8 * f.u}
        height={8 * f.u}
        patternTransform="rotate(45)"
      >
        <line
          x1="0"
          y1="0"
          x2="0"
          y2={8 * f.u}
          strokeWidth={2.5 * f.u}
          style={{ stroke: "var(--map-trap)" }}
        />
      </pattern>
    </defs>
  );
}

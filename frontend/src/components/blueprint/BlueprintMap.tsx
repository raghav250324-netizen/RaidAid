import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent, RefObject } from "react";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { clamp, convexHull } from "@/lib/geometry";
import type { AttackScript, Overlays, ScoutItem } from "@/lib/types";

export interface Layers {
  entry: boolean;
  spells: boolean;
  heroes: boolean;
  traps: boolean;
  ranges: boolean;
  spots: boolean;
  boxes: boolean;
}

export interface Highlight {
  ref: string | null;
  boxIds: string[];
}

interface Props {
  imageUrl: string;
  script: AttackScript;
  items: ScoutItem[];
  overlays: Overlays | null;
  layers: Layers;
  time: number | null; // seconds revealed so far; null = everything
  highlight: Highlight;
  svgRef: RefObject<SVGSVGElement | null>;
  /** List the plan steps in the hidden text version of the map (leave off where the steps are already listed on the page). */
  stepsAsText?: boolean;
}

const MIN_ZOOM = 1;
const MAX_ZOOM = 6;

export function BlueprintMap({
  imageUrl,
  script,
  items,
  overlays,
  layers,
  time,
  highlight,
  svgRef,
  stepsAsText = false,
}: Props) {
  const textId = useId();
  const [w, h] = script.image_size;
  const u = Math.max(w, h) / 1000; // one unit of the 0-1000 scale in image pixels, for sizing markers
  const P = (x: number, y: number): [number, number] => [(x / 1000) * w, (y / 1000) * h];
  const shown = (second: number) => time === null || second <= time;
  const dim = (ref: string) => (highlight.ref === null || highlight.ref === ref ? 1 : 0.3);
  const lit = (ref: string) => highlight.ref === ref;

  const [view, setView] = useState({ k: 1, x: 0, y: 0 });
  const drag = useRef<{ x: number; y: number } | null>(null);

  // client coordinates -> image pixels, accounting for how the SVG is letterboxed inside its box
  const toSvg = (clientX: number, clientY: number) => {
    const r = svgRef.current!.getBoundingClientRect();
    const s = Math.min(r.width / w, r.height / h);
    return {
      px: (clientX - r.left - (r.width - w * s) / 2) / s,
      py: (clientY - r.top - (r.height - h * s) / 2) / s,
      s,
    };
  };

  const zoomAt = (factor: number, px: number, py: number) =>
    setView((v) => {
      const k = clamp(v.k * factor, MIN_ZOOM, MAX_ZOOM);
      if (k === MIN_ZOOM) return { k, x: 0, y: 0 };
      const wx = (px - v.x) / v.k,
        wy = (py - v.y) / v.k;
      return { k, x: clamp(px - wx * k, w - w * k, 0), y: clamp(py - wy * k, h - h * k, 0) };
    });

  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const { px, py } = toSvg(e.clientX, e.clientY);
      zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, px, py);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });

  const onDown = (e: PointerEvent) => {
    drag.current = { x: e.clientX, y: e.clientY };
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  };
  const onMove = (e: PointerEvent) => {
    if (!drag.current) return;
    const { s } = toSvg(e.clientX, e.clientY);
    const dx = (e.clientX - drag.current.x) / s,
      dy = (e.clientY - drag.current.y) / s;
    drag.current = { x: e.clientX, y: e.clientY };
    setView((v) => ({
      ...v,
      x: clamp(v.x + dx, w - w * v.k, 0),
      y: clamp(v.y + dy, h - h * v.k, 0),
    }));
  };
  const onUp = () => {
    drag.current = null;
  };
  // Keyboard: arrow keys pan, + and - zoom (the buttons on the right do the same for zoom).
  const onKey = (e: KeyboardEvent) => {
    const step = 40;
    const move: Record<string, [number, number]> = {
      ArrowLeft: [step, 0],
      ArrowRight: [-step, 0],
      ArrowUp: [0, step],
      ArrowDown: [0, -step],
    };
    if (move[e.key]) {
      e.preventDefault();
      const [dx, dy] = move[e.key];
      setView((v) => ({
        ...v,
        x: clamp(v.x + dx, w - w * v.k, 0),
        y: clamp(v.y + dy, h - h * v.k, 0),
      }));
    } else if (e.key === "+" || e.key === "=") {
      e.preventDefault();
      zoomAt(1.4, w / 2, h / 2);
    } else if (e.key === "-") {
      e.preventDefault();
      zoomAt(1 / 1.4, w / 2, h / 2);
    }
  };

  const byId = useMemo(() => new Map(items.map((i) => [i.id, i])), [items]);
  const centre = (id: string): [number, number] | null => {
    const i = byId.get(id);
    return i ? P((i.box_2d[1] + i.box_2d[3]) / 2, (i.box_2d[0] + i.box_2d[2]) / 2) : null;
  };

  /** A point part-way along a polyline (in image pixels). */
  const along = (path: [number, number][], fraction: number): [number, number] => {
    const pts = path.map(([x, y]) => P(x, y));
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
  };

  const badge = (
    key: string,
    x: number,
    y: number,
    n: number | string,
    colour: string,
    ref: string,
  ) => (
    <g key={key} opacity={dim(ref)}>
      <circle cx={x} cy={y} r={(lit(ref) ? 14 : 11) * u} style={{ fill: colour }} />
      <text
        x={x}
        y={y}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={12 * u}
        fontFamily="JetBrains Mono, monospace"
        fontWeight={600}
        style={{ fill: "var(--action-ink)" }}
      >
        {n}
      </text>
    </g>
  );

  const polyPath = (poly: [number, number][]) =>
    "M" + poly.map(([x, y]) => P(x, y).join(" ")).join("L") + "Z";
  const centroid = (poly: [number, number][]) =>
    P(
      poly.reduce((a, p) => a + p[0], 0) / poly.length,
      poly.reduce((a, p) => a + p[1], 0) / poly.length,
    );

  return (
    <div className="relative h-full w-full overflow-hidden rounded-xl border border-border bg-surface">
      <svg
        ref={svgRef}
        viewBox={`0 0 ${w} ${h}`}
        className="h-full w-full cursor-grab touch-none select-none active:cursor-grabbing"
        tabIndex={0}
        onKeyDown={onKey}
        aria-describedby={textId}
        role="img"
        aria-label="Attack blueprint: the enemy base screenshot with the attack script drawn on it. Scroll or press plus and minus to zoom, drag or use the arrow keys to pan. The same information is listed as text below."
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
      >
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
            width={8 * u}
            height={8 * u}
            patternTransform="rotate(45)"
          >
            <line
              x1="0"
              y1="0"
              x2="0"
              y2={8 * u}
              strokeWidth={2.5 * u}
              style={{ stroke: "var(--map-trap)" }}
            />
          </pattern>
        </defs>
        <g data-zoom-group transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          <image href={imageUrl} x={0} y={0} width={w} height={h} preserveAspectRatio="none" />

          {layers.boxes &&
            items.map((i) => {
              const [x1, y1] = P(i.box_2d[1], i.box_2d[0]);
              const [x2, y2] = P(i.box_2d[3], i.box_2d[2]);
              const on = highlight.boxIds.includes(i.id);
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
                    y={y1 - 3 * u}
                    fontSize={10 * u}
                    fontFamily="JetBrains Mono, monospace"
                    style={{ fill: "var(--text)" }}
                  >
                    {i.id}
                  </text>
                </g>
              );
            })}

          {layers.ranges &&
            overlays?.rings
              .filter((r) => r.radius_px)
              .map((r) => (
                <circle
                  key={`${r.id}-${r.kind}`}
                  cx={r.center_px[0]}
                  cy={r.center_px[1]}
                  r={r.radius_px!}
                  fillOpacity={0.05}
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                  strokeDasharray={r.kind === "air" ? "3 5" : undefined}
                  style={{
                    fill: r.kind === "air" ? "var(--map-air)" : "var(--map-ground)",
                    stroke: r.kind === "air" ? "var(--map-air)" : "var(--map-ground)",
                  }}
                />
              ))}
          {layers.spots &&
            overlays &&
            Object.entries(overlays.spell_spots).flatMap(([spell, g]) =>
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
            )}

          {layers.traps &&
            script.trap_zones.map((z) => {
              const [cx, cy] = centroid(z.polygon);
              return (
                <g key={z.id}>
                  <title>{`${z.label}. Guess: ${z.guess}. ${z.basis}`}</title>
                  <path
                    d={polyPath(z.polygon) + (z.hole ? polyPath(z.hole) : "")}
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
                    fontSize={18 * u}
                    fontWeight={700}
                    fontFamily="JetBrains Mono, monospace"
                    style={{ fill: "var(--map-trap)" }}
                  >
                    ?
                  </text>
                </g>
              );
            })}

          {layers.heroes &&
            script.heroes
              .filter((hero) => shown(hero.deploy_second))
              .map((hero) => {
                const pts = hero.path.map(([x, y]) => P(x, y));
                const [dx, dy] = pts[0];
                const abilityBox = hero.ability.when_box_id
                  ? centre(hero.ability.when_box_id)
                  : null;
                const span = Math.max(script.duration_s - hero.deploy_second, 1);
                const [ax, ay] =
                  abilityBox ??
                  along(hero.path, (hero.ability.at_second - hero.deploy_second) / span);
                return (
                  <g key={hero.id} opacity={dim(hero.id)}>
                    <polyline
                      points={pts.map((p) => p.join(",")).join(" ")}
                      fill="none"
                      strokeWidth={lit(hero.id) ? 4 : 2.5}
                      strokeDasharray="10 6"
                      vectorEffect="non-scaling-stroke"
                      style={{ stroke: "var(--map-hero)" }}
                    />
                    <path
                      d={`M${dx} ${dy - 12 * u} L${dx + 11 * u} ${dy + 8 * u} L${dx - 11 * u} ${dy + 8 * u} Z`}
                      style={{ fill: "var(--map-hero)" }}
                    />
                    {shown(hero.ability.at_second) && (
                      <rect
                        x={ax - 8 * u}
                        y={ay - 8 * u}
                        width={16 * u}
                        height={16 * u}
                        transform={`rotate(45 ${ax} ${ay})`}
                        style={{ fill: "var(--bg)", stroke: "var(--map-hero)" }}
                        strokeWidth={2.5}
                        vectorEffect="non-scaling-stroke"
                      />
                    )}
                    <text
                      x={dx}
                      y={dy + 22 * u}
                      textAnchor="middle"
                      fontSize={10 * u}
                      fontFamily="Inter, sans-serif"
                      style={{ fill: "var(--map-hero)" }}
                    >
                      {hero.hero}
                    </text>
                  </g>
                );
              })}

          {layers.spells &&
            script.spells.map((s, n) => {
              if (!shown(s.trigger.at_second)) return null;
              const centres = s.target_box_ids
                .map(centre)
                .filter((c): c is [number, number] => c !== null);
              const [x, y] = s.target_point
                ? P(s.target_point.x, s.target_point.y)
                : centres.length
                  ? [
                      centres.reduce((a, c) => a + c[0], 0) / centres.length,
                      centres.reduce((a, c) => a + c[1], 0) / centres.length,
                    ]
                  : [0, 0];
              return (
                <g key={s.id}>
                  {s.radius_px ? (
                    <circle
                      cx={x}
                      cy={y}
                      r={s.radius_px}
                      fillOpacity={0.12}
                      strokeWidth={lit(s.id) ? 4 : 2.5}
                      vectorEffect="non-scaling-stroke"
                      opacity={dim(s.id)}
                      style={{ fill: "var(--map-spell)", stroke: "var(--map-spell)" }}
                    />
                  ) : (
                    <circle
                      cx={x}
                      cy={y}
                      r={14 * u}
                      fill="none"
                      strokeWidth={2}
                      strokeDasharray="4 3"
                      vectorEffect="non-scaling-stroke"
                      opacity={dim(s.id)}
                      style={{ stroke: "var(--map-spell)" }}
                    >
                      <title>Radius unknown</title>
                    </circle>
                  )}
                  {badge(`${s.id}-b`, x, y, n + 1, "var(--map-spell)", s.id)}
                </g>
              );
            })}

          {layers.entry && (
            <g>
              {(() => {
                // Funnel zone: the area between the funnel deploy points and the boxes the funnel is meant to pull.
                const pts: [number, number][] = script.waves
                  .filter((wv) => wv.purpose === "funnel" && shown(wv.second))
                  .flatMap((wv) => [
                    ...wv.deploy_points.map((p) => P(p.x, p.y)),
                    ...wv.target_box_ids
                      .map(centre)
                      .filter((c): c is [number, number] => c !== null),
                  ]);
                const hull = convexHull(pts);
                if (hull.length < 3) return null;
                const [fx, fy] = [
                  hull.reduce((a, p) => a + p[0], 0) / hull.length,
                  hull.reduce((a, p) => a + p[1], 0) / hull.length,
                ];
                return (
                  <g opacity={dim("funnel")}>
                    <path
                      d={"M" + hull.map((p) => p.join(" ")).join("L") + "Z"}
                      fillOpacity={0.12}
                      strokeWidth={2}
                      strokeDasharray="2 6"
                      vectorEffect="non-scaling-stroke"
                      style={{ fill: "var(--map-entry)", stroke: "var(--map-entry)" }}
                    />
                    <text
                      x={fx}
                      y={fy}
                      textAnchor="middle"
                      fontSize={11 * u}
                      fontFamily="Inter, sans-serif"
                      style={{ fill: "var(--map-entry)" }}
                    >
                      Funnel
                    </text>
                  </g>
                );
              })()}
              {script.waves
                .filter((wv) => shown(wv.second))
                .map((wv, n) => {
                  const [x, y] = P(wv.deploy_points[0].x, wv.deploy_points[0].y);
                  const first = wv.target_box_ids.map(centre).find((c) => c !== null) ?? null;
                  return (
                    <g key={wv.id}>
                      {first && (
                        <line
                          x1={x}
                          y1={y}
                          x2={first[0]}
                          y2={first[1]}
                          strokeWidth={lit(wv.id) ? 4 : 2.5}
                          markerEnd="url(#bp-arrow)"
                          vectorEffect="non-scaling-stroke"
                          opacity={dim(wv.id)}
                          style={{ stroke: "var(--map-entry)" }}
                        />
                      )}
                      {wv.deploy_points.slice(1).map((p, i) => {
                        const [px, py] = P(p.x, p.y);
                        return (
                          <circle
                            key={i}
                            cx={px}
                            cy={py}
                            r={5 * u}
                            opacity={dim(wv.id)}
                            style={{ fill: "var(--map-entry)" }}
                          />
                        );
                      })}
                      {badge(`${wv.id}-b`, x, y, n + 1, "var(--map-entry)", wv.id)}
                    </g>
                  );
                })}
              {script.siege &&
                shown(script.siege.second) &&
                (() => {
                  const [x, y] = P(script.siege.point.x, script.siege.point.y);
                  return (
                    <rect
                      key="siege"
                      x={x - 9 * u}
                      y={y - 9 * u}
                      width={18 * u}
                      height={18 * u}
                      opacity={dim("siege")}
                      style={{ fill: "var(--map-entry)" }}
                    >
                      <title>Siege machine</title>
                    </rect>
                  );
                })()}
              {script.clan_castle &&
                shown(script.clan_castle.second) &&
                (() => {
                  const [x, y] = P(script.clan_castle.point.x, script.clan_castle.point.y);
                  return (
                    <circle
                      key="castle"
                      cx={x}
                      cy={y}
                      r={9 * u}
                      fill="none"
                      strokeWidth={3}
                      opacity={dim("castle")}
                      style={{ stroke: "var(--map-entry)" }}
                    >
                      <title>Clan Castle troops</title>
                    </circle>
                  );
                })()}
            </g>
          )}
        </g>
      </svg>
      <div className="sr-only" role="group" aria-label="The map as text" id={textId}>
        <p>{items.length} defenses on the map. Levels are only shown when the player typed them.</p>
        <ul aria-label="Defenses">
          {items.map((i) => (
            <li key={i.id}>
              {i.label}, level {i.level ?? "Unknown"}
              {i.side ? `, on the ${i.side} o clock side` : ""}
            </li>
          ))}
        </ul>
        {stepsAsText && (
          <ol aria-label="Plan steps">
            {script.timeline.map((s, n) => (
              <li key={n}>
                At {Math.floor(s.second / 60)}:{String(Math.floor(s.second % 60)).padStart(2, "0")}:{" "}
                {s.text}
              </li>
            ))}
          </ol>
        )}
      </div>
      <div className="absolute right-2 top-2 flex flex-col gap-1">
        <Button
          size="icon-sm"
          variant="secondary"
          aria-label="Zoom in"
          onClick={() => zoomAt(1.4, w / 2, h / 2)}
        >
          <ZoomIn />
        </Button>
        <Button
          size="icon-sm"
          variant="secondary"
          aria-label="Zoom out"
          onClick={() => zoomAt(1 / 1.4, w / 2, h / 2)}
        >
          <ZoomOut />
        </Button>
        <Button
          size="icon-sm"
          variant="secondary"
          aria-label="Reset view"
          onClick={() => setView({ k: 1, x: 0, y: 0 })}
        >
          <Maximize2 />
        </Button>
      </div>
    </div>
  );
}

// Map layers drawn from the attack script: hero paths, spells, and the entry (funnel, waves, siege machine, Clan Castle).
import { convexHull } from "@/lib/geometry";
import type { AttackScript, ScriptHero, ScriptSpell } from "@/lib/types";
import { along, mean } from "./mapFrame";
import type { MapFrame, Pt } from "./mapFrame";

const isPt = (c: Pt | null): c is Pt => c !== null;

/** A numbered circle: the order of a wave or a spell. */
function StepBadge(props: { f: MapFrame; at: Pt; n: number; colour: string; stepRef: string }) {
  const { f, at, n, colour, stepRef } = props;
  const [x, y] = at;
  return (
    <g opacity={f.dim(stepRef)}>
      <circle
        cx={x}
        cy={y}
        r={Math.max((f.lit(stepRef) ? 14 : 11) * f.u, f.font(12))}
        style={{ fill: colour }}
      />
      <text
        x={x}
        y={y}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={f.font(12)}
        fontFamily="JetBrains Mono, monospace"
        fontWeight={600}
        style={{ fill: "var(--action-ink)" }}
      >
        {n}
      </text>
    </g>
  );
}

function HeroPath({ f, hero, duration }: { f: MapFrame; hero: ScriptHero; duration: number }) {
  const pts = hero.path.map(([x, y]) => f.P(x, y));
  const [dx, dy] = pts[0];
  const abilityBox = hero.ability.when_box_id ? f.centre(hero.ability.when_box_id) : null;
  const span = Math.max(duration - hero.deploy_second, 1);
  const [ax, ay] =
    abilityBox ?? along(f, hero.path, (hero.ability.at_second - hero.deploy_second) / span);
  const u = f.u;
  return (
    <g opacity={f.dim(hero.id)}>
      <polyline
        points={pts.map((p) => p.join(",")).join(" ")}
        fill="none"
        strokeWidth={f.lit(hero.id) ? 4 : 2.5}
        strokeDasharray="10 6"
        vectorEffect="non-scaling-stroke"
        style={{ stroke: "var(--map-hero)" }}
      />
      <path
        d={`M${dx} ${dy - 12 * u} L${dx + 11 * u} ${dy + 8 * u} L${dx - 11 * u} ${dy + 8 * u} Z`}
        style={{ fill: "var(--map-hero)" }}
      />
      {f.shown(hero.ability.at_second) && (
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
        fontSize={f.font(10)}
        fontFamily="Inter, sans-serif"
        style={{ fill: "var(--map-hero)" }}
      >
        {hero.hero}
      </text>
    </g>
  );
}

export function HeroesLayer({ f, script }: { f: MapFrame; script: AttackScript }) {
  return script.heroes
    .filter((hero) => f.shown(hero.deploy_second))
    .map((hero) => <HeroPath key={hero.id} f={f} hero={hero} duration={script.duration_s} />);
}

function spellCentre(f: MapFrame, s: ScriptSpell): Pt {
  if (s.target_point) return f.P(s.target_point.x, s.target_point.y);
  const centres = s.target_box_ids.map(f.centre).filter(isPt);
  return centres.length ? mean(centres) : [0, 0];
}

export function SpellsLayer({ f, script }: { f: MapFrame; script: AttackScript }) {
  return script.spells.map((s, n) => {
    if (!f.shown(s.trigger.at_second)) return null;
    const [x, y] = spellCentre(f, s);
    return (
      <g key={s.id}>
        {s.radius_px ? (
          <circle
            cx={x}
            cy={y}
            r={s.radius_px}
            fillOpacity={0.12}
            strokeWidth={f.lit(s.id) ? 4 : 2.5}
            vectorEffect="non-scaling-stroke"
            opacity={f.dim(s.id)}
            style={{ fill: "var(--map-spell)", stroke: "var(--map-spell)" }}
          />
        ) : (
          <circle
            cx={x}
            cy={y}
            r={14 * f.u}
            fill="none"
            strokeWidth={2}
            strokeDasharray="4 3"
            vectorEffect="non-scaling-stroke"
            opacity={f.dim(s.id)}
            style={{ stroke: "var(--map-spell)" }}
          >
            <title>Radius unknown</title>
          </circle>
        )}
        <StepBadge f={f} at={[x, y]} n={n + 1} colour="var(--map-spell)" stepRef={s.id} />
      </g>
    );
  });
}

/** The area between the funnel deploy points and the boxes the funnel is meant to pull. */
function FunnelZone({ f, script }: { f: MapFrame; script: AttackScript }) {
  const pts: Pt[] = script.waves
    .filter((wv) => wv.purpose === "funnel" && f.shown(wv.second))
    .flatMap((wv) => [
      ...wv.deploy_points.map((p) => f.P(p.x, p.y)),
      ...wv.target_box_ids.map(f.centre).filter(isPt),
    ]);
  const hull = convexHull(pts);
  if (hull.length < 3) return null;
  const [fx, fy] = mean(hull);
  return (
    <g opacity={f.dim("funnel")}>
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
        fontSize={f.font(11)}
        fontFamily="Inter, sans-serif"
        style={{ fill: "var(--map-entry)" }}
      >
        Funnel
      </text>
    </g>
  );
}

function Waves({ f, script }: { f: MapFrame; script: AttackScript }) {
  return script.waves
    .filter((wv) => f.shown(wv.second))
    .map((wv, n) => {
      const [x, y] = f.P(wv.deploy_points[0].x, wv.deploy_points[0].y);
      const first = wv.target_box_ids.map(f.centre).find(isPt) ?? null;
      return (
        <g key={wv.id}>
          {first && (
            <line
              x1={x}
              y1={y}
              x2={first[0]}
              y2={first[1]}
              strokeWidth={f.lit(wv.id) ? 4 : 2.5}
              markerEnd="url(#bp-arrow)"
              vectorEffect="non-scaling-stroke"
              opacity={f.dim(wv.id)}
              style={{ stroke: "var(--map-entry)" }}
            />
          )}
          {wv.deploy_points.slice(1).map((p, i) => {
            const [px, py] = f.P(p.x, p.y);
            return (
              <circle
                key={i}
                cx={px}
                cy={py}
                r={5 * f.u}
                opacity={f.dim(wv.id)}
                style={{ fill: "var(--map-entry)" }}
              />
            );
          })}
          <StepBadge f={f} at={[x, y]} n={n + 1} colour="var(--map-entry)" stepRef={wv.id} />
        </g>
      );
    });
}

function Releases({ f, script }: { f: MapFrame; script: AttackScript }) {
  const { siege, clan_castle: castle } = script;
  const u = f.u;
  return (
    <>
      {siege &&
        f.shown(siege.second) &&
        (() => {
          const [x, y] = f.P(siege.point.x, siege.point.y);
          return (
            <rect
              key="siege"
              x={x - 9 * u}
              y={y - 9 * u}
              width={18 * u}
              height={18 * u}
              opacity={f.dim("siege")}
              style={{ fill: "var(--map-entry)" }}
            >
              <title>Siege machine</title>
            </rect>
          );
        })()}
      {castle &&
        f.shown(castle.second) &&
        (() => {
          const [x, y] = f.P(castle.point.x, castle.point.y);
          return (
            <circle
              key="castle"
              cx={x}
              cy={y}
              r={9 * u}
              fill="none"
              strokeWidth={3}
              opacity={f.dim("castle")}
              style={{ stroke: "var(--map-entry)" }}
            >
              <title>Clan Castle troops</title>
            </circle>
          );
        })()}
    </>
  );
}

export function EntryLayer({ f, script }: { f: MapFrame; script: AttackScript }) {
  return (
    <g>
      <FunnelZone f={f} script={script} />
      <Waves f={f} script={script} />
      <Releases f={f} script={script} />
    </g>
  );
}

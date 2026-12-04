import { useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { clamp, isLow } from "@/lib/geometry";
import type { Overlays, ScoutItem } from "@/lib/types";

type Box = ScoutItem["box_2d"];

type Drag =
  | { kind: "move"; id: string; startX: number; startY: number; orig: Box }
  | { kind: "draw"; id: string; startX: number; startY: number };

interface Props {
  imageUrl: string | null;
  items: ScoutItem[];
  selectedId: string | null;
  highlightIds: string[];
  drawMode: boolean;
  defaultLabel: string;
  overlays: Overlays | null;
  showRings: boolean;
  showSpots: boolean;
  onChange: (items: ScoutItem[]) => void;
  onSelect: (id: string | null) => void;
}

const GROUND = "var(--danger)";
const AIR = "var(--action)";
const SPELL_COLOR: Record<string, string> = {
  "Lightning Spell": "var(--warning)",
  "Earthquake Spell": "var(--success)",
};
const SUCCESS = "var(--success)";

const MIN_SIZE = 12; // smallest box a drag can draw, on the 0-1000 scale
const SCOUT = "var(--agent-scout)";
const ACCENT = "var(--action)";
const WARNING = "var(--warning)";
const TEXT = "var(--text)";

/** The screenshot with SVG boxes on top. Box coordinates are 0-1000 and map straight onto the image. */
export function ScoutCanvas({
  imageUrl,
  items,
  selectedId,
  highlightIds,
  drawMode,
  defaultLabel,
  overlays,
  showRings,
  showSpots,
  onChange,
  onSelect,
}: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);

  const toUnits = (e: PointerEvent) => {
    const r = svgRef.current!.getBoundingClientRect();
    return {
      x: clamp(((e.clientX - r.left) / r.width) * 1000, 0, 1000),
      y: clamp(((e.clientY - r.top) / r.height) * 1000, 0, 1000),
    };
  };

  const update = (id: string, box: Box) =>
    onChange(items.map((i) => (i.id === id ? { ...i, box_2d: box } : i)));

  const startMove = (e: PointerEvent, item: ScoutItem) => {
    if (drawMode) return;
    e.stopPropagation();
    onSelect(item.id);
    const p = toUnits(e);
    svgRef.current!.setPointerCapture(e.pointerId);
    setDrag({ kind: "move", id: item.id, startX: p.x, startY: p.y, orig: item.box_2d });
  };

  const startDraw = (e: PointerEvent) => {
    if (!drawMode) {
      onSelect(null);
      return;
    }
    const p = toUnits(e);
    let n = items.length + 1;
    while (items.some((i) => i.id === `u${n}`)) n += 1;
    const id = `u${n}`;
    svgRef.current!.setPointerCapture(e.pointerId);
    onChange([...items, { id, label: defaultLabel, box_2d: [p.y, p.x, p.y, p.x], confidence: 1 }]);
    onSelect(id);
    setDrag({ kind: "draw", id, startX: p.x, startY: p.y });
  };

  const onMove = (e: PointerEvent) => {
    if (!drag) return;
    const p = toUnits(e);
    if (drag.kind === "draw") {
      update(drag.id, [
        Math.min(drag.startY, p.y),
        Math.min(drag.startX, p.x),
        Math.max(drag.startY, p.y),
        Math.max(drag.startX, p.x),
      ]);
    } else {
      const [y1, x1, y2, x2] = drag.orig;
      const dy = clamp(p.y - drag.startY, -y1, 1000 - y2); // keep the whole box inside the image
      const dx = clamp(p.x - drag.startX, -x1, 1000 - x2);
      update(drag.id, [y1 + dy, x1 + dx, y2 + dy, x2 + dx]);
    }
  };

  const onUp = () => {
    if (drag?.kind === "draw") {
      const box = items.find((i) => i.id === drag.id)?.box_2d;
      if (box && (box[2] - box[0] < MIN_SIZE || box[3] - box[1] < MIN_SIZE)) {
        onChange(items.filter((i) => i.id !== drag.id)); // a click, not a box
        onSelect(null);
      }
    }
    setDrag(null);
  };

  const onKey = (e: KeyboardEvent, item: ScoutItem) => {
    const step = e.shiftKey ? 20 : 5;
    const [y1, x1, y2, x2] = item.box_2d;
    const move = (dx: number, dy: number) => {
      e.preventDefault();
      const cdx = clamp(dx, -x1, 1000 - x2);
      const cdy = clamp(dy, -y1, 1000 - y2);
      update(item.id, [y1 + cdy, x1 + cdx, y2 + cdy, x2 + cdx]);
    };
    if (e.key === "ArrowLeft") move(-step, 0);
    else if (e.key === "ArrowRight") move(step, 0);
    else if (e.key === "ArrowUp") move(0, -step);
    else if (e.key === "ArrowDown") move(0, step);
    else if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      onChange(items.filter((i) => i.id !== item.id));
      onSelect(null);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect(item.id);
    }
  };

  return (
    <div className="relative w-full select-none overflow-hidden rounded-xl border border-border bg-card">
      {imageUrl ? (
        <img
          src={imageUrl}
          alt="War-scout screenshot"
          className="block max-h-[70vh] w-full object-contain"
          draggable={false}
        />
      ) : (
        <div className="aspect-[4/3] w-full" />
      )}
      {/* Overlay layers use image pixels (not the 0-1000 scale) so a range circle stays a circle. */}
      {overlays && (showRings || showSpots) && (
        <svg
          viewBox={`0 0 ${overlays.image_size[0]} ${overlays.image_size[1]}`}
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 h-full w-full"
          aria-hidden
        >
          {showRings &&
            overlays.rings
              .filter((r) => r.radius_px)
              .map((r) => (
                <circle
                  key={`${r.id}-${r.kind}`}
                  cx={r.center_px[0]}
                  cy={r.center_px[1]}
                  r={r.radius_px!}
                  fill={r.kind === "air" ? AIR : GROUND}
                  fillOpacity={0.05}
                  stroke={r.kind === "air" ? AIR : GROUND}
                  strokeWidth={1.5}
                  strokeDasharray={r.kind === "air" ? "3 5" : undefined}
                  vectorEffect="non-scaling-stroke"
                />
              ))}
          {showSpots &&
            Object.entries(overlays.spell_spots).flatMap(([spell, group]) =>
              group.spots.map((s, n) => (
                <circle
                  key={`${spell}-${n}`}
                  cx={s.center_px[0]}
                  cy={s.center_px[1]}
                  r={s.radius_px}
                  fill={SPELL_COLOR[spell] ?? SUCCESS}
                  fillOpacity={0.12}
                  stroke={SPELL_COLOR[spell] ?? SUCCESS}
                  strokeWidth={2.5}
                  strokeDasharray={spell === "Earthquake Spell" ? "8 4" : undefined}
                  vectorEffect="non-scaling-stroke"
                />
              )),
            )}
        </svg>
      )}
      <svg
        ref={svgRef}
        viewBox="0 0 1000 1000"
        preserveAspectRatio="none"
        className={`absolute inset-0 h-full w-full touch-none ${drawMode ? "cursor-crosshair" : ""}`}
        role="group"
        aria-label="Detected defenses. Use Tab to focus a box, arrow keys to move it, Delete to remove it."
        onPointerDown={startDraw}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
      >
        {items.map((item) => {
          const [y1, x1, y2, x2] = item.box_2d;
          const selected = item.id === selectedId;
          const highlighted = highlightIds.includes(item.id);
          const low = isLow(item);
          const color = selected
            ? TEXT
            : low
              ? WARNING
              : highlighted
                ? SUCCESS
                : item.label === "Town Hall"
                  ? ACCENT
                  : SCOUT;
          return (
            <rect
              key={item.id}
              x={x1}
              y={y1}
              width={x2 - x1}
              height={y2 - y1}
              fill={color}
              fillOpacity={selected ? 0.28 : 0.14}
              stroke={color}
              strokeWidth={selected || highlighted ? 3 : 2}
              strokeDasharray={low ? "6 4" : undefined}
              vectorEffect="non-scaling-stroke"
              tabIndex={0}
              role="button"
              aria-label={`${item.label}, ${Math.round(item.confidence * 100)} percent confidence${low ? ", low confidence, please check" : ""}${selected ? ", selected" : ""}`}
              className={`outline-none focus-visible:stroke-foreground ${drawMode ? "pointer-events-none" : "cursor-move"}`}
              onPointerDown={(e) => startMove(e, item)}
              onKeyDown={(e) => onKey(e, item)}
              onFocus={() => onSelect(item.id)}
            />
          );
        })}
      </svg>
      {/* Labels are HTML (not SVG text) so they do not stretch with the image. */}
      {items.map((item) => (
        <span
          key={item.id}
          className={`pointer-events-none absolute -translate-y-full rounded-sm bg-background/85 px-1 font-mono text-[10px] leading-4 ${isLow(item) ? "text-warning" : "text-foreground"}`}
          style={{ left: `${item.box_2d[1] / 10}%`, top: `${item.box_2d[0] / 10}%` }}
        >
          {isLow(item) ? "! " : ""}
          {item.label}
          {item.level ? ` L${item.level}` : ""}
        </span>
      ))}
      {showSpots &&
        overlays &&
        Object.entries(overlays.spell_spots).flatMap(([spell, group]) =>
          group.spots.map((s, n) => (
            <span
              key={`${spell}-${n}`}
              className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-sm bg-background/90 px-1 font-mono text-[10px] leading-4"
              style={{
                left: `${(s.center_px[0] / overlays.image_size[0]) * 100}%`,
                top: `${(s.center_px[1] / overlays.image_size[1]) * 100}%`,
                color: SPELL_COLOR[spell],
              }}
            >
              {spell === "Lightning Spell" ? "L" : "E"}
              {n + 1}: {s.covered_ids.join(", ")}
            </span>
          )),
        )}
    </div>
  );
}

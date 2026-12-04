import { useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import { clamp } from "@/lib/geometry";
import type { ScoutItem } from "@/lib/types";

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
  onChange: (items: ScoutItem[]) => void;
  onSelect: (id: string | null) => void;
}

const MIN_SIZE = 12; // smallest box a drag can draw, on the 0-1000 scale
const SCOUT = "#3CC6C9";
const ACCENT = "#6C7BFF";
const WARNING = "#F5B544";
const TEXT = "#E8EAF0";

/** The screenshot with SVG boxes on top. Box coordinates are 0-1000 and map straight onto the image. */
export function ScoutCanvas({ imageUrl, items, selectedId, highlightIds, drawMode, defaultLabel, onChange, onSelect }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [drag, setDrag] = useState<Drag | null>(null);

  const toUnits = (e: PointerEvent) => {
    const r = svgRef.current!.getBoundingClientRect();
    return { x: clamp(((e.clientX - r.left) / r.width) * 1000, 0, 1000), y: clamp(((e.clientY - r.top) / r.height) * 1000, 0, 1000) };
  };

  const update = (id: string, box: Box) => onChange(items.map((i) => (i.id === id ? { ...i, box_2d: box } : i)));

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
      update(drag.id, [Math.min(drag.startY, p.y), Math.min(drag.startX, p.x), Math.max(drag.startY, p.y), Math.max(drag.startX, p.x)]);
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
        <img src={imageUrl} alt="War-scout screenshot" className="block max-h-[70vh] w-full object-contain" draggable={false} />
      ) : (
        <div className="aspect-[4/3] w-full" />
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
          const color = selected ? TEXT : highlighted ? WARNING : item.label === "Town Hall" ? ACCENT : SCOUT;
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
              strokeDasharray={item.confidence < 0.5 ? "6 4" : undefined}
              vectorEffect="non-scaling-stroke"
              tabIndex={0}
              role="button"
              aria-label={`${item.label}, ${Math.round(item.confidence * 100)} percent confidence${selected ? ", selected" : ""}`}
              className={`outline-none focus-visible:stroke-[#E8EAF0] ${drawMode ? "pointer-events-none" : "cursor-move"}`}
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
          className="pointer-events-none absolute -translate-y-full rounded-sm bg-background/85 px-1 font-mono text-[10px] leading-4 text-foreground"
          style={{ left: `${item.box_2d[1] / 10}%`, top: `${item.box_2d[0] / 10}%` }}
        >
          {item.label}
        </span>
      ))}
    </div>
  );
}

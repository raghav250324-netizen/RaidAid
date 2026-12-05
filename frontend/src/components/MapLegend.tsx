/** A map legend: one small swatch per colour and line style, drawn the way the map draws it, with its meaning. */
export interface LegendEntry {
  label: string;
  colour: string; // a CSS colour, usually a token such as var(--map-spell)
  shape: "line" | "area" | "circle" | "box";
  dash?: string; // an SVG stroke-dasharray: dashed and dotted styles
}

function Swatch({ entry }: { entry: LegendEntry }) {
  const stroke = { stroke: entry.colour, strokeWidth: 2, strokeDasharray: entry.dash };
  return (
    <svg viewBox="0 0 28 14" className="h-3.5 w-7 shrink-0" aria-hidden>
      {entry.shape === "line" && <line x1="2" y1="7" x2="26" y2="7" {...stroke} />}
      {entry.shape === "area" && (
        <rect
          x="2"
          y="2"
          width="24"
          height="10"
          rx="2"
          fill={entry.colour}
          fillOpacity={0.25}
          {...stroke}
        />
      )}
      {entry.shape === "circle" && (
        <circle cx="14" cy="7" r="5" fill={entry.colour} fillOpacity={0.15} {...stroke} />
      )}
      {entry.shape === "box" && <rect x="7" y="2" width="14" height="10" fill="none" {...stroke} />}
    </svg>
  );
}

export function MapLegend({ label, entries }: { label: string; entries: LegendEntry[] }) {
  if (entries.length === 0) return null;
  return (
    <ul aria-label={label} className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {entries.map((e) => (
        <li key={e.label} className="flex items-center gap-1.5">
          <Swatch entry={e} />
          {e.label}
        </li>
      ))}
    </ul>
  );
}

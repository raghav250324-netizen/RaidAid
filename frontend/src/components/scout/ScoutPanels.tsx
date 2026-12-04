import { AlertTriangle, Crosshair, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Toggle } from "@/components/ui/toggle";
import { isLow, LOW_CONFIDENCE, previewCounts } from "@/lib/geometry";
import type { Overlays, ScoutFlag, ScoutItem, ScoutMap, Side, WeakPoint } from "@/lib/types";

const pct = (c: number) => `${Math.round(c * 100)}%`;

export function DetectionList({
  items: all,
  selectedId,
  onSelect,
}: {
  items: ScoutItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  // Low-confidence detections first (least sure at the top), then the rest in their original order.
  const items = [...all].sort(
    (a, b) =>
      Number(isLow(b)) - Number(isLow(a)) ||
      (isLow(a) && isLow(b) ? a.confidence - b.confidence : 0),
  );
  const lowCount = all.filter(isLow).length;
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">Detections ({items.length})</CardTitle>
        {lowCount > 0 && (
          <p className="flex items-center gap-1 text-xs text-warning">
            <AlertTriangle className="size-3.5" aria-hidden /> {lowCount} below{" "}
            {pct(LOW_CONFIDENCE)} confidence: please check these first.
          </p>
        )}
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Nothing detected. Switch on Draw and drag on the screenshot to add defenses.
          </p>
        ) : (
          <ScrollArea className="h-56 pr-3">
            <ul className="space-y-1">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onSelect(item.id)}
                    aria-pressed={item.id === selectedId}
                    className={`flex w-full items-center justify-between rounded-lg px-2 py-1 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                      item.id === selectedId ? "bg-primary/20" : "hover:bg-muted/30"
                    } ${isLow(item) ? "border-l-2 border-warning" : ""}`}
                  >
                    <span className="flex items-center gap-1 truncate">
                      {isLow(item) && (
                        <AlertTriangle
                          className="size-3.5 shrink-0 text-warning"
                          aria-label="Low confidence"
                        />
                      )}
                      {item.label}
                      {item.level ? (
                        <span className="font-mono text-xs text-muted-foreground">
                          L{item.level}
                        </span>
                      ) : null}
                    </span>
                    <span className="flex items-center gap-2">
                      {item.side && (
                        <Badge variant="outline" className="font-mono">
                          {item.side}
                        </Badge>
                      )}
                      <span
                        className={`font-mono text-xs ${isLow(item) ? "text-warning" : "text-muted-foreground"}`}
                      >
                        {pct(item.confidence)}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </ScrollArea>
        )}
      </CardContent>
    </Card>
  );
}

export function SelectedEditor({
  item,
  labels,
  onRelabel,
  onLevel,
  onDelete,
}: {
  item: ScoutItem | null;
  labels: string[];
  onRelabel: (label: string) => void;
  onLevel: (level: number | null) => void;
  onDelete: () => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">Selected box</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {!item ? (
          <p className="text-sm text-muted-foreground">
            Click a box to change its type or level, or delete it. Drag to move it. Arrow keys also
            move the focused box.
          </p>
        ) : (
          <>
            <Select value={item.label} onValueChange={(v) => v && onRelabel(v)}>
              <SelectTrigger aria-label="Label" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(labels.includes(item.label) ? labels : [item.label, ...labels]).map((l) => (
                  <SelectItem key={l} value={l}>
                    {l}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="space-y-1">
              <label htmlFor="item-level" className="text-xs text-muted-foreground">
                Level (optional: a screenshot cannot show it)
              </label>
              <Input
                id="item-level"
                inputMode="numeric"
                placeholder="Unknown"
                value={item.level ?? ""}
                onChange={(e) => {
                  const text = e.target.value.trim();
                  if (text === "") return onLevel(null);
                  if (/^\d{1,3}$/.test(text) && Number(text) >= 1) onLevel(Number(text));
                }}
              />
            </div>
            <p className="font-mono text-xs text-muted-foreground">
              {item.id} Â· box {item.box_2d.map(Math.round).join(", ")} Â· {pct(item.confidence)}
            </p>
            <Button variant="destructive" size="sm" onClick={onDelete}>
              <Trash2 /> Delete box
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  );
}

function flagText(f: ScoutFlag): string {
  if (f.type === "count_above_limit")
    return `${f.label}: ${f.count} found, but the Town Hall limit is ${f.limit}.`;
  return f.message ?? f.type;
}

export function SideCounts({
  map,
  items,
  dirty,
}: {
  map: ScoutMap;
  items: ScoutItem[];
  dirty: boolean;
}) {
  // After edits the server counts are out of date, so show a preview computed from the edited boxes.
  const preview = dirty ? previewCounts(items) : null;
  const total = (s: Side) => (preview ? preview[s] : map.side_counts[s]?.total);
  const cell = (s: Side, className: string) => (
    <div className={`${className} rounded-lg border border-border bg-muted/20 p-2 text-center`}>
      <div className="font-mono text-[11px] text-muted-foreground">{s} o'clock</div>
      <div className="font-mono text-2xl">{total(s) ?? "?"}</div>
    </div>
  );
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between text-sm">
          Key defenses per side
          {dirty && <Badge variant="outline">Updating…</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-3 gap-2">
          <div />
          {cell("12", "")}
          <div />
          {cell("9", "")}
          <div className="flex items-center justify-center text-xs text-muted-foreground">
            Town Hall
          </div>
          {cell("3", "")}
          <div />
          {cell("6", "")}
          <div />
        </div>
        {dirty && !preview && (
          <p className="text-xs text-warning">No Town Hall box, so sides cannot be counted.</p>
        )}
        {map.flags.length > 0 && (
          <ul className="space-y-1" aria-label="Warnings">
            {map.flags.map((f, i) => (
              <li key={i} className="flex gap-2 text-xs text-warning">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {flagText(f)}
              </li>
            ))}
          </ul>
        )}
        {dirty && map.flags.length > 0 && (
          <p className="text-xs text-muted-foreground">Warnings above refresh in a moment.</p>
        )}
      </CardContent>
    </Card>
  );
}

export function OverlayPanel({
  overlays,
  showRings,
  showSpots,
  onRings,
  onSpots,
  loading,
}: {
  overlays: Overlays | null;
  showRings: boolean;
  showSpots: boolean;
  onRings: (v: boolean) => void;
  onSpots: (v: boolean) => void;
  loading: boolean;
}) {
  const unknown = overlays
    ? [...new Set(overlays.rings.filter((r) => r.status === "range unknown").map((r) => r.label))]
    : [];
  const drawn = overlays ? overlays.rings.filter((r) => r.radius_px).length : 0;
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center justify-between text-sm">
          Layers
          <Badge variant="outline">Approximate</Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex flex-wrap gap-2">
          <Toggle
            pressed={showRings}
            onPressedChange={onRings}
            variant="outline"
            aria-label="Range rings"
          >
            Range rings
          </Toggle>
          <Toggle
            pressed={showSpots}
            onPressedChange={onSpots}
            variant="outline"
            aria-label="Spell spots"
          >
            Spell spots
          </Toggle>
        </div>
        {(showRings || showSpots) && loading && (
          <p className="text-xs text-muted-foreground">Updating layers…</p>
        )}
        {showRings && overlays && (
          <div className="space-y-1 text-xs">
            <p className="text-muted-foreground">
              <span className="text-danger">Solid red</span> = ground range,{" "}
              <span className="text-primary">dotted blue</span> = air range. {drawn} ring
              {drawn === 1 ? "" : "s"} drawn.
            </p>
            {unknown.length > 0 && (
              <p className="flex gap-1 text-warning">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden /> Range unknown, no
                ring: {unknown.join(", ")}.
              </p>
            )}
          </div>
        )}
        {showSpots && overlays && (
          <div className="space-y-2 text-xs">
            {Object.entries(overlays.spell_spots).map(([spell, group]) => (
              <div key={spell}>
                <p className="font-medium">
                  {spell}
                  {group.radius_tiles
                    ? ` (radius ${group.radius_tiles} tiles, lowest level)`
                    : " (radius unknown)"}
                </p>
                {group.spots.length === 0 ? (
                  <p className="text-muted-foreground">No spots to show.</p>
                ) : (
                  <ol className="list-decimal pl-5 text-muted-foreground">
                    {group.spots.map((s, i) => (
                      <li key={i}>
                        covers {s.count}:{" "}
                        <span className="font-mono">{s.covered_ids.join(", ")}</span>
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            ))}
          </div>
        )}
        {overlays && (showRings || showSpots) && overlays.notes.length > 0 && (
          <ul className="space-y-1 text-xs text-muted-foreground">
            {overlays.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

export function WeakPoints({
  weakPoints,
  onHover,
}: {
  weakPoints: WeakPoint[];
  onHover: (ids: string[]) => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle
          className="flex items-center gap-2 text-sm"
          style={{ color: "var(--agent-scout)" }}
        >
          <Crosshair className="size-4" aria-hidden /> Base Scout: weak points and entry zones
        </CardTitle>
      </CardHeader>
      <CardContent>
        {weakPoints.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            The Scout named no weak points. Without entry zones the Battle Strategist cannot pick an
            entry side.
          </p>
        ) : (
          <ul className="space-y-2">
            {weakPoints.map((w, i) => (
              <li
                key={i}
                // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- focusable on purpose so keyboard users can reach this tooltip or detail
                tabIndex={0}
                className="rounded-lg border border-border bg-muted/20 p-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                onMouseEnter={() => onHover(w.box_ids)}
                onMouseLeave={() => onHover([])}
                onFocus={() => onHover(w.box_ids)}
                onBlur={() => onHover([])}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{w.title}</span>
                  <Badge className="font-mono">{w.entry_zone} o'clock</Badge>
                </div>
                <p className="mt-1 text-muted-foreground">{w.reason}</p>
                <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                  cites {w.box_ids.join(", ")} Â· counts{" "}
                  {w.cited_counts.map((c) => `${c.side}:${c.total}`).join(" ")}
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-muted-foreground">
          The screenshot does not show traps, Clan Castle troops or defense levels, so the Scout
          never claims them.
        </p>
      </CardContent>
    </Card>
  );
}

/** The defenses the player most needs to see, found from the detected boxes. Listed with their box ids. */
export function ThreatsCard({
  overlays,
  onPick,
}: {
  overlays: Overlays | null;
  onPick?: (id: string) => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">Key threats</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 text-sm">
        {!overlays ? (
          <p className="text-muted-foreground">Threats are listed once the boxes are saved.</p>
        ) : (
          <ul className="space-y-1">
            {Object.entries(overlays.threats).map(([label, ids]) => (
              <li key={label} className="flex items-center justify-between gap-2">
                <span className={ids.length ? "" : "text-muted-foreground"}>{label}</span>
                <span className="flex flex-wrap justify-end gap-1">
                  {ids.length === 0 ? (
                    <span className="font-mono text-xs text-muted-foreground">none found</span>
                  ) : (
                    ids.map((id) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => onPick?.(id)}
                        className="rounded-full border border-border px-2 font-mono text-[11px] outline-none hover:bg-raised focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {id}
                      </button>
                    ))
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
        {overlays?.rings.some((r) => r.label === "Clan Castle") && (
          <p className="text-xs text-muted-foreground">
            Clan Castle range:{" "}
            {overlays.rings.find((r) => r.label === "Clan Castle" && r.radius_px)
              ? "drawn on the Range rings layer (approximate)."
              : "range unknown (not in the game data), so no ring is drawn."}{" "}
            The screenshot does not show its troops.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

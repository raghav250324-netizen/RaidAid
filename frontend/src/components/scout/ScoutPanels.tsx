import { AlertTriangle, Crosshair, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { previewCounts } from "@/lib/geometry";
import type { ScoutFlag, ScoutItem, ScoutMap, Side, WeakPoint } from "@/lib/types";

const pct = (c: number) => `${Math.round(c * 100)}%`;

export function DetectionList({ items, selectedId, onSelect }: { items: ScoutItem[]; selectedId: string | null; onSelect: (id: string) => void }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">Detections ({items.length})</CardTitle>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing detected. Switch on Draw and drag on the screenshot to add defenses.</p>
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
                    }`}
                  >
                    <span className="truncate">{item.label}</span>
                    <span className="flex items-center gap-2">
                      {item.side && <Badge variant="outline" className="font-mono">{item.side}</Badge>}
                      <span className={`font-mono text-xs ${item.confidence < 0.5 ? "text-[#F5B544]" : "text-muted-foreground"}`}>{pct(item.confidence)}</span>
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
  onDelete,
}: {
  item: ScoutItem | null;
  labels: string[];
  onRelabel: (label: string) => void;
  onDelete: () => void;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm">Selected box</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {!item ? (
          <p className="text-sm text-muted-foreground">Click a box to relabel or delete it. Drag to move it. Arrow keys also move the focused box.</p>
        ) : (
          <>
            <Select value={item.label} onValueChange={(v) => v && onRelabel(v)}>
              <SelectTrigger aria-label="Label" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {(labels.includes(item.label) ? labels : [item.label, ...labels]).map((l) => (
                  <SelectItem key={l} value={l}>{l}</SelectItem>
                ))}
              </SelectContent>
            </Select>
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
  if (f.type === "count_above_limit") return `${f.label}: ${f.count} found, but the Town Hall limit is ${f.limit}.`;
  return f.message ?? f.type;
}

export function SideCounts({ map, items, dirty }: { map: ScoutMap; items: ScoutItem[]; dirty: boolean }) {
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
          {dirty && <Badge variant="outline">Preview: confirm to recount</Badge>}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-3 gap-2">
          <div />
          {cell("12", "")}
          <div />
          {cell("9", "")}
          <div className="flex items-center justify-center text-xs text-muted-foreground">Town Hall</div>
          {cell("3", "")}
          <div />
          {cell("6", "")}
          <div />
        </div>
        {dirty && !preview && <p className="text-xs text-[#F5B544]">No Town Hall box, so sides cannot be counted.</p>}
        {map.flags.length > 0 && (
          <ul className="space-y-1" aria-label="Warnings">
            {map.flags.map((f, i) => (
              <li key={i} className="flex gap-2 text-xs text-[#F5B544]">
                <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden /> {flagText(f)}
              </li>
            ))}
          </ul>
        )}
        {dirty && map.flags.length > 0 && <p className="text-xs text-muted-foreground">Warnings above are from the last scan and refresh on confirm.</p>}
      </CardContent>
    </Card>
  );
}

export function WeakPoints({ weakPoints, onHover }: { weakPoints: WeakPoint[]; onHover: (ids: string[]) => void }) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm" style={{ color: "#3CC6C9" }}>
          <Crosshair className="size-4" aria-hidden /> Base Scout: weak points and entry zones
        </CardTitle>
      </CardHeader>
      <CardContent>
        {weakPoints.length === 0 ? (
          <p className="text-sm text-muted-foreground">The Scout named no weak points. Without entry zones the Battle Strategist cannot pick an entry side.</p>
        ) : (
          <ul className="space-y-2">
            {weakPoints.map((w, i) => (
              <li
                key={i}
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
                  cites {w.box_ids.join(", ")} Â· counts {w.cited_counts.map((c) => `${c.side}:${c.total}`).join(" ")}
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-muted-foreground">
          The screenshot does not show traps, Clan Castle troops or defense levels, so the Scout never claims them.
        </p>
      </CardContent>
    </Card>
  );
}



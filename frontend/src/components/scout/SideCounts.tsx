import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { previewCounts } from "@/lib/geometry";
import type { ScoutFlag, ScoutItem, ScoutMap, Side } from "@/lib/types";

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
  const cell = (s: Side) => (
    <div className="rounded-lg border border-border bg-muted/20 p-2 text-center">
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
          {cell("12")}
          <div />
          {cell("9")}
          <div className="flex items-center justify-center text-xs text-muted-foreground">
            Town Hall
          </div>
          {cell("3")}
          <div />
          {cell("6")}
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

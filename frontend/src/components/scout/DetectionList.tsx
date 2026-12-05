import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { isLow, LOW_CONFIDENCE } from "@/lib/geometry";
import type { ScoutItem } from "@/lib/types";

export const pct = (c: number) => `${Math.round(c * 100)}%`;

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

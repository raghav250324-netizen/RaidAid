import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { ScoutItem } from "@/lib/types";
import { pct } from "./DetectionList";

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
              {item.id} · box {item.box_2d.map(Math.round).join(", ")} · {pct(item.confidence)}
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

import { Crosshair } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { WeakPoint } from "@/lib/types";

/** The Base Scout's weak points. Pointing at one, focusing it or clicking it highlights the boxes it cites. */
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
              <li key={i}>
                <button
                  type="button"
                  className="w-full rounded-lg border border-border bg-muted/20 p-2 text-left text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  onMouseEnter={() => onHover(w.box_ids)}
                  onMouseLeave={() => onHover([])}
                  onFocus={() => onHover(w.box_ids)}
                  onBlur={() => onHover([])}
                  onClick={() => onHover(w.box_ids)}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="font-medium">{w.title}</span>
                    <Badge className="font-mono">{w.entry_zone} o'clock</Badge>
                  </span>
                  <span className="mt-1 block text-muted-foreground">{w.reason}</span>
                  <span className="mt-1 block font-mono text-[11px] text-muted-foreground">
                    cites {w.box_ids.join(", ")} · counts{" "}
                    {w.cited_counts.map((c) => `${c.side}:${c.total}`).join(" ")}
                  </span>
                </button>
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

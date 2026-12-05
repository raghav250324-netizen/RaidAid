import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Overlays } from "@/lib/types";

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

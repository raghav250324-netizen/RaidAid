import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Toggle } from "@/components/ui/toggle";
import type { Overlays } from "@/lib/types";

function SpellSpotList({ overlays }: { overlays: Overlays }) {
  return (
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
                  covers {s.count}: <span className="font-mono">{s.covered_ids.join(", ")}</span>
                </li>
              ))}
            </ol>
          )}
        </div>
      ))}
    </div>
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
        <div className="flex flex-wrap gap-2" role="group" aria-label="Map layers">
          <Toggle
            pressed={showRings}
            aria-pressed={showRings}
            onPressedChange={onRings}
            variant="outline"
            aria-label="Range rings"
          >
            Range rings
          </Toggle>
          <Toggle
            pressed={showSpots}
            aria-pressed={showSpots}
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
        {showSpots && overlays && <SpellSpotList overlays={overlays} />}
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

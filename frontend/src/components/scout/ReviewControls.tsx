// The Scout Review's page intro and the toolbar above the canvas.
import { AlertCircle, CheckCircle2, PencilRuler, RotateCcw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Toggle } from "@/components/ui/toggle";
import type { ScoutMap } from "@/lib/types";

/** The page title, what to do, and the current error (if any). */
export function ScoutReviewIntro({ roast, error }: { roast: boolean; error: string | null }) {
  return (
    <>
      <header className="space-y-1">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">
          {roast ? "Roast my base" : "Scout review"}
        </h1>
        <p className="text-sm text-muted-foreground">
          {roast
            ? "Upload a screenshot of your own base. Check the boxes, then get the strongest attack against it, a vulnerability score and defense moves."
            : "Check what the Base Scout found, fix any mistakes, then confirm the map to start the battle council."}
        </p>
      </header>
      {error && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-destructive/50 bg-destructive/10 p-3 text-sm"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden /> {error}
        </div>
      )}
    </>
  );
}

export function ReviewToolbar({
  map,
  drawMode,
  onDrawMode,
  canUndo,
  onUndo,
}: {
  map: ScoutMap;
  drawMode: boolean;
  onDrawMode: (on: boolean) => void;
  canUndo: boolean;
  onUndo: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Toggle
        pressed={drawMode}
        onPressedChange={onDrawMode}
        variant="outline"
        aria-label="Draw a new box"
      >
        <PencilRuler /> Draw
      </Toggle>
      <Button variant="ghost" size="sm" onClick={onUndo} disabled={!canUndo}>
        <RotateCcw /> Undo edits
      </Button>
      <div className="ml-auto flex items-center gap-2">
        {map.replayed && <Badge variant="outline">Replay</Badge>}
        {map.cached && <Badge variant="outline">Cached</Badge>}
        <Badge variant="outline" className="gap-1">
          {map.status === "confirmed" ? (
            <>
              <CheckCircle2 className="size-3" /> Confirmed
            </>
          ) : (
            "Draft"
          )}
        </Badge>
      </div>
    </div>
  );
}

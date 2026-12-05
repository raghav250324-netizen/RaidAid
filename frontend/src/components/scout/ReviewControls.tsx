// The Scout Review's page intro, the toolbar above the canvas and the confirm card in the side panel.
import { AlertCircle, CheckCircle2, Loader2, PencilRuler, RotateCcw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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

export function ConfirmCard({
  roast,
  roasted,
  starting,
  canConfirm,
  playerTag,
  onPlayerTag,
  onConfirm,
  onReset,
}: {
  roast: boolean;
  roasted: boolean;
  starting: boolean;
  canConfirm: boolean;
  playerTag: string;
  onPlayerTag: (tag: string) => void;
  onConfirm: () => void;
  onReset: () => void;
}) {
  const label = roast
    ? roasted
      ? "Roast again with these boxes"
      : "Roast my base"
    : "Confirm map and start";
  return (
    <Card>
      <CardContent className="space-y-3 p-4">
        <div className="space-y-2">
          <Label htmlFor="tag">Your player tag</Label>
          <Input
            id="tag"
            placeholder="#2PP"
            value={playerTag}
            onChange={(e) => onPlayerTag(e.target.value)}
            disabled={starting}
          />
        </div>
        <Button className="w-full" onClick={onConfirm} disabled={starting || !canConfirm}>
          {starting ? (
            <>
              <Loader2 className="animate-spin" /> Starting…
            </>
          ) : (
            label
          )}
        </Button>
        <Button variant="ghost" className="w-full" onClick={onReset} disabled={starting}>
          Scan a different screenshot
        </Button>
      </CardContent>
    </Card>
  );
}

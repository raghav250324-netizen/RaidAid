import { useEffect, useRef, useState } from "react";
import type { DragEvent } from "react";
import { ImagePlus, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { LiveScout } from "@/components/scout/LiveScout";
import type { ScoutMap } from "@/lib/types";

/** Step 1 of the Scout Review: choose (or drop, or paste) a screenshot, type the Town Hall level, scan. */
export function UploadCard({
  roast,
  scanning,
  imageUrl,
  townHall,
  onTownHall,
  onFile,
  onScan,
  onLiveScan,
}: {
  roast: boolean;
  scanning: boolean;
  imageUrl: string | null;
  townHall: string;
  onTownHall: (value: string) => void;
  onFile: (file: File | undefined) => void;
  onScan: () => void;
  onLiveScan: (result: ScoutMap, frame: File) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [dragOver, setDragOver] = useState(false);
  const [elapsed, setElapsed] = useState(0); // seconds since the scan started, measured
  const th = Number(townHall);

  useEffect(() => {
    if (!scanning) return;
    const started = Date.now();
    setElapsed(0);
    const t = window.setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(t);
  }, [scanning]);

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation(); // the page-level drop handler would pick it a second time
    setDragOver(false);
    onFile(e.dataTransfer.files[0]);
  };

  return (
    <Card>
      <CardContent className="grid gap-6 p-6 md:grid-cols-2">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
          className={`flex min-h-64 flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed p-6 text-center ${dragOver ? "border-primary bg-primary/10" : "border-border"}`}
        >
          {imageUrl ? (
            <img src={imageUrl} alt="Chosen screenshot" className="max-h-56 rounded-lg" />
          ) : (
            <>
              <ImagePlus className="size-8 text-muted-foreground" aria-hidden />
              <p className="text-sm text-muted-foreground">
                Drop a war-scout screenshot here, paste it with Ctrl+V, or choose a file (PNG or
                JPEG, up to 10 MB)
              </p>
            </>
          )}
          <input
            ref={fileInput}
            type="file"
            accept="image/png,image/jpeg"
            className="sr-only"
            aria-label="Screenshot file"
            onChange={(e) => onFile(e.target.files?.[0])}
          />
          <Button
            variant="secondary"
            onClick={() => fileInput.current?.click()}
            disabled={scanning}
          >
            {imageUrl ? "Choose another" : "Choose a file"}
          </Button>
        </div>
        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="th">{roast ? "Your Town Hall level" : "Enemy Town Hall level"}</Label>
            <Input
              id="th"
              inputMode="numeric"
              placeholder="e.g. 14"
              value={townHall}
              onChange={(e) => onTownHall(e.target.value)}
              disabled={scanning}
            />
            <p className="text-xs text-muted-foreground">
              Used to flag defense counts above the Town Hall limit.
            </p>
          </div>
          <LiveScout townHall={Number.isInteger(th) && th >= 1 ? th : null} onOpen={onLiveScan} />
          <Button onClick={onScan} disabled={scanning} className="w-full">
            {scanning ? (
              <>
                <Loader2 className="animate-spin" /> Base Scout is reading the base…
              </>
            ) : (
              "Scan the base"
            )}
          </Button>
          {scanning && (
            <div className="space-y-2" role="status" aria-live="polite">
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-2/3" />
              <p className="text-xs text-muted-foreground">
                The Base Scout reads the screenshot for the key defenses, then names the weak sides.
                This can take up to a minute.{" "}
                <span className="font-mono tabular-nums">{elapsed} s</span>
              </p>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

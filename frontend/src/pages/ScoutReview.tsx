import { useEffect, useMemo, useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import {
  AlertCircle,
  CheckCircle2,
  ImagePlus,
  Loader2,
  PencilRuler,
  RotateCcw,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Toggle } from "@/components/ui/toggle";
import { LiveScout } from "@/components/scout/LiveScout";
import { ScoutCanvas } from "@/components/scout/ScoutCanvas";
import {
  DetectionList,
  OverlayPanel,
  SelectedEditor,
  SideCounts,
  ThreatsCard,
  WeakPoints,
} from "@/components/scout/ScoutPanels";
import { api, ApiError } from "@/lib/api";
import { RoastResults, VulnerabilityCard } from "@/components/roast/RoastPanels";
import { itemsSignature } from "@/lib/geometry";
import type { DefenseMove, Overlays, ScoutItem, ScoutMap, Vulnerability } from "@/lib/types";

const MAX_BYTES = 10 * 1024 * 1024;
const TAG_PATTERN = /^#?[0289PYLQGRJCUV]{3,}$/i; // characters allowed in Clash of Clans tags

type Step = "upload" | "scanning" | "review" | "starting";

const message = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

export default function ScoutReview({ mode = "battle" }: { mode?: "battle" | "roast" }) {
  const roast = mode === "roast";
  const navigate = useNavigate();
  const fileInput = useRef<HTMLInputElement>(null);

  const [step, setStep] = useState<Step>("upload");
  const [error, setError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [townHall, setTownHall] = useState("");
  const [playerTag, setPlayerTag] = useState("");
  const [labels, setLabels] = useState<string[]>([]);
  const [map, setMap] = useState<ScoutMap | null>(null);
  const [items, setItems] = useState<ScoutItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<string[]>([]);
  const [drawMode, setDrawMode] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [original, setOriginal] = useState<ScoutItem[]>([]); // items as scanned, for "Undo edits"
  const [syncedSig, setSyncedSig] = useState(""); // the edit the server has counted
  const [showRings, setShowRings] = useState(false);
  const [showSpots, setShowSpots] = useState(false);
  const [overlays, setOverlays] = useState<Overlays | null>(null);
  const [overlaysLoading, setOverlaysLoading] = useState(false);
  const [vuln, setVuln] = useState<Vulnerability | null>(null); // Roast My Base only
  const [vulnLoading, setVulnLoading] = useState(false);
  const [roastRunId, setRoastRunId] = useState<string | null>(null);
  const [moves, setMoves] = useState<DefenseMove[] | null>(null);
  const [movesLoading, setMovesLoading] = useState(false);

  useEffect(() => {
    api
      .labels()
      .then((r) => setLabels(r.labels))
      .catch((e) => toast.error(message(e)));
  }, []);
  useEffect(
    () => () => {
      if (imageUrl) URL.revokeObjectURL(imageUrl);
    },
    [imageUrl],
  );

  const sig = useMemo(() => itemsSignature(items), [items]);
  const dirty = sig !== itemsSignature(original); // edited since the scan (for Undo)
  const pending = map !== null && sig !== syncedSig; // edited since the server last recounted
  const selected = items.find((i) => i.id === selectedId) ?? null;
  const defaultLabel = labels.find((l) => l !== "Town Hall") ?? "Cannon";

  const pickFile = (f: File | undefined) => {
    if (!f) return;
    if (!["image/png", "image/jpeg"].includes(f.type))
      return setError("Please choose a PNG or JPEG screenshot.");
    if (f.size > MAX_BYTES)
      return setError("That image is over 10 MB. Please use a smaller screenshot.");
    setError(null);
    setFile(f);
    setImageUrl(URL.createObjectURL(f));
  };

  // Ctrl+V pastes a screenshot, and a file dropped anywhere on the page is used (not opened by the browser).
  useEffect(() => {
    if (step !== "upload") return;
    const onPaste = (e: ClipboardEvent) => {
      const image = Array.from(e.clipboardData?.files ?? []).find((f) =>
        f.type.startsWith("image/"),
      );
      if (!image) return;
      e.preventDefault();
      pickFile(image);
    };
    const onDragOver = (e: globalThis.DragEvent) => e.preventDefault();
    const onWindowDrop = (e: globalThis.DragEvent) => {
      e.preventDefault();
      pickFile(e.dataTransfer?.files[0]);
    };
    window.addEventListener("paste", onPaste);
    window.addEventListener("dragover", onDragOver);
    window.addEventListener("drop", onWindowDrop);
    return () => {
      window.removeEventListener("paste", onPaste);
      window.removeEventListener("dragover", onDragOver);
      window.removeEventListener("drop", onWindowDrop);
    };
  }, [step]);

  // Any edit is saved as a draft after a short pause. The server recounts the sides and re-checks the entry zones.
  useEffect(() => {
    if (!map || step !== "review" || sig === syncedSig) return;
    const sent = items;
    const timer = setTimeout(async () => {
      try {
        const saved = await api.saveDraft(map.id, sent);
        setMap((m) =>
          m
            ? {
                ...m,
                side_counts: saved.side_counts,
                weak_points: saved.weak_points,
                flags: saved.flags,
              }
            : m,
        );
        setItems((current) => {
          if (itemsSignature(current) !== itemsSignature(sent)) return current; // edited again meanwhile: wait for the next save
          const sides = new Map(saved.items.map((i) => [i.id, i.side]));
          return current.map((i) => ({ ...i, side: sides.get(i.id) ?? i.side }));
        });
        setSyncedSig(itemsSignature(sent));
      } catch (e) {
        toast.error(message(e));
        setSyncedSig(itemsSignature(sent)); // do not retry in a loop; the next edit tries again
      }
    }, 400);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the id or status on purpose; depending on the whole object would re-run on every edit
  }, [items, map?.id, step, sig, syncedSig]);

  // Layers are computed by the server from the saved items, so wait until the save is done.
  useEffect(() => {
    if (!map || step !== "review" || pending) return;
    let current = true;
    setOverlaysLoading(true);
    api
      .overlays(map.id)
      .then((o) => current && setOverlays(o))
      .catch((e) => current && toast.error(message(e)))
      .finally(() => current && setOverlaysLoading(false));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the id or status on purpose; depending on the whole object would re-run on every edit
  }, [map?.id, step, pending, syncedSig, showRings, showSpots]);

  // Roast My Base: the score is computed by the server from the saved boxes, so it follows every drag once the save is done.
  useEffect(() => {
    if (!roast || !map || step === "upload" || step === "scanning" || pending) return;
    let current = true;
    setVulnLoading(true);
    api
      .vulnerability(map.id)
      .then((v) => current && setVuln(v))
      .catch((e) => current && toast.error(message(e)))
      .finally(() => current && setVulnLoading(false));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed on the id or status on purpose; depending on the whole object would re-run on every edit
  }, [roast, map?.id, step, pending, syncedSig]);

  const loadMoves = async (scoutId: string) => {
    setMovesLoading(true);
    try {
      setMoves((await api.roastMoves(scoutId)).moves);
    } catch (e) {
      toast.error(message(e));
    } finally {
      setMovesLoading(false);
    }
  };

  const openLiveScan = (result: ScoutMap, frame: File) => {
    setFile(frame);
    setImageUrl(URL.createObjectURL(frame));
    setMap(result);
    setItems(result.items);
    setOriginal(result.items);
    setSyncedSig(itemsSignature(result.items));
    setOverlays(null);
    setSelectedId(null);
    setError(null);
    setStep("review");
  };

  const scan = async () => {
    const th = Number(townHall);
    if (!file) return setError("Choose a screenshot first.");
    if (!Number.isInteger(th) || th < 1)
      return setError("Enter the enemy Town Hall level as a whole number.");
    setError(null);
    setStep("scanning");
    try {
      const result = await api.createScout(file, th);
      setMap(result);
      setItems(result.items);
      setOriginal(result.items);
      setSyncedSig(itemsSignature(result.items));
      setOverlays(null);
      setSelectedId(null);
      setStep("review");
    } catch (e) {
      setError(message(e));
      setStep("upload");
    }
  };

  const confirm = async () => {
    if (!map) return;
    if (!TAG_PATTERN.test(playerTag.trim()))
      return setError("Enter your player tag, for example #2PP.");
    setError(null);
    setStep("starting");
    try {
      const confirmed = await api.confirmScout(map.id, items);
      setMap(confirmed);
      setItems(confirmed.items);
      setSyncedSig(itemsSignature(confirmed.items));
      const { run_id } = await api.startBattle(confirmed.id, playerTag.trim(), roast);
      if (roast) {
        toast.success("Planning the strongest attack against your base.");
        setRoastRunId(run_id);
        setStep("review");
        loadMoves(confirmed.id);
        return;
      }
      toast.success("Map confirmed. The council is starting.");
      navigate(`/war-room/${run_id}`);
    } catch (e) {
      setError(message(e));
      setStep("review");
    }
  };

  const reset = () => {
    setStep("upload");
    setMap(null);
    setItems([]);
    setOriginal([]);
    setSyncedSig("");
    setOverlays(null);
    setVuln(null);
    setRoastRunId(null);
    setMoves(null);
    setFile(null);
    setImageUrl(null);
    setError(null);
    setDrawMode(false);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation(); // the page-level drop handler would pick it a second time
    setDragOver(false);
    pickFile(e.dataTransfer.files[0]);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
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

      {(step === "upload" || step === "scanning") && (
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
                onChange={(e: ChangeEvent<HTMLInputElement>) => pickFile(e.target.files?.[0])}
              />
              <Button
                variant="secondary"
                onClick={() => fileInput.current?.click()}
                disabled={step === "scanning"}
              >
                {imageUrl ? "Choose another" : "Choose a file"}
              </Button>
            </div>
            <div className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="th">
                  {roast ? "Your Town Hall level" : "Enemy Town Hall level"}
                </Label>
                <Input
                  id="th"
                  inputMode="numeric"
                  placeholder="e.g. 14"
                  value={townHall}
                  onChange={(e) => setTownHall(e.target.value)}
                  disabled={step === "scanning"}
                />
                <p className="text-xs text-muted-foreground">
                  Used to flag defense counts above the Town Hall limit.
                </p>
              </div>
              <LiveScout
                townHall={
                  Number.isInteger(Number(townHall)) && Number(townHall) >= 1
                    ? Number(townHall)
                    : null
                }
                onOpen={openLiveScan}
              />
              <Button onClick={scan} disabled={step === "scanning"} className="w-full">
                {step === "scanning" ? (
                  <>
                    <Loader2 className="animate-spin" /> Base Scout is reading the base…
                  </>
                ) : (
                  "Scan the base"
                )}
              </Button>
              {step === "scanning" && (
                <div className="space-y-2" aria-live="polite">
                  <Skeleton className="h-4 w-full" />
                  <Skeleton className="h-4 w-2/3" />
                  <p className="text-xs text-muted-foreground">This can take up to a minute.</p>
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      {(step === "review" || step === "starting") && map && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Toggle
                pressed={drawMode}
                onPressedChange={setDrawMode}
                variant="outline"
                aria-label="Draw a new box"
              >
                <PencilRuler /> Draw
              </Toggle>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setItems(original);
                  setSelectedId(null);
                }}
                disabled={!dirty}
              >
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
            <ScoutCanvas
              imageUrl={imageUrl}
              items={items}
              selectedId={selectedId}
              highlightIds={highlight}
              drawMode={drawMode}
              defaultLabel={defaultLabel}
              overlays={overlays}
              showRings={showRings}
              showSpots={showSpots}
              onChange={setItems}
              onSelect={setSelectedId}
            />
            <p className="text-xs text-muted-foreground">
              Drag a box to move it, click to select, or switch on Draw and drag on empty space to
              add one. Amber dashed boxes are below 70% confidence: check those first.
            </p>
          </div>

          <aside className="space-y-4">
            {roast && <VulnerabilityCard vuln={vuln} loading={vulnLoading || pending} />}
            {roast && (
              <RoastResults
                runId={roastRunId}
                moves={moves}
                movesLoading={movesLoading}
                onMovesRefresh={() => loadMoves(map.id)}
                onPick={setSelectedId}
              />
            )}
            <WeakPoints weakPoints={map.weak_points} onHover={setHighlight} />
            <SideCounts map={map} items={items} dirty={pending} />
            <ThreatsCard overlays={overlays} onPick={setSelectedId} />
            <OverlayPanel
              overlays={overlays}
              showRings={showRings}
              showSpots={showSpots}
              onRings={setShowRings}
              onSpots={setShowSpots}
              loading={overlaysLoading || pending}
            />
            <SelectedEditor
              item={selected}
              labels={labels}
              onRelabel={(label) =>
                setItems(items.map((i) => (i.id === selectedId ? { ...i, label } : i)))
              }
              onLevel={(level) =>
                setItems(items.map((i) => (i.id === selectedId ? { ...i, level } : i)))
              }
              onDelete={() => {
                setItems(items.filter((i) => i.id !== selectedId));
                setSelectedId(null);
              }}
            />
            <DetectionList items={items} selectedId={selectedId} onSelect={setSelectedId} />
            <Card>
              <CardContent className="space-y-3 p-4">
                <div className="space-y-2">
                  <Label htmlFor="tag">Your player tag</Label>
                  <Input
                    id="tag"
                    placeholder="#2PP"
                    value={playerTag}
                    onChange={(e) => setPlayerTag(e.target.value)}
                    disabled={step === "starting"}
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={confirm}
                  disabled={step === "starting" || items.length === 0}
                >
                  {step === "starting" ? (
                    <>
                      <Loader2 className="animate-spin" /> Starting…
                    </>
                  ) : roast ? (
                    roastRunId ? (
                      "Roast again with these boxes"
                    ) : (
                      "Roast my base"
                    )
                  ) : (
                    "Confirm map and start"
                  )}
                </Button>
                <Button
                  variant="ghost"
                  className="w-full"
                  onClick={reset}
                  disabled={step === "starting"}
                >
                  Scan a different screenshot
                </Button>
              </CardContent>
            </Card>
          </aside>
        </div>
      )}
    </div>
  );
}

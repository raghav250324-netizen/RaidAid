import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ScoutCanvas } from "@/components/scout/ScoutCanvas";
import {
  DetectionList,
  OverlayPanel,
  SelectedEditor,
  SideCounts,
  ThreatsCard,
  WeakPoints,
} from "@/components/scout/ScoutPanels";
import { MapLegend } from "@/components/MapLegend";
import { BOX_LEGEND } from "@/components/scout/OverlayPanel";
import { ConfirmCard, ReviewToolbar, ScoutReviewIntro } from "@/components/scout/ReviewControls";
import { UploadCard } from "@/components/scout/UploadCard";
import { RoastResults, VulnerabilityCard } from "@/components/roast/RoastPanels";
import { useScreenshotInput } from "@/hooks/useScreenshotInput";
import { message, useDraftSync, useScoutOverlays, useVulnerability } from "@/hooks/useScoutSync";
import { api } from "@/lib/api";
import { itemsSignature } from "@/lib/geometry";
import type { DefenseMove, ScoutItem, ScoutMap } from "@/lib/types";

const TAG_PATTERN = /^#?[0289PYLQGRJCUV]{3,}$/i; // characters allowed in Clash of Clans tags

type Step = "upload" | "scanning" | "review" | "starting";

export default function ScoutReview({ mode = "battle" }: { mode?: "battle" | "roast" }) {
  const roast = mode === "roast";
  const navigate = useNavigate();

  const [step, setStep] = useState<Step>("upload");
  const [error, setError] = useState<string | null>(null);
  const [townHall, setTownHall] = useState("");
  const [playerTag, setPlayerTag] = useState("");
  const [labels, setLabels] = useState<string[]>([]);
  const [map, setMap] = useState<ScoutMap | null>(null);
  const [items, setItems] = useState<ScoutItem[]>([]);
  const [original, setOriginal] = useState<ScoutItem[]>([]); // items as scanned, for "Undo edits"
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<string[]>([]);
  const [drawMode, setDrawMode] = useState(false);
  const [showRings, setShowRings] = useState(false);
  const [showSpots, setShowSpots] = useState(false);
  const [roastRunId, setRoastRunId] = useState<string | null>(null);
  const [moves, setMoves] = useState<DefenseMove[] | null>(null);
  const [movesLoading, setMovesLoading] = useState(false);

  const screenshot = useScreenshotInput(step === "upload", setError);
  const { sig, syncedSig, setSyncedSig, pending } = useDraftSync(
    map,
    step === "review",
    items,
    setItems,
    setMap,
  );
  const { overlays, setOverlays, overlaysLoading } = useScoutOverlays(
    map?.id,
    step === "review" && !pending,
    `${syncedSig}|${showRings}|${showSpots}`,
  );
  const { vuln, setVuln, vulnLoading } = useVulnerability(
    roast,
    map?.id,
    (step === "review" || step === "starting") && !pending,
    `${syncedSig}|${step}`,
  );

  useEffect(() => {
    api
      .labels()
      .then((r) => setLabels(r.labels))
      .catch((e: unknown) => toast.error(message(e)));
  }, []);

  const dirty = sig !== itemsSignature(original); // edited since the scan (for Undo)
  const selected = items.find((i) => i.id === selectedId) ?? null;
  const defaultLabel = labels.find((l) => l !== "Town Hall") ?? "Cannon";
  const updateSelected = (change: Partial<ScoutItem>) =>
    setItems(items.map((i) => (i.id === selectedId ? { ...i, ...change } : i)));

  /** Show a freshly scanned map (from the scan button or a Live Scout frame). */
  const openScan = (result: ScoutMap) => {
    setMap(result);
    setItems(result.items);
    setOriginal(result.items);
    setSyncedSig(itemsSignature(result.items));
    setOverlays(null);
    setSelectedId(null);
    setStep("review");
  };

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

  const scan = async () => {
    const th = Number(townHall);
    if (!screenshot.file) return setError("Choose a screenshot first.");
    if (!Number.isInteger(th) || th < 1)
      return setError("Enter the enemy Town Hall level as a whole number.");
    setError(null);
    setStep("scanning");
    try {
      openScan(await api.createScout(screenshot.file, th));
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
        void loadMoves(confirmed.id);
        return;
      }
      toast.success("Map confirmed. The council is starting.");
      void navigate(`/war-room/${run_id}`);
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
    screenshot.clear();
    setError(null);
    setDrawMode(false);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-6">
      <ScoutReviewIntro roast={roast} error={error} />

      {(step === "upload" || step === "scanning") && (
        <UploadCard
          roast={roast}
          scanning={step === "scanning"}
          imageUrl={screenshot.imageUrl}
          townHall={townHall}
          onTownHall={setTownHall}
          onFile={screenshot.pickFile}
          onScan={() => void scan()}
          onLiveScan={(result, frame) => {
            screenshot.takeFrame(frame);
            setError(null);
            openScan(result);
          }}
        />
      )}

      {(step === "review" || step === "starting") && map && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <div className="space-y-3">
            <ReviewToolbar
              map={map}
              drawMode={drawMode}
              onDrawMode={setDrawMode}
              canUndo={dirty}
              onUndo={() => {
                setItems(original);
                setSelectedId(null);
              }}
            />
            <ScoutCanvas
              imageUrl={screenshot.imageUrl}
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
            <MapLegend label="Box colours" entries={BOX_LEGEND} />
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
                onMovesRefresh={() => void loadMoves(map.id)}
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
              onRelabel={(label) => updateSelected({ label })}
              onLevel={(level) => updateSelected({ level })}
              onDelete={() => {
                setItems(items.filter((i) => i.id !== selectedId));
                setSelectedId(null);
              }}
            />
            <DetectionList items={items} selectedId={selectedId} onSelect={setSelectedId} />
            <ConfirmCard
              roast={roast}
              roasted={roastRunId !== null}
              starting={step === "starting"}
              canConfirm={items.length > 0}
              playerTag={playerTag}
              onPlayerTag={setPlayerTag}
              onConfirm={() => void confirm()}
              onReset={reset}
            />
          </aside>
        </div>
      )}
    </div>
  );
}

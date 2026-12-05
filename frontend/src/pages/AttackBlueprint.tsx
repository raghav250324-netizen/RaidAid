import { useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { toast } from "sonner";
import { BlueprintHeader } from "@/components/blueprint/BlueprintHeader";
import { BlueprintMap } from "@/components/blueprint/BlueprintMap";
import type { Highlight, Layers } from "@/components/blueprint/BlueprintMap";
import {
  BlueprintSkeletons,
  LoadErrorState,
  NoRunState,
  PlanNotReadyState,
  WriteScriptState,
} from "@/components/blueprint/BlueprintStates";
import { CouncilPanel } from "@/components/blueprint/CouncilPanel";
import { DEFAULT_LAYERS, MapLayerControls } from "@/components/blueprint/MapLayerControls";
import { ReplayBar } from "@/components/blueprint/ReplayBar";
import { ScriptTimeline, fmtTime } from "@/components/blueprint/ScriptTimeline";
import { ThreatsCard } from "@/components/scout/ScoutPanels";
import { DONE_PLAN, useBlueprintRun } from "@/hooks/useBlueprintRun";
import { useReplay } from "@/hooks/useReplay";
import { api } from "@/lib/api";
import { exportBlueprintPng } from "@/lib/exportPng";
import { spoken } from "@/lib/raidCall";
import type { AttackScript, TimelineStep } from "@/lib/types";

/** What the Raid Call says right now, while the replay plays. */
function RaidCallNow({ script, time }: { script: AttackScript; time: number }) {
  const now = [...script.timeline].reverse().find((s) => s.second <= time);
  if (!now) return null;
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-xl border border-border bg-raised px-4 py-2"
    >
      <p className="text-xs uppercase tracking-wide text-muted-foreground">
        Raid Call · <span className="font-mono">{fmtTime(now.second)}</span>
      </p>
      <p className="text-base">{spoken(now.text)}</p>
    </div>
  );
}

export default function AttackBlueprint() {
  const { runId } = useParams();
  const { run, scout, overlays, error, loading, starting, writeScript } = useBlueprintRun(runId);
  const script = run?.script ?? null;
  const replay = useReplay(script);
  const [layers, setLayers] = useState<Layers>(DEFAULT_LAYERS);
  const [hover, setHover] = useState<TimelineStep | null>(null);
  const [exporting, setExporting] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const exportPng = async () => {
    if (!svgRef.current || !script) return;
    setExporting(true);
    try {
      await exportBlueprintPng(svgRef.current, script.image_size, `attack-blueprint-${runId}.png`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not export the image.");
    } finally {
      setExporting(false);
    }
  };

  const highlight: Highlight = { ref: hover?.ref ?? null, boxIds: hover?.box_ids ?? [] };

  // ---- states ----
  if (!runId) return <NoRunState />;
  if (loading) return <BlueprintSkeletons />;
  if (error && !run) return <LoadErrorState error={error} />;
  if (!run) return null;
  if (!DONE_PLAN.includes(run.status)) return <PlanNotReadyState run={run} />;
  if (!script) {
    if (run.script_status === "running") return <BlueprintSkeletons />;
    return <WriteScriptState run={run} starting={starting} onWrite={() => void writeScript()} />;
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <BlueprintHeader
        run={run}
        scout={scout}
        onExport={() => void exportPng()}
        exporting={exporting}
      />
      <div className="grid min-h-0 flex-1 gap-4 p-4 lg:grid-cols-[minmax(0,3fr)_minmax(320px,2fr)]">
        <div className="flex min-h-0 flex-col gap-2">
          <MapLayerControls layers={layers} onChange={setLayers} />
          <div className="min-h-0 flex-1">
            <BlueprintMap
              imageUrl={api.screenshotUrl(run.scout_id ?? "")}
              script={script}
              items={scout?.items ?? []}
              overlays={overlays}
              layers={layers}
              time={replay.time}
              highlight={highlight}
              svgRef={svgRef}
            />
          </div>
          {replay.playing && <RaidCallNow script={script} time={replay.time} />}
          <ReplayBar
            playing={replay.playing}
            time={replay.time}
            duration={replay.duration}
            speed={replay.speed}
            voice={replay.voice}
            onToggle={replay.togglePlay}
            onSeek={replay.seek}
            onSpeed={replay.setSpeed}
            onVoice={replay.setVoice}
          />
        </div>
        <aside className="flex min-h-0 flex-col gap-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Attack script</p>
          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            <ScriptTimeline
              steps={script.timeline}
              time={replay.time}
              onHover={setHover}
              onJump={(s) => replay.seek(s.second)}
            />
            {script.notes.map((n, i) => (
              <p key={i} className="mt-3 text-xs text-muted-foreground">
                {n}
              </p>
            ))}
          </div>
          <ThreatsCard overlays={overlays} />
          <CouncilPanel run={run} />
        </aside>
      </div>
    </div>
  );
}

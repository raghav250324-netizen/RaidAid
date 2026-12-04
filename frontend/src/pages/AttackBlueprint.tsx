import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AlertCircle, Crosshair, Loader2, ScrollText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Toggle } from "@/components/ui/toggle";
import { EmptyState } from "@/components/EmptyState";
import { BlueprintHeader } from "@/components/blueprint/BlueprintHeader";
import { BlueprintMap } from "@/components/blueprint/BlueprintMap";
import type { Highlight, Layers } from "@/components/blueprint/BlueprintMap";
import { CouncilPanel } from "@/components/blueprint/CouncilPanel";
import { ThreatsCard } from "@/components/scout/ScoutPanels";
import { ReplayBar } from "@/components/blueprint/ReplayBar";
import { ScriptTimeline, fmtTime } from "@/components/blueprint/ScriptTimeline";
import { api, ApiError } from "@/lib/api";
import { exportBlueprintPng } from "@/lib/exportPng";
import { say, spoken, stopSpeaking } from "@/lib/raidCall";
import type { Overlays, Run, ScoutMap, TimelineStep } from "@/lib/types";

const errText = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";
const POLL_MS = 2000;
const DONE_PLAN = ["approved", "accepted_with_issues"];

const LAYER_LABELS: [keyof Layers, string][] = [
  ["entry", "Entry"],
  ["spells", "Spells"],
  ["heroes", "Heroes"],
  ["traps", "Traps"],
  ["ranges", "Ranges"],
  ["spots", "Spell spots"],
  ["boxes", "Defenses"],
];

function PageTitle() {
  return (
    <h1 className="font-title text-[length:var(--text-title)] leading-tight">Attack blueprint</h1>
  );
}

function Skeletons() {
  return (
    <div
      className="grid h-full gap-4 p-4 lg:grid-cols-[minmax(0,3fr)_minmax(320px,2fr)]"
      aria-busy="true"
      aria-label="Loading the blueprint"
    >
      <h1 className="sr-only">Attack blueprint</h1>
      <Skeleton className="h-full min-h-96" />
      <div className="space-y-2">
        <Skeleton className="h-16" />
        <Skeleton className="h-16" />
        <Skeleton className="h-16" />
        <Skeleton className="h-16" />
      </div>
    </div>
  );
}

export default function AttackBlueprint() {
  const { runId } = useParams();
  const [run, setRun] = useState<Run | null>(null);
  const [scout, setScout] = useState<ScoutMap | null>(null);
  const [overlays, setOverlays] = useState<Overlays | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!runId);
  const [starting, setStarting] = useState(false);

  const [layers, setLayers] = useState<Layers>({
    entry: true,
    spells: true,
    heroes: true,
    traps: true,
    ranges: false,
    spots: false,
    boxes: true,
  });
  const [hover, setHover] = useState<TimelineStep | null>(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<1 | 2>(1);
  const [voice, setVoice] = useState(false);
  const [exporting, setExporting] = useState(false);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const script = run?.script ?? null;
  const duration = script?.duration_s ?? 0;

  // Poll the run until the plan is approved and the script is written (or failed).
  const load = useCallback(async () => {
    if (!runId) return;
    try {
      setRun(await api.run(runId));
      setError(null);
    } catch (e) {
      setError(errText(e));
    } finally {
      setLoading(false);
    }
  }, [runId]);

  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!runId || (run && run.script && run.script_status !== "running")) return;
    if (
      run &&
      !["running"].includes(run.status) &&
      run.script_status !== "running" &&
      !DONE_PLAN.includes(run.status)
    )
      return;
    const t = window.setInterval(load, POLL_MS);
    return () => window.clearInterval(t);
  }, [runId, run, load]);

  useEffect(() => {
    if (!run?.scout_id) return;
    api
      .scout(run.scout_id)
      .then(setScout)
      .catch(() => setScout(null));
    api
      .overlays(run.scout_id)
      .then(setOverlays)
      .catch(() => setOverlays(null));
  }, [run?.scout_id]);

  // Show the whole script once it exists.
  useEffect(() => {
    setTime(script?.duration_s ?? 0);
  }, [script?.duration_s]);

  // Replay: advance the clock, and speak each step as it is reached.
  const timeRef = useRef(time);
  timeRef.current = time;
  useEffect(() => {
    if (!playing || !script) return;
    let last = performance.now();
    let prev = timeRef.current - 0.001;
    let raf = 0;
    const tick = (now: number) => {
      const next = Math.min(timeRef.current + ((now - last) / 1000) * speed, script.duration_s);
      last = now;
      if (voice)
        script.timeline
          .filter((s) => s.second > prev && s.second <= next)
          .forEach((s) => say(s.text));
      prev = next;
      setTime(next);
      if (next >= script.duration_s) return setPlaying(false);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, voice, script]);

  useEffect(() => {
    if (!playing || !voice) stopSpeaking();
  }, [playing, voice]);
  useEffect(() => () => stopSpeaking(), []);

  const togglePlay = () => {
    if (!playing && time >= duration) setTime(0);
    setPlaying(!playing);
  };

  const write = async () => {
    if (!runId) return;
    setStarting(true);
    try {
      await api.startScript(runId);
      await load();
    } catch (e) {
      toast.error(errText(e));
    } finally {
      setStarting(false);
    }
  };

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
  if (!runId) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 p-6">
        <PageTitle />
        <EmptyState
          icon={Crosshair}
          title="No attack plan yet"
          text="The blueprint is drawn from an approved battle plan. Scan an enemy base and confirm the map to start the council."
        >
          <Button nativeButton={false} render={<Link to="/scout" />}>
            Scan an enemy base
          </Button>
        </EmptyState>
      </div>
    );
  }
  if (loading) return <Skeletons />;
  if (error && !run) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 p-6">
        <PageTitle />
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/50 bg-danger/10 p-3 text-sm"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden /> {error} Check
          that the backend is running, then reload.
        </div>
      </div>
    );
  }
  if (!run) return null;

  const planReady = DONE_PLAN.includes(run.status);
  if (!planReady) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 p-6">
        <PageTitle />
        <EmptyState
          icon={ScrollText}
          title={
            run.status === "running" ? "The council is still planning" : "This plan is not approved"
          }
          text={
            run.status === "running"
              ? "The attack script is written once the plan is approved. Watch the debate in the War Room."
              : `The run is ${run.status.replaceAll("_", " ")}. Only an approved plan becomes an attack script.`
          }
        >
          <Button nativeButton={false} render={<Link to={`/war-room/${run.id}`} />}>
            Open the War Room
          </Button>
        </EmptyState>
      </div>
    );
  }
  if (!script) {
    if (run.script_status === "running") return <Skeletons />;
    return (
      <div className="mx-auto max-w-2xl space-y-4 p-6">
        <PageTitle />
        <EmptyState
          icon={ScrollText}
          title={
            run.script_status === "failed"
              ? "The attack script could not be written"
              : "The plan is approved"
          }
          text={
            run.script_status === "failed"
              ? `${run.script_error ?? "Something went wrong."} Try again.`
              : "Turn it into a timed attack script: waves, spells, hero paths and likely trap zones. The Critic reviews it."
          }
        >
          <Button onClick={write} disabled={starting}>
            {starting ? (
              <>
                <Loader2 className="animate-spin" /> Starting…
              </>
            ) : run.script_status === "failed" ? (
              "Try again"
            ) : (
              "Write the attack script"
            )}
          </Button>
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <BlueprintHeader run={run} scout={scout} onExport={exportPng} exporting={exporting} />
      <div className="grid min-h-0 flex-1 gap-4 p-4 lg:grid-cols-[minmax(0,3fr)_minmax(320px,2fr)]">
        <div className="flex min-h-0 flex-col gap-2">
          <div role="group" aria-label="Map layers" className="flex flex-wrap gap-1">
            {LAYER_LABELS.map(([key, label]) => (
              <Toggle
                key={key}
                size="sm"
                variant="outline"
                pressed={layers[key]}
                onPressedChange={(v) => setLayers({ ...layers, [key]: v })}
              >
                {label}
              </Toggle>
            ))}
          </div>
          <div className="min-h-0 flex-1">
            <BlueprintMap
              imageUrl={api.screenshotUrl(run.scout_id!)}
              script={script}
              items={scout?.items ?? []}
              overlays={overlays}
              layers={layers}
              time={time}
              highlight={highlight}
              svgRef={svgRef}
            />
          </div>
          {playing &&
            (() => {
              const now = [...script.timeline].reverse().find((s) => s.second <= time);
              return now ? (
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
              ) : null;
            })()}
          <ReplayBar
            playing={playing}
            time={time}
            duration={duration}
            speed={speed}
            voice={voice}
            onToggle={togglePlay}
            onSeek={(t) => {
              setPlaying(false);
              setTime(t);
            }}
            onSpeed={setSpeed}
            onVoice={setVoice}
          />
        </div>
        <aside className="flex min-h-0 flex-col gap-3">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">Attack script</p>
          <div className="min-h-0 flex-1 overflow-y-auto pr-1">
            <ScriptTimeline
              steps={script.timeline}
              time={time}
              onHover={setHover}
              onJump={(s) => {
                setPlaying(false);
                setTime(s.second);
              }}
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

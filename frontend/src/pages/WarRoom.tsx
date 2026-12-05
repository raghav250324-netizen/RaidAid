import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AlertCircle, Crosshair, FileText, Swords } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AgentRoster } from "@/components/war-room/AgentRoster";
import { VillageTab } from "@/components/village/VillageTab";
import { QuickStart } from "@/components/war-room/QuickStart";
import { PlanReadyBanner } from "@/components/war-room/PlanReadyBanner";
import { BattleMapCard } from "@/components/war-room/BattleMapCard";
import { BriefingCard } from "@/components/war-room/BriefingCard";
import { DebateFeed } from "@/components/war-room/DebateFeed";
import { RulesBadge } from "@/components/war-room/RulesBadge";
import { RiskCard } from "@/components/war-room/RiskCard";
import { TopBar } from "@/components/war-room/TopBar";
import { useRun } from "@/hooks/useRun";
import { useRunEvents } from "@/hooks/useRunEvents";
import { useUsage } from "@/hooks/useUsage";
import { api, ApiError } from "@/lib/api";
import { changesByEvent } from "@/lib/diff";
import type { Overlays, ScoutMap } from "@/lib/types";

const REPLAY_STEP_MS = 700;
const errText = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

export default function WarRoom() {
  const { runId } = useParams();
  const { events: liveEvents, connection } = useRunEvents(runId);
  const { run, error, loading } = useRun(runId, liveEvents.length);
  const usage = useUsage(liveEvents.length);

  const [mode, setMode] = useState<"live" | "replay">("live");
  const [replayCount, setReplayCount] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [scout, setScout] = useState<ScoutMap | null>(null);
  const [overlays, setOverlays] = useState<Overlays | null>(null);
  const [deciding, setDeciding] = useState(false);
  const total = useRef(0);
  total.current = liveEvents.length;

  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);

  // Replay plays the stored events back one by one. It is only a playback, nothing is re-run.
  useEffect(() => {
    if (mode !== "replay") return;
    setReplayCount(0);
    const t = window.setInterval(
      () => setReplayCount((c) => Math.min(c + 1, total.current)),
      REPLAY_STEP_MS,
    );
    return () => window.clearInterval(t);
  }, [mode, runId]);

  useEffect(() => {
    if (!run?.scout_id) {
      setScout(null);
      return;
    }
    api
      .scout(run.scout_id)
      .then(setScout)
      .catch(() => setScout(null));
    api
      .overlays(run.scout_id)
      .then(setOverlays)
      .catch(() => setOverlays(null));
  }, [run?.scout_id]);

  const shown = mode === "live" ? liveEvents : liveEvents.slice(0, replayCount);
  const changes = useMemo(() => changesByEvent(shown), [shown]);

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn();
      toast.success(ok);
    } catch (e) {
      toast.error(errText(e));
    }
  };

  if (!runId) {
    return (
      <div className="max-w-2xl space-y-4 p-6">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">War Room</h1>
        <EmptyState
          icon={Swords}
          title="No run to show"
          text="The War Room shows the agents debating a plan as it happens. Start one below."
        >
          <Button nativeButton={false} render={<Link to="/scout" />}>
            Scan an enemy base
          </Button>
        </EmptyState>
        <QuickStart />
      </div>
    );
  }

  if (error && !run) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-danger/50 bg-danger/10 p-4 text-sm"
        >
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden /> {error} Check
          that the backend is running, then reload.
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1600px] space-y-4 p-4 md:p-6">
      <div className="flex items-center justify-between gap-2">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">War Room</h1>
        <div className="flex items-center gap-2">
          <RulesBadge run={run} />
          {run?.army_source === "typed" && (
            <Badge variant="outline">Army typed by the player</Badge>
          )}
          {run?.data_replay && <Badge variant="outline">Replay: saved player data</Badge>}
          {run?.replayed && <Badge variant="outline">Replay: recorded model responses</Badge>}
        </div>
      </div>
      <PlanReadyBanner run={run} />
      {run?.budget_stop && (
        <div
          role="alert"
          className="flex flex-wrap items-center gap-3 rounded-xl border border-danger/50 bg-danger/10 p-3 text-sm"
        >
          <AlertCircle className="size-4 shrink-0 text-danger" aria-hidden />
          <span className="flex-1">
            <strong>Stopped by a budget cap.</strong> {run.budget_stop.message}
          </span>
          <Button nativeButton={false} size="sm" variant="secondary" render={<Link to="/rules" />}>
            Open Rules
          </Button>
        </div>
      )}
      <TopBar
        run={run}
        usage={usage}
        connection={connection}
        mode={mode}
        onMode={setMode}
        now={now}
        onPause={() => void act(() => api.pause(runId), "Pausing before the next step.")}
        onResume={() => void act(() => api.resume(runId), "Resuming.")}
      />
      {loading && !run ? (
        <div className="grid items-start gap-4 xl:grid-cols-[280px_minmax(0,1fr)_360px]">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      ) : (
        <div className="grid items-start gap-4 xl:grid-cols-[280px_minmax(0,1fr)_360px]">
          <AgentRoster events={shown} run={run} scout={scout} />
          <DebateFeed
            events={shown}
            changes={changes}
            run={run}
            replay={mode === "replay"}
            deciding={deciding}
            onDecide={(decision) => {
              setDeciding(true);
              void act(
                () => api.decide(runId, decision),
                decision === "accept" ? "Plan accepted." : "Plan rejected.",
              ).finally(() => setDeciding(false));
            }}
          />
          <div className="space-y-4">
            <BriefingCard run={run} />
            <Tabs defaultValue={run?.kind === "village" ? "village" : "battle"}>
              <TabsList className="w-full">
                <TabsTrigger value="battle" className="flex-1">
                  Battle
                </TabsTrigger>
                <TabsTrigger value="village" className="flex-1">
                  Village
                </TabsTrigger>
              </TabsList>
              <TabsContent value="battle">
                {run?.kind !== "village" && (
                  <div className="mb-3">
                    <RiskCard run={run} />
                  </div>
                )}
                {run?.kind === "village" ? (
                  <EmptyState
                    icon={Crosshair}
                    title="This is a village run"
                    text="Battle plans come from a scouted enemy base. Scan one to get a plan, a risk score and an attack blueprint."
                  >
                    <Button nativeButton={false} render={<Link to="/scout" />}>
                      Scan an enemy base
                    </Button>
                  </EmptyState>
                ) : run ? (
                  <BattleMapCard run={run} scout={scout} overlays={overlays} />
                ) : null}
                {run?.plan && (
                  <Sheet>
                    <SheetTrigger
                      render={<Button variant="secondary" size="sm" className="mt-3 w-full" />}
                    >
                      <FileText /> View plan data
                    </SheetTrigger>
                    <SheetContent className="w-[480px] max-w-full sm:max-w-[480px]">
                      <SheetHeader>
                        <SheetTitle>Plan, round {run.round}</SheetTitle>
                        <SheetDescription>
                          The current plan exactly as the validators and the Critic see it.
                        </SheetDescription>
                      </SheetHeader>
                      <ScrollArea className="h-[80vh] px-4">
                        <pre className="whitespace-pre-wrap font-mono text-xs">
                          {JSON.stringify(run.plan, null, 2)}
                        </pre>
                      </ScrollArea>
                    </SheetContent>
                  </Sheet>
                )}
              </TabsContent>
              <TabsContent value="village">
                <VillageTab run={run} />
              </TabsContent>
            </Tabs>
          </div>
        </div>
      )}
    </div>
  );
}

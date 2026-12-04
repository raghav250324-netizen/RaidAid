import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AlertCircle, Crosshair, FileText, Hammer, Swords } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { AgentRoster } from "@/components/war-room/AgentRoster";
import { BriefingCard } from "@/components/war-room/BriefingCard";
import { DebateFeed } from "@/components/war-room/DebateFeed";
import { RiskCard } from "@/components/war-room/RiskCard";
import { TopBar } from "@/components/war-room/TopBar";
import { useRun } from "@/hooks/useRun";
import { useRunEvents } from "@/hooks/useRunEvents";
import { useUsage } from "@/hooks/useUsage";
import { api, ApiError } from "@/lib/api";
import { changesByEvent } from "@/lib/diff";
import type { ScoutMap } from "@/lib/types";

const REPLAY_STEP_MS = 700;
const errText = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Please try again.");


export default function WarRoom() {
  const { runId } = useParams();
  const { events: liveEvents, connection } = useRunEvents(runId);
  const { run, error, loading } = useRun(runId, liveEvents.length);
  const usage = useUsage(liveEvents.length);

  const [mode, setMode] = useState<"live" | "replay">("live");
  const [replayCount, setReplayCount] = useState(0);
  const [now, setNow] = useState(Date.now());
  const [scout, setScout] = useState<ScoutMap | null>(null);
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
    const t = window.setInterval(() => setReplayCount((c) => Math.min(c + 1, total.current)), REPLAY_STEP_MS);
    return () => window.clearInterval(t);
  }, [mode, runId]);

  useEffect(() => {
    if (!run?.scout_id) {
      setScout(null);
      return;
    }
    api.scout(run.scout_id).then(setScout).catch(() => setScout(null));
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
        <EmptyState icon={Swords} title="No run to show" text="The War Room shows the agents debating a plan as it happens. Scan an enemy base and confirm the map to start one.">
          <Button nativeButton={false} render={<Link to="/scout" />}>Scan an enemy base</Button>
        </EmptyState>
      </div>
    );
  }

  if (error && !run) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/50 bg-danger/10 p-4 text-sm">
          <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden /> {error} Check that the backend is running, then reload.
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1600px] space-y-4 p-4 md:p-6">
      <div className="flex items-center justify-between gap-2">
        <h1 className="font-title text-[length:var(--text-title)] leading-tight">War Room</h1>
        {run?.replayed && <Badge variant="outline">Replay: recorded model responses</Badge>}
      </div>
      <TopBar
        run={run}
        usage={usage}
        connection={connection}
        mode={mode}
        onMode={setMode}
        now={now}
        onPause={() => act(() => api.pause(runId), "Pausing before the next step.")}
        onResume={() => act(() => api.resume(runId), "Resuming.")}
      />
      {loading && !run ? (
        <div className="grid items-start gap-4 xl:grid-cols-[280px_minmax(0,1fr)_360px]">
          <Skeleton className="h-96" /><Skeleton className="h-96" /><Skeleton className="h-96" />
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
            onDecide={async (decision) => {
              setDeciding(true);
              await act(() => api.decide(runId, decision), decision === "accept" ? "Plan accepted." : "Plan rejected.");
              setDeciding(false);
            }}
          />
          <div className="space-y-4">
            <BriefingCard run={run} />
            <Tabs defaultValue={run?.kind === "village" ? "village" : "battle"}>
              <TabsList className="w-full">
                <TabsTrigger value="battle" className="flex-1">Battle</TabsTrigger>
                <TabsTrigger value="village" className="flex-1">Village</TabsTrigger>
              </TabsList>
              <TabsContent value="battle">
                {run?.kind !== "village" && <div className="mb-3"><RiskCard run={run} /></div>}
                {run?.kind === "village" ? (
                  <EmptyState icon={Crosshair} title="This is a village run" text="Battle plans come from a scouted enemy base. Scan one to get a plan, a risk score and an attack blueprint.">
                    <Button nativeButton={false} render={<Link to="/scout" />}>Scan an enemy base</Button>
                  </EmptyState>
                ) : run && (run.status === "approved" || run.status === "accepted_with_issues") ? (
                  <Card>
                    <CardContent className="space-y-2 p-4">
                      <p className="text-sm font-medium">Attack blueprint</p>
                      <p className="text-sm text-muted-foreground">The approved plan as a timed script on the enemy base: waves, spells, hero paths and likely trap zones.</p>
                      <Button nativeButton={false} render={<Link to={`/blueprint/${run.id}`} />}>Open the blueprint</Button>
                    </CardContent>
                  </Card>
                ) : (
                  <p className="text-sm text-muted-foreground">The attack blueprint opens once the council approves the plan.</p>
                )}
                {run?.plan && (
                  <Sheet>
                    <SheetTrigger render={<Button variant="secondary" size="sm" className="mt-3 w-full" />}>
                      <FileText /> View plan data
                    </SheetTrigger>
                    <SheetContent className="w-[480px] max-w-full sm:max-w-[480px]">
                      <SheetHeader>
                        <SheetTitle>Plan, round {run.round}</SheetTitle>
                        <SheetDescription>The current plan exactly as the validators and the Critic see it.</SheetDescription>
                      </SheetHeader>
                      <ScrollArea className="h-[80vh] px-4">
                        <pre className="whitespace-pre-wrap font-mono text-xs">{JSON.stringify(run.plan, null, 2)}</pre>
                      </ScrollArea>
                    </SheetContent>
                  </Sheet>
                )}
              </TabsContent>
              <TabsContent value="village">
                {run?.kind === "village" && run.ranking && run.ranking.length > 0 ? (
                  <Card>
                    <CardContent className="space-y-2 p-4">
                      <p className="text-xs uppercase tracking-wide text-muted-foreground">Upgrade ranking, best first</p>
                      <ol className="space-y-2 text-sm">
                        {run.ranking.map((r, i) => (
                          <li key={r.key} className="flex gap-3"><span className="font-mono text-muted-foreground">{i + 1}</span><span>{r.key}<span className="block text-xs text-muted-foreground">{r.reason}</span></span></li>
                        ))}
                      </ol>
                    </CardContent>
                  </Card>
                ) : (
                  <EmptyState icon={Hammer} title="No village run" text="Rank your upgrades and schedule them around the clan's war.">
                    <Button nativeButton={false} render={<Link to="/village" />}>Plan my upgrades</Button>
                  </EmptyState>
                )}
              </TabsContent>
            </Tabs>
          </div>
        </div>
      )}
    </div>
  );
}


import { Link } from "react-router-dom";
import { AlertTriangle, Hammer, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";
import { UpgradeTimeline } from "@/components/village/UpgradeTimeline";
import type { Run } from "@/lib/types";

const when = (iso: string) =>
  new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
const VERIFIED = ["approved", "accepted_with_issues"];

/** The Village tab. Nothing about the plan is shown until the Critic has verified it. */
export function VillageTab({ run }: { run: Run | null }) {
  if (!run || run.kind !== "village") {
    return (
      <EmptyState
        icon={Hammer}
        title="No village run"
        text="Rank your upgrades and schedule them around the clan's war."
      >
        <Button nativeButton={false} render={<Link to="/village" />}>
          Plan my upgrades
        </Button>
      </EmptyState>
    );
  }
  if (!VERIFIED.includes(run.status)) {
    const text =
      run.status === "running"
        ? "The Critic is checking the plan. It is shown once it is verified."
        : run.status === "awaiting_human"
          ? "The council could not settle this plan. Decide in the debate feed: accept it as is, or reject it."
          : run.status === "paused"
            ? "The run is paused. Resume it to finish the check."
            : run.status === "failed"
              ? (run.error ?? "The run failed.")
              : "This plan was rejected, so there is nothing to show.";
    return (
      <div className="space-y-2" aria-busy={run.status === "running"}>
        <p className="text-sm text-muted-foreground">{text}</p>
        {run.status === "running" && (
          <>
            <Skeleton className="h-7" />
            <Skeleton className="h-7" />
            <Skeleton className="h-24" />
          </>
        )}
      </div>
    );
  }
  const war = run.schedule?.war_windows[0];
  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-1 p-4 text-sm">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">War schedule</p>
          {war ? (
            <>
              <p>{run.war_source ?? war.source ?? "Current war"}</p>
              <p className="font-mono text-xs text-muted-foreground">
                {war.state} · starts {when(war.start)} · ends {when(war.end)}
              </p>
            </>
          ) : (
            <p className="text-muted-foreground">
              Unknown. {run.war_note ?? "No war is known, so the hero lock could not be applied."}
            </p>
          )}
        </CardContent>
      </Card>

      {run.callouts && run.callouts.length > 0 && (
        <ul className="space-y-1" aria-label="Callouts">
          {run.callouts.map((c, i) => (
            <li
              key={i}
              className={`flex items-start gap-2 text-sm ${c.severity === "warning" ? "text-warning" : c.severity === "unknown" ? "text-muted-foreground" : ""}`}
            >
              {c.severity === "warning" ? (
                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
              ) : (
                <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
              )}
              {c.text}
            </li>
          ))}
        </ul>
      )}

      {run.progression_briefing && run.progression_briefing.length > 0 && (
        <Card style={{ borderTop: "3px solid var(--agent-optimizer)" }}>
          <CardContent className="space-y-2 p-4">
            <p
              className="flex items-center gap-2 text-sm font-medium"
              style={{ color: "var(--agent-optimizer)" }}
            >
              <Hammer className="size-4" aria-hidden /> Progression briefing
            </p>
            <ol className="space-y-2 text-sm">
              {run.progression_briefing.map((l, i) => (
                <li key={i} className="flex gap-3">
                  <span className="font-mono text-muted-foreground">{i + 1}</span>
                  <span>{l}</span>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      )}

      {run.schedule && <UpgradeTimeline run={run} />}
    </div>
  );
}

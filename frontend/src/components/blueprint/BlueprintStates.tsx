// The Attack Blueprint's states before the map can be drawn: no run, loading, load error, plan not approved, no script yet.
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Crosshair, Loader2, ScrollText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/EmptyState";
import type { Run } from "@/lib/types";

function PageTitle() {
  return (
    <h1 className="font-title text-[length:var(--text-title)] leading-tight">Attack blueprint</h1>
  );
}

function Page({ children }: { children: ReactNode }) {
  return (
    <div className="mx-auto max-w-2xl space-y-4 p-6">
      <PageTitle />
      {children}
    </div>
  );
}

export function BlueprintSkeletons() {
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

export function NoRunState() {
  return (
    <Page>
      <EmptyState
        icon={Crosshair}
        title="No attack plan yet"
        text="The blueprint is drawn from an approved battle plan. Scan an enemy base and confirm the map to start the council."
      >
        <Button nativeButton={false} render={<Link to="/scout" />}>
          Scan an enemy base
        </Button>
      </EmptyState>
    </Page>
  );
}

export function LoadErrorState({ error }: { error: string }) {
  return (
    <Page>
      <div
        role="alert"
        className="flex items-start gap-2 rounded-xl border border-danger/50 bg-danger/10 p-3 text-sm"
      >
        <AlertCircle className="mt-0.5 size-4 shrink-0 text-danger" aria-hidden /> {error} Check
        that the backend is running, then reload.
      </div>
    </Page>
  );
}

export function PlanNotReadyState({ run }: { run: Run }) {
  return (
    <Page>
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
    </Page>
  );
}

export function WriteScriptState({
  run,
  starting,
  onWrite,
}: {
  run: Run;
  starting: boolean;
  onWrite: () => void;
}) {
  const failed = run.script_status === "failed";
  return (
    <Page>
      <EmptyState
        icon={ScrollText}
        title={failed ? "The attack script could not be written" : "The plan is approved"}
        text={
          failed
            ? `${run.script_error ?? "Something went wrong."} Try again.`
            : "Turn it into a timed attack script: waves, spells, hero paths and likely trap zones. The Critic reviews it."
        }
      >
        <Button onClick={onWrite} disabled={starting}>
          {starting ? (
            <>
              <Loader2 className="animate-spin" /> Starting…
            </>
          ) : failed ? (
            "Try again"
          ) : (
            "Write the attack script"
          )}
        </Button>
      </EmptyState>
    </Page>
  );
}

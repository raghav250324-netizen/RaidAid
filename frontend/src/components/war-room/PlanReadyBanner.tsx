import { useEffect, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, Loader2, Map as MapIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Run } from "@/lib/types";

const FINISHED = ["approved", "accepted_with_issues"];

/** What happens after the debate: the attack script is being written, it is ready, or it failed.
 * When this page watched the council (or the script) work and the run asked for it, the attack plan opens by itself. */
export function PlanReadyBanner({ run }: { run: Run | null }) {
  const navigate = useNavigate();
  const watched = useRef(false); // set once this page has seen the run still working
  if (run && (run.status === "running" || run.script_status === "running")) watched.current = true;

  const ready = !!run?.script && run.script_status !== "running";
  useEffect(() => {
    if (run && ready && run.auto_script && watched.current) {
      watched.current = false; // only once
      void navigate(`/blueprint/${run.id}`);
    }
  }, [run, ready, navigate]);

  if (!run || run.kind === "village" || !FINISHED.includes(run.status)) return null;
  if (run.script_status === "running")
    return (
      <div
        role="status"
        className="flex items-center gap-3 rounded-xl border border-border bg-raised p-3 text-sm"
      >
        <Loader2 className="size-4 shrink-0 animate-spin text-primary" aria-hidden />
        <span className="flex-1">
          The plan is approved. The Battle Strategist is writing the attack script and the Critic is
          checking it{run.auto_script ? "; the attack plan opens when it is ready." : "."}
        </span>
      </div>
    );
  if (run.script_status === "failed")
    return (
      <div
        role="alert"
        className="flex flex-wrap items-center gap-3 rounded-xl border border-danger/50 bg-danger/10 p-3 text-sm"
      >
        <AlertCircle className="size-4 shrink-0 text-danger" aria-hidden />
        <span className="flex-1">
          {run.script_error ?? "The attack script could not be written."}
        </span>
        <Button nativeButton={false} size="sm" render={<Link to={`/blueprint/${run.id}`} />}>
          Try again on the attack plan
        </Button>
      </div>
    );
  if (!ready) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-raised p-3 text-sm">
      <MapIcon className="size-4 shrink-0 text-primary" aria-hidden />
      <span className="flex-1">
        The attack plan is ready, drawn on the screenshot with a playback.
      </span>
      <Button nativeButton={false} size="sm" render={<Link to={`/blueprint/${run.id}`} />}>
        Open the attack plan
      </Button>
    </div>
  );
}

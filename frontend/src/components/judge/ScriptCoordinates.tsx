import { useEffect, useState } from "react";
import { matchPath } from "react-router-dom";
import { fmtTime } from "@/components/blueprint/ScriptTimeline";
import { api } from "@/lib/api";
import type { AttackScript } from "@/lib/types";

/** The run the current page shows (War Room or Attack Blueprint), or null on any other page. */
export function runInView(pathname: string): string | null {
  return (
    matchPath("/war-room/:runId", pathname)?.params.runId ??
    matchPath("/blueprint/:runId", pathname)?.params.runId ??
    null
  );
}

/** Judge view: every attack-script step with the exact points it uses, on the 0-1000 scale of the screenshot.
 * The player-facing script says "on the bottom-left edge"; this is where those words come from. */
export function ScriptCoordinates({ runId }: { runId: string }) {
  const [script, setScript] = useState<AttackScript | null | undefined>(undefined);
  useEffect(() => {
    let current = true;
    api
      .run(runId)
      .then((r) => current && setScript(r.script ?? null))
      .catch(() => current && setScript(null));
    return () => {
      current = false;
    };
  }, [runId]);

  if (script === undefined) return <p className="text-xs text-muted-foreground">Loading…</p>;
  if (script === null)
    return <p className="text-xs text-muted-foreground">This run has no attack script yet.</p>;
  return (
    <ol className="space-y-1 text-xs" aria-label="Attack script coordinates">
      {script.timeline.map((s, i) => (
        <li key={i} className="grid grid-cols-[3rem_minmax(0,1fr)] gap-2">
          <span className="font-mono text-muted-foreground">{fmtTime(s.second)}</span>
          <span>
            {s.text}{" "}
            <span className="font-mono text-muted-foreground">{s.coords || "no point"}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}

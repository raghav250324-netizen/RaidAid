import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Loader2, ScrollText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { BlueprintMap } from "@/components/blueprint/BlueprintMap";
import type { Layers } from "@/components/blueprint/BlueprintMap";
import { api, ApiError } from "@/lib/api";
import type { Overlays, Run, ScoutMap } from "@/lib/types";

const LAYERS: Layers = {
  entry: true,
  spells: true,
  heroes: true,
  traps: true,
  ranges: false,
  spots: false,
  boxes: true,
};

/** The Battle tab: entry arrows, the funnel zone and spell drops on the screenshot. Shown only for an approved plan with a script. */
export function BattleMapCard({
  run,
  scout,
  overlays,
}: {
  run: Run;
  scout: ScoutMap | null;
  overlays: Overlays | null;
}) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [starting, setStarting] = useState(false);
  const approved = run.status === "approved" || run.status === "accepted_with_issues";

  const write = async () => {
    setStarting(true);
    try {
      await api.startScript(run.id);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not start the attack script.");
    } finally {
      setStarting(false);
    }
  };

  if (!approved)
    return (
      <p className="text-sm text-muted-foreground">
        The battle map appears once the council approves the plan.
      </p>
    );
  if (!run.script) {
    const busy = starting || run.script_status === "running";
    return (
      <Card>
        <CardContent className="space-y-2 p-4">
          <p className="flex items-center gap-2 text-sm font-medium">
            <ScrollText className="size-4" aria-hidden /> Attack script
          </p>
          <p className="text-sm text-muted-foreground">
            {run.script_status === "failed"
              ? `${run.script_error ?? "It could not be written."} Try again.`
              : "Turn the approved plan into a timed script: entry arrows, the funnel, spell drops and likely trap zones. The Critic checks it before it is shown."}
          </p>
          <Button onClick={() => void write()} disabled={busy}>
            {busy ? (
              <>
                <Loader2 className="animate-spin" /> Writing…
              </>
            ) : run.script_status === "failed" ? (
              "Try again"
            ) : (
              "Write the attack script"
            )}
          </Button>
        </CardContent>
      </Card>
    );
  }
  return (
    <div className="space-y-2">
      <div className="h-72">
        <BlueprintMap
          imageUrl={api.screenshotUrl(run.scout_id!)}
          script={run.script}
          items={scout?.items ?? []}
          overlays={overlays}
          layers={LAYERS}
          time={null}
          highlight={{ ref: null, boxIds: [] }}
          svgRef={svgRef}
          stepsAsText
        />
      </div>
      <Button
        nativeButton={false}
        variant="secondary"
        size="sm"
        className="w-full"
        render={<Link to={`/blueprint/${run.id}`} />}
      >
        Open the full blueprint
      </Button>
    </div>
  );
}

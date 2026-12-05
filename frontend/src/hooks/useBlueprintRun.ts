import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type { Overlays, Run, ScoutMap } from "@/lib/types";

const POLL_MS = 2000;
export const DONE_PLAN = ["approved", "accepted_with_issues"];

export const errText = (e: unknown) =>
  e instanceof ApiError ? e.message : "Something went wrong. Please try again.";

/** The run behind the Attack Blueprint, polled until the plan is approved and the script is written (or failed),
 * plus its scout map and overlays, and the action that starts writing the script. */
export function useBlueprintRun(runId: string | undefined) {
  const [run, setRun] = useState<Run | null>(null);
  const [scout, setScout] = useState<ScoutMap | null>(null);
  const [overlays, setOverlays] = useState<Overlays | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(!!runId);
  const [starting, setStarting] = useState(false);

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
    void load();
  }, [load]);

  useEffect(() => {
    if (!runId || (run?.script && run.script_status !== "running")) return;
    if (
      run &&
      run.status !== "running" &&
      run.script_status !== "running" &&
      !DONE_PLAN.includes(run.status)
    )
      return;
    const t = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(t);
  }, [runId, run, load]);

  const scoutId = run?.scout_id;
  useEffect(() => {
    if (!scoutId) return;
    api
      .scout(scoutId)
      .then(setScout)
      .catch(() => setScout(null));
    api
      .overlays(scoutId)
      .then(setOverlays)
      .catch(() => setOverlays(null));
  }, [scoutId]);

  const writeScript = async () => {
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

  return { run, scout, overlays, error, loading, starting, writeScript };
}

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Run } from "@/lib/types";

type RunWithPlans = Awaited<ReturnType<typeof api.run>>;

/** Loads the run and reloads it whenever `refreshKey` changes (we pass the number of events received). */
export function useRun(runId: string | undefined, refreshKey: number) {
  const [run, setRun] = useState<RunWithPlans | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!runId) return;
    let cancelled = false;
    api
      .run(runId)
      .then((r) => !cancelled && (setRun(r), setError(null)))
      .catch(
        (e: unknown) =>
          !cancelled && setError(e instanceof ApiError ? e.message : "Could not load the run."),
      )
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [runId, refreshKey]);

  return { run: run as (Run & { plans: RunWithPlans["plans"] }) | null, error, loading };
}

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Usage } from "@/lib/types";

/** Measured model usage from the server. Refreshes when `refreshKey` changes and every 10 s. */
export function useUsage(refreshKey: number) {
  const [usage, setUsage] = useState<Usage | null>(null);
  useEffect(() => {
    const load = () =>
      api
        .usage()
        .then(setUsage)
        .catch(() => setUsage(null));
    void load();
    const t = window.setInterval(load, 10000);
    return () => window.clearInterval(t);
  }, [refreshKey]);
  return usage;
}

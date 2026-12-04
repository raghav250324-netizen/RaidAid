import { useEffect, useState } from "react";
import { matchPath, useLocation } from "react-router-dom";

const KEY = "war-council:last-run";

const read = () => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null; // storage can be blocked: the rail then simply opens the empty states
  }
};

/** The run the player looked at last, so the rail can open the War Room and the Blueprint on it. */
export function useLastRun(): string | null {
  const { pathname } = useLocation();
  const [last, setLast] = useState<string | null>(read);
  useEffect(() => {
    const id =
      matchPath("/war-room/:runId", pathname)?.params.runId ??
      matchPath("/blueprint/:runId", pathname)?.params.runId;
    if (!id) return;
    setLast(id);
    try {
      localStorage.setItem(KEY, id);
    } catch {
      /* not remembered, nothing else breaks */
    }
  }, [pathname]);
  return last;
}

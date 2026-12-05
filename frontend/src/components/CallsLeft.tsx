import type { Usage } from "@/lib/types";

/** How many live model calls are left before a cap stops new ones, as counted by the server:
 * this server process (LLM_MAX_CALLS) and today (the Rules page). */
export function callsLeftText(usage: Usage): string {
  if (usage.replay_mode) return "Replay mode: recorded answers only, no live model calls.";
  const server = usage.remaining_live_calls ?? Math.max(0, usage.max_live_calls - usage.live_calls);
  const today = usage.remaining_calls_today;
  return `Model calls left: ${server} on this server${today === undefined ? "" : `, ${today} today`}.`;
}

export function CallsLeft({ usage }: { usage: Usage | null }) {
  if (!usage) return null;
  return <p className="text-xs text-muted-foreground">{callsLeftText(usage)}</p>;
}

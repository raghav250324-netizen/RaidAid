import type { AgentKey } from "./agents";
import { AGENT_BY_NAME } from "./agents";
import type { AgentEvent, Run, ScoutMap } from "./types";

export type AgentState = "idle" | "working" | "done" | "waiting" | "error" | "na";
export interface AgentStatus {
  state: AgentState;
  text: string;
}

const lastBy = (events: AgentEvent[], key: AgentKey) =>
  [...events].reverse().find((e) => AGENT_BY_NAME[e.agent] === key);

/** Roster status comes only from events (and the scout map), never from guesses. */
export function agentStatus(
  key: AgentKey,
  events: AgentEvent[],
  run: Run | null,
  scout: ScoutMap | null,
): AgentStatus {
  const kind = run?.kind ?? "battle";
  if (key === "scout") {
    if (kind === "village") return { state: "na", text: "Not used in village runs" };
    if (scout?.status === "confirmed")
      return { state: "done", text: `Map confirmed: ${scout.items.length} detections` };
    return { state: "idle", text: "Waiting for a screenshot" };
  }
  if (key === "strategist" && kind === "village")
    return { state: "na", text: "Not used in village runs" };
  if (key === "optimizer" && kind === "battle")
    return { state: "na", text: "Not used in battle runs" };

  const last = lastBy(events, key);
  if (!last) return { state: "idle", text: "Idle" };
  let status: AgentStatus;
  switch (last.type) {
    case "draft":
    case "revise":
    case "review":
      status = { state: "working", text: last.text };
      break;
    case "needs_human":
      status = { state: "waiting", text: "Waiting for you" };
      break;
    default:
      status = { state: "done", text: last.text };
  }
  if (status.state === "working" && run?.status === "failed")
    return { state: "error", text: "Stopped by an error" };
  return status;
}

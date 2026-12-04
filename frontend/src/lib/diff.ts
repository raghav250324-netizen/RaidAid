import type { AgentEvent, Plan } from "./types";

export interface Change {
  field: string;
  from: string;
  to: string;
}

const show = (v: unknown): string => {
  if (v === undefined || v === null || v === "") return "none";
  if (typeof v === "string" || typeof v === "number") return String(v);
  if (Array.isArray(v)) return `${v.length} item${v.length === 1 ? "" : "s"}`;
  return "changed";
};

/** Field-by-field difference between two plans, as "old -> new" chips. */
export function diffPlans(before: Plan, after: Plan): Change[] {
  const changes: Change[] = [];
  for (const field of Object.keys(after)) {
    if (field === "answers") continue;
    if (JSON.stringify(before[field]) !== JSON.stringify(after[field])) {
      changes.push({ field, from: summarize(before[field]), to: summarize(after[field]) });
    }
  }
  return changes;
}

// Short readable form: unit lists become "Barbarian x10, Archer x8".
function summarize(v: unknown): string {
  if (
    Array.isArray(v) &&
    v.every((x) => x && typeof x === "object" && "unit" in x && "count" in x)
  ) {
    return (
      (v as { unit: string; count: number }[]).map((x) => `${x.unit} x${x.count}`).join(", ") ||
      "none"
    );
  }
  return show(v);
}

function rankChanges(before: { key: string }[], after: { key: string }[]): Change[] {
  return after.flatMap((item, i) => {
    const old = before.findIndex((b) => b.key === item.key);
    return old === i
      ? []
      : [{ field: item.key, from: old < 0 ? "unranked" : `#${old + 1}`, to: `#${i + 1}` }];
  });
}

/** For each event id, the "old -> new" chips to show on it. Walks the events in order, tracking the current plan. */
export function changesByEvent(events: AgentEvent[]): Map<number, Change[]> {
  const out = new Map<number, Change[]>();
  let plan: Plan | null = null;
  let ranking: { key: string }[] | null = null;
  for (const e of events) {
    if (e.type === "plan") {
      const next = e.data.plan as Plan;
      if (plan) out.set(e.id, diffPlans(plan, next));
      plan = next;
    } else if (e.type === "override" && plan) {
      const field = e.data.field as string;
      const next: Plan = { ...plan, [field]: e.data.value };
      out.set(e.id, diffPlans(plan, next));
      plan = next;
    } else if (e.type === "ranking") {
      const next = e.data.ranking as { key: string }[];
      if (ranking) out.set(e.id, rankChanges(ranking, next));
      ranking = next;
    }
  }
  return out;
}

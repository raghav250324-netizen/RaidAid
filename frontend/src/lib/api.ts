// All requests go through /api (Vite strips the prefix and forwards to the backend on port 8000).
export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("Cannot reach the server. Is the backend running on port 8000?", 0);
  }
  if (!res.ok) {
    let message = `Something went wrong (${res.status}).`;
    try {
      const body = (await res.json()) as { detail?: unknown } | null;
      if (typeof body?.detail === "string") message = body.detail;
      else if (Array.isArray(body?.detail)) message = "Some of the values sent are not valid.";
    } catch {
      /* keep the generic message: never show raw server output */
    }
    throw new ApiError(message, res.status);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body),
});

import type {
  AgentEvent,
  ArmyOptions,
  Attacker,
  Benchmark,
  NotMeasured,
  DefenseMove,
  Overlays,
  Plan,
  ReplanCard,
  Run,
  ScoutItem,
  ScoutMap,
  Usage,
  Vulnerability,
  WarTargets,
  PlayerRules,
  RulesPayload,
} from "./types";

export const api = {
  labels: () => request<{ labels: string[] }>("/scout/labels"),
  createScout: (image: File, townHall: number) =>
    request<ScoutMap>(`/scout?town_hall=${townHall}`, { method: "POST", body: image }),
  scout: (id: string) => request<ScoutMap>(`/scout/${id}`),
  confirmScout: (id: string, items: ScoutItem[]) =>
    request<ScoutMap>(`/scout/${id}`, json("PUT", { items })),
  // Saves the edits as a draft: the server recomputes side counts and entry zones.
  saveDraft: (id: string, items: ScoutItem[]) =>
    request<ScoutMap>(`/scout/${id}?confirm=false`, json("PUT", { items })),
  overlays: (id: string) => request<Overlays>(`/scout/${id}/overlays`),
  vulnerability: (id: string) => request<Vulnerability>(`/scout/${id}/vulnerability`),
  roastMoves: (id: string) =>
    request<{ moves: DefenseMove[]; dropped: number; replayed: boolean }>(
      `/scout/${id}/roast-moves`,
      json("POST"),
    ),
  /** Start the battle council. `attacker` is a player tag (or `{ player_tag }`) or `{ army }` typed by the player;
   * with `autoScript` the attack script is written as soon as the plan is accepted. */
  startBattle: (scoutId: string, attacker: string | Attacker, roast = false, autoScript = false) =>
    request<{ run_id: string }>(
      "/runs/battle",
      json("POST", {
        scout_id: scoutId,
        ...(typeof attacker === "string" ? { player_tag: attacker } : attacker),
        roast,
        ...(autoScript ? { auto_script: true } : {}),
      }),
    ),
  armyOptions: (townHall: number) => request<ArmyOptions>(`/army/options?town_hall=${townHall}`),
  run: (id: string) => request<Run & { plans: { round: number; plan: Plan }[] }>(`/runs/${id}`),
  events: (id: string) => request<AgentEvent[]>(`/runs/${id}/events`),
  pause: (id: string) => request<unknown>(`/runs/${id}/pause`, json("POST")),
  resume: (id: string) => request<unknown>(`/runs/${id}/resume`, json("POST")),
  decide: (id: string, decision: "accept" | "reject", note = "") =>
    request<unknown>(`/runs/${id}/resume`, json("POST", { decision, note })),
  override: (id: string, field: string, value: unknown, note: string) =>
    request<unknown>(`/runs/${id}/override`, json("POST", { field, value, note })),
  replan: (
    id: string,
    body: {
      surprise: string;
      custom_text: string;
      used_so_far: {
        spells: { unit: string; count: number }[];
        heroes_dead: string[];
        seconds_elapsed: number | null;
      };
    },
  ) => request<ReplanCard>(`/runs/${id}/replan`, json("POST", body)),
  warTargets: (clanTag: string) =>
    request<WarTargets>(`/clan/${encodeURIComponent(clanTag)}/war/targets`),
  startVillage: (
    playerTag: string,
    clanTag: string,
    loot?: { gold: number | null; elixir: number | null; dark_elixir: number | null },
  ) =>
    request<{ run_id: string }>(
      "/runs/village",
      json("POST", { player_tag: playerTag, clan_tag: clanTag, loot }),
    ),
  importVillage: (exportJson: string) =>
    request<{
      player_tag: string;
      town_hall: number;
      builders: number | null;
      heroes: number;
      units: number;
      lab_idle: boolean;
      unknown: string[];
    }>("/village/import", { method: "POST", body: exportJson }),
  setConstraints: (id: string, pin: string[], veto: string[]) =>
    request<unknown>(`/runs/${id}/constraints`, json("POST", { pin, veto })),
  startScript: (id: string) =>
    request<{ script_status: string }>(`/runs/${id}/script`, json("POST")),
  screenshotUrl: (scoutId: string) => `/api/scout/${scoutId}/image`,
  rules: () => request<RulesPayload>("/rules"),
  saveRules: (rules: PlayerRules) => request<RulesPayload>("/rules", json("PUT", rules)),
  usage: () => request<Usage>("/usage"),
  benchmark: () => request<Benchmark | NotMeasured>("/benchmark"),
};

import type { AgentEvent, AttackScript, Run, ScoutItem, Usage } from "@/lib/types";

// Small hand-written fixtures. They are labelled test data and never shown in the app.

export const event = (over: Partial<AgentEvent> = {}): AgentEvent => ({
  id: 1,
  run_id: "r1",
  agent: "Base Scout",
  type: "message",
  text: "Scouted the base.",
  data: {},
  created_at: "2030-01-01T10:00:00Z",
  ...over,
});

export const usage = (over: Partial<Usage> = {}): Usage => ({
  live_calls: 3,
  replayed_calls: 1,
  input_tokens: 1200,
  output_tokens: 300,
  max_live_calls: 10,
  replay_mode: false,
  ...over,
});

export const items: ScoutItem[] = [
  { id: "b1", label: "Air Defense", box_2d: [100, 100, 200, 200], confidence: 0.9 },
  { id: "b2", label: "Inferno Tower", box_2d: [400, 400, 500, 500], confidence: 0.8 },
];

export const script: AttackScript = {
  entry: { side: "9", reason: "Test.", scores: [], rule: "Test rule." },
  waves: [],
  spells: [],
  heroes: [],
  siege: null,
  clan_castle: null,
  trap_zones: [],
  timeline: [
    {
      second: 5,
      kind: "troop",
      text: "Deploy 10 Giant at (100, 100).",
      why: "Funnel.",
      ref: "w1",
      box_ids: ["b1"],
      estimated: false,
    },
  ],
  duration_s: 30,
  image_size: [1000, 1000],
  tile_px: null,
  air_army: false,
  notes: [],
};

/** A run with only the fields a test cares about; the rest of Run is optional anyway. */
export const run = (over: Partial<Run> = {}): Run => ({
  id: "r1",
  kind: "battle",
  status: "running",
  round: 1,
  ...over,
});

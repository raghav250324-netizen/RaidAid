export type Side = "12" | "3" | "6" | "9";

export interface ScoutItem {
  id: string;
  label: string;
  box_2d: [number, number, number, number]; // [ymin, xmin, ymax, xmax] on a 0-1000 scale
  confidence: number;
  level?: number | null; // only ever typed by the player; null/undefined = Unknown
  side?: Side | null;
}

export interface Ring {
  id: string;
  label: string;
  center_px: [number, number];
  kind: "ground" | "air" | null;
  status: "ok" | "range unknown";
  radius_px: number | null;
  radius_tiles: number | null;
  reason?: string;
}

export interface SpellSpot {
  center_px: [number, number];
  radius_px: number;
  covered_ids: string[];
  count: number;
  priority_score: number;
}

export interface Overlays {
  approximate: boolean;
  image_size: [number, number];
  tile_px: number | null;
  rings: Ring[];
  spell_spots: Record<string, { radius_tiles: number | null; spots: SpellSpot[] }>;
  spell_priority: string[];
  notes: string[];
}

export interface SideCount {
  total: number;
  by_label: Record<string, number>;
}

export interface WeakPoint {
  title: string;
  entry_zone: Side;
  reason: string;
  box_ids: string[];
  cited_counts: { side: string; total: number }[];
}

export interface ScoutFlag {
  type: string;
  label?: string;
  count?: number;
  limit?: number;
  message?: string;
}

export interface ScoutMap {
  id: string;
  status: "draft" | "confirmed";
  town_hall: number;
  items: ScoutItem[];
  side_counts: Record<string, SideCount>;
  weak_points: WeakPoint[];
  flags: ScoutFlag[];
  replayed: boolean;
  cached?: boolean;
}

export type RunStatus =
  | "running"
  | "paused"
  | "awaiting_human"
  | "approved"
  | "accepted_with_issues"
  | "rejected"
  | "failed";

export interface Objection {
  id: string;
  severity: "high" | "medium" | "low";
  text: string;
  target_field: string;
}

export interface ValidatorError {
  field: string;
  text: string;
}

export interface Conflict {
  id: string;
  type: string;
  item: string;
  detail: string;
  battle_plan_field: string;
  lane: string;
}

export interface ConflictNote {
  conflict_id: string;
  explanation: string;
  change: "battle_plan" | "village_plan";
  suggestion: string;
}

export type Plan = Record<string, unknown>;

export interface Run {
  id: string;
  kind?: "battle" | "village";
  status: RunStatus;
  round: number;
  scout_id?: string | null;
  player_tag?: string;
  player_name?: string;
  clan_tag?: string;
  town_hall?: number;
  plan?: Plan;
  ranking?: { key: string; reason: string }[];
  schedule?: { war_windows?: { start: string; end: string; state: string }[] };
  objections?: Objection[];
  validator_errors?: ValidatorError[];
  verdict?: string;
  briefing?: string[] | null;
  pending_question?: { message: string; unresolved: string[] } | null;
  conflicts?: Conflict[];
  conflict_notes?: ConflictNote[];
  error?: string;
  replayed?: boolean;
  war_note?: string;
  pause_requested?: boolean;
}

export interface AgentEvent {
  id: number;
  run_id: string;
  agent: string;
  type: string;
  text: string;
  data: Record<string, unknown>;
  created_at: string;
}

export interface Usage {
  live_calls: number;
  replayed_calls: number;
  input_tokens: number;
  output_tokens: number;
  max_live_calls: number;
  replay_mode: boolean;
}


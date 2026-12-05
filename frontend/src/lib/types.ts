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
  threats: Record<string, string[]>;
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
  player_tag?: string | null;
  player_name?: string;
  army_source?: "api" | "typed" | null; // where the attacker's army came from
  auto_script?: boolean; // the attack script is written as soon as the plan is accepted
  clan_tag?: string;
  town_hall?: number;
  plan?: Plan;
  ranking?: { key: string; reason: string }[];
  schedule?: VillageSchedule;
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
  rules_check?: RulesCheck;
  usage?: {
    live_calls: number;
    replayed_calls: number;
    input_tokens: number;
    output_tokens: number;
  };
  budget_stop?: { kind: string; message: string } | null;
  war_source?: string | null;
  data_replay?: boolean;
  callouts?: Callout[];
  progression_briefing?: string[];
  constraints?: { pin: string[]; veto: string[] } | null;
  script?: AttackScript | null;
  script_status?: "running" | "approved" | "accepted_with_issues" | "failed" | null;
  script_rounds?: ScriptRound[];
  script_error?: string | null;
  script_warnings?: string[];
  risk?: Risk | null;
  risk_before?: Risk | null;
  what_if?: { field: string; value: unknown } | null;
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
  remaining_live_calls?: number;
  remaining_calls_today?: number;
  replay_mode: boolean;
  blocked?: boolean;
  blocked_reason?: string | null;
  budget?: BudgetInfo;
  estimated_cost?: { amount: number; currency: string } | null;
}
// ---- a typed army (GET /army/options, POST /runs/battle with "army") ----
export interface ArmyOption {
  name: string;
  housing_space: number | null;
  unlock_town_hall: number;
}
export interface ArmyOptions {
  town_hall: number;
  max_town_hall: number;
  troops: ArmyOption[];
  sieges: ArmyOption[];
  spells: ArmyOption[];
  heroes: { name: string; max_level: number | null }[];
  army_capacity: number | null; // null = not in the game data
  spell_capacity: number | null;
  notes: string[];
}
export interface TypedArmy {
  town_hall: number;
  troops: { name: string; count: number }[];
  spells: { name: string; count: number }[];
  heroes: { name: string; level: number | null }[];
  siege_machine: string;
}
/** Who attacks: a player tag (army read from the API) or a typed army. */
export type Attacker = { player_tag: string } | { army: TypedArmy };

export interface BudgetInfo {
  max_calls_per_run: number;
  max_tokens_per_run: number;
  max_calls_per_day: number;
  calls_today: number;
}

// ---- Judge view (demo_pack/benchmark.json, written by scripts/benchmark.py) ----
export interface LabelMetrics {
  found: number;
  missed: number;
  extra: number;
  precision: number | null;
  recall: number | null;
}
export interface UsageCounts {
  live_calls: number;
  replayed_calls: number;
  input_tokens: number;
  output_tokens: number;
}
export interface LoopRound {
  round: number;
  errors: ValidatorError[];
  objections: Objection[];
  verdict: string | null;
  changed_fields: string[];
}
export interface BenchmarkRun {
  error?: string;
  detection: { per_label: Record<string, LabelMetrics>; total: LabelMetrics };
  latency_s: number;
  usage: UsageCounts;
  plan: null | {
    validator_errors: number;
    by_category?: Record<string, number>;
    first_draft_errors?: Record<string, number> | null;
    validator_repairs?: number;
    status?: string;
    rounds?: LoopRound[];
  };
}
/** What GET /benchmark answers (200) before scripts/benchmark.py has been run. */
export interface NotMeasured {
  status: "not_measured";
  command: string;
}
export const isNotMeasured = (b: Benchmark | NotMeasured): b is NotMeasured =>
  "status" in b && b.status === "not_measured";
export interface Benchmark {
  generated_at: string;
  mode: "live" | "replay";
  note: string;
  village_source: string;
  skipped: { name: string; reason: string }[];
  images: {
    name: string;
    town_hall: number;
    truth_items: number;
    approaches: Record<string, BenchmarkRun>;
  }[];
  summary: Record<
    string,
    {
      images: number;
      detection: { total: LabelMetrics };
      latency_s: number;
      usage: UsageCounts;
      plans: number;
      validator_errors: number;
    }
  >;
}

// ---- Risk score and re-planner ----
export interface RiskFactor {
  id: string;
  label: string;
  rule: string;
  points: number;
  max: number;
  value: string;
  detail: string;
  unknown: boolean;
}
export interface Risk {
  level: "Low" | "Medium" | "High";
  points: number;
  max_points: number;
  bands: Record<string, string>;
  factors: RiskFactor[];
  disclaimer: string;
}
export interface ReplanCard {
  surprise: string;
  surprise_text: string;
  summary: string;
  actions: { text: string; spell: string; hero: string; box_id: string }[];
  remaining_spells: { unit: string; count: number }[];
  remaining_heroes: string[];
  validator_errors: ValidatorError[];
  objections: Objection[];
  verdict: string;
  replayed: boolean;
}

// ---- Roast My Base ----
export interface VulnerabilityFactor {
  id: string;
  label: string;
  formula: string;
  vulnerability: number | null;
  value: string;
  detail: string;
  unknown: boolean;
}
export interface Vulnerability {
  score: number | null;
  level: "Low" | "Medium" | "High" | null;
  factors: VulnerabilityFactor[];
  measured_factors: number;
  key_defenses: number;
  disclaimer: string;
  bands: Record<string, string>;
}
export interface DefenseMove {
  text: string;
  box_ids: string[];
  reason: string;
}

// ---- Clan war target matcher ----
export interface WarPlayer {
  tag: string;
  name: string;
  town_hall: number;
  map_position: number;
  heroes?: { name: string; level: number }[] | null;
}
export interface TargetAssignment {
  member: WarPlayer;
  enemy: WarPlayer;
  score: number;
  components: {
    th_diff: number;
    th_points: number;
    hero_points: number | null;
    hero_detail: { hero: string; level: number; max_at_enemy_th: number }[];
  };
  reason: string;
  weak: boolean;
  critic_flag: string | null;
}
export interface WarTargets {
  war: { state: string; is_cwl: boolean; team_size: number };
  rules: Record<string, string>;
  assignments: TargetAssignment[];
  unassigned: { member: WarPlayer; reason: string }[];
  critic: {
    status: "ok" | "skipped" | "unavailable";
    reason: string;
    flags: { member_tag: string; reason: string }[];
  };
  profiles: { cached: number; fetched: number; unknown: number };
}

// ---- Attack Script (run.script) ----
export interface Pt {
  x: number;
  y: number;
}
export interface Trigger {
  at_second: number;
  when: string;
  when_box_id: string;
}
export interface ScriptWave {
  id: string;
  second: number;
  units: { unit: string; count: number; level: number | null }[];
  deploy_points: Pt[];
  target_box_ids: string[];
  purpose: "funnel" | "main_push" | "core" | "cleanup";
  reason: string;
}
export interface ScriptSpell {
  id: string;
  spell: string;
  target_point: Pt | null;
  target_box_ids: string[];
  trigger: Trigger;
  reason: string;
  radius_tiles: number | null;
  radius_px: number | null;
}
export interface ScriptHero {
  id: string;
  hero: string;
  level: number | null;
  equipment: { name: string; level: number }[] | null; // null = Unknown
  deploy_second: number;
  deploy_point: Pt;
  target_box_ids: string[];
  ability: Trigger;
  ability_reason: string;
  path: [number, number][];
}
export interface ScriptRelease {
  id: string;
  second: number;
  point: Pt;
  reason: string;
  machine?: string;
  request?: { unit: string; count: number }[];
}
export interface TrapZone {
  id: string;
  kind: "gap" | "air_ring" | "town_hall" | "funnel";
  guess: string;
  basis: string;
  polygon: [number, number][];
  hole: [number, number][] | null;
  label: string;
}
export interface TimelineStep {
  second: number;
  kind: "troop" | "spell" | "hero" | "ability" | "siege" | "castle";
  text: string;
  why: string;
  ref: string;
  box_ids: string[];
  estimated: boolean;
  /** The exact points on the 0-1000 scale (shown in the Judge view; `text` uses words). */
  coords?: string;
}
export interface AttackScript {
  entry: {
    side: Side;
    reason: string;
    scores: { side: Side; total: number; score: number }[];
    rule: string;
  };
  waves: ScriptWave[];
  spells: ScriptSpell[];
  heroes: ScriptHero[];
  siege: ScriptRelease | null;
  clan_castle: ScriptRelease | null;
  trap_zones: TrapZone[];
  timeline: TimelineStep[];
  duration_s: number;
  image_size: [number, number];
  tile_px: number | null;
  air_army: boolean;
  notes: string[];
}
export interface ScriptRound {
  round: number;
  errors: ValidatorError[];
  objections: Objection[];
  verdict: string | null;
  changed_fields: string[];
}

// ---- Village plan (run.schedule and friends) ----
export interface ScheduleJob {
  key: string;
  item: string;
  from_level: number;
  to_level: number;
  start: string;
  end: string;
  hours: number | null;
  cost: { resource: string; amount: number } | null;
  existing: boolean;
}
export interface ScheduleLane {
  id: string;
  kind: "hero" | "lab" | "builder";
  name: string;
  jobs: ScheduleJob[];
  idle_gaps: { start: string; end: string; reason: string }[];
  idle_hours: number;
}
export interface VillageSchedule {
  now: string;
  horizon_end: string;
  war_windows: { start: string; end: string; state: string; source?: string }[];
  lanes: ScheduleLane[];
  unknowns: string[];
  assumptions: string[];
  skipped: { item: string; reason: string }[];
  rule_checks: { rule: string; ok: boolean | null; detail: string }[];
}
export interface Callout {
  kind: string;
  severity: "info" | "warning" | "unknown";
  text: string;
}

// ---- Rules, rules check, budget stop ----
export interface PlayerRules {
  priority_mode: "offense" | "defense" | "balanced";
  heroes_ready_hours_before_war: number;
  max_calls_per_run: number;
  max_tokens_per_run: number;
  max_calls_per_day: number;
}
export interface RulesPayload {
  rules: PlayerRules;
  modes: string[];
  labels: Record<string, string>;
  limits: Record<string, [number, number]>;
  price_table_set: boolean;
}
export interface RuleResult {
  rule: string;
  label: string;
  status: "passed" | "blocked" | "unknown" | "na";
  detail: string;
}
export interface RulesCheck {
  status: "passed" | "blocked" | "unknown";
  rules: RuleResult[];
}

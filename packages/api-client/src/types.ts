// Hand-written types for the current API (services/api/app/main.py, app 0.2.0).
// TEMPORARY: replace with the types M1-02 generates into packages/shared-types from /openapi.json.
// Keep field names identical to the JSON the API returns.

export type Provenance = "published" | "derived" | "assumption" | "missing";
export type Decision = "interested" | "maybe" | "no";
export type Unit = "per_purchase" | "per_month" | "one_time";
export type Channel = "online" | "delivery" | "store" | "any";
export type Area = "mix" | "urban" | "rural";
export type Engine = "auto" | "llm" | "rules";

export interface ScenarioInput {
  name: string;
  price: number;
  discount_pct?: number;
  channel?: Channel | null;
  reference_price?: number | null;
  message?: string;
}

export interface StudyInput {
  product: string;
  business_question?: string;
  category: string;
  governorate: string;
  area: Area;
  city?: string;
  notes?: string;
  price_a: number;
  price_b: number;
  unit: Unit;
  purchases_per_month: number;
  channel: Channel;
  reference_price?: number | null;
  n: number;
  rounds: number;
  scenarios: ScenarioInput[];
  repeats?: number;
  conversion_rate?: number;
  engine: Engine;
  seed: number;
}

export interface Fact {
  key: string;
  label: string;
  value: string;
  status: Provenance;
  source: string;
}

export interface Persona {
  id: string;
  name: string; // synthetic name
  gender: "male" | "female";
  age: number;
  gov: string;
  gov_name: string;
  stratum: string;
  urban: boolean;
  place: string;
  hh_size: number;
  children: number;
  hh_exp_now: number;
  cat_budget: number;
  quintile: number;
  food_insecure: boolean;
  internet: boolean;
  online_daily: boolean;
  news: string;
  occupation: string;
  employed: boolean;
  facts: Fact[];
  friends: string[];
  [k: string]: unknown;
}

export interface RunDataRow {
  fact: string;
  value: string | number;
  status: Provenance;
  source: string;
  url?: string;
}

export interface PopulationCheck {
  metric: string;
  sample: number;
  target: number;
  source: string;
}

export interface Measure {
  value: number | null;
  status: Provenance;
  method: string;
}

export interface SegmentRow {
  segment: string;
  n: number;
  /** @deprecated Means stated intent (intent >= 4); read stated_intent_pct, falling back to this. */
  interested_pct: number;
  /** Stated intent in the segment: intent >= 4 of 5, percent. */
  stated_intent_pct?: number;
  /** Interest in the segment (engine definition), percent; null when not computed. */
  interest_pct?: number | null;
  avg_intent: number;
}

export interface Quote {
  agent_id: string;
  name: string;
  text: string;
  who: string;
}

export interface HerdingRound {
  round: number;
  intent_std: number;
  raw_std: number;
  /** @deprecated Means stated intent (intent >= 4); read stated_intent_pct, falling back to this. */
  interested_pct: number;
  /** Stated intent this round: intent >= 4 of 5, percent. */
  stated_intent_pct?: number;
  /** Interest this round (engine definition), percent; null when not computed. */
  interest_pct?: number | null;
}

export interface Reaction {
  agent_id: string;
  round: number;
  decision: Decision;
  intent: number;
  wtp_egp: number;
  reason: string;
  objection: string;
  shares_with_friends: boolean;
  influenced_by: string[];
  /** Behaviour-model scores, when the engine records them (interest in 0..1). */
  scores?: { interest?: number | null; [k: string]: unknown };
}

export interface Switch {
  agent_id: string;
  name: string;
  from: Decision;
  to: Decision;
  reason: string;
  influenced_by: string[];
}

export interface Summary {
  n: number;
  measures: {
    interest_pct: Measure;
    stated_intent_pct: Measure;
    modelled_conversion_pct: Measure;
    actual_purchases: Measure;
  };
  interested_ci: [number, number];
  first: Record<Decision, number>;
  final: Record<Decision, number>;
  avg_intent: number;
  median_wtp: number;
  segments: Record<string, SegmentRow[]>;
  price_curve: { price: number; accept_pct: number }[];
  objections: { key: string; label: string; count: number; pct: number }[];
  transitions: { from: Decision; to: Decision; count: number }[];
  switched: Switch[];
  quotes: Record<Decision, Quote[]>;
  herding: { per_round: HerdingRound[]; diversity_drop_pct: number; flag: boolean; method: string };
  stability: { runs: number; values: number[]; mean: number; sd: number; min: number; max: number };
  confidence: { label: string; points: number; reasons: string[]; rubric: string };
}

export interface Brief {
  scenario_id: string;
  scenario_name: string;
  is_baseline: boolean;
  product: string;
  category: string;
  category_label: string;
  city: string;
  unit: Unit;
  purchases_per_month: number;
  channel: Channel;
  reference_price: number | null;
  list_price: number;
  discount_pct: number;
  price: number;
  message: string;
  conversion_rate: number;
  changed_variables: Record<string, unknown>;
  [k: string]: unknown;
}

export interface Variant {
  brief: Brief;
  summary: Summary;
  rounds: Record<string, Reaction>[]; // rounds[r][agent_id]
}

export interface Meta {
  llm_available: boolean;
  model: string;
  governorates: { key: string; name: string; name_ar: string }[];
  categories: { key: string; label: string; label_ar: string }[];
  units: { key: Unit; label: string }[];
  channels: { key: Channel; label: string }[];
  max_agents: number;
  herding: { lambda: number; max_step: number };
  inflators: Record<string, number>;
  /** Study runs apply the creative assessment to scenario messages (a message can change stated intent). Absent = false. */
  message_scoring?: boolean;
  /** The creative comparison API is available (Creative Studio). Absent = false. */
  creative_available?: boolean;
  /** Engines the creative comparison accepts: ["rules"], plus "llm" when credentials are set. */
  creative_engines?: ("rules" | "llm")[];
  /** Public demo limits (absent outside the public demo). */
  public_demo?: boolean;
  public_demo_limits?: { max_creatives?: number; max_n?: number };
}

export interface Run {
  run_id?: number;
  study: StudyInput;
  engine: "llm" | "rules";
  seconds: number;
  personas: Persona[];
  population_check: PopulationCheck[];
  run_data: RunDataRow[];
  variants: Variant[];
  recommendations: string[];
  llm_calls: number;
  llm_fallbacks: number;
  llm_first_error: string | null;
  model: string | null;
  versions: Record<string, string | number>;
  meta?: Meta;
}

export interface RunListItem {
  id: number;
  created: number;
  title: string;
}

// ---- Creative comparison (API v1, contract owned by the backend issue for /api/v1/creative/compare).
// Hand-written until the generated shared types include it; then re-export those instead.

export interface CreativeInput {
  id?: string;
  name: string;
  message: string;
  slogan?: string;
  brand_name?: string;
  product_description?: string;
  image_upload_id?: string;
  storyboard?: unknown;
}

export interface CreativeOffer {
  product: string; category: string; price: number; unit?: Unit; purchases_per_month?: number;
  channel?: string; discount_pct?: number; message?: string; notes?: string;
}

export interface CreativeCompareRequest {
  offer: CreativeOffer;
  audience: { governorate?: string; area?: string; [k: string]: unknown };
  sample_size: number;
  creatives: CreativeInput[];
  engine?: "auto" | "rules" | "llm";
  rounds?: number;
  repeats?: number;
  exposures?: number;
  seed?: number;
  study_id?: string | null;
}

export type CreativeDimension = "clarity" | "comprehension" | "language_ambiguity" | "relevance" | "credibility"
  | "emotional_appeal" | "differentiation" | "purchase_motivation" | "memorability_proxy";

export interface CreativeSegmentRow { segment: string; n: number; stated_intent_pct: number; ci: number[]; comprehension: number; supported: boolean }

export interface CreativeRow {
  creative_id: string;
  scenario_id?: string;
  name: string;
  rank: number;
  dimensions: Record<CreativeDimension, number>;
  dimensions_status?: "assumption";
  stated_intent_pct: number;
  ci: number[];
  interest_pct: number;
  vs_baseline: null | { diff_pts: number; lower_pts: number; upper_pts: number; method: string;
    repeat_diffs_pts: number[]; consistent_direction_pct: number; clear: boolean };
  top_objection: string | null;
  confusing_phrases: { phrase: string; why: string }[];
  interpretations: { positive: string[]; negative: string[] };
  suggestions: { original: string | null; suggested: string | null; reason: string | null }[];
  method_key: "heuristic" | "llm_observations+rubric" | string;
  limitations: string[];
  fatigue_curve: { exposures: number; retained: number }[];
  confidence: { label: string; rubric: string; reasons: string[]; [k: string]: unknown };
  segments: Record<string, CreativeSegmentRow[]>;
}

export interface CreativeComparison {
  creatives: CreativeRow[];
  best: string;
  clear_difference: boolean;
  summary: string;
  segment_differences: Record<string, { segment: string; best: number; other: string; other_pct: number; diff_pts: number }[]>;
  exposures: number;
  comparison: Record<string, unknown>;
  versions: Record<string, unknown>;
  status: "simulated";
  method: string;
  limitations: string[];
  sample_size?: number;
  seed?: number;
}

export interface CreativeJob {
  id: string;
  status: "queued" | "running" | "completed" | "failed";
  request: CreativeCompareRequest;
  engine_used: "rules" | "llm" | null;
  guardrail: { decision: string; findings: { reason: string; [k: string]: unknown }[]; requires_human_review: boolean };
  result: CreativeComparison | null;
  error: { type: string; message: string; retryable: boolean } | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  simulated: boolean;
}

export interface UploadInfo { id: string; media_type: string; bytes: number; sha256: string }

// ---- One run identity across the app (contract of GET /api/v1/runs, owned by the backend list issue).

/** A run reference: a v1 run id ("run-..."), or a legacy integer id as a digit string. null means the cached demo run. */
export type RunRef = string;

/** One row of GET /api/v1/runs (newest first). Fields an older API cannot give are null. */
export interface RunListEntry {
  id: RunRef;
  legacy_run_id: number | null;
  study_id: string | null;
  study_title: string | null;
  title: string;
  product: string | null;
  status: "queued" | "running" | "paused" | "completed" | "failed" | "cancelled";
  engine: "rules" | "llm" | null;
  sample_size: number | null;
  rounds: number | null;
  seed: number | null;
  scenario_ids: string[];
  scenario_names: string[];
  created_at: string;
  completed_at: string | null;
  error: { type: string; message: string; retryable: boolean } | null;
  simulated: boolean;
}

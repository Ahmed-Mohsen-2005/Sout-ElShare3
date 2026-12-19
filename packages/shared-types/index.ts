// Generated from services/api/app/schemas (schema version 1.0.0). Do not edit by hand.
// Regenerate: python -m services.api.app.schemas.export

export const SCHEMA_VERSION = "1.0.0";

export interface AbuseReport {
  resource_type: "study" | "run" | "report" | "other";
  resource_id?: string | null;
  reason: "political_manipulation" | "discrimination" | "impersonation" | "harmful_content" | "privacy" | "other";
  details: string;
  id: string;
  organization_id: string;
  reporter_id: string;
  status?: "open" | "reviewed" | "closed";
  created_at: string;
}

export interface AbuseReportCreate {
  resource_type: "study" | "run" | "report" | "other";
  resource_id?: string | null;
  reason: "political_manipulation" | "discrimination" | "impersonation" | "harmful_content" | "privacy" | "other";
  details: string;
}

export interface AgentReaction {
  id: string;
  run_id: string;
  scenario_id: string;
  persona_id: string;
  /** 0 = first reaction, 1+ = word-of-mouth rounds */
  round_number: number;
  /** Repeated-run index (different behavioural seed) */
  repeat?: number;
  structured_response: StructuredResponse;
  /** Reasoning summary in Egyptian Arabic; language only, not evidence */
  generated_explanation: string;
  explanation_engine: "llm" | "rules";
  /** e.g. 'rules fallback (RateLimitError)', 'herding control overruled the model' */
  evidence_flags?: string[];
}

export interface AgentSnapshot {
  persona_id: string;
  decision: string;
  intent: number;
  objections: string[];
  reason: string;
  influenced_by: string[];
}

/** One stored metric. Every chart value is one of these, with its interval and method. */
export interface AnalysisResult {
  id: string;
  run_id: string;
  scenario_id?: string | null;
  /** e.g. 'stated_intent_pct', 'median_wtp_egp', 'accept_pct@10' */
  metric_name: string;
  /** 'all' or 'Dimension=Value', e.g. 'Area=Urban' */
  segment_key?: string;
  metric_value?: number | null;
  unit?: "pct" | "egp" | "score" | "count";
  /** Agents behind the value */
  n: number;
  uncertainty?: Interval | null;
  method: string;
  status?: "published" | "derived" | "assumption" | "missing";
}

export interface ApiKeyCreate {
  name: string;
  role?: "viewer" | "analyst";
}

export interface ApiKeyCreated {
  id: string;
  name: string;
  prefix: string;
  role: string;
  created_at: string;
  last_used_at?: string | null;
  revoked_at?: string | null;
  /** Shown once. Send as 'Authorization: Bearer <key>' or 'X-API-Key: <key>' */
  key: string;
}

export interface ApiKeyInfo {
  id: string;
  name: string;
  prefix: string;
  role: string;
  created_at: string;
  last_used_at?: string | null;
  revoked_at?: string | null;
}

export interface ApproveRequest {
  approved_by?: string | null;
  /** Required when the brief was flagged for human review (M1-17) */
  review_acknowledged?: boolean;
}

export interface AudienceCreate {
  name?: string | null;
  filters?: AudienceFilters;
  target_sample_size?: number;
}

export interface AudienceDefinition {
  id: string;
  study_id: string;
  name?: string | null;
  filters: AudienceFilters;
  /** Dataset name -> version or checksum (data/registry.yaml) */
  source_versions?: Record<string, string>;
  /** e.g. 'aggregate calibrated selection (fallback)' or 'HIECS survey weights' */
  weighting_method: string;
  target_sample_size: number;
  /** e.g. too few source records for this governorate */
  coverage_warnings?: string[];
  assumptions?: ProvenancedValue[];
}

/** Only filters the source data supports (M2-05). Unsupported ones are rejected, not approximated. */
export interface AudienceFilters {
  /** Governorate key or 'egypt' (population-weighted) */
  governorate?: string;
  area?: "mix" | "urban" | "rural";
  age_min?: number | null;
  age_max?: number | null;
  gender?: "female" | "male" | null;
  /** 1 (poorest) to 5; empty = all */
  expenditure_quintiles?: number[];
  household_size_min?: number | null;
  household_size_max?: number | null;
  employment?: string[];
  education?: string[];
}

export interface AuditEvent {
  id: string;
  organization_id: string;
  user_id: string;
  /** e.g. 'study.approve', 'run.cancel', 'report.download' */
  action: string;
  resource_type: string;
  resource_id: string;
  timestamp: string;
  metadata?: Record<string, unknown>;
}

export interface Benchmark {
  id: string;
  /** e.g. 'Arab Barometer Wave VII Egypt, v<checksum>' */
  dataset_version: string;
  /** Variable name in the source codebook */
  question_id: string;
  question_text: string;
  question_type: "binary" | "categorical" | "ordinal" | "numeric";
  answer_options?: string[];
  benchmark_split?: "holdout" | "train" | "validation";
  used_in_persona_construction?: false;
  /** Weighted share per answer option */
  observed_distribution: Record<string, number>;
  /** 'Dimension=Value' -> distribution */
  subgroup_distributions?: Record<string, Record<string, number>>;
  weighted?: boolean;
  /** Metric chosen for this question type, e.g. 'MAE in points' */
  evaluation_method: string;
  source: string;
  url?: string | null;
}

export interface BriefRequest {
  /** The idea in Egyptian Arabic, English or Franco-Arabic */
  text: string;
}

export interface BriefResult {
  /** Every field is editable; missing_information blocks approval */
  brief: StudyBrief;
  /** Tokens, cost and prompt version when an LLM was used */
  llm_usage?: Record<string, unknown> | null;
}

export interface Comment {
  resource_type: "study" | "run" | "report";
  resource_id: string;
  body: string;
  parent_id?: string | null;
  id: string;
  organization_id: string;
  user_id: string;
  resolved?: boolean;
  created_at: string;
}

export interface CommentCreate {
  resource_type: "study" | "run" | "report";
  resource_id: string;
  body: string;
  parent_id?: string | null;
}

/** Output of the confidence rubric (docs/methodology/confidence.md). Labels are computed, never hard-coded. */
export interface ConfidenceAssessment {
  label: "higher" | "moderate" | "low";
  points: number;
  /** '+ ...' for checks passed, '- ...' for checks failed */
  reasons: string[];
  /** Rubric version, e.g. 'v1' */
  rubric: string;
  /** Points available, so `points` reads as a fraction */
  of?: number | null;
  /** What was scored: 'scenario', 'segment' or 'question' */
  level?: string | null;
  /** Each rubric check: whether it passed, and why */
  checks?: Record<string, unknown> | null;
  /** Cap the evidence puts on the label, with its reason */
  ceiling?: Record<string, unknown> | null;
}

export interface CostEstimate {
  llm_calls: number;
  cost_usd?: number | null;
  minutes?: number | null;
  /** How the estimate was computed, e.g. 'agents x (rounds+1) x scenarios x repeats' */
  method: string;
}

/** Per-run LLM usage (M1-10). Zero calls on the rules engine. */
export interface CostMetadata {
  llm_calls?: number;
  /** Calls that failed and fell back to the rules engine */
  llm_fallbacks?: number;
  input_tokens?: number;
  output_tokens?: number;
  /** null until computed from the provider price table */
  cost_usd?: number | null;
  latency_ms_total?: number | null;
  first_error?: string | null;
}

export interface CouncilEvidence {
  fact: string;
  value: unknown;
  /** Scenario the fact was read from */
  ref?: string | null;
}

/** One analytical lens of the Adversarial Consumer Council (M1-14). A way of reading the evidence, not a measured population segment. */
export interface CouncilLens {
  lens: string;
  label: string;
  is_population_segment?: false;
  argument: string;
  evidence: CouncilEvidence[];
  /** Rule: >= 30 high, >= 15 medium, on the share of agents affected (%); household budget lens: the larger of that and the poorest-richest quintile gap in stated intent (points) */
  severity: "low" | "medium" | "high";
  worded_by?: "rules" | "llm";
}

export interface CouncilObjection {
  objection: string;
  scenario: string;
  /** Share of agents in that scenario, final round */
  pct: number;
}

export interface CouncilReport {
  run_id: string;
  /** The scenario with the highest stated intent */
  scenario_reviewed: string;
  lenses: CouncilLens[];
  strongest_objections: CouncilObjection[];
  failure_conditions: string[];
  contradictory_evidence: string[];
  unanswered_questions: string[];
  disproving_experiments: string[];
  note?: string;
  llm_usage?: Record<string, unknown> | null;
}

export interface CreativeCompareRequest {
  /** Same v1 Offer as scenarios: product, category, price, unit, channel, ... */
  offer: Offer;
  audience?: AudienceFilters;
  sample_size?: number;
  /** First = baseline */
  creatives: CreativeInput[];
  /** Assessment engine (observations); the simulation is always the rules behaviour model */
  engine?: "auto" | "rules" | "llm";
  rounds?: number;
  repeats?: number;
  exposures?: number;
  seed?: number;
  /** Optional link for history; must be visible to the caller */
  study_id?: string | null;
}

export interface CreativeComparison {
  creatives: CreativeRow[];
  /** creative_id of rank 1 */
  best: string;
  clear_difference: boolean;
  summary: string;
  segment_differences: Record<string, Record<string, unknown>[]>;
  exposures: number;
  comparison: Record<string, unknown>;
  versions: Record<string, unknown>;
  status?: "simulated";
  method: string;
  limitations: string[];
  sample_size: number;
  seed: number;
}

/** 0-1 scores from a fixed rubric; status "assumption". */
export interface CreativeDimensions {
  clarity: number;
  comprehension: number;
  language_ambiguity: number;
  relevance: number;
  credibility: number;
  emotional_appeal: number;
  differentiation: number;
  purchase_motivation: number;
  /** A model proxy, never a measured memory result */
  memorability_proxy: number;
}

export interface CreativeInput {
  /** Client id; default C1..C6 */
  id?: string | null;
  name: string;
  message?: string;
  slogan?: string | null;
  brand_name?: string | null;
  product_description?: string | null;
  /** id from POST /api/v1/uploads; read only by the LLM engine */
  image_upload_id?: string | null;
  /** Scenes {text, voiceover, visual, duration_s}; 1-20 */
  storyboard?: Record<string, unknown>[] | null;
}

export interface CreativeJob {
  /** "cr-<12 hex>" */
  id: string;
  status: "queued" | "running" | "completed" | "failed";
  /** As stored: image upload ids only, never image bytes */
  request: CreativeCompareRequest;
  engine_used?: "rules" | "llm" | null;
  /** allow | flag (block never creates a job) */
  guardrail: GuardrailResult;
  result?: CreativeComparison | null;
  error?: RunError | null;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  simulated?: true;
}

export interface CreativeRow {
  /** The request id (C1.. by default) */
  creative_id: string;
  /** Engine scenario id S0..S5 */
  scenario_id: string;
  name: string;
  dimensions: CreativeDimensions;
  dimensions_status?: "assumption";
  /** Simulated stated intent (intent >= 4), derived */
  stated_intent_pct: number;
  /** 95% bootstrap interval of stated intent */
  ci: number[];
  /** Interest, kept separate from stated intent */
  interest_pct: number;
  rank: number;
  /** null for the baseline */
  vs_baseline?: CreativeVsBaseline | null;
  top_objection?: string | null;
  /** {phrase, why} */
  confusing_phrases: Record<string, string>[];
  /** {positive: [...], negative: [...]} */
  interpretations: Record<string, string[]>;
  /** {original, suggested, reason} */
  suggestions: (Record<string, string | null>)[];
  method_key: "heuristic" | "llm_observations+rubric";
  limitations: string[];
  /** {exposures, retained} */
  fatigue_curve: Record<string, number>[];
  /** Confidence rubric output: label, points, of, rubric, checks, ... */
  confidence: Record<string, unknown>;
  segments: Record<string, CreativeSegmentRow[]>;
}

export interface CreativeSegmentRow {
  segment: string;
  n: number;
  stated_intent_pct: number;
  ci: number[];
  comprehension: number;
  /** n >= 10 */
  supported: boolean;
}

export interface CreativeVsBaseline {
  diff_pts: number;
  lower_pts: number;
  upper_pts: number;
  method: string;
  repeat_diffs_pts: number[];
  consistent_direction_pct: number;
  clear: boolean;
}

export interface DataCoverage {
  /** Checksum of every engine input file */
  dataset_version: string;
  datasets: DataSource[];
  supported_filters: string[];
  note: string;
}

export interface DataSource {
  file: string;
  name: string;
  url?: string | null;
  used_for: string;
  /** null when the file mixes published values and assumptions */
  status?: "published" | "derived" | "assumption" | "missing" | null;
}

export interface DeleteOrgData {
  /** Type the organisation's name exactly */
  confirm: string;
}

export interface DeletionResult {
  studies_deleted: number;
  runs_deleted: number;
  saved_audiences_deleted: number;
  kept: string[];
}

/** Study Designer output (M1-09). Not saved: edit, then POST /studies/{id}/design and /scenarios, then approve. */
export interface DesignProposal {
  design: StudyDesign;
  proposed_scenarios: ScenarioCreate[];
  plan_preview: string[];
  warnings?: string[];
  llm_usage?: Record<string, unknown> | null;
}

export interface EvidenceEdge {
  source: string;
  target: string;
  relation: "supports" | "contradicts" | "derived_from" | "uses" | "tested_in";
}

/** GET /api/v1/runs/{run_id}/evidence: answers 'why this recommendation, and how reliable is it?' */
export interface EvidenceGraph {
  run_id: string;
  nodes: EvidenceNode[];
  edges: EvidenceEdge[];
  recommendations?: Recommendation[];
}

export interface EvidenceNode {
  id: string;
  kind: "business_question" | "scenario" | "population" | "data_source" | "segment" | "persona" | "reaction" | "social_change" | "model_output" | "stability" | "validation" | "assumption" | "recommendation";
  label: string;
  /** Id of the stored object this node points to */
  ref?: string | null;
  status?: "published" | "derived" | "assumption" | "missing" | null;
}

/** Parallel Egypt request (M3-12). Futures: higher_price_pressure, lower_purchasing_power, competitor_promotion, better_delivery, positioning; default all. Magnitudes override the defaults (e.g. {"higher_price_pressure": 40}). */
export interface FuturesRequest {
  futures?: string[] | null;
  magnitudes?: Record<string, unknown> | null;
  repeats?: number;
  sensitivity?: boolean;
}

export interface GuardrailFinding {
  category: string;
  decision: "block" | "flag";
  reason: string;
  source: "rules" | "llm";
}

/** Responsible-use screen of a brief (M1-17). block: nothing is stored or run; flag: allowed, but approval needs an explicit human-review acknowledgement. */
export interface GuardrailResult {
  decision: "allow" | "flag" | "block";
  findings?: GuardrailFinding[];
  requires_human_review?: boolean;
}

export interface HTTPValidationError {
  detail?: ValidationError[];
}

export interface Hypothesis {
  text: string;
  label?: "proposed hypothesis";
}

export interface Influencer {
  persona_id: string;
  /** Times other agents named this persona as having changed their mind */
  mentions: number;
}

export interface Interval {
  lower: number;
  upper: number;
  level?: number;
  /** e.g. 'bootstrap, 500 resamples' */
  method?: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResult {
  /** Send as 'Authorization: Bearer <token>'; also set as the ses_session cookie */
  token: string;
  expires_at: string;
  me: Me;
}

export interface Me {
  user: User;
  organization: Organization;
  role: "owner" | "admin" | "analyst" | "viewer";
  workspaces: Workspace[];
  auth: "on" | "off";
}

/** Interest, stated intent, modelled conversion and actual purchases are different things; never merge them. */
export interface Measures {
  interest_pct: ProvenancedValue;
  stated_intent_pct: ProvenancedValue;
  modelled_conversion_pct: ProvenancedValue;
  actual_purchases: ProvenancedValue;
}

export interface MemoryEntry {
  round_number: number;
  scenario_id?: string | null;
  /** What happened in the simulation, e.g. 'heard A-012 say the fee is too high' */
  event: string;
  /** State variables this event changed */
  changed?: string[];
}

export interface NextTestApprove {
  candidate_id: string;
  approved_by?: string | null;
  engine?: "auto" | "llm" | "rules";
}

/** One candidate experiment (M1-15). Score = heuristic expected reduction of decision uncertainty; see score_method. */
export interface NextTestCandidate {
  /** Stable id: kind plus parameter */
  id: string;
  kind: "larger_sample" | "more_repeats" | "price_point" | "channel" | "real_world_pilot" | "missing_information";
  title: string;
  reasoning: string;
  expected_effect: string;
  score: number;
  score_method: string;
  /** False: needs real-world data or information, not a simulation */
  runnable: boolean;
  scenario?: ScenarioCreate | null;
  sample_size?: number | null;
  repeats?: number | null;
}

export interface NextTestProposal {
  run_id: string;
  candidates: NextTestCandidate[];
  recommended?: string | null;
  note?: string;
}

export interface NodeRecord {
  node: string;
  status?: "pending" | "running" | "done" | "waiting" | "failed";
  detail?: string;
  finished_at?: string | null;
}

export interface ObjectionCount {
  scenario_id: string;
  key: string;
  label_ar?: string | null;
  count: number;
  /** Share of all agents in the scenario, final round */
  pct: number;
}

/** What the consumer agents see. Field names match the legacy scenario brief. */
export interface Offer {
  product: string;
  category: string;
  /** Price the consumer pays, after discount */
  price: number;
  list_price?: number | null;
  discount_pct?: number;
  unit?: "per_purchase" | "per_month" | "one_time";
  purchases_per_month?: number;
  channel?: "online" | "delivery" | "store" | "any";
  /** What people pay today for the closest alternative */
  reference_price?: number | null;
  /** Ad text or proposition; read by LLM agents only */
  message?: string;
  notes?: string;
}

export interface OpinionState {
  id: string;
  run_id: string;
  scenario_id: string;
  persona_id: string;
  round_number: number;
  awareness?: number | null;
  sentiment?: number | null;
  interest?: number | null;
  stated_intent: number;
  /** Proposed intent before herding control */
  raw_intent?: number | null;
  changed?: boolean;
  /** Why the state changed (required when changed) */
  change_reason?: string | null;
  influenced_by?: string[];
}

export interface OrgSettings {
  /** Runs older than this are purged; null keeps them */
  retention_days?: number | null;
  /** False: runs, briefs, design and council use rules only, so no study text is sent to an LLM provider */
  allow_llm_agents?: boolean;
  allow_uploads?: boolean;
}

export interface OrgSettingsUpdate {
  retention_days?: number | null;
  allow_llm_agents?: boolean | null;
  allow_uploads?: boolean | null;
  /** True: keep runs forever (retention_days = null) */
  clear_retention?: boolean;
}

export interface Organization {
  id: string;
  name: string;
  plan?: string;
  created_at: string;
}

export interface Persona {
  /** Synthetic id, e.g. 'A-001'. Never a source respondent id */
  id: string;
  study_id?: string | null;
  synthetic_name: string;
  is_synthetic?: true;
  profile: PersonaProfile;
  facts: PersonaFact[];
  confidence_flags?: string[];
  /** Fields with no source data (shown in the UI, not hidden) */
  missing_data?: string[];
  initial_state?: PersonaState | null;
}

/** One attribute and its origin. Matches the `facts` items in the legacy run payload. */
export interface PersonaFact {
  key: string;
  /** Display label (Egyptian Arabic in the current engine) */
  label: string;
  value: string | number | boolean;
  status: "published" | "derived" | "assumption" | "missing";
  source: string;
  url?: string | null;
  /** How the value came to exist, from source data to generator */
  layer?: "observed" | "derived" | "modelled" | "generated" | null;
  /** How much weight this fact carries */
  confidence?: "high" | "medium" | "low" | null;
  /** True when no source gives this fact; shown as missing, never filled in */
  missing?: boolean | null;
}

/** Stable facts. Never changed by the simulation (7.3). */
export interface PersonaProfile {
  gender: "female" | "male";
  age: number;
  /** Governorate key */
  governorate: string;
  governorate_name: string;
  /** HIECS stratum, e.g. 'lower_rural' */
  stratum: string;
  urban: boolean;
  place: string;
  household_size: number;
  children: number;
  expenditure_quintile: number;
  /** EGP per month at 2021/22 prices (HIECS vintage) */
  per_capita_exp_2122: number;
  /** EGP per month, CPI-adjusted to today */
  household_exp_now: number;
  /** EGP per month for the study's category */
  category_budget_now: number;
  food_share: number;
  food_insecure: boolean;
  internet: boolean;
  online_daily: boolean;
  news_source: string;
  occupation: string;
  employed: boolean;
}

/** Behavioural state (M2-07). Every change is recorded in memory with its reason; replayable from the initial state. */
export interface PersonaState {
  category_familiarity?: StateVariable | null;
  brand_familiarity?: StateVariable | null;
  price_sensitivity?: StateVariable | null;
  trust_propensity?: StateVariable | null;
  convenience_preference?: StateVariable | null;
  quality_value_priority?: StateVariable | null;
  awareness?: StateVariable | null;
  sentiment?: StateVariable | null;
  interest?: StateVariable | null;
  purchase_intent?: StateVariable | null;
  objections?: string[];
  exposure_history?: string[];
  /** Persona ids this persona is connected to */
  social_links?: string[];
  memory?: MemoryEntry[];
}

export interface PipelineResume {
  engine?: "auto" | "llm" | "rules";
  seed?: number;
}

export interface PipelineStart {
  /** The business idea in Egyptian Arabic, English or Franco-Arabic */
  text: string;
  title?: string | null;
}

/** Explicit state passed between orchestrator nodes (M1-07); saved after every node. */
export interface PipelineState {
  study_id: string;
  status: "running" | "awaiting_approval" | "completed" | "failed";
  nodes: NodeRecord[];
  run_id?: string | null;
  report_id?: string | null;
  trust_checks?: TrustCheck[];
  warnings?: string[];
  llm_usage?: Record<string, unknown>[];
}

export interface Plan {
  name: string;
  limits: PlanLimits;
  /** Not set: prices are validated in pilots first (blueprint 18.2) */
  price?: string | null;
}

export interface PlanChange {
  plan: string;
}

export interface PlanLimits {
  /** null = no limit */
  runs_per_month?: number | null;
  max_agents?: number | null;
}

export interface PlaybackControl {
  action: "pause" | "resume" | "step" | "replay" | "seek" | "speed";
  /** For step: how many events, or rounds with unit=round */
  steps?: number;
  unit?: "event" | "round";
  /** For seek: continue after this event seq */
  seq?: number | null;
  speed?: number | null;
}

export interface PlaybackCreate {
  /** Events per second while playing */
  speed?: number;
  paused?: boolean;
  /** Start after this event seq (-1 = from the beginning) */
  start_after?: number;
}

/** Control-room playback over a run's stored events (live or finished run). Playback never passes the latest event the engine has produced. */
export interface PlaybackState {
  session_id: string;
  run_id: string;
  state: "playing" | "paused";
  /** Seq of the last event delivered */
  cursor: number;
  speed: number;
  pending_steps: number;
  step_unit: "event" | "round";
  latest_seq: number;
  run_status: string;
}

export interface PopulationPreview {
  n: number;
  weighting_method: string;
  /** Dimension -> value -> number of personas */
  composition: Record<string, Record<string, number>>;
  /** Sample vs the published targets it was built to match */
  population_check: Record<string, unknown>[];
  /** First personas of the sample, with per-fact provenance */
  personas: Persona[];
  warnings?: string[];
  simulated?: true;
}

export interface PopulationPreviewRequest {
  filters?: AudienceFilters;
  sample_size?: number;
  category?: string;
  seed?: number;
}

export interface PriceRange {
  min?: number | null;
  max?: number | null;
  currency?: "EGP";
  unit?: "per_purchase" | "per_month" | "one_time";
}

export interface PricingResponse {
  acceptance_curve: AnalysisResult[];
  willingness_to_pay: AnalysisResult[];
}

export interface Provenance {
  status: "published" | "derived" | "assumption" | "missing";
  /** Dataset, table or 'our modelling choice'; required for every number */
  source: string;
  url?: string | null;
  /** Formula or rule for derived values and assumptions */
  method?: string | null;
}

/** A value plus where it came from. Used for measures, assumptions and run data rows. */
export interface ProvenancedValue {
  /** null only when status is 'missing' */
  value: string | number | boolean | null;
  status: "published" | "derived" | "assumption" | "missing";
  method: string;
  source?: string | null;
}

export interface PurgeResult {
  retention_days: number | null;
  cutoff: string | null;
  runs_deleted: number;
}

export interface Recommendation {
  id: string;
  /** Written from structured results only */
  text: string;
  confidence: ConfidenceAssessment;
  evidence_node_id: string;
}

export interface Report {
  id: string;
  study_id?: string | null;
  run_id: string;
  report_type?: "decision_report" | "decision_memo";
  format?: "html" | "pdf" | "pptx" | "xlsx";
  storage_location?: string | null;
  sections?: ReportSection[];
  simulated_notice?: string;
  /** null: not reviewed (reports made before the review existed, or the Trust Agent raised an error) */
  trust_review?: TrustReview | null;
  created_at: string;
}

/** A sentence with a number in it, and the stored results it comes from (checked by the Trust Agent, M2-12). */
export interface ReportClaim {
  text: string;
  /** AnalysisResult / PersonaFact / run_data ids; empty = unsupported claim */
  source_refs: string[];
}

export interface ReportSection {
  number: number;
  title: string;
  html?: string;
  claims?: ReportClaim[];
}

/** State of one scenario at one round, from stored reactions (replay jump). */
export interface RoundSnapshot {
  run_id: string;
  scenario_id: string;
  round_number: number;
  stats: RoundStat;
  agents: AgentSnapshot[];
}

export interface RoundStat {
  scenario_id: string;
  round_number: number;
  mean_intent: number;
  intent_sd: number;
  interested_pct: number;
  /** Agents whose stated intent changed in this round */
  changed: number;
}

export interface RunCreate {
  engine?: "auto" | "llm" | "rules";
  rounds?: number;
  /** Repeated runs for stability; 0 = engine default */
  repeats?: number;
  seed?: number;
}

export interface RunError {
  type: string;
  message: string;
  retryable?: boolean;
}

/** One Server-Sent Event on GET /api/v1/runs/{run_id}/events (M1-05). `seq` lets a client resume. */
export interface RunEvent {
  run_id: string;
  seq: number;
  type: "run_started" | "round_started" | "agent_reacted" | "round_completed" | "scenario_completed" | "run_paused" | "run_resumed" | "run_completed" | "run_failed" | "run_cancelled" | "log";
  scenario_id?: string | null;
  round_number?: number | null;
  persona_id?: string | null;
  payload?: Record<string, unknown>;
  created_at: string;
}

export interface RunSummary {
  run: SimulationRun;
  scenario_results: ScenarioResult[];
  recommendations: string[];
  data_provenance: Record<string, unknown>[];
}

/** Everything needed to replay a run (blueprint 14.2, principle 5). Field names match the legacy run payload. */
export interface RunVersions {
  app: string;
  /** Version or checksum of data/processed inputs */
  dataset?: string | null;
  sampling_method?: string | null;
  persona_schema: string;
  behavioral_model: string;
  social_model: string;
  llm_provider?: string | null;
  llm_model?: string | null;
  prompt_template?: string | null;
  scenario?: string | null;
  analysis_code?: string | null;
  confidence_rubric?: string | null;
  seed: number;
  repeats?: number;
}

export interface SavedAudience {
  name: string;
  filters?: AudienceFilters;
  target_sample_size?: number;
  id: string;
  organization_id: string;
  created_by?: string | null;
  created_at: string;
}

export interface SavedAudienceCreate {
  name: string;
  filters?: AudienceFilters;
  target_sample_size?: number;
}

export interface Scenario {
  id: string;
  study_id?: string | null;
  name: string;
  is_baseline?: boolean;
  /** null for the baseline itself */
  baseline_id?: string | null;
  scenario_types?: ("price_change" | "discount_promotion" | "bundle_pack_size" | "product_feature" | "quality_claim" | "packaging" | "brand_name" | "slogan" | "advertisement" | "delivery_fee" | "delivery_speed" | "return_policy" | "distribution_channel" | "competitor_entry" | "economic_shock" | "positioning")[];
  offer: Offer;
  /** Offer field -> value that differs from the baseline; {} for the baseline */
  changed_variables?: Record<string, unknown>;
  /** e.g. intent-to-purchase conversion rate, status 'assumption' */
  assumptions?: ProvenancedValue[];
  /** True for Parallel Egypt futures: 'hypothetical, not a forecast' */
  hypothetical?: boolean;
  version?: number;
}

/** The first scenario of a study is its baseline; changed_variables of later ones are computed by the server. */
export interface ScenarioCreate {
  name: string;
  offer: Offer;
  scenario_types?: ("price_change" | "discount_promotion" | "bundle_pack_size" | "product_feature" | "quality_claim" | "packaging" | "brand_name" | "slogan" | "advertisement" | "delivery_fee" | "delivery_speed" | "return_policy" | "distribution_channel" | "competitor_entry" | "economic_shock" | "positioning")[];
  assumptions?: ProvenancedValue[];
  hypothetical?: boolean;
}

/** Headline result for one scenario of a run. */
export interface ScenarioResult {
  scenario_id: string;
  n: number;
  measures: Measures;
  stated_intent_interval?: Interval | null;
  stability?: Stability | null;
  confidence: ConfidenceAssessment;
}

export interface ShareCreate {
  expires_in_days?: number;
}

export interface ShareLinkInfo {
  id: string;
  report_id: string;
  /** Shown once; anyone with it can read this report until it expires or is revoked */
  url: string;
  expires_at: string;
}

export interface Signup {
  organization_name: string;
  email: string;
  password: string;
  display_name: string;
}

export interface SimulationRun {
  id: string;
  study_id?: string | null;
  audience_id?: string | null;
  /** All scenarios share this run's population and seeds */
  scenario_ids: string[];
  status?: "queued" | "running" | "paused" | "completed" | "failed" | "cancelled";
  engine: "llm" | "rules";
  sample_size: number;
  rounds?: number;
  seed: number;
  repeats?: number;
  versions: RunVersions;
  cost?: CostMetadata;
  started_at?: string | null;
  completed_at?: string | null;
  error?: RunError | null;
  simulated?: true;
}

/** A modelled tie, not a measured Egyptian social network (7.5). */
export interface SocialEdge {
  id: string;
  run_id: string;
  source_persona_id: string;
  target_persona_id: string;
  relationship_type?: "household" | "friend" | "community" | "interest" | "influence";
  influence_weight: number;
  status?: "assumption";
}

export interface SocialSummary {
  edges: SocialEdge[];
  rounds: RoundStat[];
  top_influencers: Influencer[];
  /** Scenario -> fall in intent spread from round 0 to the last round */
  diversity_drop_pct: Record<string, number>;
  /** Scenario -> spread fell by more than 35% */
  herding_flag: Record<string, boolean>;
  graph_status?: "assumption";
}

/** Spread of a headline metric across repeated runs (same population, different behavioural seeds). */
export interface Stability {
  runs: number;
  values: number[];
  mean: number;
  sd: number;
  min: number;
  max: number;
}

/** A modelled behavioural variable: not a fact about a real person, so it carries its estimation method. */
export interface StateVariable {
  value?: number | null;
  method: string;
  status?: "published" | "derived" | "assumption" | "missing";
}

/** Blueprint 9.4 reaction shape. Scores are 0-1 unless stated; null = not modelled by this engine. */
export interface StructuredResponse {
  /** null when the engine does not model interest separately from intent */
  interest_score?: number | null;
  /** Stated purchase intent on a 1-5 scale */
  intent: number;
  /** interested if intent >= 4, maybe if 3, no otherwise */
  stated_purchase_intent: "interested" | "maybe" | "no";
  perceived_value_score?: number | null;
  willingness_to_pay?: WillingnessToPay | null;
  perceived_quality?: number | null;
  trust?: number | null;
  comprehension?: number | null;
  brand_preference?: number | null;
  switching_likelihood?: number | null;
  retention_intention?: number | null;
  objections?: ("price_too_high" | "cheaper_alternative" | "tight_budget" | "no_internet" | "not_relevant" | "trust_quality" | "access" | "none")[];
  motivations?: string[];
  information_needs?: string[];
  shares_with_friends?: boolean;
  influenced_by?: string[];
  evidence_status: "model_generated" | "rules_generated";
  /** e.g. 'willingness_to_pay_not_directly_observed' */
  uncertainty_flags?: string[];
}

export interface Study {
  id: string;
  organization_id?: string | null;
  workspace_id?: string | null;
  created_by?: string | null;
  title: string;
  business_problem: string;
  objective: string;
  status?: "draft" | "designed" | "approved" | "running" | "completed" | "failed" | "archived";
  methodology_version?: string;
  brief?: StudyBrief | null;
  design?: StudyDesign | null;
  created_at: string;
  updated_at: string;
}

/** Fields the Brief Agent extracts (M1-08). Every field is editable by the user before approval. */
export interface StudyBrief {
  study_name: string;
  business_problem: string;
  product_service: string;
  /** Key from GET /api/meta categories */
  category: string;
  current_proposition?: string | null;
  target_market?: string | null;
  target_audience?: string | null;
  /** Governorate key or 'egypt' */
  geographic_scope?: string;
  primary_decision: string;
  alternatives?: string[];
  competitors?: string[];
  price_range?: PriceRange | null;
  success_metric?: string | null;
  constraints?: string[];
  evidence_required?: string | null;
  risk_level?: "low" | "medium" | "high";
  input_language?: "ar" | "en" | "franco" | "mixed";
  /** Critical gaps; the run is blocked until they are filled */
  missing_information?: string[];
  contradictions?: string[];
  parsed_by?: "llm" | "regex" | "user";
  guardrail?: GuardrailResult | null;
}

export interface StudyCreate {
  /** Default: the organisation's first workspace */
  workspace_id?: string | null;
  title: string;
  business_problem: string;
  objective: string;
  brief?: StudyBrief | null;
}

/** Output of the Study Designer Agent (M1-09). Nothing runs until approved_at is set. */
export interface StudyDesign {
  research_questions: string[];
  hypotheses: Hypothesis[];
  scenario_ids?: string[];
  proposed_sample_size: number;
  sample_size_rationale: string;
  rounds?: number;
  complexity?: "low" | "medium" | "high";
  cost_estimate?: CostEstimate | null;
  approved_by?: string | null;
  approved_at?: string | null;
}

/** Partial update. Editing an approved study withdraws the approval: the plan must be approved again. */
export interface StudyUpdate {
  title?: string | null;
  business_problem?: string | null;
  objective?: string | null;
  brief?: StudyBrief | null;
}

export interface TrustCheck {
  check: string;
  passed: boolean;
  detail: string;
}

export interface TrustOverview {
  data: DataCoverage;
  benchmarks: number;
  evaluations: number;
  benchmark_status: string;
  confidence_rubric: string;
  known_limitations: string[];
}

/** The Trust Agent's review of a report (issue #77): a report that fails is shown as not final. */
export interface TrustReview {
  passed: boolean;
  /** Share of checked numbers with no stored source */
  unsupported_claim_rate?: number | null;
  failed_checks?: string[];
  /** {value, unit, context}; at most 25 */
  unsupported_claims?: Record<string, unknown>[];
  /** Trust Agent version */
  version: string;
  reviewed_at: string;
}

export interface Upload {
  id: string;
  media_type: "image/png" | "image/jpeg" | "image/webp";
  bytes: number;
  sha256: string;
}

export interface Usage {
  organization_id: string;
  plan: string;
  /** YYYY-MM (UTC) */
  period: string;
  runs: number;
  agents_simulated: number;
  llm_calls: number;
  input_tokens: number;
  output_tokens: number;
  /** null when a run's cost is unknown */
  llm_cost_usd?: number | null;
  reports: number;
  limits: PlanLimits;
  runs_remaining?: number | null;
}

export interface User {
  id: string;
  organization_id: string;
  email: string;
  display_name: string;
  role?: "owner" | "admin" | "analyst" | "viewer";
  created_at: string;
}

export interface UserCreate {
  email: string;
  display_name: string;
  role?: "owner" | "admin" | "analyst" | "viewer";
  password: string;
}

export interface ValidationError {
  loc: (string | number)[];
  msg: string;
  type: string;
  input?: unknown;
  ctx?: Record<string, unknown>;
}

export interface ValidationResult {
  id: string;
  benchmark_id: string;
  run_id?: string | null;
  model_version: string;
  dataset_version: string;
  simulated_distribution: Record<string, number>;
  /** e.g. {'mae_pts': 7.2, 'brier': 0.21} */
  metrics: Record<string, number>;
  subgroup_metrics?: Record<string, Record<string, number>>;
  n_agents: number;
  evaluated_at: string;
}

/** Never a precise estimate from an LLM statement alone (10.2): method and calibration are mandatory. */
export interface WillingnessToPay {
  value: number;
  currency?: "EGP";
  unit?: "per_purchase" | "per_month" | "one_time";
  confidence?: "low" | "medium" | "high";
  /** e.g. 'bisection on the rules utility' or 'LLM stated, uncalibrated' */
  method: string;
  evidence?: string[];
  calibration_status?: "uncalibrated" | "calibrated";
}

export interface Workspace {
  id: string;
  organization_id: string;
  name: string;
  created_at: string;
}

export interface WorkspaceCreate {
  name: string;
}

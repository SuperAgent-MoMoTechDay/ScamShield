import { AuthApiError, type PersonalCashflowPayload } from "./auth";

export const MAX_VENTURE_IDEA_LENGTH = 4000;
export const MIN_VENTURE_IDEA_LENGTH = 5;

export type VentureVerdict =
  | "SCAM_BLOCK"
  | "HIGH_RISK_AVOID"
  | "CAUTION_MICRO_TEST"
  | "VIABLE_WITH_GUARDRAILS"
  | "INSUFFICIENT_DATA";

export type VentureArchetype =
  | "INVENTORY_RESALE"
  | "CREATOR_AFFILIATE"
  | "MICRO_OFFLINE_FNB"
  | "PASSIVE_POOL_CRYPTO"
  | "TOOL_SKILL_INVEST";

export interface VentureUserOverrides {
  unit_cost_vnd?: number | null;
  expected_price_vnd?: number | null;
  expected_monthly_units?: number | null;
  expected_daily_customers?: number | null;
  monthly_fixed_rent_vnd?: number | null;
  sunk_equipment_capex_vnd?: number | null;
  promised_return_pct_per_month?: number | null;
}

export interface VentureAssumptionAdjustments {
  inbound_shipping_per_unit_vnd?: number | null;
  packaging_cost_per_unit_vnd?: number | null;
  selling_fee_pct?: number | null;
  marketing_cost_per_unit_vnd?: number | null;
  return_rate_pct?: number | null;
  return_handling_cost_vnd?: number | null;
  minutes_per_order?: number | null;
  payout_delay_days?: number | null;
  initial_batch_units?: number | null;
  deposit_vnd?: number | null;
  max_acceptable_test_loss_vnd?: number | null;
  material_cost_per_unit_vnd?: number | null;
  waste_rate_pct?: number | null;
  production_minutes_per_unit?: number | null;
  owner_hourly_rate_vnd?: number | null;
  outbound_shipping_per_unit_vnd?: number | null;
}

export interface VentureClarificationAnswer {
  question_id?: string | null;
  field_path: string;
  label?: string | null;
  value?: string | number | null;
  is_unknown?: boolean;
}

export interface VentureClarificationOption {
  value: string;
  label: string;
}

export interface VentureClarificationQuestion {
  question_id: string;
  field_path: string;
  label: string;
  prompt: string;
  input_type: "currency_vnd" | "number" | "percentage" | "select" | "text";
  unit?: string | null;
  options?: VentureClarificationOption[];
  allow_unknown: boolean;
  impact_reason: string;
  placeholder?: string | null;
}

export interface VentureClarificationBlock {
  needs_clarification: boolean;
  round_number: number;
  max_questions_per_turn: number;
  questions: VentureClarificationQuestion[];
  answered: VentureClarificationAnswer[];
  completed: boolean;
}

export interface VentureTrackedField<T = string | number | null> {
  value: T | null;
  status: "user_stated" | "user_confirmed" | "inferred" | "reference" | "unknown" | string;
  evidence_quote?: string | null;
  note?: string | null;
}

export interface VentureIdeaUnderstanding {
  product?: VentureTrackedField<string>;
  product_specific?: VentureTrackedField<string>;
  production_mode?: VentureTrackedField<string>;
  is_handmade?: boolean;
  monetization_model?: VentureTrackedField<string>;
  target_customer?: VentureTrackedField<string>;
  sourcing_channel?: VentureTrackedField<string>;
  sales_channel?: VentureTrackedField<string>;
  sales_channel_label?: string;
  sales_platform?: VentureTrackedField<string>;
  geography?: VentureTrackedField<string>;
  fulfillment_mode?: VentureTrackedField<string>;
  numbers_in_text?: Record<string, VentureTrackedField<number>>;
}

export interface VentureExploratoryOffer {
  offer_id: string;
  product_name: string;
  brand?: string | null;
  pack_spec?: string | null;
  pricing_unit?: string | null;
  price_type?: "retail" | "wholesale" | string;
  price_vnd?: number | null;
  price_range_vnd?: [number, number] | null;
  source_url?: string | null;
  source_date?: string | null;
  retrieved_date?: string | null;
  conditions?: string[];
  limitations?: string[];
  freshness_status?: string;
  verification_level?: string;
  calculation_eligible?: boolean;
}

export interface VentureMarketReferenceItem {
  parameter: string;
  label?: string;
  value?: number | null;
  range?: [number, number] | null;
  unit?: string | null;
  pricing_unit?: string | null;
  unit_detail?: string | null;
  brand?: string | null;
  pack_spec?: string | null;
  price_type?: string | null;
  source_url?: string | null;
  source_date?: string | null;
  retrieved_date?: string | null;
  scope?: Record<string, unknown>;
  conditions?: string[];
  limitations?: string[];
  origin?: string;
  freshness_status?: string;
  max_age_days_policy?: number | null;
  verification_level?: string;
  calculation_eligible?: boolean;
}

export interface VentureMarketVerificationSummary {
  json_valid: boolean;
  provider_search_evidenced: boolean;
  corroborated_count: number;
  unverified_count: number;
  calculation_eligible_count: number;
}

export interface VentureResearchClaim {
  topic: string;
  text: string;
  source_ids: string[];
  is_inference: boolean;
}

export interface VentureResearchOption {
  title: string;
  description: string;
  production_mode: string;
  fulfillment_mode?: string | null;
  economics: string;
  source_ids: string[];
  is_inference: boolean;
}

export interface VentureProgressEvent {
  request_id: string;
  step: "intake" | "research" | "economics" | "report";
  state: "pending" | "running" | "completed" | "skipped" | "error";
  cache_hit?: boolean;
  reason?: string;
}

export interface VentureMarketReference {
  schema_version?: number;
  market_overview?: VentureResearchClaim[];
  options?: VentureResearchOption[];
  risks?: VentureResearchClaim[];
  experiment_suggestions?: VentureResearchClaim[];
  cost_items?: Array<{label: string; value: number | null; range: [number, number] | null; unit: string; scope: Record<string, string>; source_id: string; source_date: string | null; retrieved_date: string; verification_level: string; mandatory: boolean | null; conditions: string}>;
  sources?: Array<{source_id: string; title: string; url: string; source_date: string | null; retrieved_date: string; verification_level: string}>;
  limitations?: string[];
  scope_fingerprint?: string | null;
  status: "ok" | "partial" | "unavailable" | "skipped" | string;
  search_mode?: string | null;
  reused_from_snapshot?: boolean;
  request_count?: number;
  retrieved_at?: string | null;
  retrieved_date?: string | null;
  internal_items?: VentureMarketReferenceItem[];
  external_items?: VentureMarketReferenceItem[];
  exploratory_offers?: VentureExploratoryOffer[];
  rejected_items?: Array<{ parameter?: string; source_url?: string; reason?: string }>;
  missing?: string[];
  verification_summary?: VentureMarketVerificationSummary | null;
  search_verification?: {
    endpoint?: string;
    model?: string;
    tool_requested?: string;
    has_provider_search_metadata?: boolean;
    provider_search_evidence?: string[];
    provider_citation_urls?: string[];
  } | null;
  error?: string | null;
  note?: string | null;
}

export interface VentureCalculationTrace {
  metric_id: string;
  label: string;
  value: number | null;
  formatted_value: string;
  formula: string;
  parameters_used: Array<{
    name: string;
    value: unknown;
    formatted_value: string;
    source: string;
    status: string;
  }>;
  assumptions: string[];
  limitations: string[];
}

export interface VentureEconomicScenario {
  scenario_id: "slow" | "base" | "good" | string;
  label: string;
  horizon_months: number;
  monthly_demand_units: number;
  total_units_sold: number;
  total_operating_profit_vnd: number;
  average_monthly_operating_profit_vnd: number;
  ending_cash_vnd: number;
  min_cash_balance_vnd: number;
  ending_inventory_units: number;
  ending_inventory_value_vnd: number;
  receivables_ending_vnd: number;
  profitable_but_cash_constrained: boolean;
  assumption_note: string;
  requested_monthly_units?: number;
  capacity_limited?: boolean;
  profit_after_owner_labor_vnd?: number | null;
  owner_labor_cost_vnd?: number | null;
  is_conditional?: boolean;
}

export interface VentureSensitivityItem {
  driver_key: string;
  driver_label: string;
  shock_label: string;
  metric_label: string;
  base_value_vnd: number;
  shocked_value_vnd: number;
  delta_vnd: number;
  shocked_ending_cash_vnd: number | null;
}

export interface VentureEconomicAnalysis {
  production_mode?: string;
  cost_lines?: Array<{key: string; label: string; value: number | null; status: string; source: string; unit: string}>;
  production?: {
    material_cost_per_unit_vnd: number | null;
    waste_rate_pct: number | null;
    production_minutes_per_unit: number | null;
    handling_minutes_per_order: number | null;
    total_minutes_per_unit: number | null;
    owner_hourly_rate_vnd: number | null;
    owner_labor_per_unit_vnd: number | null;
    monthly_capacity_units: number | null;
    monthly_capacity_upper_bound_units?: number | null;
    labor_formula?: string;
    breakeven_after_owner_labor_units?: number | null;
    cash_contribution_per_unit_vnd: number | null;
    contribution_after_owner_labor_vnd: number | null;
    minimum_price_after_owner_labor_vnd: number | null;
    note: string;
  };
  readiness_status: "insufficient_data" | "unit_economics_only" | "scenario_ready" | string;
  readiness_summary: string;
  should_run_monte_carlo: boolean;
  sales_channel: string;
  selling_fee_pct_applied: number | null;
  selling_fee_note: string;
  payout_delay_days: number | null;
  payout_schedule_note: string;
  unit_economics: {
    pricing_unit?: string | null;
    pricing_unit_status?: string | null;
    unit_cost_vnd: number | null;
    landed_unit_cost_vnd: number | null;
    selling_price_vnd: number | null;
    variable_selling_cost_vnd: number | null;
    return_defect_drag_vnd: number | null;
    contribution_margin_per_unit_vnd: number | null;
    contribution_margin_pct: number | null;
    margin_label?: string | null;
    is_upper_bound_due_to_unknown_costs: boolean;
    unknown_cost_items: string[];
    cost_statuses?: Record<string, "known_value" | "confirmed_zero" | "unknown" | string>;
    market_price_reference_range?: [number, number] | null;
    market_price_reference_unit?: string | null;
    wholesale_cost_reference_range?: [number, number] | null;
    wholesale_cost_reference_unit?: string | null;
  };
  thresholds: {
    max_viable_unit_cost_vnd: number | null;
    max_viable_unit_cost_label?: string | null;
    min_viable_selling_price_vnd: number | null;
    min_viable_selling_price_label?: string | null;
    max_cac_per_order_vnd: number | null;
    breakeven_status: string;
    breakeven_label?: string | null;
    breakeven_units_per_month: number | null;
    breakeven_revenue_per_month_vnd: number | null;
    breakeven_note: string;
    is_conditional_due_to_unknown_costs?: boolean;
    capex_payback_units: number | null;
    max_affordable_initial_units: number | null;
  };
  financial_separation: {
    capital_ceiling_vnd?: number;
    upfront_is_lower_bound?: boolean;
    upfront_cash_required_vnd: number | null;
    upfront_cash_basis: string;
    monthly_fixed_cost_vnd: number | null;
    monthly_profit_status: string;
    monthly_profit_note: string;
    scenarios: VentureEconomicScenario[];
  };
  sensitivity: VentureSensitivityItem[];
  calculations: VentureCalculationTrace[];
  editable_assumptions?: Record<string, number | null>;
}

export interface VentureResourceFit {
  cash_fit: {
    upfront_is_lower_bound?: boolean;
    status: string;
    cashflow_provided: boolean;
    upfront_cash_required_vnd: number | null;
    payout_schedule_note: string;
    minimum_reserve_months: number;
    required_living_reserve_vnd: number | null;
    safe_surplus_after_reserve_vnd: number | null;
    remaining_liquidity_after_upfront_vnd: number | null;
    post_upfront_runway_months: number | null;
    note: string;
  };
  time_fit: {
    status: string;
    weekly_hours_available: number;
    monthly_hours_available: number;
    minutes_per_order: number | null;
    breakeven_units_per_month: number | null;
    hours_needed_for_breakeven_per_month: number | null;
    hours_needed_per_week: number | null;
    limitation: string | null;
    note: string;
  };
}

export interface VentureDecisionSummary {
  viability_conditions: string[];
  highest_impact_assumption: {
    parameter: string;
    label: string;
    reason: string;
  };
  headline?: string;
  pre_capital_measurement: string;
  known_useful_facts?: string[];
  compared_options_summary?: string | null;
  next_confirmation_needed?: string | null;
  current_actionable_decision?: string | null;
}

export interface VentureValidationExperiment {
  is_enabled: boolean;
  experiment_name: string;
  hypothesis?: string;
  duration_days?: number;
  objective: string;
  steps: string[];
  metrics_to_record: string[];
  evaluation_criteria: string;
  trial_stage?: "discovery_zero_cost" | "pilot_batch" | "blocked" | string;
  trial_budget_vnd: number | null;
  trial_budget_is_lower_bound?: boolean;
  user_capital_ceiling_vnd?: number | null;
  safe_cashflow_ceiling_vnd?: number | null;
  acceptable_loss_limit_vnd?: number | null;
  pilot_batch_units?: number | null;
  budget_basis: string;
  methodology_note?: string | null;
}

export interface VentureExecutionDiagnostics {
  request_id?: string;
  timings_ms?: Record<string, number>;
  provider_calls?: Record<string, number>;
  cache_hits?: Record<string, boolean>;
}

export interface VentureAnalyzePayload {
  idea_text: string;
  capital_vnd: number;
  weekly_hours: number;
  user_overrides?: VentureUserOverrides | null;
  assumption_adjustments?: VentureAssumptionAdjustments | null;
  clarification_answers?: VentureClarificationAnswer[] | null;
  previous_market_search_snapshot?: VentureMarketReference | null;
  personal_cashflow?: PersonalCashflowPayload | null;
  use_saved_cashflow?: boolean;
  include_web_signals?: boolean;
  enable_market_web_search?: boolean;
  include_ai_memo?: boolean;
  minimum_reserve_months?: number;
  n_simulations?: number;
  seed?: number | null;
  reasoning_effort?: "minimal" | "low" | "medium" | "high" | null;
  conversation_id?: string | null;
  conversation_title?: string | null;
  parent_analysis_id?: string | null;
  client_request_id?: string | null;
}

export interface VentureAnalyzeCallResult {
  report: VentureReport;
  conversationId: string | null;
  analysisId: string | null;
}

export interface VentureBenchmarkItem {
  sub_category_id: string;
  sub_category_label: string;
  lifecycle_status: string;
  crowding_score: number;
  min_viable_capex_vnd: number;
  benchmark_ranges: Record<string, unknown>;
}

export interface VentureBenchmarksResponse {
  metadata: Record<string, unknown>;
  total_categories: number;
  by_archetype: Record<string, VentureBenchmarkItem[]>;
}

export interface VentureMlClassification {
  predicted_label?: string | null;
  archetype?: VentureArchetype | string | null;
  archetype_label?: string | null;
  confidence?: number | null;
  scam_scheme_type?: string | null;
  scam_scheme_label?: string | null;
  scam_probability?: number | null;
  is_scam_blocked?: boolean;
  is_scam_warning?: boolean;
  sub_category_id?: string | null;
  sub_category_label?: string | null;
  is_partnership_or_rental?: boolean;
  counterparty_name?: string | null;
  intake_source?: string | null;
  guardrail_overrides?: string[];
}

export interface VentureForensicAnalysis {
  evidence_quotes?: string[];
  trap_mechanism_explanation?: string | null;
  hidden_cost_warnings?: string[];
  custom_field_checks?: string[];
  extracted_financial_slots?: Record<string, unknown>;
}

export interface VentureCounterpartyVerification {
  company_name?: string | null;
  tax_id?: string | null;
  exists_status?: string | null;
  tax_id_matches_name?: boolean | null;
  company_status?: string | null;
  scam_alert_level?: "none" | "warning" | "high" | string | null;
  scam_alerts?: string[];
  summary?: string | null;
  sources?: string[];
}

export interface VentureMarketIntelligence {
  data_tier_used?: string | null;
  lifecycle_status?: string | null;
  crowding_score?: number | null;
  min_viable_capex_vnd?: number | null;
  benchmark_ranges?: Record<string, unknown> | null;
  resolved_parameters?: Record<string, number> | null;
  assumed_parameters?: string[];
  live_signals?: {
    counterparty_verification?: VentureCounterpartyVerification | null;
    live_market_summary?: string | null;
    market_notes?: string[];
  };
}

export interface VentureMonteCarloSummary {
  n_simulations: number;
  horizon_months: number;
  prob_loss_pct: number;
  p05_net_profit_vnd: number;
  p50_net_profit_vnd: number;
  p90_net_profit_vnd: number;
  mc_var_95_loss_vnd: number;
  mc_cvar_95_loss_vnd: number;
  effective_hourly_wage_p50_vnd: number;
  locked_capital_vnd: number;
}

export interface VenturePolymorphicSimulation {
  model_type?: string;
  horizon_months?: number;
  deterministic_unit_economics?: Record<string, number | string | null>;
  monte_carlo_summary?: VentureMonteCarloSummary;
  breaking_points?: Record<string, number | string | null>;
}

export interface VentureOpportunityCostItem {
  option: string;
  monthly_return_vnd: number;
  var_95_loss_vnd: number;
  hours_per_month: number;
}

export interface VentureCashflowStressTest {
  comparison_basis?: string;
  capital_ceiling_vnd?: number;
  cashflow_provided?: boolean;
  has_var95_simulation?: boolean;
  monthly_income_vnd?: number | null;
  monthly_essential_outflow_vnd?: number | null;
  liquidity_before_invest_vnd?: number | null;
  remaining_liquidity_after_invest_vnd?: number | null;
  recoverable_capital_after_var95_vnd?: number | null;
  post_invest_runway_months?: number | null;
  worst_case_runway_months_at_var95?: number | null;
  expense_shock_15pct_runway_months?: number | null;
  expense_shock_note?: string | null;
  capital_equivalent_living_months?: number | null;
  minimum_reserve_months?: number;
  status?:
    | "within_reserve_limit"
    | "below_minimum_reserve"
    | "insufficient_liquidity"
    | "cashflow_not_provided"
    | string;
  note?: string | null;
}

export interface VentureTriggeredRule {
  rule_id: string;
  severity: "low" | "medium" | "high" | "critical" | string;
  title: string;
  detail: string;
  evidence_fields?: string[];
  verification_item?: string | null;
}

export interface VentureValidationPlaybook {
  is_enabled?: boolean;
  test_budget_cap_pct?: number | null;
  max_test_budget_vnd?: number | null;
  user_capital_ceiling_vnd?: number | null;
  safe_cashflow_ceiling_vnd?: number | null;
  acceptable_loss_limit_vnd?: number | null;
  trial_stage?: string | null;
  capital_preserved_vnd?: number | null;
  budget_basis?: string | null;
  methodology_note?: string | null;
  scam_block_reason?: string | null;
  evidence_quotes?: string[];
  field_check_steps?: string[];
  hidden_cost_warnings?: string[];
  kill_criteria?: string | null;
}

export interface VentureEcosystemLinks {
  recommended_contract_checker?: string | null;
  recommended_stock_comparison_url?: string | null;
  recommended_gold_comparison_url?: string | null;
  recommended_memo_url?: string | null;
}

export interface VentureAiMemo {
  stance_badge: "AVOID_SCAM" | "AVOID" | "CAUTIOUS" | "CONSTRUCTIVE" | string;
  headline: string;
  devil_advocate_critique: string[];
  survival_conditions: string[];
  cashflow_verdict_note: string;
  next_48h_action: string;
  disclaimer?: string;
  memo_source?: string;
}

export interface VentureReport {
  schema_version?: number;
  verdict: VentureVerdict;
  risk_score: number | null;
  readiness_status?: string | null;
  readiness_summary?: string | null;
  ml_classification: VentureMlClassification;
  idea_understanding?: VentureIdeaUnderstanding | null;
  clarification?: VentureClarificationBlock | null;
  forensic_analysis: VentureForensicAnalysis;
  market_intelligence: VentureMarketIntelligence & {
    external_search_snapshot?: VentureMarketReference | null;
  };
  market_reference?: VentureMarketReference | null;
  economic_analysis?: VentureEconomicAnalysis | null;
  resource_fit?: VentureResourceFit | null;
  decision_summary?: VentureDecisionSummary | null;
  validation_experiment?: VentureValidationExperiment | null;
  polymorphic_simulation: VenturePolymorphicSimulation | null;
  opportunity_cost_comparison: VentureOpportunityCostItem[];
  cashflow_stress_test: VentureCashflowStressTest;
  triggered_rules: VentureTriggeredRule[];
  validation_playbook: VentureValidationPlaybook;
  ecosystem_links: VentureEcosystemLinks;
  ai_memo: VentureAiMemo | null;
  diagnostics?: VentureExecutionDiagnostics | null;
}

export interface VentureMemoResponse {
  ai_memo: VentureAiMemo;
  cached: boolean;
}

export interface VentureConversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  last_message_preview: string;
  latest_analysis_id: string | null;
  active_analysis_id: string | null;
  archived: boolean;
  schema_version: number;
}

export interface VentureConversationListResponse {
  items: VentureConversation[];
  next_page_token: string | null;
}

export interface VentureMessage {
  id: string;
  role: "user" | "assistant";
  type: "text" | "analysis_result" | "memo_result";
  content: string | null;
  analysis_ids: string[];
  reply_to_message_id: string | null;
  request_id: string | null;
  status: "pending" | "streaming" | "completed" | "failed";
  created_at: string;
}

export interface VentureMessageListResponse {
  items: VentureMessage[];
  next_page_token: string | null;
}

export interface VentureAnalysisError {
  code: string;
  message: string;
}

export interface VentureAnalysis {
  id: string;
  source_message_id: string;
  request_id: string;
  parent_analysis_id: string | null;
  status: "processing" | "completed" | "failed";
  input_snapshot: VentureAnalyzePayload;
  cashflow_snapshot: PersonalCashflowPayload | null;
  cashflow_source: "request" | "saved_profile" | "none";
  created_at: string;
  completed_at: string | null;
  result: VentureReport | null;
  error: VentureAnalysisError | null;
  memo_status: "not_requested" | "processing" | "completed" | "failed";
  memo_generated_at: string | null;
  execution_meta: Record<string, unknown>;
  schema_version: number;
}

export interface VentureHistoryListOptions {
  limit?: number;
  pageToken?: string | null;
  signal?: AbortSignal;
}

export class VentureApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = "VentureApiError";
    this.status = status;
    this.detail = detail;
  }
}

function extractApiErrorMessage(data: unknown, fallback: string): string {
  if (!data || typeof data !== "object") return fallback;
  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0];
    if (first && typeof first === "object" && "msg" in first) {
      const msg = (first as { msg?: unknown }).msg;
      if (typeof msg === "string" && msg.trim()) return msg;
    }
  }
  return fallback;
}

function buildPaginationQuery(options?: VentureHistoryListOptions): string {
  const params = new URLSearchParams();
  if (typeof options?.limit === "number") {
    params.set("limit", String(options.limit));
  }
  if (options?.pageToken) {
    params.set("page_token", options.pageToken);
  }
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

async function requestHistoryJson<T>(
  path: string,
  init: RequestInit,
  fallbackError: string
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new AuthApiError(
      "Không thể kết nối tới máy chủ lịch sử ScamShield.",
      0,
      "NETWORK_ERROR"
    );
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    const message = extractApiErrorMessage(data, fallbackError);
    throw new AuthApiError(message, response.status, message);
  }

  return data as T;
}

/**
 * 1. GET /api/market/other/benchmarks
 * Returns 15 curated student venture benchmarks grouped by 5 archetypes.
 */
export async function getVentureBenchmarks(
  signal?: AbortSignal
): Promise<VentureBenchmarksResponse> {
  let response: Response;
  try {
    response = await fetch("/api/market/other/benchmarks", {
      method: "GET",
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new VentureApiError(
      "Không thể tải bảng chuẩn ngành lúc này.",
      0
    );
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    throw new VentureApiError(
      extractApiErrorMessage(data, "Không thể tải danh mục chuẩn ngành."),
      response.status,
      data
    );
  }

  return data as VentureBenchmarksResponse;
}

/**
 * 2. POST /api/market/other/analyze
 * Runs fast 5-Layer analysis (1-Call LLM Intake + Monte Carlo + Rules + Playbook).
 */
export async function analyzeVentureIdea(
  payload: VentureAnalyzePayload,
  options?: {
    idToken?: string | null;
    conversationId?: string | null;
    conversationTitle?: string | null;
    parentAnalysisId?: string | null;
    signal?: AbortSignal;
    timeoutMs?: number;
    onProgress?: (event: VentureProgressEvent) => void;
  }
): Promise<VentureAnalyzeCallResult> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options?.idToken && options.idToken.trim()) {
    headers.Authorization = `Bearer ${options.idToken.trim()}`;
  }

  const requestBody: VentureAnalyzePayload = { ...payload };
  if (options?.conversationId) {
    requestBody.conversation_id = options.conversationId;
  }
  if (options?.conversationTitle?.trim()) {
    requestBody.conversation_title = options.conversationTitle.trim().slice(0, 200);
  }
  if (options?.parentAnalysisId) {
    requestBody.parent_analysis_id = options.parentAnalysisId;
  }

  requestBody.client_request_id ||= `va_${crypto.randomUUID()}`;
  const requestId = requestBody.client_request_id;
  headers.Accept = "text/event-stream";
  const timeoutMs = options?.timeoutMs ?? 110_000;
  const timeoutController = new AbortController();
  let timedOut = false;
  const onExternalAbort = () => timeoutController.abort();
  if (options?.signal) {
    if (options.signal.aborted) {
      timeoutController.abort();
    } else {
      options.signal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }
  const timerId = window.setTimeout(() => {
    timedOut = true;
    timeoutController.abort();
  }, timeoutMs);

  try {
    const response = await fetch("/api/market/other/analyze", {
      method: "POST", headers, body: JSON.stringify(requestBody), signal: timeoutController.signal,
    });
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new VentureApiError(extractApiErrorMessage(data, "Không thể hoàn tất phân tích ý tưởng lúc này."), response.status, data);
    }
    if (!response.headers.get("Content-Type")?.includes("text/event-stream")) {
      return {report: await response.json() as VentureReport,
        conversationId: response.headers.get("X-Venture-Conversation-Id"),
        analysisId: response.headers.get("X-Venture-Analysis-Id")};
    }
    if (!response.body) throw new VentureApiError("Máy chủ không trả luồng phân tích.", 502);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
      while (true) {
        const {value, done} = await reader.read();
        buffer += decoder.decode(value, {stream: !done}).replace(/\r/g, "");
        let end: number;
        while ((end = buffer.indexOf("\n\n")) !== -1) {
          const frame = buffer.slice(0, end);
          buffer = buffer.slice(end + 2);
          const data = frame.split("\n").filter(line => line.startsWith("data:")).map(line => line.slice(5).trimStart()).join("\n");
          if (!data) continue;
          const event = JSON.parse(data);
          if (event.request_id !== requestId || timeoutController.signal.aborted) continue;
          if (event.type === "progress") options?.onProgress?.(event as VentureProgressEvent);
          if (event.type === "error") throw new VentureApiError(event.message || "Phân tích không hoàn tất.", event.status || 500);
          if (event.type === "result") return {report: event.report as VentureReport, conversationId: event.conversation_id ?? null, analysisId: event.analysis_id ?? null};
        }
        if (done) break;
      }
    } finally {
      await reader.cancel().catch(() => undefined);
      reader.releaseLock();
    }
    throw new VentureApiError("Luồng phân tích bị gián đoạn trước khi có báo cáo. Vui lòng thử lại.", 502);
  } catch (err) {
    if (timedOut) throw new VentureApiError("Yêu cầu phân tích quá thời gian chờ. Dữ liệu đã nhập vẫn được giữ nguyên.", 504);
    if (timeoutController.signal.aborted) throw new DOMException("Đã dừng chờ trên trình duyệt.", "AbortError");
    if (err instanceof VentureApiError) throw err;
    throw new VentureApiError("Không thể nhận báo cáo từ máy chủ phân tích VentureAdvisor. Vui lòng thử lại.", 0);
  } finally {
    window.clearTimeout(timerId);
    options?.signal?.removeEventListener("abort", onExternalAbort);
  }
}

/**
 * 3. POST /api/market/other/memo
 * Secondary post-result call generating Devil's Advocate Memo anchored on calculated numbers.
 */
export async function generateVentureMemo(
  analysisResult: VentureReport,
  options?: {
    reasoningEffort?: "minimal" | "low" | "medium" | "high" | null;
    idToken?: string | null;
    conversationId?: string | null;
    analysisId?: string | null;
    signal?: AbortSignal;
  }
): Promise<VentureMemoResponse> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (options?.idToken && options.idToken.trim()) {
    headers.Authorization = `Bearer ${options.idToken.trim()}`;
  }

  const requestBody: Record<string, unknown> = {
    analysis_result: analysisResult,
    reasoning_effort: options?.reasoningEffort ?? "low",
  };
  if (options?.conversationId) {
    requestBody.conversation_id = options.conversationId;
  }
  if (options?.analysisId) {
    requestBody.analysis_id = options.analysisId;
  }

  let response: Response;
  try {
    response = await fetch("/api/market/other/memo", {
      method: "POST",
      headers,
      body: JSON.stringify(requestBody),
      signal: options?.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new VentureApiError(
      "Không thể kết nối máy chủ để viết bản phản biện Devil's Advocate.",
      0
    );
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }

  if (!response.ok) {
    throw new VentureApiError(
      extractApiErrorMessage(
        data,
        "Không thể sinh bản phản biện lúc này. Vui lòng thử lại."
      ),
      response.status,
      data
    );
  }

  return data as VentureMemoResponse;
}

/**
 * 4. POST /api/market/other/conversations
 */
export async function createVentureConversation(
  idToken: string,
  title?: string,
  signal?: AbortSignal
): Promise<VentureConversation> {
  const trimmed = title?.trim();
  const payload = trimmed ? { title: trimmed.slice(0, 200) } : {};
  return requestHistoryJson<VentureConversation>(
    "/api/market/other/conversations",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${idToken.trim()}`,
      },
      body: JSON.stringify(payload),
      signal,
    },
    "Không thể tạo hội thoại tư vấn mới."
  );
}

/**
 * 5. GET /api/market/other/conversations
 */
export async function listVentureConversations(
  idToken: string,
  options?: VentureHistoryListOptions
): Promise<VentureConversationListResponse> {
  const query = buildPaginationQuery(options);
  return requestHistoryJson<VentureConversationListResponse>(
    `/api/market/other/conversations${query}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    },
    "Không thể tải danh sách lịch sử tư vấn."
  );
}

/**
 * 6. GET /api/market/other/conversations/{conversation_id}/messages
 */
export async function listVentureMessages(
  idToken: string,
  conversationId: string,
  options?: VentureHistoryListOptions
): Promise<VentureMessageListResponse> {
  const query = buildPaginationQuery(options);
  return requestHistoryJson<VentureMessageListResponse>(
    `/api/market/other/conversations/${encodeURIComponent(conversationId)}/messages${query}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    },
    "Không thể tải danh sách tin nhắn trong hội thoại."
  );
}

/**
 * 7. GET /api/market/other/conversations/{conversation_id}/analyses/{analysis_id}
 */
export async function getVentureAnalysis(
  idToken: string,
  conversationId: string,
  analysisId: string,
  options?: { signal?: AbortSignal }
): Promise<VentureAnalysis> {
  return requestHistoryJson<VentureAnalysis>(
    `/api/market/other/conversations/${encodeURIComponent(
      conversationId
    )}/analyses/${encodeURIComponent(analysisId)}`,
    {
      method: "GET",
      headers: {
        Authorization: `Bearer ${idToken.trim()}`,
      },
      signal: options?.signal,
    },
    "Không thể tải báo cáo tư vấn đã lưu."
  );
}

export function buildVentureConversationTitle(
  ideaText: string,
  report: VentureReport
): string {
  const isUnknownSub =
    (report.ml_classification?.sub_category_id ?? "").toLowerCase() === "unknown";
  const subLabel = isUnknownSub
    ? undefined
    : report.ml_classification?.sub_category_label?.trim();
  const productLabel = report.idea_understanding?.product?.value?.trim();
  const compactIdea = ideaText.replace(/\s+/g, " ").trim();
  if (subLabel) {
    const shortSnippet = compactIdea.slice(0, 48);
    const title = `${subLabel}: ${shortSnippet}${
      compactIdea.length > 48 ? "..." : ""
    }`;
    return title.slice(0, 120);
  }
  if (productLabel && compactIdea) {
    const shortSnippet = compactIdea.slice(0, 56);
    const title = `${productLabel.charAt(0).toUpperCase() + productLabel.slice(1)}: ${shortSnippet}${
      compactIdea.length > 56 ? "..." : ""
    }`;
    return title.slice(0, 120);
  }
  if (compactIdea) {
    return `${compactIdea.slice(0, 72)}${compactIdea.length > 72 ? "..." : ""}`;
  }
  return "Hội thoại tư vấn kinh doanh mới";
}

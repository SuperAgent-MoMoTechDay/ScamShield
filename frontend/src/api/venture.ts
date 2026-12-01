import { AuthApiError, type PersonalCashflowPayload } from "./auth";

export const MAX_VENTURE_IDEA_LENGTH = 4000;
export const MIN_VENTURE_IDEA_LENGTH = 5;

export type VentureVerdict =
  | "SCAM_BLOCK"
  | "HIGH_RISK_AVOID"
  | "CAUTION_MICRO_TEST"
  | "VIABLE_WITH_GUARDRAILS";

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

export interface VentureAnalyzePayload {
  idea_text: string;
  capital_vnd: number;
  weekly_hours: number;
  user_overrides?: VentureUserOverrides | null;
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
  cashflow_provided?: boolean;
  monthly_income_vnd?: number | null;
  monthly_essential_outflow_vnd?: number | null;
  liquidity_before_invest_vnd?: number | null;
  remaining_liquidity_after_invest_vnd?: number | null;
  recoverable_capital_after_var95_vnd?: number | null;
  post_invest_runway_months?: number | null;
  worst_case_runway_months_at_var95?: number | null;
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
  test_budget_cap_pct?: number;
  max_test_budget_vnd?: number;
  capital_preserved_vnd?: number;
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
  verdict: VentureVerdict;
  risk_score: number;
  ml_classification: VentureMlClassification;
  forensic_analysis: VentureForensicAnalysis;
  market_intelligence: VentureMarketIntelligence;
  polymorphic_simulation: VenturePolymorphicSimulation | null;
  opportunity_cost_comparison: VentureOpportunityCostItem[];
  cashflow_stress_test: VentureCashflowStressTest;
  triggered_rules: VentureTriggeredRule[];
  validation_playbook: VentureValidationPlaybook;
  ecosystem_links: VentureEcosystemLinks;
  ai_memo: VentureAiMemo | null;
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

  let response: Response;
  try {
    response = await fetch("/api/market/other/analyze", {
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
      "Không thể kết nối tới máy chủ phân tích VentureAdvisor. Vui lòng thử lại.",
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
    const fallback =
      response.status === 422
        ? "Thông tin ý tưởng hoặc số liệu vốn chưa hợp lệ. Vui lòng kiểm tra lại."
        : "Không thể hoàn tất phân tích ý tưởng lúc này. Vui lòng thử lại.";
    throw new VentureApiError(
      extractApiErrorMessage(data, fallback),
      response.status,
      data
    );
  }

  return {
    report: data as VentureReport,
    conversationId: response.headers.get("X-Venture-Conversation-Id"),
    analysisId: response.headers.get("X-Venture-Analysis-Id"),
  };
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
  const subLabel = report.ml_classification?.sub_category_label?.trim();
  const compactIdea = ideaText.replace(/\s+/g, " ").trim();
  if (subLabel) {
    const shortSnippet = compactIdea.slice(0, 48);
    const title = `${subLabel}: ${shortSnippet}${
      compactIdea.length > 48 ? "..." : ""
    }`;
    return title.slice(0, 120);
  }
  if (compactIdea) {
    return `${compactIdea.slice(0, 72)}${compactIdea.length > 72 ? "..." : ""}`;
  }
  return "Hội thoại tư vấn kinh doanh mới";
}

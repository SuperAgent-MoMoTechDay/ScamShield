import { getApiBaseUrl, type PersonalCashflowPayload } from "./auth";

export interface StockBenchmark {
  symbol: string;
  close: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_1y_pct: number | null;
  trend_regime: string | null;
  annualized_volatility_pct: number | null;
  max_drawdown_1y_pct: number | null;
}

export interface StockListing {
  symbol: string;
  company_name: string;
  exchange: string;
  sector: string;
  sector_en?: string;
  accounting_regime?: "CORPORATE" | "BANK" | "SECURITIES" | string;
  close_price_vnd?: number | null;
  overall_score?: number | null;
  grade?: string | null;
  quant_stability_score?: number | null;
  risk_tier?: "LOW" | "MEDIUM" | "HIGH" | "UNKNOWN" | string | null;
  trend_regime?: string | null;
}

export interface StockUniverseResponse {
  universe: string;
  as_of_date: string | null;
  count: number;
  benchmark: StockBenchmark | null;
  items: StockListing[];
}

export interface StockBar {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface StockChart {
  symbol?: string;
  as_of_date: string;
  source: "market" | "snapshot";
  chart_series: StockBar[];
}

export interface StockQuantMetrics {
  close_price_vnd: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_1y_pct: number | null;
  ma20_gap_pct: number | null;
  ma200_gap_pct: number | null;
  trend_regime: string | null;
  rsi_14: number | null;
  volume_vs_ma20: number | null;
  annualized_volatility_pct: number | null;
  garch_forecast_21d_vol_pct: number | null;
  max_drawdown_1y_pct: number | null;
  beta_vnindex: number | null;
  sharpe_1y: number | null;
  var_95_monthly_pct: number | null;
  cvar_95_monthly_pct: number | null;
  mc_var_95_monthly_pct: number | null;
  mc_cvar_95_monthly_pct: number | null;
  spread_zscore_20d: number | null;
  risk_tier: string | null;
  quant_stability_score: number | null;
}

export interface StockQuantTrend {
  close_price_vnd: number | null;
  return_1m_pct: number | null;
  return_3m_pct: number | null;
  return_1y_pct: number | null;
  ma20_vnd: number | null;
  ma50_vnd: number | null;
  ma200_vnd: number | null;
  ma20_gap_pct: number | null;
  ma50_gap_pct: number | null;
  ma200_gap_pct: number | null;
  trend_regime: string | null;
  rsi_14: number | null;
  rsi_zone: string | null;
  volume_last: number | null;
  volume_ma20: number | null;
  volume_vs_ma20: number | null;
  volume_5d_vs_ma20: number | null;
  high_52w_vnd: number | null;
  low_52w_vnd: number | null;
  distance_from_52w_high_pct: number | null;
}

export interface StockQuantRisk {
  annualized_volatility_pct: number | null;
  max_drawdown_1y_pct: number | null;
  max_drawdown_1y_peak_date: string | null;
  max_drawdown_1y_trough_date: string | null;
  max_drawdown_3y_pct: number | null;
  beta_vnindex: number | null;
  correlation_vnindex: number | null;
  beta_profile: string | null;
  risk_tier: string | null;
  sharpe_1y: number | null;
  sortino_1y: number | null;
  var_95_daily_pct: number | null;
  cvar_95_daily_pct: number | null;
  var_95_monthly_pct: number | null;
  cvar_95_monthly_pct: number | null;
  risk_free_rate_pct: number | null;
}

export interface StockSpreadZScore {
  benchmark: string;
  zscore_20d: number | null;
  zscore_60d: number | null;
  relative_return_20d_pct: number | null;
  relative_return_60d_pct: number | null;
  signal: string | null;
}

export interface StockGarch {
  model: string;
  converged: boolean;
  mu_daily_pct?: number | null;
  omega: number | null;
  alpha: number | null;
  beta: number | null;
  persistence: number | null;
  current_vol_ann_pct: number | null;
  forecast_1d_vol_ann_pct: number | null;
  forecast_21d_vol_ann_pct: number | null;
  long_run_vol_ann_pct: number | null;
  vol_regime_ratio: number | null;
  vol_regime: string | null;
}

export interface StockMonteCarlo1M {
  horizon_days: number;
  n_simulations: number;
  simulation_mode: string;
  shock_distribution: string;
  daily_price_limit_pct: number | null;
  vol_source: string;
  input_vol_ann_pct: number | null;
  assumed_annual_drift_pct: number | null;
  p05_return_pct: number | null;
  p10_return_pct: number | null;
  p25_return_pct: number | null;
  p50_return_pct: number | null;
  p75_return_pct: number | null;
  p90_return_pct: number | null;
  mc_var_95_pct: number | null;
  mc_cvar_95_pct: number | null;
  prob_loss_gt_5pct: number | null;
  prob_loss_gt_10pct: number | null;
  prob_loss_gt_15pct: number | null;
  prob_gain_gt_10pct: number | null;
}

export interface StockQuantDetails {
  trend: StockQuantTrend | null;
  risk: StockQuantRisk | null;
  spread_zscore: StockSpreadZScore | null;
  garch: StockGarch | null;
  monte_carlo_1m: StockMonteCarlo1M | null;
}

export interface StockFundamentalScorecard {
  overall_score: number | null;
  grade: string | null;
  rating_vi: string | null;
  rank_vn50: number | null;
  rank_in_sector: number | null;
  sector_size: number | null;
  valuation_score: number | null;
  profitability_score: number | null;
  growth_score: number | null;
  safety_score: number | null;
  key_ratios: Record<string, number | null> | null;
  guards_triggered: string[];
}

export interface StockOfficialFiling {
  period: string | null;
  title: string;
  report_type: string | null;
  source_url: string | null;
  is_audited: boolean;
  is_reviewed: boolean;
  is_standalone_only: boolean;
  has_restatement_or_adjustment: boolean;
  note: string | null;
}

export type StockSuitabilityStatus = "SUITABLE" | "CAUTION" | "NOT_SUITABLE" | "BLOCKED";

export interface StockOrderReality {
  exchange: string;
  close_price_vnd: number;
  board_lot_shares: number;
  min_lot_cost_vnd: number;
  can_buy_board_lot: boolean;
  affordable_board_lots: number;
  affordable_shares: number;
  estimated_order_value_vnd: number;
  estimated_buy_fee_vnd: number;
  estimated_total_cost_vnd: number;
  unallocated_cash_vnd: number;
  estimated_round_trip_cost_pct: number;
  settlement_cycle: string;
  note_vi: string;
}

export interface StockStressTestVnd {
  symbol: string;
  intended_investment_vnd: number;
  historical_monthly_var_95_loss_vnd: number | null;
  historical_monthly_cvar_95_loss_vnd: number | null;
  monte_carlo_monthly_var_95_loss_vnd: number | null;
  monte_carlo_monthly_cvar_95_loss_vnd: number | null;
  conservative_monthly_var_loss_vnd: number | null;
  conservative_monthly_cvar_loss_vnd: number | null;
  historical_worst_1y_drawdown_loss_vnd: number | null;
  prob_loss_gt_10pct_in_1m: number | null;
}

export interface StockSizingRecommendation {
  stock_allocation_cap_ratio: number;
  stock_allocation_cap_reason: string;
  general_suggested_max_investment_vnd: number | null;
  recommended_max_for_stock_vnd: number | null;
  recommended_board_lots: number | null;
  recommended_shares: number | null;
}

export interface StockCashflowFit {
  suitability_status: StockSuitabilityStatus;
  intended_amount_vnd: number;
  estimated_monthly_var_loss_vnd: number | null;
  estimated_monthly_cvar_loss_vnd: number | null;
  historical_worst_drawdown_vnd: number | null;
  post_investment_runway_months: number | null;
  cvar_loss_in_surplus_months: number | null;
  cvar_loss_pct_of_liquidity: number | null;
  guidance: string;
}

export interface StockCashflowAnalysis {
  financial_health: {
    monthly_income: number;
    monthly_expenses: number;
    monthly_debt_payment: number;
    monthly_surplus: number;
    debt_to_income_ratio: number | null;
  };
  investment_impact: {
    investment_amount: number;
    remaining_liquidity: number;
    liquidity_allocation_ratio: number | null;
    emergency_runway_months: number | null;
  };
  stress_test: {
    income_drop_pct: number;
    expense_increase_pct: number;
    stressed_monthly_surplus: number;
    deficit_runway_months: number | null;
  };
  recommendation: {
    status: string;
    minimum_reserve_months: number;
    suggested_max_investment: number;
    reasons: string[];
  };
  cvar_loss_in_surplus_months: number | null;
  cvar_loss_pct_of_liquidity: number | null;
}

export interface StockRiskFlag {
  rule_id: string;
  severity: "critical" | "high" | "medium" | "low" | string;
  title: string;
  detail: string;
  evidence_fields?: string[];
  verification_item?: string | null;
}

export interface StockAiMemo {
  archetype_code: string;
  stock_archetype: string;
  stance_badge: "POSITIVE" | "NEUTRAL" | "CAUTIOUS" | "AVOID" | string;
  summary: string;
  bull_case: string[];
  bear_case: string[];
  cashflow_fit_note: string;
  suitable_investor_profile: string;
  next_quarter_watchlist: string[];
  disclaimer: string;
}

export interface StockSuitabilityData {
  symbol: string;
  suitability_status: StockSuitabilityStatus;
  cashflow_checked: boolean;
  cashflow_source: string;
  order_reality: StockOrderReality;
  stress_test_vnd: StockStressTestVnd;
  sizing_recommendation: StockSizingRecommendation;
  cashflow_fit: StockCashflowFit;
  cashflow_analysis: StockCashflowAnalysis | null;
  risk_flags: StockRiskFlag[];
  stock_risk_flags: StockRiskFlag[];
  cashflow_risk_flags: StockRiskFlag[];
  actionable_steps: string[];
}

export interface StockAnalysis {
  symbol: string;
  company_name: string;
  exchange: string;
  sector: string;
  accounting_regime: "CORPORATE" | "BANK" | "SECURITIES" | string;
  as_of_date: string;
  latest_period: string | null;
  quant_metrics: StockQuantMetrics;
  quant_details: StockQuantDetails;
  fundamental_scorecard: StockFundamentalScorecard;
  order_reality: StockOrderReality;
  stress_test_vnd: StockStressTestVnd;
  sizing_recommendation: StockSizingRecommendation;
  cashflow_fit: StockCashflowFit;
  cashflow_checked?: boolean;
  suitability_status?: StockSuitabilityStatus;
  cashflow_analysis?: StockCashflowAnalysis | null;
  risk_flags: StockRiskFlag[];
  stock_risk_flags: StockRiskFlag[];
  cashflow_risk_flags: StockRiskFlag[];
  actionable_steps: string[];
  stock_news: string | null;
  ai_memo: StockAiMemo | null;
  official_filings: StockOfficialFiling[];
  pipeline_meta: {
    recompute_live: boolean;
    cashflow_source: string;
    news_source: string;
    news_save_scheduled: boolean;
    memo_cached: boolean;
    steps_executed: string[];
    timings_ms: Record<string, number>;
  };
}

export interface StockSuitabilityOptions {
  intended_investment_vnd?: number | null;
  personal_cashflow?: PersonalCashflowPayload | null;
  use_saved_cashflow?: boolean;
  income_drop_pct?: number;
  expense_increase_pct?: number;
  minimum_reserve_months?: number;
  idToken?: string | null;
}

export interface StockMemoStepResponse {
  step: number;
  total_steps: number;
  key: string;
  label: string;
  status: string;
  cached: boolean;
  news_source: string;
  news_save_scheduled: boolean;
  elapsed_ms: number;
  data: {
    symbol: string;
    ai_memo: StockAiMemo;
    stock_news: string | null;
  };
}

export interface StockNews {
  stock_info: string;
  date: string;
}

export interface GoldFeed {
  gold_type: string;
  market: string;
  source: string;
  currency: string;
  weight_unit: string;
}

export interface GoldHistory {
  name: string;
  source: string;
  source_url: string;
  points: { date: string; buy: number; sell: number; quoted_at: string }[];
  requested_start: string;
  requested_end: string;
  missing_days: number;
  failed_days: number;
}

export function getGoldHistory(product: string, days: number, signal: AbortSignal) {
  return marketRequest<GoldHistory>(`/api/gold/history?product=${encodeURIComponent(product)}&days=${days}`, { signal });
}

export interface GoldAnalysis {
  summary: {
    as_of_date: string;
    buy_price: number;
    sell_price: number;
    spread_ratio: number;
    selected_risk: { method: string; var: number | null; cvar: number | null };
  };
  series_metadata: GoldFeed & { observation_count: number };
  cash_stress?: { immediate_exit_loss: number };
}

export interface GoldGarchForecastPoint {
  step: number;
  variance: number;
  volatility: number;
}

export interface GoldCashStress {
  currency: string;
  investment_amount: number;
  immediate_exit_loss: number;
  historical_var_loss: number | null;
  historical_cvar_loss: number | null;
  simulated_var_loss: number | null;
  simulated_cvar_loss: number | null;
  selected_var_loss: number | null;
  selected_cvar_loss: number | null;
  historical_joint_stress_loss: number | null;
}

export interface GoldQuantReport {
  schema_version: string;
  summary: {
    as_of_date: string;
    buy_price: number;
    sell_price: number;
    spread_ratio: number;
    relative_spread_z_score_20: number | null;
    relative_spread_z_score_60: number | null;
    return_21: number | null;
    return_63: number | null;
    return_252: number | null;
    max_drawdown_252: number | null;
    intervals_spanning_multiple_days: number;
    currency: string;
    weight_unit: string;
    horizon: number;
    confidence_level: number;
    historical_risk_status: string;
    simulation_status: string;
    selected_risk: {
      method: "garch_monte_carlo" | "historical" | "unavailable" | string;
      status: string;
      var: number | null;
      cvar: number | null;
    };
    historical_after_spread_var: number | null;
    historical_after_spread_cvar: number | null;
    simulated_after_spread_var: number | null;
    simulated_after_spread_cvar: number | null;
    probability_of_loss_after_spread: number | null;
  };
  series_metadata: GoldFeed & {
    start_date: string;
    end_date: string;
    observation_count: number;
    return_price: string;
  };
  training_window: {
    lookback: number;
    start_date: string;
    end_date: string;
    observation_count: number;
  };
  historical_risk: {
    confidence_level: number;
    return_count: number;
    volatility: number | null;
    var: number;
    cvar: number;
    volatility_status: string;
  };
  historical_horizon_risk: {
    horizon: number;
    sample_count: number;
    non_overlapping_sample_count: number;
    status: string;
    quote_var: number | null;
    quote_cvar: number | null;
    after_spread_var: number | null;
    after_spread_cvar: number | null;
  };
  spread: {
    as_of_date: string;
    latest_spread: number;
    baseline_count: number;
    z_score: number | null;
    status: string;
    currency: string;
    weight_unit: string;
  };
  garch: {
    status: string;
    return_count: number;
    forecasts: GoldGarchForecastPoint[];
    parameters: { omega: number; alpha: number; beta: number } | null;
    horizon: number;
  };
  simulation: {
    status: string;
    horizon: number;
    simulations: number;
    confidence_level: number;
    var: number | null;
    cvar: number | null;
    exit_spread_ratio: number;
    after_spread_var: number | null;
    after_spread_cvar: number | null;
    probability_of_loss_after_spread: number | null;
  };
  stress_scenario: {
    status: string;
    historical_entry_date: string | null;
    historical_exit_date: string | null;
    quote_decline: number | null;
    spread_widening: number | null;
    exit_spread: number | null;
    loss: number | null;
    horizon: number;
  };
  cash_stress?: GoldCashStress | null;
}

export interface GoldOrderReality {
  product: string;
  currency: string;
  weight_unit: string;
  is_vnd_luong: boolean;
  buy_price: number;
  sell_price: number;
  price_per_chi_vnd: number | null;
  spread_per_unit: number;
  spread_pct: number;
  breakeven_gain_pct: number;
  immediate_exit_loss_vnd: number;
  estimated_luong: number;
  estimated_chi: number | null;
  min_standard_unit_label: string;
  min_standard_unit_cost_vnd: number;
  meets_standard_unit: boolean;
  note_vi: string;
}

export interface GoldSizingRecommendation {
  cashflow_investable_surplus_vnd: number | null;
  gold_allocation_cap_pct: number;
  cap_reason_vi: string;
  recommended_max_for_gold_vnd: number | null;
  suggested_tranches: number;
}

export interface GoldCashflowFit {
  suitability_status: StockSuitabilityStatus;
  verdict_vi: string;
  cashflow_checked: boolean;
  intended_investment_vnd: number;
  monthly_surplus_vnd: number | null;
  remaining_liquidity_vnd: number | null;
  post_investment_runway_months: number | null;
  liquidity_allocation_pct: number | null;
  cvar_loss_in_surplus_months: number | null;
}

export interface GoldFullAnalysis {
  source_mode: "pnj" | "csv";
  product: "sjc" | "pnj-ring" | "custom" | string;
  product_name: string;
  as_of_date: string | null;
  latest_quoted_at: string | null;
  cashflow_source: string;
  history_meta: {
    source: string;
    source_url: string | null;
    observation_count: number;
    missing_days: number;
    failed_days: number;
    lookback_days: number;
    quant_cache_hit: boolean;
  };
  quant: GoldQuantReport;
  suitability_status: StockSuitabilityStatus;
  cashflow_checked: boolean;
  order_reality: GoldOrderReality;
  cash_stress: GoldCashStress | null;
  sizing_recommendation: GoldSizingRecommendation;
  cashflow_fit: GoldCashflowFit;
  cashflow_analysis: StockCashflowAnalysis | null;
  gold_risk_flags: StockRiskFlag[];
  cashflow_risk_flags: StockRiskFlag[];
  risk_flags: StockRiskFlag[];
  actionable_steps: string[];
}

export interface GoldAnalyzeOptions {
  source_mode?: "pnj" | "csv";
  product?: "sjc" | "pnj-ring";
  lookback_days?: number;
  feed?: GoldFeed | null;
  quotes_csv?: string | null;
  horizon?: number;
  intended_investment_vnd?: number | null;
  personal_cashflow?: PersonalCashflowPayload | null;
  use_saved_cashflow?: boolean;
  income_drop_pct?: number;
  expense_increase_pct?: number;
  minimum_reserve_months?: number;
  idToken?: string | null;
}

async function marketRequest<T>(path: string, options: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, options);
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new Error("Không kết nối được máy chủ. Vui lòng thử lại.");
  }
  if (response.ok) return response.json() as Promise<T>;

  const data = await response.json().catch(() => null);
  if (response.status === 422 && typeof data?.detail === "string") {
    const detail = data.detail as string;
    const row = /CSV line (\d+)/.exec(detail)?.[1];
    if (detail.includes("duplicate date")) throw new Error(`Dòng ${row} bị trùng ngày. Mỗi ngày chỉ nhập một cặp giá mua và bán.`);
    if (detail.includes("YYYY-MM-DD")) throw new Error(`Kiểm tra ngày ở dòng ${row}. Dùng thứ tự năm-tháng-ngày, ví dụ 2026-11-29.`);
    if (detail.includes("sell_price must be at least")) throw new Error(`Giá bán ra ở dòng ${row} phải bằng hoặc cao hơn giá mua vào.`);
    if (detail.includes("At least two")) throw new Error("Tệp cần báo giá của ít nhất hai ngày khác nhau.");
    if (row) throw new Error(`Kiểm tra dòng ${row}. Mỗi dòng cần ngày và hai mức giá là số dương.`);
    throw new Error("Kiểm tra tệp CSV. Dòng đầu cần có ba cột date, buy_price và sell_price.");
  }
  if (response.status === 422) {
    throw new Error("Dữ liệu nhập chưa đúng định dạng. Vui lòng kiểm tra lại.");
  }
  if (typeof data?.detail === "string" && data.detail.trim()) {
    throw new Error(data.detail);
  }
  throw new Error("Dữ liệu hiện chưa khả dụng. Vui lòng thử lại.");
}

function buildStockHeaders(idToken?: string | null): Record<string, string> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (idToken && idToken.trim()) {
    headers.Authorization = `Bearer ${idToken.trim()}`;
  }
  return headers;
}

function buildSuitabilityBody(symbol: string, options: StockSuitabilityOptions = {}) {
  const body: Record<string, unknown> = {
    symbol,
    use_saved_cashflow: options.personal_cashflow ? false : Boolean(options.use_saved_cashflow),
  };
  if (options.intended_investment_vnd !== undefined && options.intended_investment_vnd !== null) {
    body.intended_investment_vnd = options.intended_investment_vnd;
  }
  if (options.personal_cashflow) {
    body.personal_cashflow = options.personal_cashflow;
  }
  if (options.income_drop_pct !== undefined) {
    body.income_drop_pct = options.income_drop_pct;
  }
  if (options.expense_increase_pct !== undefined) {
    body.expense_increase_pct = options.expense_increase_pct;
  }
  if (options.minimum_reserve_months !== undefined) {
    body.minimum_reserve_months = options.minimum_reserve_months;
  }
  return body;
}

export function getStockUniverse(signal: AbortSignal) {
  return marketRequest<StockUniverseResponse>("/api/stock/universe", { signal });
}

export function getStockChart(symbol: string, signal: AbortSignal) {
  return marketRequest<StockChart>(`/api/stock/${encodeURIComponent(symbol)}/chart?days=300`, { signal });
}

export function getStockNews(stock: StockListing, signal: AbortSignal) {
  return marketRequest<StockNews>(
    `/api/market/stock/${encodeURIComponent(stock.symbol)}?exchange=${encodeURIComponent(stock.exchange)}`,
    { signal },
  );
}

export function analyzeStock(
  symbol: string,
  signal: AbortSignal,
  options: StockSuitabilityOptions = {},
) {
  return marketRequest<StockAnalysis>("/api/stock/analyze", {
    method: "POST",
    headers: buildStockHeaders(options.personal_cashflow ? null : options.idToken),
    body: JSON.stringify({
      ...buildSuitabilityBody(symbol, options),
      include_ai_memo: false,
      include_web_search: false,
    }),
    signal,
  });
}

export async function runStockSuitabilityStep(
  symbol: string,
  options: StockSuitabilityOptions,
  signal: AbortSignal,
): Promise<StockSuitabilityData> {
  const res = await marketRequest<{ data: StockSuitabilityData }>("/api/stock/step/suitability", {
    method: "POST",
    headers: buildStockHeaders(options.personal_cashflow ? null : options.idToken),
    body: JSON.stringify(buildSuitabilityBody(symbol, options)),
    signal,
  });
  return res.data;
}

export function runStockMemoStep(
  symbol: string,
  options: StockSuitabilityOptions & {
    news_context?: string | null;
    include_web_search?: boolean;
    reasoning_effort?: "minimal" | "low" | "medium" | "high";
  },
  signal?: AbortSignal,
) {
  return marketRequest<StockMemoStepResponse>("/api/stock/step/memo", {
    method: "POST",
    headers: buildStockHeaders(options.personal_cashflow ? null : options.idToken),
    body: JSON.stringify({
      ...buildSuitabilityBody(symbol, options),
      news_context: options.news_context ?? null,
      include_web_search: options.include_web_search ?? true,
      reasoning_effort: options.reasoning_effort ?? "low",
    }),
    signal,
  });
}

export function getGoldMarket(signal: AbortSignal) {
  return marketRequest<{ gold_info: string }>("/api/market/gold", { signal });
}

export function analyzeGold(
  feed: GoldFeed,
  quotesCsv: string,
  horizon: number,
  amount: string,
  signal: AbortSignal,
) {
  return marketRequest<GoldAnalysis>("/api/gold/quant", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      feed,
      quotes_csv: quotesCsv,
      horizon,
      investment_amount: amount || null,
    }),
    signal,
  });
}

export function analyzeGoldFull(
  options: GoldAnalyzeOptions,
  signal: AbortSignal,
) {
  const body: Record<string, unknown> = {
    source_mode: options.source_mode ?? "pnj",
    product: options.product ?? "sjc",
    lookback_days: options.lookback_days ?? 180,
    horizon: options.horizon ?? 21,
    use_saved_cashflow: options.personal_cashflow ? false : Boolean(options.use_saved_cashflow),
  };
  if (options.feed) body.feed = options.feed;
  if (options.quotes_csv) body.quotes_csv = options.quotes_csv;
  if (options.intended_investment_vnd !== undefined && options.intended_investment_vnd !== null) {
    body.intended_investment_vnd = options.intended_investment_vnd;
  }
  if (options.personal_cashflow) body.personal_cashflow = options.personal_cashflow;
  if (options.income_drop_pct !== undefined) body.income_drop_pct = options.income_drop_pct;
  if (options.expense_increase_pct !== undefined) body.expense_increase_pct = options.expense_increase_pct;
  if (options.minimum_reserve_months !== undefined) {
    body.minimum_reserve_months = options.minimum_reserve_months;
  }

  return marketRequest<GoldFullAnalysis>("/api/gold/analyze", {
    method: "POST",
    headers: buildStockHeaders(options.personal_cashflow ? null : options.idToken),
    body: JSON.stringify(body),
    signal,
  });
}

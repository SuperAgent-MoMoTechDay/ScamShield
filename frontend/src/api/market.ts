import { getApiBaseUrl } from "./auth";

export interface StockListing {
  symbol: string;
  company_name: string;
  exchange: string;
  sector: string;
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
  as_of_date: string;
  source: "market" | "snapshot";
  chart_series: StockBar[];
}

export interface StockAnalysis {
  as_of_date: string;
  quant_metrics: {
    annualized_volatility_pct: number | null;
    max_drawdown_1y_pct: number | null;
  };
  fundamental_scorecard: {
    overall_score: number | null;
    rating_vi: string | null;
  };
  risk_flags: { rule_id: string; title: string; detail: string }[];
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
  throw new Error("Dữ liệu hiện chưa khả dụng. Vui lòng thử lại.");
}

export function getStockUniverse(signal: AbortSignal) {
  return marketRequest<{ items: StockListing[] }>("/api/stock/universe", { signal });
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

export function analyzeStock(symbol: string, signal: AbortSignal) {
  return marketRequest<StockAnalysis>("/api/stock/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ symbol, include_ai_memo: false, use_saved_cashflow: false }),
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

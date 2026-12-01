import { useCallback, useEffect, useMemo, useRef, useState, type ComponentProps } from "react";
import {
  CaretDown,
  ChartBar,
  ChartLineUp,
  ChatCircleDots,
  MagnifyingGlass,
  Newspaper,
  ShieldCheck,
  Wallet,
} from "@phosphor-icons/react";
import type { PersonalCashflowPayload } from "../api/auth";
import type { ActivePageReport } from "../api/chatbot";
import {
  analyzeStock,
  getStockChart,
  getStockNews,
  getStockUniverse,
  runStockSuitabilityStep,
  type StockAnalysis,
  type StockListing,
  type StockNews,
  type StockQuantTrend,
} from "../api/market";
import { computeCashflowSummary } from "../utils/cashflow";
import { formatDecimalVi } from "../utils/formatters";
import {
  CashflowContextBar,
  type CashflowMode,
  type CashflowStressParams,
  type QuickAmountPreset,
} from "./market/CashflowContextBar";
import { MarketDigest } from "./MarketDigest";
import { MarketStatus } from "./MarketStatus";
import { StockFilingsSection } from "./stock/StockFilingsSection";
import { StockFundamentalPanel } from "./stock/StockFundamentalPanel";
import { StockQuantPanel } from "./stock/StockQuantPanel";
import { StockSuitabilityHero } from "./stock/StockSuitabilityHero";
import {
  RISK_TIER_META,
  SUITABILITY_META,
  TREND_META,
  formatSignedPct,
} from "./stock/stockLabels";
import { StockPriceChart } from "./StockPriceChart";
import { WorkspaceShell } from "./WorkspaceShell";
import { marketDate, marketError, marketNumber, useMarketData, useMarketTitle } from "./marketView";
import "./MarketPage.css";
import "./stock/StockWorkspace.css";

type BaseShellProps = Pick<
  ComponentProps<typeof WorkspaceShell>,
  "session" | "onNavigate" | "onOpenAuth" | "onOpenCashflow" | "onLogout"
>;

interface StockPageProps extends BaseShellProps {
  onActiveReportChange?: (report: ActivePageReport | null) => void;
  onOpenChatbot?: (report?: ActivePageReport | null) => void;
}

type AnalysisTab = "chart" | "suitability" | "risk" | "fundamental" | "news";
type RiskFilter = "ALL" | "LOW" | "MEDIUM" | "HIGH";

const DEFAULT_GUEST_AMOUNT = 20_000_000;

function StockChartContent({
  stock,
  trend,
}: {
  stock: StockListing;
  trend?: StockQuantTrend | null;
}) {
  const loadChart = useCallback(
    (signal: AbortSignal) => getStockChart(stock.symbol, signal),
    [stock.symbol],
  );
  const chart = useMarketData(loadChart);

  return (
    <div className="ax-chart-tab">
      <div className="ax-section-head">
        <div>
          <h3 className="ax-section-title">
            Diễn biến giá {stock.symbol} ({stock.exchange})
          </h3>
          <p className="market-muted">
            {stock.company_name} · {stock.sector}
          </p>
        </div>
        {chart.result.status === "ready" && (
          <span className="ax-meta-text">
            {chart.result.data.source === "market" ? "Dữ liệu phiên giao dịch" : "Dữ liệu lưu gần nhất"}
            {" · "}
            {marketDate(chart.result.data.as_of_date)}
          </span>
        )}
      </div>

      {chart.result.status === "ready" && chart.result.data.chart_series.length > 0 ? (
        <StockPriceChart series={chart.result.data.chart_series} trend={trend} />
      ) : (
        <MarketStatus result={chart.result} loading="Đang tải lịch sử giá…" onRetry={chart.retry} />
      )}
    </div>
  );
}

export function StockPage(props: StockPageProps) {
  const { session, onActiveReportChange, onOpenChatbot } = props;
  useMarketTitle("Phân tích cổ phiếu");

  const universe = useMarketData(getStockUniverse);
  const stocks = universe.result.status === "ready" ? universe.result.data.items : [];
  const benchmark = universe.result.status === "ready" ? universe.result.data.benchmark : null;

  const [filter, setFilter] = useState("");
  const [sectorFilter, setSectorFilter] = useState("ALL");
  const [riskFilter, setRiskFilter] = useState<RiskFilter>("ALL");
  const [selectedSymbol, setSelectedSymbol] = useState("FPT");
  const [activeTab, setActiveTab] = useState<AnalysisTab>("chart");
  const picker = useRef<HTMLDetailsElement>(null);

  const savedCashflow = session?.account.PersonalCashflow ?? null;
  const [cashflowMode, setCashflowMode] = useState<CashflowMode>(() =>
    savedCashflow ? "saved" : "none",
  );
  const [customCashflow, setCustomCashflow] = useState<PersonalCashflowPayload | null>(null);
  const [intendedAmount, setIntendedAmount] = useState<number>(() =>
    savedCashflow && savedCashflow.invest > 0 ? savedCashflow.invest : DEFAULT_GUEST_AMOUNT,
  );
  const [stressParams, setStressParams] = useState<CashflowStressParams>({
    minimumReserveMonths: 6,
    incomeDropPct: 30,
    expenseIncreasePct: 10,
  });

  // Sync automatically when user logs in or updates PersonalCashflowModal
  const prevSavedRef = useRef<PersonalCashflowPayload | null>(savedCashflow);
  useEffect(() => {
    const prev = prevSavedRef.current;
    prevSavedRef.current = savedCashflow;
    if (savedCashflow && !prev) {
      setCashflowMode("saved");
      if (savedCashflow.invest > 0) {
        setIntendedAmount(savedCashflow.invest);
      }
    } else if (!savedCashflow && prev && cashflowMode === "saved") {
      setCashflowMode(customCashflow ? "custom" : "none");
    } else if (
      savedCashflow &&
      prev &&
      cashflowMode === "saved" &&
      savedCashflow.invest !== prev.invest &&
      savedCashflow.invest > 0
    ) {
      setIntendedAmount(savedCashflow.invest);
    }
  }, [savedCashflow, cashflowMode, customCashflow]);

  const activeCashflow: PersonalCashflowPayload | null =
    cashflowMode === "saved"
      ? savedCashflow
      : cashflowMode === "custom"
        ? customCashflow
        : null;

  const stock = stocks.find((item) => item.symbol === selectedSymbol) ?? stocks[0];

  const [analysis, setAnalysis] = useState<StockAnalysis | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisRetryTick, setAnalysisRetryTick] = useState(0);
  const [suitabilityUpdating, setSuitabilityUpdating] = useState(false);

  const [newsState, setNewsState] = useState<
    | { status: "idle" }
    | { status: "loading" }
    | { status: "ready"; data: StockNews }
    | { status: "error"; message: string }
  >({ status: "idle" });
  const [newsReloadTick, setNewsReloadTick] = useState(0);

  const suitabilitySignature = useMemo(
    () =>
      JSON.stringify({
        symbol: stock?.symbol ?? "",
        intendedAmount,
        activeCashflow,
        stressParams,
      }),
    [stock?.symbol, intendedAmount, activeCashflow, stressParams],
  );

  const latestSuitabilityInputsRef = useRef({
    intendedAmount,
    activeCashflow,
    stressParams,
    idToken: session?.idToken ?? null,
    cashflowMode,
  });
  latestSuitabilityInputsRef.current = {
    intendedAmount,
    activeCashflow,
    stressParams,
    idToken: session?.idToken ?? null,
    cashflowMode,
  };

  const lastLoadedSigRef = useRef<string>("");

  // Load offline Steps 1-3 whenever selected stock changes (< 5ms, zero LLM)
  useEffect(() => {
    if (!stock) return;
    const controller = new AbortController();
    const {
      intendedAmount: amt,
      activeCashflow: cf,
      stressParams: sp,
      idToken,
      cashflowMode: mode,
    } = latestSuitabilityInputsRef.current;

    const currentSig = JSON.stringify({
      symbol: stock.symbol,
      intendedAmount: amt,
      activeCashflow: cf,
      stressParams: sp,
    });

    setAnalysisLoading(true);
    setAnalysisError(null);
    setNewsState({ status: "idle" });

    analyzeStock(stock.symbol, controller.signal, {
      intended_investment_vnd: amt,
      personal_cashflow: cf,
      use_saved_cashflow: mode === "saved" && !cf && Boolean(idToken),
      income_drop_pct: sp.incomeDropPct,
      expense_increase_pct: sp.expenseIncreasePct,
      minimum_reserve_months: sp.minimumReserveMonths,
      idToken,
    }).then(
      (data) => {
        if (controller.signal.aborted) return;
        lastLoadedSigRef.current = currentSig;
        setAnalysis(data);
        setAnalysisLoading(false);
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setAnalysis(null);
        setAnalysisError(marketError(error));
        setAnalysisLoading(false);
      },
    );

    return () => controller.abort();
  }, [stock, analysisRetryTick]);

  // Debounced < 2ms Step 3 Suitability update when slider / cashflow / stress changes
  useEffect(() => {
    if (!stock || !analysis || analysis.symbol !== stock.symbol) return;
    if (suitabilitySignature === lastLoadedSigRef.current) return;

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setSuitabilityUpdating(true);
      runStockSuitabilityStep(
        stock.symbol,
        {
          intended_investment_vnd: intendedAmount,
          personal_cashflow: activeCashflow,
          use_saved_cashflow: cashflowMode === "saved" && !activeCashflow && Boolean(session?.idToken),
          income_drop_pct: stressParams.incomeDropPct,
          expense_increase_pct: stressParams.expenseIncreasePct,
          minimum_reserve_months: stressParams.minimumReserveMonths,
          idToken: session?.idToken ?? null,
        },
        controller.signal,
      ).then(
        (suit) => {
          if (controller.signal.aborted) return;
          lastLoadedSigRef.current = suitabilitySignature;
          setAnalysis((prev) =>
            prev && prev.symbol === suit.symbol
              ? {
                  ...prev,
                  suitability_status: suit.suitability_status,
                  cashflow_checked: suit.cashflow_checked,
                  order_reality: suit.order_reality,
                  stress_test_vnd: suit.stress_test_vnd,
                  sizing_recommendation: suit.sizing_recommendation,
                  cashflow_fit: suit.cashflow_fit,
                  cashflow_analysis: suit.cashflow_analysis,
                  risk_flags: suit.risk_flags,
                  stock_risk_flags: suit.stock_risk_flags,
                  cashflow_risk_flags: suit.cashflow_risk_flags,
                  actionable_steps: suit.actionable_steps,
                }
              : prev,
          );
          setSuitabilityUpdating(false);
        },
        () => {
          if (!controller.signal.aborted) {
            setSuitabilityUpdating(false);
          }
        },
      );
    }, 150);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [
    stock,
    analysis,
    suitabilitySignature,
    intendedAmount,
    activeCashflow,
    cashflowMode,
    stressParams,
    session?.idToken,
  ]);

  // Lazy load Stock News only when user visits the "Tin tức" tab
  useEffect(() => {
    if (!stock || activeTab !== "news") return;
    if (newsState.status === "ready") return;
    const controller = new AbortController();
    setNewsState({ status: "loading" });
    getStockNews(stock, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setNewsState({ status: "ready", data });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) {
          setNewsState({ status: "error", message: marketError(error) });
        }
      },
    );
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stock, activeTab, newsReloadTick]);

  // Build grounded Chatbot report payload: Stock analysis + Personal Cashflow (+ news if loaded)
  const loadedNewsText = newsState.status === "ready" ? newsState.data.stock_info : null;
  const activeChatbotReport = useMemo<ActivePageReport | null>(() => {
    if (!analysis || !stock || analysis.symbol !== stock.symbol) return null;

    const reportPayload: Record<string, unknown> = {
      symbol: analysis.symbol,
      company_name: analysis.company_name,
      exchange: analysis.exchange,
      sector: analysis.sector,
      accounting_regime: analysis.accounting_regime,
      as_of_date: analysis.as_of_date,
      latest_period: analysis.latest_period,
      suitability_status: analysis.suitability_status ?? analysis.cashflow_fit.suitability_status,
      cashflow_checked: analysis.cashflow_checked ?? Boolean(analysis.cashflow_analysis),
      personal_cashflow: activeCashflow
        ? { ...activeCashflow, invest: intendedAmount }
        : null,
      cashflow_context: {
        mode: cashflowMode,
        intended_investment_vnd: intendedAmount,
        minimum_reserve_months: stressParams.minimumReserveMonths,
        income_drop_pct: stressParams.incomeDropPct,
        expense_increase_pct: stressParams.expenseIncreasePct,
      },
      order_reality: analysis.order_reality,
      sizing_recommendation: analysis.sizing_recommendation,
      cashflow_fit: analysis.cashflow_fit,
      cashflow_analysis: analysis.cashflow_analysis ?? null,
      stress_test_vnd: analysis.stress_test_vnd,
      stock_risk_flags: analysis.stock_risk_flags,
      cashflow_risk_flags: analysis.cashflow_risk_flags,
      actionable_steps: analysis.actionable_steps,
      fundamental_scorecard: analysis.fundamental_scorecard,
      quant_metrics: analysis.quant_metrics,
      quant_details: analysis.quant_details,
      official_filings: analysis.official_filings,
    };

    if (loadedNewsText) {
      reportPayload.stock_news = loadedNewsText.slice(0, 2500);
    }

    return {
      module: "stock",
      title: `Phân tích cổ phiếu ${analysis.symbol} (${analysis.company_name})`,
      report: reportPayload,
    };
  }, [
    analysis,
    stock,
    activeCashflow,
    cashflowMode,
    intendedAmount,
    stressParams,
    loadedNewsText,
  ]);

  useEffect(() => {
    if (suitabilityUpdating) return;
    onActiveReportChange?.(activeChatbotReport);
  }, [activeChatbotReport, suitabilityUpdating, onActiveReportChange]);

  useEffect(() => {
    return () => {
      onActiveReportChange?.(null);
    };
  }, [onActiveReportChange]);

  const sectors = useMemo(
    () => Array.from(new Set(stocks.map((item) => item.sector))).sort((a, b) => a.localeCompare(b, "vi")),
    [stocks],
  );

  const term = filter.trim().toLocaleLowerCase("vi");
  const matches = useMemo(
    () =>
      stocks.filter((item) => {
        if (sectorFilter !== "ALL" && item.sector !== sectorFilter) return false;
        if (riskFilter !== "ALL" && item.risk_tier !== riskFilter) return false;
        if (!term) return true;
        return (
          item.symbol.toLowerCase().includes(term) ||
          item.company_name.toLocaleLowerCase("vi").includes(term) ||
          item.sector.toLocaleLowerCase("vi").includes(term)
        );
      }),
    [stocks, sectorFilter, riskFilter, term],
  );

  const confirmStock = (item: StockListing) => {
    setSelectedSymbol(item.symbol);
    setFilter("");
    if (picker.current) {
      picker.current.open = false;
      picker.current.querySelector("summary")?.focus();
    }
  };

  const amountPresets = useMemo<QuickAmountPreset[]>(() => {
    const list: QuickAmountPreset[] = [];
    const seen = new Set<number>();
    const pushUnique = (label: string, amount: number, hint?: string) => {
      const rounded = Math.round(amount);
      if (rounded <= 0 || seen.has(rounded)) return;
      seen.add(rounded);
      list.push({ label, amount: rounded, hint });
    };

    const minLot = analysis?.order_reality.min_lot_cost_vnd;
    if (minLot && minLot > 0) {
      pushUnique("1 lô tối thiểu", minLot, "Mức tiền tối thiểu để mua 1 lô chẵn 100 cp");
    }

    const recMax = analysis?.sizing_recommendation.recommended_max_for_stock_vnd;
    if (recMax != null && recMax > 0) {
      pushUnique(`Mức an toàn ${analysis?.symbol ?? ""}`, recMax, "Hạn mức khuyến nghị riêng cho mã này");
    }

    if (activeCashflow) {
      const cfSum = computeCashflowSummary(
        activeCashflow,
        stressParams.minimumReserveMonths,
        stressParams.incomeDropPct,
        stressParams.expenseIncreasePct,
      );
      if (cfSum && cfSum.suggestedMaxInvestment > 0) {
        pushUnique("50% vốn nhàn rỗi", cfSum.suggestedMaxInvestment * 0.5);
        pushUnique("100% vốn nhàn rỗi", cfSum.suggestedMaxInvestment);
      }
    } else {
      pushUnique("10 triệu", 10_000_000);
      pushUnique("25 triệu", 25_000_000);
      pushUnique("50 triệu", 50_000_000);
    }

    return list;
  }, [analysis, activeCashflow, stressParams]);

  const currentAnalysis =
    stock && analysis && analysis.symbol === stock.symbol ? analysis : null;
  const verdictTone = currentAnalysis
    ? SUITABILITY_META[
        currentAnalysis.suitability_status ?? currentAnalysis.cashflow_fit.suitability_status
      ]?.tone ?? "neutral"
    : null;

  const topbarActions =
    currentAnalysis && onOpenChatbot ? (
      <button
        type="button"
        className="ws-btn ws-btn-secondary ws-btn-sm"
        onClick={() => onOpenChatbot(activeChatbotReport)}
      >
        <ChatCircleDots size={16} aria-hidden="true" />
        <span>Hỏi trợ lý AI về {currentAnalysis.symbol}</span>
      </button>
    ) : undefined;

  return (
    <WorkspaceShell
      {...props}
      activeNav="stocks"
      title="Phân tích cổ phiếu"
      subtitle="Chọn mã cổ phiếu và số tiền định mua để xem biểu đồ giá, đánh giá phù hợp ví tiền, đo lường rủi ro, sức khỏe doanh nghiệp và tin tức."
      topbarActions={topbarActions}
    >
      <div className="market-page ax-stock-page">
        {/* BAND 1: Unified Stock Selector + Cashflow Control Bar */}
        <section className="market-panel ax-control-panel" aria-labelledby="stock-search-heading">
          <div className="ax-control-top">
            <h2 id="stock-search-heading" className="ws-sr-only">
              Chọn cổ phiếu VN50
            </h2>

            {stock && (
              <details className="ax-stock-picker" ref={picker}>
                <summary>
                  <div className="ax-picker-selected">
                    <strong className="ax-picker-symbol">{stock.symbol}</strong>
                    <div className="ax-picker-info">
                      <span className="ax-picker-name">{stock.company_name}</span>
                      <span className="ax-meta-text">
                        {stock.exchange} · {stock.sector}
                        {stock.close_price_vnd != null
                          ? ` · Giá gần nhất ${marketNumber(stock.close_price_vnd, " ₫")}`
                          : ""}
                      </span>
                    </div>
                  </div>
                  <span className="ax-picker-change">
                    <span>Đổi mã</span>
                    <CaretDown size={15} aria-hidden="true" />
                  </span>
                </summary>

                <div className="ax-picker-dropdown">
                  <div className="stk-picker-filters">
                    <div className="market-search-field">
                      <MagnifyingGlass size={18} aria-hidden="true" />
                      <input
                        type="search"
                        aria-label="Tìm theo mã, tên công ty hoặc ngành"
                        value={filter}
                        placeholder="Tìm theo mã, tên công ty hoặc ngành…"
                        onChange={(event) => {
                          const value = event.target.value;
                          setFilter(value);
                          const exact = stocks.find((item) => item.symbol === value.trim().toUpperCase());
                          if (exact) setSelectedSymbol(exact.symbol);
                        }}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" && matches.length === 1) {
                            event.preventDefault();
                            confirmStock(matches[0]);
                          }
                        }}
                      />
                    </div>

                    <select
                      aria-label="Lọc theo ngành"
                      className="stk-sector-select"
                      value={sectorFilter}
                      onChange={(event) => setSectorFilter(event.target.value)}
                    >
                      <option value="ALL">Tất cả ngành ({sectors.length})</option>
                      {sectors.map((sec) => (
                        <option key={sec} value={sec}>
                          {sec}
                        </option>
                      ))}
                    </select>

                    <div className="market-ranges" role="group" aria-label="Lọc theo độ biến động">
                      {(
                        [
                          { id: "ALL", label: "Tất cả" },
                          { id: "LOW", label: "Ít biến động" },
                          { id: "MEDIUM", label: "Vừa" },
                          { id: "HIGH", label: "Biến động mạnh" },
                        ] as const
                      ).map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          aria-pressed={riskFilter === opt.id}
                          onClick={() => setRiskFilter(opt.id)}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <p className="ax-meta-text" role="status" style={{ marginTop: "10px" }}>
                    {matches.length
                      ? `Hiển thị ${matches.length} trên ${stocks.length} mã VN50`
                      : "Không tìm thấy mã phù hợp."}
                  </p>

                  {matches.length > 0 && (
                    <ul className="market-stock-list stk-rich-list">
                      {matches.map((item) => {
                        const tier = item.risk_tier ? RISK_TIER_META[item.risk_tier] : null;
                        return (
                          <li key={item.symbol}>
                            <button
                              type="button"
                              aria-pressed={item.symbol === stock.symbol}
                              onClick={() => confirmStock(item)}
                            >
                              <strong>{item.symbol}</strong>
                              <span className="stk-list-company">
                                <span>{item.company_name}</span>
                                <small>
                                  {item.exchange} · {item.sector}
                                </small>
                              </span>
                              <span className="stk-list-meta">
                                {item.overall_score != null && (
                                  <small className="ws-num">
                                    Sức khỏe {formatDecimalVi(item.overall_score)}/100
                                  </small>
                                )}
                                {tier && (
                                  <span className="ax-inline-label">
                                    <span className={`ax-dot is-${tier.tone}`} aria-hidden="true" />
                                    <small>{tier.label}</small>
                                  </span>
                                )}
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </details>
            )}

            {benchmark && (
              <div className="ax-bench-inline" aria-label="Bối cảnh thị trường VN-Index">
                <span>VN-Index</span>
                <strong className="ws-num">
                  {benchmark.close != null ? formatDecimalVi(benchmark.close) : "—"}
                </strong>
                <span className={`ws-num ${(benchmark.return_1m_pct ?? 0) < 0 ? "is-danger" : "is-positive"}`}>
                  1 tháng {formatSignedPct(benchmark.return_1m_pct)}
                </span>
                {benchmark.trend_regime && TREND_META[benchmark.trend_regime] && (
                  <span className="ax-inline-label">
                    <span className={`ax-dot is-${TREND_META[benchmark.trend_regime].tone}`} aria-hidden="true" />
                    <span>{TREND_META[benchmark.trend_regime].label}</span>
                  </span>
                )}
              </div>
            )}
          </div>

          <MarketStatus result={universe.result} loading="Đang tải danh sách VN50…" onRetry={universe.retry} />
          {universe.result.status === "ready" && !stock && (
            <p className="market-muted">Danh sách cổ phiếu hiện chưa có dữ liệu.</p>
          )}

          {stock && (
            <CashflowContextBar
              embedded
              session={props.session}
              cashflowMode={cashflowMode}
              onChangeCashflowMode={setCashflowMode}
              customCashflow={customCashflow}
              onChangeCustomCashflow={setCustomCashflow}
              intendedAmount={intendedAmount}
              onChangeIntendedAmount={setIntendedAmount}
              stressParams={stressParams}
              onChangeStressParams={setStressParams}
              presets={amountPresets}
              sliderMaxVnd={
                analysis?.order_reality.min_lot_cost_vnd
                  ? analysis.order_reality.min_lot_cost_vnd * 12
                  : undefined
              }
              assetLabel={`cổ phiếu ${stock.symbol}`}
              onOpenCashflow={props.onOpenCashflow}
              onOpenAuth={props.onOpenAuth}
            />
          )}
        </section>

        {/* BAND 2: 5 Clean Tabs (Chart, Suitability, Risk, Fundamental, News) */}
        {stock && (
          <section className="market-panel stk-tabs-panel" aria-label={`Thông tin chi tiết ${stock.symbol}`}>
            <div className="stk-tablist" role="tablist" aria-label="Các mục phân tích cổ phiếu">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "chart"}
                className={`stk-tab ${activeTab === "chart" ? "is-active" : ""}`}
                onClick={() => setActiveTab("chart")}
              >
                <ChartLineUp size={17} aria-hidden="true" />
                <span>Biểu đồ giá</span>
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "suitability"}
                className={`stk-tab ${activeTab === "suitability" ? "is-active" : ""}`}
                onClick={() => setActiveTab("suitability")}
              >
                <Wallet size={17} aria-hidden="true" />
                <span>Đánh giá phù hợp</span>
                {verdictTone && (
                  <span
                    className={`ax-dot is-${verdictTone}`}
                    aria-label="Trạng thái phù hợp"
                  />
                )}
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "risk"}
                className={`stk-tab ${activeTab === "risk" ? "is-active" : ""}`}
                onClick={() => setActiveTab("risk")}
              >
                <ChartBar size={17} aria-hidden="true" />
                <span>Đo lường rủi ro</span>
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "fundamental"}
                className={`stk-tab ${activeTab === "fundamental" ? "is-active" : ""}`}
                onClick={() => setActiveTab("fundamental")}
              >
                <ShieldCheck size={17} aria-hidden="true" />
                <span>
                  Sức khỏe doanh nghiệp
                  {currentAnalysis && currentAnalysis.fundamental_scorecard.overall_score != null
                    ? ` (${formatDecimalVi(currentAnalysis.fundamental_scorecard.overall_score)}/100)`
                    : ""}
                </span>
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "news"}
                className={`stk-tab ${activeTab === "news" ? "is-active" : ""}`}
                onClick={() => setActiveTab("news")}
              >
                <Newspaper size={17} aria-hidden="true" />
                <span>Tin tức {stock.symbol}</span>
              </button>
            </div>

            <div className="stk-tab-panel" role="tabpanel">
              {activeTab === "chart" && (
                <StockChartContent
                  key={stock.symbol}
                  stock={stock}
                  trend={currentAnalysis?.quant_details?.trend ?? null}
                />
              )}

              {activeTab !== "chart" && activeTab !== "news" && analysisLoading && (
                <p className="market-status" role="status">
                  Đang kiểm tra dữ liệu giá, sức khỏe doanh nghiệp và dòng tiền cho {stock.symbol}…
                </p>
              )}

              {activeTab !== "chart" && activeTab !== "news" && !analysisLoading && analysisError && (
                <div className="market-status market-status-error" role="alert">
                  <p>{analysisError}</p>
                  <button
                    type="button"
                    className="market-secondary"
                    onClick={() => setAnalysisRetryTick((t) => t + 1)}
                  >
                    Thử lại
                  </button>
                </div>
              )}

              {activeTab === "suitability" && currentAnalysis && (
                <StockSuitabilityHero
                  analysis={currentAnalysis}
                  minimumReserveMonths={stressParams.minimumReserveMonths}
                  updating={suitabilityUpdating}
                  onApplyRecommendedAmount={(amt) => setIntendedAmount(amt)}
                  onOpenCashflow={props.onOpenCashflow}
                />
              )}

              {activeTab === "risk" && currentAnalysis && (
                <StockQuantPanel analysis={currentAnalysis} />
              )}

              {activeTab === "fundamental" && currentAnalysis && (
                <StockFundamentalPanel analysis={currentAnalysis} />
              )}

              {activeTab === "news" && (
                <div className="ax-section">
                  <div className="ax-section-head">
                    <h3 className="ax-section-title">Bản tin mới nhất về {stock.symbol}</h3>
                    {newsState.status === "ready" && (
                      <span className="ax-meta-text">
                        Tổng hợp từ web · {marketDate(newsState.data.date)}
                      </span>
                    )}
                  </div>
                  {newsState.status === "ready" ? (
                    <MarketDigest text={newsState.data.stock_info} />
                  ) : newsState.status === "error" ? (
                    <div className="market-status market-status-error" role="alert">
                      <p>{newsState.message}</p>
                      <button
                        type="button"
                        className="market-secondary"
                        onClick={() => setNewsReloadTick((t) => t + 1)}
                      >
                        Thử lại
                      </button>
                    </div>
                  ) : (
                    <p className="market-status" role="status">
                      Đang lấy bản tin hôm nay cho {stock.symbol}…
                    </p>
                  )}
                </div>
              )}
            </div>
          </section>
        )}

        {/* BAND 3: Standalone Collapsible Financial Filings Section (collapsed by default) */}
        {stock && currentAnalysis && <StockFilingsSection analysis={currentAnalysis} />}
      </div>
    </WorkspaceShell>
  );
}

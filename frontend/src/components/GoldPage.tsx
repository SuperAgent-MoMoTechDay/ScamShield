import { useCallback, useEffect, useMemo, useRef, useState, type ComponentProps } from "react";
import {
  ChartBar,
  ChartLineUp,
  ChatCircleDots,
  Coins,
  Newspaper,
  Wallet,
} from "@phosphor-icons/react";
import type { PersonalCashflowPayload } from "../api/auth";
import type { ActivePageReport } from "../api/chatbot";
import {
  analyzeGoldFull,
  getGoldHistory,
  getGoldMarket,
  type GoldFullAnalysis,
} from "../api/market";
import { computeCashflowSummary } from "../utils/cashflow";
import { formatCompactVnd, formatDecimalVi } from "../utils/formatters";
import {
  CashflowContextBar,
  type CashflowMode,
  type CashflowStressParams,
  type QuickAmountPreset,
} from "./market/CashflowContextBar";
import { GoldQuantPanel } from "./gold/GoldQuantPanel";
import { GoldSuitabilityPanel } from "./gold/GoldSuitabilityPanel";
import { GoldPriceChart } from "./GoldPriceChart";
import { MarketDigest } from "./MarketDigest";
import { MarketStatus } from "./MarketStatus";
import { SUITABILITY_META } from "./stock/stockLabels";
import { WorkspaceShell } from "./WorkspaceShell";
import { marketError, useMarketData, useMarketTitle } from "./marketView";
import "./MarketPage.css";
import "./stock/StockWorkspace.css";
import "./gold/GoldWorkspace.css";

type BaseShellProps = Pick<
  ComponentProps<typeof WorkspaceShell>,
  "session" | "onNavigate" | "onOpenAuth" | "onOpenCashflow" | "onLogout"
>;

interface GoldPageProps extends BaseShellProps {
  onActiveReportChange?: (report: ActivePageReport | null) => void;
  onOpenChatbot?: (report?: ActivePageReport | null) => void;
}

type GoldProduct = "sjc" | "pnj-ring";
type GoldTab = "chart" | "suitability" | "risk" | "news";

const PRODUCTS: { id: GoldProduct; label: string }[] = [
  { id: "sjc", label: "Vàng miếng SJC" },
  { id: "pnj-ring", label: "Nhẫn trơn PNJ 9999" },
];

const PERIODS = [
  { days: 30, label: "1 tháng" },
  { days: 90, label: "3 tháng" },
  { days: 180, label: "6 tháng" },
  { days: 365, label: "1 năm" },
];

const DEFAULT_GUEST_AMOUNT = 20_000_000;

export function GoldPage(props: GoldPageProps) {
  const { session, onActiveReportChange, onOpenChatbot } = props;
  useMarketTitle("Thị trường vàng");

  const [product, setProduct] = useState<GoldProduct>("sjc");
  const [days, setDays] = useState(30);
  const [horizon, setHorizon] = useState(21);
  const [activeTab, setActiveTab] = useState<GoldTab>("chart");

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

  // Sync automatically when user logs in or edits PersonalCashflowModal
  const prevSavedRef = useRef<PersonalCashflowPayload | null>(savedCashflow);
  useEffect(() => {
    const prev = prevSavedRef.current;
    prevSavedRef.current = savedCashflow;
    if (savedCashflow && !prev) {
      setCashflowMode("saved");
      if (savedCashflow.invest > 0) setIntendedAmount(savedCashflow.invest);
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

  // Chart history from PNJ (with persistent server cache + auto backfill)
  const loadHistory = useCallback(
    (signal: AbortSignal) => getGoldHistory(product, days, signal),
    [product, days],
  );
  const history = useMarketData(loadHistory);

  // Quant + Personal Cashflow analysis (cached on backend, debounced for slider)
  const [analysis, setAnalysis] = useState<GoldFullAnalysis | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisUpdating, setAnalysisUpdating] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisRetryTick, setAnalysisRetryTick] = useState(0);

  const sourceKey = `${product}:${horizon}`;
  const prevSourceKeyRef = useRef<string>("");

  useEffect(() => {
    const isMajorChange = sourceKey !== prevSourceKeyRef.current || analysis == null;
    const controller = new AbortController();

    const run = () => {
      if (isMajorChange) {
        setAnalysisLoading(true);
      } else {
        setAnalysisUpdating(true);
      }
      setAnalysisError(null);

      analyzeGoldFull(
        {
          source_mode: "pnj",
          product,
          lookback_days: 180,
          horizon,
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
        (data) => {
          if (controller.signal.aborted) return;
          prevSourceKeyRef.current = sourceKey;
          setAnalysis(data);
          setAnalysisLoading(false);
          setAnalysisUpdating(false);
        },
        (error: unknown) => {
          if (controller.signal.aborted) return;
          if (isMajorChange) setAnalysis(null);
          setAnalysisError(marketError(error));
          setAnalysisLoading(false);
          setAnalysisUpdating(false);
        },
      );
    };

    const delay = isMajorChange ? 0 : 160;
    const timer = window.setTimeout(run, delay);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    sourceKey,
    product,
    horizon,
    intendedAmount,
    activeCashflow,
    cashflowMode,
    stressParams,
    session?.idToken,
    analysisRetryTick,
  ]);

  // Lazy load Gold News only when user visits the "Tin tức vàng" tab
  const [newsState, setNewsState] = useState<
    | { status: "idle" }
    | { status: "loading" }
    | { status: "ready"; text: string }
    | { status: "error"; message: string }
  >({ status: "idle" });
  const [newsReloadTick, setNewsReloadTick] = useState(0);

  useEffect(() => {
    if (activeTab !== "news") return;
    if (newsState.status === "ready") return;
    const controller = new AbortController();
    setNewsState({ status: "loading" });
    getGoldMarket(controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) setNewsState({ status: "ready", text: data.gold_info });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) {
          setNewsState({ status: "error", message: marketError(error) });
        }
      },
    );
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, newsReloadTick]);

  // Build grounded Chatbot report payload: Gold Quant + Suitability + Personal Cashflow (+ news if loaded)
  const loadedNewsText = newsState.status === "ready" ? newsState.text : null;
  const activeChatbotReport = useMemo<ActivePageReport | null>(() => {
    if (!analysis) return null;

    const reportPayload: Record<string, unknown> = {
      source_mode: analysis.source_mode,
      product: analysis.product,
      product_name: analysis.product_name,
      as_of_date: analysis.as_of_date,
      latest_quoted_at: analysis.latest_quoted_at,
      suitability_status: analysis.suitability_status,
      cashflow_checked: analysis.cashflow_checked,
      personal_cashflow: activeCashflow
        ? { ...activeCashflow, invest: intendedAmount }
        : null,
      cashflow_context: {
        mode: cashflowMode,
        intended_investment_vnd: intendedAmount,
        holding_horizon_sessions: horizon,
        minimum_reserve_months: stressParams.minimumReserveMonths,
        income_drop_pct: stressParams.incomeDropPct,
        expense_increase_pct: stressParams.expenseIncreasePct,
      },
      order_reality: analysis.order_reality,
      sizing_recommendation: analysis.sizing_recommendation,
      cashflow_fit: analysis.cashflow_fit,
      cashflow_analysis: analysis.cashflow_analysis ?? null,
      cash_stress: analysis.cash_stress ?? null,
      gold_risk_flags: analysis.gold_risk_flags,
      cashflow_risk_flags: analysis.cashflow_risk_flags,
      actionable_steps: analysis.actionable_steps,
      quant: analysis.quant,
      history_meta: analysis.history_meta,
    };

    if (loadedNewsText) {
      reportPayload.gold_news = loadedNewsText.slice(0, 2500);
    }

    return {
      module: "gold",
      title: `Phân tích vàng — ${analysis.product_name}`,
      report: reportPayload,
    };
  }, [
    analysis,
    activeCashflow,
    cashflowMode,
    intendedAmount,
    horizon,
    stressParams,
    loadedNewsText,
  ]);

  useEffect(() => {
    if (analysisUpdating) return;
    onActiveReportChange?.(activeChatbotReport);
  }, [activeChatbotReport, analysisUpdating, onActiveReportChange]);

  useEffect(() => {
    return () => {
      onActiveReportChange?.(null);
    };
  }, [onActiveReportChange]);

  // Live quote summary from either analysis or chart history
  const latestQuote = useMemo(() => {
    if (analysis) {
      return {
        buy: analysis.order_reality.buy_price,
        sell: analysis.order_reality.sell_price,
        spreadPct: analysis.order_reality.spread_pct,
        isVndLuong: analysis.order_reality.is_vnd_luong,
        currency: analysis.order_reality.currency,
        unit: analysis.order_reality.weight_unit,
      };
    }
    if (history.result.status === "ready" && history.result.data.points.length > 0) {
      const pt = history.result.data.points[history.result.data.points.length - 1];
      return {
        buy: pt.buy,
        sell: pt.sell,
        spreadPct: pt.sell > 0 ? ((pt.sell - pt.buy) / pt.sell) * 100 : 0,
        isVndLuong: true,
        currency: "VND",
        unit: "lượng",
      };
    }
    return null;
  }, [analysis, history.result]);

  // Quick amount presets tailored to real gold units (1 chỉ, 5 chỉ, 1 lượng, safe max, cashflow %)
  const amountPresets = useMemo<QuickAmountPreset[]>(() => {
    const list: QuickAmountPreset[] = [];
    const seen = new Set<number>();
    const pushUnique = (label: string, amount: number, hint?: string) => {
      const rounded = Math.round(amount);
      if (rounded <= 0 || seen.has(rounded)) return;
      seen.add(rounded);
      list.push({ label, amount: rounded, hint });
    };

    if (latestQuote?.isVndLuong && latestQuote.sell > 0) {
      const oneChi = latestQuote.sell / 10;
      pushUnique("1 chỉ", oneChi, "Khoảng 1 chỉ theo giá bán ra mới nhất");
      pushUnique("5 chỉ", oneChi * 5, "Nửa lượng vàng");
      pushUnique("1 lượng", latestQuote.sell, "1 lượng (10 chỉ) theo giá bán ra mới nhất");
    }

    const recMax = analysis?.sizing_recommendation.recommended_max_for_gold_vnd;
    if (recMax != null && recMax > 0) {
      pushUnique("Mức an toàn", recMax, "Hạn mức khuyến nghị phù hợp dòng tiền");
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
    } else if (list.length === 0) {
      pushUnique("15 triệu", 15_000_000);
      pushUnique("50 triệu", 50_000_000);
      pushUnique("100 triệu", 100_000_000);
    }

    return list;
  }, [latestQuote, analysis, activeCashflow, stressParams]);

  const verdictTone = analysis
    ? SUITABILITY_META[analysis.suitability_status]?.tone ?? "neutral"
    : null;

  const activeProductLabel = PRODUCTS.find((p) => p.id === product)?.label ?? "Vàng";

  const topbarActions =
    analysis && onOpenChatbot ? (
      <button
        type="button"
        className="ws-btn ws-btn-secondary ws-btn-sm"
        onClick={() => onOpenChatbot(activeChatbotReport)}
      >
        <ChatCircleDots size={16} aria-hidden="true" />
        <span>Hỏi trợ lý AI về vàng</span>
      </button>
    ) : undefined;

  return (
    <WorkspaceShell
      {...props}
      activeNav="gold"
      title="Thị trường vàng"
      subtitle="Theo dõi giá vàng tự động cập nhật từ PNJ, kiểm tra mức phù hợp với dòng tiền cá nhân và đo lường rủi ro chênh lệch mua–bán."
      topbarActions={topbarActions}
    >
      <div className="market-page ax-stock-page">
        {/* BAND 1: Unified Gold Selector + Live Price Strip + Personal Cashflow Bar */}
        <section className="market-panel ax-control-panel" aria-labelledby="gold-control-heading">
          <h2 id="gold-control-heading" className="ws-sr-only">
            Chọn loại vàng và số tiền dự kiến mua
          </h2>

          <div className="gld-selector-row">
            <div className="gld-product-switch" role="group" aria-label="Chọn loại vàng theo dõi">
              {PRODUCTS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="gld-product-btn"
                  aria-pressed={product === item.id}
                  onClick={() => setProduct(item.id)}
                >
                  <Coins size={17} aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              ))}
            </div>

            {latestQuote && (
              <div className="gld-live-strip" aria-label="Tóm tắt giá vàng gần nhất">
                <span>
                  Mua vào{" "}
                  <strong className="ws-num">
                    {latestQuote.isVndLuong
                      ? formatCompactVnd(latestQuote.buy)
                      : `${formatDecimalVi(latestQuote.buy, 2)} ${latestQuote.currency}`}
                  </strong>
                </span>
                <span className="ax-sep" aria-hidden="true">·</span>
                <span>
                  Bán ra{" "}
                  <strong className="ws-num">
                    {latestQuote.isVndLuong
                      ? formatCompactVnd(latestQuote.sell)
                      : `${formatDecimalVi(latestQuote.sell, 2)} ${latestQuote.currency}`}
                  </strong>
                </span>
                <span className="ax-sep" aria-hidden="true">·</span>
                <span>
                  Chênh lệch{" "}
                  <strong className="ws-num">{formatDecimalVi(latestQuote.spreadPct, 2)}%</strong>
                </span>
              </div>
            )}
          </div>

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
              latestQuote?.isVndLuong && latestQuote.sell > 0
                ? Math.round(latestQuote.sell * 3)
                : 300_000_000
            }
            assetLabel={activeProductLabel}
            onOpenCashflow={props.onOpenCashflow}
            onOpenAuth={props.onOpenAuth}
          />
        </section>

        {/* BAND 2: 4 Clean Tabs (Chart, Suitability, Risk Quant, Gold News) */}
        <section className="market-panel stk-tabs-panel" aria-label={`Phân tích chi tiết ${activeProductLabel}`}>
          <div className="stk-tablist" role="tablist" aria-label="Các mục phân tích vàng">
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
                <span className={`ax-dot is-${verdictTone}`} aria-label="Trạng thái phù hợp" />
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
              aria-selected={activeTab === "news"}
              className={`stk-tab ${activeTab === "news" ? "is-active" : ""}`}
              onClick={() => setActiveTab("news")}
            >
              <Newspaper size={17} aria-hidden="true" />
              <span>Tin tức vàng</span>
            </button>
          </div>

          <div className="stk-tab-panel" role="tabpanel">
            {activeTab === "chart" && (
              <div className="ax-chart-tab">
                <div className="ax-section-head">
                  <div>
                    <h3 className="ax-section-title">
                      Lịch sử giá {PRODUCTS.find((p) => p.id === product)?.label} (PNJ)
                    </h3>
                    <p className="market-muted">
                      Tự động cập nhật giá mới nhất từ PNJ và lưu đệm lịch sử để xem nhanh.
                    </p>
                  </div>
                  <div className="market-ranges" role="group" aria-label="Thời gian xem giá vàng">
                    {PERIODS.map((period) => (
                      <button
                        key={period.days}
                        type="button"
                        aria-pressed={period.days === days}
                        onClick={() => setDays(period.days)}
                      >
                        {period.label}
                      </button>
                    ))}
                  </div>
                </div>

                {history.result.status === "ready" ? (
                  <GoldPriceChart key={`${product}-${days}`} data={history.result.data} />
                ) : (
                  <MarketStatus
                    result={history.result}
                    loading="Đang cập nhật lịch sử giá từ PNJ…"
                    onRetry={history.retry}
                  />
                )}
              </div>
            )}

            {(activeTab === "suitability" || activeTab === "risk") && analysisLoading && (
              <p className="market-status" role="status">
                Đang chạy mô hình định lượng rủi ro và kiểm tra dòng tiền cho {activeProductLabel}…
              </p>
            )}

            {(activeTab === "suitability" || activeTab === "risk") && !analysisLoading && analysisError && (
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

            {activeTab === "suitability" && analysis && !analysisLoading && (
              <GoldSuitabilityPanel
                analysis={analysis}
                minimumReserveMonths={stressParams.minimumReserveMonths}
                updating={analysisUpdating}
                onApplyRecommendedAmount={(amt) => setIntendedAmount(amt)}
                onOpenCashflow={props.onOpenCashflow}
              />
            )}

            {activeTab === "risk" && analysis && !analysisLoading && (
              <GoldQuantPanel
                analysis={analysis}
                horizon={horizon}
                onChangeHorizon={setHorizon}
                updating={analysisUpdating}
              />
            )}

            {activeTab === "news" && (
              <div className="ax-section">
                <div className="ax-section-head">
                  <h3 className="ax-section-title">Bản tin thị trường vàng</h3>
                  <span className="ax-meta-text">Tổng hợp diễn biến giá vàng trong nước và thế giới</span>
                </div>
                {newsState.status === "ready" ? (
                  <MarketDigest text={newsState.text} foldNews />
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
                    Đang tải bản tin thị trường vàng…
                  </p>
                )}
              </div>
            )}
          </div>
        </section>
      </div>
    </WorkspaceShell>
  );
}

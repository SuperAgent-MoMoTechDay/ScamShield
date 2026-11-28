import { useMemo, useState } from "react";
import {
  CheckCircle,
  LightbulbFilament,
  PencilSimple,
  TrendUp,
  WarningOctagon,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import {
  CASHFLOW_BREAKDOWN,
  CASHFLOW_OVERVIEW,
  INVESTMENT_SCENARIOS,
  formatVnd,
  type CashflowItem,
  type InvestmentScenario,
} from "../data/content";
import { useReveal } from "../hooks/useReveal";
import { computeCashflowSummary } from "../utils/cashflow";

interface PersonalFinanceProps {
  session: AuthSession | null;
  onOpenCashflow: () => void;
}

export function PersonalFinance({
  session,
  onOpenCashflow,
}: PersonalFinanceProps) {
  const [scenarioId, setScenarioId] = useState<string>(
    INVESTMENT_SCENARIOS[0].id
  );
  const { ref, isVisible } = useReveal<HTMLElement>();

  const userCashflowData = useMemo(() => {
    const cf = session?.account.PersonalCashflow;
    if (!cf) return null;

    const baseSummary = computeCashflowSummary(cf, 6, 20, 10);
    if (!baseSummary) return null;

    const maxSafeSummary =
      computeCashflowSummary(
        { ...cf, invest: baseSummary.suggestedMaxInvestment },
        6,
        20,
        10
      ) ?? baseSummary;

    const buildScenario = (
      id: string,
      label: string,
      investAmount: number,
      summary: typeof baseSummary
    ): InvestmentScenario => {
      const isWithinLimit = summary.status === "within_reserve_limit";
      const statusLabel =
        summary.status === "within_reserve_limit"
          ? "Trong ngưỡng dự phòng an toàn"
          : summary.status === "insufficient_liquidity"
            ? "Vượt quá thanh khoản sẵn có"
            : "Vượt ngưỡng dự phòng khuyến nghị";

      const runwayText = summary.emergencyRunwayMonths
        .toFixed(1)
        .replace(".", ",");

      const stressSummary =
        summary.stressedMonthlySurplus >= 0
          ? `Thặng dư bị nén từ ${formatVnd(summary.monthlySurplus)} còn +${formatVnd(Math.round(summary.stressedMonthlySurplus))}/tháng; quỹ dự phòng giữ ${runwayText} tháng chi tiêu thiết yếu & trả nợ.`
          : `Trong kịch bản xấu, dòng tiền âm ${formatVnd(Math.round(Math.abs(summary.stressedMonthlySurplus)))}/tháng; quỹ dự phòng còn ${runwayText} tháng.`;

      const recommendation = isWithinLimit
        ? `Khoản ${formatVnd(investAmount)} nằm trong mức đầu tư tối đa khuyến nghị (${formatVnd(summary.suggestedMaxInvestment)}) để giữ tối thiểu 6 tháng dự phòng (${formatVnd(summary.requiredReserve)}).`
        : `Khoản ${formatVnd(investAmount)} cao hơn mức gợi ý ${formatVnd(summary.suggestedMaxInvestment)}. Nên cân nhắc giảm số tiền xuống một lần hoặc tích lũy thêm để giữ đủ 6 tháng dự phòng (${formatVnd(summary.requiredReserve)}).`;

      return {
        id,
        label,
        investAmount,
        remainingLiquidity: summary.remainingLiquidity,
        liquidityAllocationPct: summary.liquidityAllocationPct,
        emergencyRunwayMonths: summary.emergencyRunwayMonths,
        statusLabel,
        isWithinLimit,
        stressTitle: "Stress test (thu nhập -20%, chi tiêu +10%)",
        stressSummary,
        recommendation,
      };
    };

    const scenarios: InvestmentScenario[] = [
      buildScenario(
        "user-current",
        `Dự định đầu tư ${formatVnd(cf.invest)}`,
        cf.invest,
        baseSummary
      ),
      buildScenario(
        "user-max-safe",
        `Mức tối đa gợi ý ${formatVnd(baseSummary.suggestedMaxInvestment)}`,
        baseSummary.suggestedMaxInvestment,
        maxSafeSummary
      ),
    ];

    const largestOutflow = Math.max(
      cf.essential_spending,
      cf.non_essential,
      cf.repay
    );
    const shareOfIncome = (val: number) =>
      Math.max(0, Math.min(100, (val / cf.income) * 100));

    const breakdown: CashflowItem[] = [
      {
        id: "essential",
        name: "Chi thiết yếu",
        amount: cf.essential_spending,
        sharePercent: shareOfIncome(cf.essential_spending),
        color: "#E83E8C",
        note: "Nhà ở, ăn uống, điện nước sinh hoạt",
        isLargestOutflow:
          cf.essential_spending === largestOutflow && cf.essential_spending > 0,
      },
      {
        id: "non-essential",
        name: "Chi không thiết yếu",
        amount: cf.non_essential,
        sharePercent: shareOfIncome(cf.non_essential),
        color: "#C47BB2",
        note: "Giải trí, mua sắm linh hoạt",
        isLargestOutflow:
          cf.non_essential === largestOutflow &&
          cf.non_essential > cf.essential_spending,
      },
      {
        id: "repay",
        name: "Trả nợ hàng tháng",
        amount: cf.repay,
        sharePercent: shareOfIncome(cf.repay),
        color: "#8E92D4",
        note: `Tỷ lệ trả nợ / thu nhập (DTI): ${baseSummary.debtToIncomePct.toFixed(1).replace(".", ",")}%`,
        isLargestOutflow:
          cf.repay === largestOutflow &&
          cf.repay > cf.essential_spending &&
          cf.repay > cf.non_essential,
      },
      {
        id: "surplus",
        name:
          baseSummary.monthlySurplus >= 0
            ? "Thặng dư tích lũy"
            : "Thâm hụt tháng",
        amount: baseSummary.monthlySurplus,
        sharePercent: shareOfIncome(Math.max(0, baseSummary.monthlySurplus)),
        color: baseSummary.monthlySurplus >= 0 ? "#7ADDD5" : "#F6B756",
        note: "Phần dư sau chi tiêu & trả nợ mỗi tháng",
      },
    ];

    return {
      overview: {
        monthlyIncome: baseSummary.monthlyIncome,
        monthlyOutflow: baseSummary.monthlyOutflow,
        monthlySurplus: baseSummary.monthlySurplus,
        debtToIncomePct: baseSummary.debtToIncomePct,
        currentLiquidity: cf.liquidity,
        minReserveMonths: baseSummary.minReserveMonths,
        minReserveAmount: baseSummary.requiredReserve,
        suggestedMaxInvestment: baseSummary.suggestedMaxInvestment,
      },
      breakdown,
      scenarios,
    };
  }, [session?.account.PersonalCashflow]);

  const overview = userCashflowData?.overview ?? CASHFLOW_OVERVIEW;
  const breakdown = userCashflowData?.breakdown ?? CASHFLOW_BREAKDOWN;
  const scenarios = userCashflowData?.scenarios ?? INVESTMENT_SCENARIOS;

  const activePlan =
    scenarios.find((item) => item.id === scenarioId) ?? scenarios[0];

  const reserveUsagePct = Math.max(
    0,
    Math.min(
      100,
      Math.round(
        (activePlan.remainingLiquidity / overview.currentLiquidity) * 100
      )
    )
  );

  return (
    <section
      id="tai-chinh-ca-nhan"
      ref={ref}
      className={`section-block section-finance reveal-block ${
        isVisible ? "is-visible" : ""
      }`}
      aria-labelledby="finance-heading"
    >
      <div className="container">
        <div className="section-intro finance-intro">
          <h2 id="finance-heading" className="section-title">
            Biết dòng tiền chịu được bao nhiêu.
            <br />
            Dễ chọn bước tiếp theo.
          </h2>
          <p className="section-lead">
            Một hợp đồng dù hấp dẫn vẫn trở thành áp lực nếu rút cạn quỹ dự
            phòng của bạn. ScamSheild đặt khoản dự định xuống tiền cạnh 6 chỉ số
            dòng tiền cá nhân để đo sức chịu tải trước khi quyết định.
          </p>
        </div>

        <div className="finance-layout">
          <div className="finance-narrative">
            <div className="finance-insight-card">
              <div className="insight-header">
                <LightbulbFilament size={18} weight="fill" aria-hidden="true" />
                <span>Gợi ý từ số liệu đang hiển thị</span>
              </div>
              <p className="insight-body">{activePlan.recommendation}</p>
            </div>

            <div className="market-context-note">
              <div className="market-note-head">
                <TrendUp size={16} weight="bold" aria-hidden="true" />
                <span>Tham chiếu bối cảnh thị trường theo ngày</span>
              </div>
              <p className="market-note-body">
                Hệ thống tích hợp tra cứu thông tin cổ phiếu (HOSE, NASDAQ) và
                giá vàng theo ngày giúp đối chiếu mặt bằng thị trường trước khi
                cân nhắc lời mời đầu tư.
              </p>
            </div>
          </div>

          <div
            className="finance-preview-panel"
            aria-label="Giao diện phân tích dòng tiền và sức chịu tải trước khi đầu tư"
          >
            <div className="finance-panel-header">
              <div>
                <h3 className="finance-panel-title">
                  Phân tích dòng tiền &amp; tác động xuống tiền
                </h3>
                <p className="finance-panel-sub">
                  Thanh khoản sẵn có:{" "}
                  <strong>{formatVnd(overview.currentLiquidity)}</strong> · Mức
                  đầu tư gợi ý tối đa:{" "}
                  <strong>{formatVnd(overview.suggestedMaxInvestment)}</strong>
                </p>
              </div>
              <div className="finance-panel-badges">
                <span
                  className={`sample-pill ${
                    userCashflowData ? "sample-pill-live" : ""
                  }`}
                >
                  {userCashflowData ? "Hồ sơ của bạn" : "Dữ liệu minh họa"}
                </span>
                {session && (
                  <button
                    type="button"
                    className="finance-edit-btn"
                    onClick={onOpenCashflow}
                  >
                    <PencilSimple size={14} weight="bold" aria-hidden="true" />
                    <span>
                      {userCashflowData ? "Cập nhật" : "Nhập dòng tiền"}
                    </span>
                  </button>
                )}
              </div>
            </div>

            <div
              className="scenario-pills finance-scenario-pills"
              role="group"
              aria-label="Chọn mức xuống tiền để so sánh"
            >
              {scenarios.map((plan) => {
                const isSelected = plan.id === activePlan.id;
                return (
                  <button
                    key={plan.id}
                    type="button"
                    className={`pill-btn ${isSelected ? "is-active" : ""}`}
                    aria-pressed={isSelected}
                    onClick={() => setScenarioId(plan.id)}
                  >
                    {plan.label}
                  </button>
                );
              })}
            </div>

            <div className="finance-metrics">
              <div className="metric-block">
                <span className="metric-label">Thu nhập tháng</span>
                <strong className="metric-value">
                  {formatVnd(overview.monthlyIncome)}
                </strong>
              </div>
              <div className="metric-block">
                <span className="metric-label">Thanh khoản còn lại</span>
                <strong
                  className={`metric-value ${
                    activePlan.isWithinLimit
                      ? "metric-value-remaining"
                      : "metric-value-warn"
                  }`}
                >
                  {formatVnd(activePlan.remainingLiquidity)}
                </strong>
              </div>
              <div className="metric-block">
                <span className="metric-label">Quỹ dự phòng sau đầu tư</span>
                <strong
                  className={`metric-value ${
                    activePlan.isWithinLimit
                      ? "metric-value-remaining"
                      : "metric-value-warn"
                  }`}
                >
                  {activePlan.emergencyRunwayMonths.toFixed(1).replace(".", ",")}{" "}
                  tháng
                </strong>
              </div>
            </div>

            <div className="budget-meter-wrap">
              <div className="budget-meter-labels">
                <span>
                  Giữ lại {reserveUsagePct}% thanh khoản (phân bổ đầu tư{" "}
                  {activePlan.liquidityAllocationPct
                    .toFixed(1)
                    .replace(".", ",")}
                  %)
                </span>
                <span>
                  Mốc tối thiểu: {overview.minReserveMonths} tháng (
                  {formatVnd(overview.minReserveAmount)})
                </span>
              </div>
              <div
                className="budget-meter-track"
                role="img"
                aria-label={`Thanh khoản còn lại ${formatVnd(activePlan.remainingLiquidity)} trên tổng ${formatVnd(overview.currentLiquidity)}`}
              >
                <div
                  className={`budget-meter-fill ${
                    activePlan.isWithinLimit ? "is-safe" : "is-caution"
                  }`}
                  style={{ width: `${reserveUsagePct}%` }}
                />
              </div>
            </div>

            <div className="finance-lower-grid">
              <div className="category-chart">
                <h4 className="subsection-title">
                  Cơ cấu thu nhập tháng ({formatVnd(overview.monthlyIncome)})
                </h4>

                <div className="category-rows">
                  {breakdown.map((item) => (
                    <div key={item.id} className="category-row-card">
                      <div className="category-row-top">
                        <span className="category-name-wrap">
                          <span
                            className="category-swatch"
                            style={{ backgroundColor: item.color }}
                            aria-hidden="true"
                          />
                          <span className="category-name">{item.name}</span>
                          {item.isLargestOutflow && (
                            <span className="highest-tag">Chi lớn nhất</span>
                          )}
                        </span>
                        <span className="category-figure">
                          {formatVnd(item.amount)} ·{" "}
                          {item.sharePercent.toFixed(0)}%
                        </span>
                      </div>
                      <div className="category-bar-track" aria-hidden="true">
                        <div
                          className="category-bar-fill"
                          style={{
                            width: `${item.sharePercent}%`,
                            backgroundColor: item.color,
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
                <p className="chart-sum-note">
                  Tổng 4 nhóm khớp thu nhập tháng:{" "}
                  <strong>{formatVnd(overview.monthlyIncome)}</strong> (chi tiêu
                  &amp; trả nợ {formatVnd(overview.monthlyOutflow)}, thặng dư{" "}
                  {formatVnd(overview.monthlySurplus)}).
                </p>
              </div>

              <div className="stress-column">
                <h4 className="subsection-title">Đánh giá &amp; Stress test</h4>

                <div
                  className={`cashflow-status-card ${
                    activePlan.isWithinLimit ? "is-safe" : "is-caution"
                  }`}
                >
                  <div className="cashflow-status-head">
                    {activePlan.isWithinLimit ? (
                      <CheckCircle size={18} weight="fill" aria-hidden="true" />
                    ) : (
                      <WarningOctagon
                        size={18}
                        weight="fill"
                        aria-hidden="true"
                      />
                    )}
                    <span>{activePlan.statusLabel}</span>
                  </div>
                  <p className="cashflow-stress-title">
                    {activePlan.stressTitle}
                  </p>
                  <p className="cashflow-stress-body">
                    {activePlan.stressSummary}
                  </p>
                </div>

                <dl className="stress-mini-list">
                  <div className="stress-mini-row">
                    <dt>Tỷ lệ trả nợ / thu nhập (DTI)</dt>
                    <dd>
                      {overview.debtToIncomePct.toFixed(1).replace(".", ",")}%
                    </dd>
                  </div>
                  <div className="stress-mini-row">
                    <dt>Chi phí nền mỗi tháng</dt>
                    <dd>{formatVnd(overview.monthlyOutflow)}</dd>
                  </div>
                  <div className="stress-mini-row">
                    <dt>Thặng dư trước stress test</dt>
                    <dd>{formatVnd(overview.monthlySurplus)}</dd>
                  </div>
                </dl>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

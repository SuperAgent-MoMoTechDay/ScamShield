import { useState } from "react";
import {
  CheckCircle,
  LightbulbFilament,
  TrendUp,
  WarningOctagon,
} from "@phosphor-icons/react";
import {
  CASHFLOW_BREAKDOWN,
  CASHFLOW_OVERVIEW,
  INVESTMENT_SCENARIOS,
  formatVnd,
} from "../data/content";
import { useReveal } from "../hooks/useReveal";

export function PersonalFinance() {
  const [scenarioId, setScenarioId] = useState<string>(
    INVESTMENT_SCENARIOS[0].id
  );
  const { ref, isVisible } = useReveal<HTMLElement>();

  const activePlan =
    INVESTMENT_SCENARIOS.find((item) => item.id === scenarioId) ??
    INVESTMENT_SCENARIOS[0];

  const reserveUsagePct = Math.min(
    100,
    Math.round(
      (activePlan.remainingLiquidity / CASHFLOW_OVERVIEW.currentLiquidity) * 100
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
            aria-label="Giao diện minh họa phân tích dòng tiền và sức chịu tải trước khi đầu tư"
          >
          <div className="finance-panel-header">
            <div>
              <h3 className="finance-panel-title">
                Phân tích dòng tiền &amp; tác động xuống tiền
              </h3>
              <p className="finance-panel-sub">
                Thanh khoản sẵn có:{" "}
                <strong>{formatVnd(CASHFLOW_OVERVIEW.currentLiquidity)}</strong>{" "}
                · Mức đầu tư gợi ý tối đa:{" "}
                <strong>
                  {formatVnd(CASHFLOW_OVERVIEW.suggestedMaxInvestment)}
                </strong>
              </p>
            </div>
            <span className="sample-pill">Dữ liệu minh họa</span>
          </div>

          <div
            className="scenario-pills finance-scenario-pills"
            role="group"
            aria-label="Chọn mức xuống tiền minh họa"
          >
            {INVESTMENT_SCENARIOS.map((plan) => {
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
                {formatVnd(CASHFLOW_OVERVIEW.monthlyIncome)}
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
                {activePlan.liquidityAllocationPct.toFixed(1).replace(".", ",")}
                %)
              </span>
              <span>
                Mốc tối thiểu: {CASHFLOW_OVERVIEW.minReserveMonths} tháng (
                {formatVnd(CASHFLOW_OVERVIEW.minReserveAmount)})
              </span>
            </div>
            <div
              className="budget-meter-track"
              role="img"
              aria-label={`Thanh khoản còn lại ${formatVnd(activePlan.remainingLiquidity)} trên tổng ${formatVnd(CASHFLOW_OVERVIEW.currentLiquidity)}`}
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
                Cơ cấu thu nhập tháng ({formatVnd(CASHFLOW_OVERVIEW.monthlyIncome)})
              </h4>

              <div className="category-rows">
                {CASHFLOW_BREAKDOWN.map((item) => (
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
                <strong>{formatVnd(CASHFLOW_OVERVIEW.monthlyIncome)}</strong>{" "}
                (chi tiêu &amp; trả nợ{" "}
                {formatVnd(CASHFLOW_OVERVIEW.monthlyOutflow)}, thặng dư{" "}
                {formatVnd(CASHFLOW_OVERVIEW.monthlySurplus)}).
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
                <p className="cashflow-stress-title">{activePlan.stressTitle}</p>
                <p className="cashflow-stress-body">
                  {activePlan.stressSummary}
                </p>
              </div>

              <dl className="stress-mini-list">
                <div className="stress-mini-row">
                  <dt>Tỷ lệ trả nợ / thu nhập (DTI)</dt>
                  <dd>
                    {CASHFLOW_OVERVIEW.debtToIncomePct
                      .toFixed(1)
                      .replace(".", ",")}
                    %
                  </dd>
                </div>
                <div className="stress-mini-row">
                  <dt>Chi phí nền mỗi tháng</dt>
                  <dd>{formatVnd(CASHFLOW_OVERVIEW.monthlyOutflow)}</dd>
                </div>
                <div className="stress-mini-row">
                  <dt>Thặng dư trước stress test</dt>
                  <dd>{formatVnd(CASHFLOW_OVERVIEW.monthlySurplus)}</dd>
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

import { CheckCircle } from "@phosphor-icons/react";
import type {
  StockAnalysis,
  StockRiskFlag,
  StockSuitabilityStatus,
} from "../../api/market";
import { formatVnd } from "../../data/content";
import { formatDecimalVi } from "../../utils/formatters";
import { HelpTip } from "../workspace/HelpTip";
import { StatusBadge } from "../workspace/StatusBadge";
import { SEVERITY_META, STOCK_HELP, SUITABILITY_META } from "./stockLabels";

interface StockSuitabilityHeroProps {
  analysis: StockAnalysis;
  minimumReserveMonths: number;
  updating?: boolean;
  onApplyRecommendedAmount?: (amount: number) => void;
  onOpenCashflow?: () => void;
}

export function StockSuitabilityHero({
  analysis,
  minimumReserveMonths,
  updating = false,
  onApplyRecommendedAmount,
  onOpenCashflow,
}: StockSuitabilityHeroProps) {
  const verdict: StockSuitabilityStatus =
    analysis.suitability_status ?? analysis.cashflow_fit.suitability_status;
  const meta = SUITABILITY_META[verdict] ?? SUITABILITY_META.CAUTION;

  const cashflowChecked =
    analysis.cashflow_checked ?? Boolean(analysis.cashflow_analysis);
  const {
    order_reality: order,
    sizing_recommendation: sizing,
    cashflow_fit: cfFit,
    stress_test_vnd: stress,
  } = analysis;
  const cfAnalysis = analysis.cashflow_analysis ?? null;

  const runway = cfFit.post_investment_runway_months;
  const runwayTone =
    runway == null
      ? "neutral"
      : runway >= minimumReserveMonths
        ? "positive"
        : runway >= 3
          ? "warning"
          : "danger";

  const canApplyRec =
    onApplyRecommendedAmount &&
    sizing.recommended_max_for_stock_vnd !== null &&
    sizing.recommended_max_for_stock_vnd !== cfFit.intended_amount_vnd;

  const combinedFlags: Array<{ flag: StockRiskFlag; source: string }> = [
    ...analysis.cashflow_risk_flags.map((flag) => ({ flag, source: "Dòng tiền cá nhân" })),
    ...analysis.stock_risk_flags.map((flag) => ({ flag, source: `Cổ phiếu ${analysis.symbol}` })),
  ];

  return (
    <section
      className={`market-panel ax-verdict-panel is-${meta.tone}`}
      aria-labelledby="stk-suitability-heading"
    >
      {/* Lead line: ONE status + ONE plain headline + ONE optional action */}
      <header className="ax-verdict-head">
        <div className="ax-verdict-copy">
          <div className="ax-verdict-meta">
            <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
            <span className="ax-meta-text">
              {analysis.symbol} · Sức khỏe doanh nghiệp{" "}
              <strong>{analysis.fundamental_scorecard.overall_score ?? "—"}/100</strong> · Độ êm giá{" "}
              <strong>{analysis.quant_metrics.quant_stability_score ?? "—"}/100</strong>
            </span>
            {updating && (
              <span className="stk-updating-pill" role="status">
                Đang cập nhật…
              </span>
            )}
          </div>
          <h2 id="stk-suitability-heading" className="ax-verdict-title">
            {cfFit.guidance || meta.headline}
          </h2>
        </div>

        {canApplyRec && sizing.recommended_max_for_stock_vnd !== null && (
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => onApplyRecommendedAmount(sizing.recommended_max_for_stock_vnd!)}
          >
            Chỉnh về mức gợi ý ({formatVnd(sizing.recommended_max_for_stock_vnd)})
          </button>
        )}
      </header>

      {/* 4 Core VND Metrics on a single clean horizontal band (hairline dividers, no nested cards) */}
      <div className="ax-metric-band">
        <div className="ax-metric-cell">
          <div className="ax-metric-label">
            <span>Mức tiền an toàn cho {analysis.symbol}</span>
            <HelpTip label={`Giải thích về mức tiền an toàn cho ${analysis.symbol}`} content={STOCK_HELP.safeCap} />
          </div>
          {cashflowChecked && sizing.recommended_max_for_stock_vnd !== null ? (
            <>
              <strong className="ax-metric-value ws-num">
                {formatVnd(sizing.recommended_max_for_stock_vnd)}
              </strong>
              <p className="ax-metric-note">
                Tối đa {Math.round(sizing.stock_allocation_cap_ratio * 100)}% vốn nhàn rỗi
                {sizing.recommended_shares ? ` (≈ ${sizing.recommended_shares.toLocaleString("vi-VN")} cp)` : ""}.
              </p>
            </>
          ) : (
            <>
              <strong className="ax-metric-value is-muted">Chưa bật dòng tiền</strong>
              <p className="ax-metric-note">
                {onOpenCashflow ? (
                  <button type="button" className="stk-inline-link" onClick={onOpenCashflow}>
                    Kết nối hồ sơ dòng tiền
                  </button>
                ) : (
                  "Kết nối dòng tiền"
                )}{" "}
                để tính hạn mức riêng cho ví bạn.
              </p>
            </>
          )}
        </div>

        <div className="ax-metric-cell">
          <div className="ax-metric-label">
            <span>Số cổ phiếu mua được</span>
            <HelpTip label="Giải thích về quy tắc lô chẵn và phí giao dịch" content={STOCK_HELP.orderReality} />
          </div>
          <strong className="ax-metric-value ws-num">
            {order.affordable_shares > 0
              ? `${order.affordable_shares.toLocaleString("vi-VN")} cp`
              : "Chưa đủ 1 lô"}
          </strong>
          <p className="ax-metric-note">
            {order.affordable_shares > 0
              ? `${order.affordable_board_lots} lô chẵn · hết ~${formatVnd(order.estimated_total_cost_vnd)}, dư ${formatVnd(order.unallocated_cash_vnd)}.`
              : `Cần tối thiểu ${formatVnd(order.min_lot_cost_vnd)} cho 1 lô (100 cp).`}
          </p>
        </div>

        <div className="ax-metric-cell">
          <div className="ax-metric-label">
            <span>Quỹ dự phòng sau khi mua</span>
            <HelpTip label="Giải thích về quỹ dự phòng sau đầu tư" content={STOCK_HELP.emergencyRunway} />
          </div>
          {cashflowChecked ? (
            <>
              <strong className={`ax-metric-value ws-num is-${runwayTone}`}>
                {runway != null ? `${formatDecimalVi(runway)} tháng` : "Không rõ"}
              </strong>
              <p className="ax-metric-note">
                Mục tiêu {minimumReserveMonths} tháng
                {cfAnalysis
                  ? ` · còn ${formatVnd(cfAnalysis.investment_impact.remaining_liquidity)} tiền mặt.`
                  : "."}
              </p>
            </>
          ) : (
            <>
              <strong className="ax-metric-value is-muted">—</strong>
              <p className="ax-metric-note">Cần số liệu chi tiêu hàng tháng để tính.</p>
            </>
          )}
        </div>

        <div className="ax-metric-cell">
          <div className="ax-metric-label">
            <span>Tạm lỗ nếu gặp tháng xấu</span>
            <HelpTip
              label="Giải thích về mức tạm lỗ trong 5% tháng xấu nhất"
              content={STOCK_HELP.badMonthLoss}
              align="end"
            />
          </div>
          <strong className="ax-metric-value ws-num is-danger">
            {stress.conservative_monthly_cvar_loss_vnd != null
              ? `-${formatVnd(stress.conservative_monthly_cvar_loss_vnd)}`
              : "—"}
          </strong>
          <p className="ax-metric-note">
            {cfFit.cvar_loss_in_surplus_months != null
              ? `≈ ${formatDecimalVi(cfFit.cvar_loss_in_surplus_months)} tháng tiết kiệm ròng.`
              : `Giảm sâu nhất 1 năm: ${
                  stress.historical_worst_1y_drawdown_loss_vnd != null
                    ? `-${formatVnd(stress.historical_worst_1y_drawdown_loss_vnd)}`
                    : "—"
                }.`}
          </p>
        </div>
      </div>

      {/* Warnings rendered as clean edge-to-edge divided rows (no nested 2-col card soup) */}
      <div className="ax-verdict-section">
        {combinedFlags.length === 0 ? (
          <p className="ax-clean-ok">
            <CheckCircle size={17} weight="fill" aria-hidden="true" />
            <span>
              {cashflowChecked
                ? `Không phát hiện cảnh báo rủi ro nào từ dòng tiền cá nhân lẫn cổ phiếu ${analysis.symbol} ở mức tiền này.`
                : `Chưa ghi nhận cảnh báo rủi ro lớn từ cổ phiếu ${analysis.symbol}. Bật dòng tiền cá nhân ở trên để kiểm tra thêm sức chịu tải ví tiền.`}
            </span>
          </p>
        ) : (
          <>
            <h3 className="ax-subsection-title">
              Điểm cần lưu ý ({combinedFlags.length})
            </h3>
            <ul className="ax-row-list">
              {combinedFlags.map(({ flag, source }) => {
                const sev = SEVERITY_META[flag.severity] ?? SEVERITY_META.medium;
                return (
                  <li key={`${source}-${flag.rule_id}`} className="ax-row-item">
                    <div className="ax-row-item-head">
                      <span className={`ax-dot is-${sev.tone}`} aria-hidden="true" />
                      <strong>{flag.title}</strong>
                      <span className="ax-row-source">{source}</span>
                    </div>
                    {flag.verification_item && (
                      <p className="ax-row-guidance">{flag.verification_item}</p>
                    )}
                    <details className="ax-inline-details">
                      <summary>Xem con số chi tiết</summary>
                      <p>{flag.detail}</p>
                    </details>
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </div>

      {/* Optional compact disclosures: Next Steps & Double-Shock Stress Test */}
      {(analysis.actionable_steps.length > 0 || cfAnalysis) && (
        <div className="ax-verdict-foot">
          {analysis.actionable_steps.length > 0 && (
            <div className="ax-steps-inline">
              <strong>Nên làm gì tiếp theo:</strong>
              <ul>
                {analysis.actionable_steps.map((step, index) => (
                  <li key={index}>{step}</li>
                ))}
              </ul>
            </div>
          )}

          {cfAnalysis && (
            <details className="ax-inline-details ax-shock-disclosure">
              <summary>
                <span>
                  Xem thử kịch bản xấu đồng thời (thu nhập giảm {cfAnalysis.stress_test.income_drop_pct}%, chi tiêu tăng{" "}
                  {cfAnalysis.stress_test.expense_increase_pct}%)
                </span>
              </summary>
              <dl className="ax-kv-strip">
                <div>
                  <dt>Dư thu chi bình thường / tháng</dt>
                  <dd className={`ws-num ${cfAnalysis.financial_health.monthly_surplus <= 0 ? "is-danger" : ""}`}>
                    {formatVnd(cfAnalysis.financial_health.monthly_surplus)}
                  </dd>
                </div>
                <div>
                  <dt>Dư / thiếu khi gặp kịch bản xấu</dt>
                  <dd className={`ws-num ${cfAnalysis.stress_test.stressed_monthly_surplus < 0 ? "is-danger" : "is-positive"}`}>
                    {formatVnd(cfAnalysis.stress_test.stressed_monthly_surplus)}
                  </dd>
                </div>
                <div>
                  <dt>Tiền mặt còn lại gồng được</dt>
                  <dd className="ws-num">
                    {cfAnalysis.stress_test.deficit_runway_months != null
                      ? `${formatDecimalVi(cfAnalysis.stress_test.deficit_runway_months)} tháng`
                      : "Không bị thâm hụt"}
                  </dd>
                </div>
                <div>
                  <dt>Tỷ lệ rút tiền mặt sẵn có</dt>
                  <dd className="ws-num">
                    {cfAnalysis.investment_impact.liquidity_allocation_ratio != null
                      ? `${formatDecimalVi(cfAnalysis.investment_impact.liquidity_allocation_ratio * 100)}%`
                      : "—"}
                  </dd>
                </div>
              </dl>
            </details>
          )}
        </div>
      )}
    </section>
  );
}

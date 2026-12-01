import { CheckCircle } from "@phosphor-icons/react";
import type { GoldFullAnalysis, StockRiskFlag } from "../../api/market";
import { formatVnd } from "../../data/content";
import { formatCompactVnd, formatDecimalVi } from "../../utils/formatters";
import { HelpTip } from "../workspace/HelpTip";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";
import { SUITABILITY_META } from "../stock/stockLabels";
import { GOLD_HELP, formatGoldUnits } from "./goldLabels";

interface GoldSuitabilityPanelProps {
  analysis: GoldFullAnalysis;
  minimumReserveMonths: number;
  updating?: boolean;
  onApplyRecommendedAmount: (amount: number) => void;
  onOpenCashflow?: () => void;
}

function severityDotTone(sev: string): BadgeTone {
  switch (sev.toLowerCase()) {
    case "critical":
    case "high":
      return "danger";
    case "medium":
      return "warning";
    default:
      return "neutral";
  }
}

function FlagListItem({ flag, source }: { flag: StockRiskFlag; source: string }) {
  const tone = severityDotTone(flag.severity);
  return (
    <li className="ax-row-item">
      <div className="ax-row-item-head">
        <span className={`ax-dot is-${tone}`} aria-hidden="true" />
        <strong>{flag.title}</strong>
        <span className="ax-row-source">{source}</span>
      </div>
      {flag.verification_item && <p className="ax-row-guidance">{flag.verification_item}</p>}
      {flag.detail && (
        <details className="ax-inline-details">
          <summary>Xem số liệu chi tiết</summary>
          <p>{flag.detail}</p>
        </details>
      )}
    </li>
  );
}

export function GoldSuitabilityPanel({
  analysis,
  minimumReserveMonths,
  updating = false,
  onApplyRecommendedAmount,
  onOpenCashflow,
}: GoldSuitabilityPanelProps) {
  const status = analysis.suitability_status ?? analysis.cashflow_fit.suitability_status;
  const meta = SUITABILITY_META[status] ?? SUITABILITY_META.CAUTION;
  const fit = analysis.cashflow_fit;
  const order = analysis.order_reality;
  const sizing = analysis.sizing_recommendation;
  const cfAnalysis = analysis.cashflow_analysis;

  const canApplyRec =
    sizing.recommended_max_for_gold_vnd != null &&
    sizing.recommended_max_for_gold_vnd > 0 &&
    fit.intended_investment_vnd > sizing.recommended_max_for_gold_vnd;

  const combinedFlags: { flag: StockRiskFlag; source: string }[] = [
    ...analysis.cashflow_risk_flags.map((flag) => ({ flag, source: "Dòng tiền cá nhân" })),
    ...analysis.gold_risk_flags.map((flag) => ({ flag, source: "Thị trường vàng" })),
  ];

  const runwayTone =
    fit.post_investment_runway_months == null
      ? "neutral"
      : fit.post_investment_runway_months < 3
        ? "danger"
        : fit.post_investment_runway_months < minimumReserveMonths
          ? "warning"
          : "positive";

  return (
    <div className="ax-verdict-tab" aria-labelledby="gold-verdict-heading">
      {/* Verdict Headline */}
      <div className={`ax-verdict-head ax-verdict-lead is-${meta.tone}`}>
        <div className="ax-verdict-copy">
          <div className="ax-verdict-meta">
            <StatusBadge tone={meta.tone}>
              {meta.label}
            </StatusBadge>
            <span className="ax-meta-text">
              {analysis.product_name}
              {analysis.as_of_date ? ` · Dữ liệu tới ${analysis.as_of_date}` : ""}
            </span>
            {updating && <span className="stk-updating-pill">Đang tính lại…</span>}
          </div>
          <h3 id="gold-verdict-heading" className="ax-verdict-title">
            {fit.verdict_vi}
          </h3>
        </div>

        {canApplyRec && sizing.recommended_max_for_gold_vnd != null && (
          <button
            type="button"
            className="ws-btn ws-btn-primary ws-btn-sm"
            onClick={() => onApplyRecommendedAmount(sizing.recommended_max_for_gold_vnd!)}
          >
            Áp dụng mức an toàn ({formatCompactVnd(sizing.recommended_max_for_gold_vnd)})
          </button>
        )}
      </div>

      {/* 4 Key Metrics — clean hairline-divided band */}
      <div className="ax-metric-band">
        <div className="ax-metric-cell">
          <span className="ax-metric-label">
            Ước tính mua được
            <HelpTip label="Giải thích về ước tính lượng/chỉ mua được" content={GOLD_HELP.estimatedUnits} />
          </span>
          <strong className="ax-metric-value ws-num">
            {fit.intended_investment_vnd > 0 ? formatGoldUnits(order) : "0 chỉ"}
          </strong>
          <p className="ax-metric-note">
            {order.is_vnd_luong && order.price_per_chi_vnd != null
              ? `~${formatCompactVnd(order.price_per_chi_vnd)}/chỉ · 1 lượng ${formatCompactVnd(order.sell_price)}`
              : `Giá bán ra ${formatVnd(order.sell_price)}/${order.weight_unit}`}
          </p>
        </div>

        <div className="ax-metric-cell">
          <span className="ax-metric-label">
            Chênh lệch mất ngay
            <HelpTip label="Giải thích về chênh lệch mua-bán tức thì" content={GOLD_HELP.immediateSpreadLoss} />
          </span>
          <strong className={`ax-metric-value ws-num ${order.spread_pct >= 3 ? "is-danger" : order.spread_pct >= 2.2 ? "is-warning" : ""}`}>
            {fit.intended_investment_vnd > 0
              ? order.is_vnd_luong
                ? formatCompactVnd(order.immediate_exit_loss_vnd)
                : `${formatDecimalVi(order.spread_pct, 2)}%`
              : `${formatDecimalVi(order.spread_pct, 2)}%`}
          </strong>
          <p className="ax-metric-note">
            Giá mua vào cần tăng ít nhất{" "}
            <strong className="ws-num">{formatDecimalVi(order.breakeven_gain_pct, 2)}%</strong> để hòa vốn
          </p>
        </div>

        <div className="ax-metric-cell">
          <span className="ax-metric-label">
            Quỹ dự phòng còn lại
            <HelpTip label="Giải thích về quỹ dự phòng còn lại" content={GOLD_HELP.emergencyRunway} />
          </span>
          {fit.cashflow_checked ? (
            <>
              <strong className={`ax-metric-value ws-num is-${runwayTone}`}>
                {fit.post_investment_runway_months != null
                  ? `${formatDecimalVi(fit.post_investment_runway_months, 1)} tháng`
                  : "—"}
              </strong>
              <p className="ax-metric-note">
                {fit.remaining_liquidity_vnd != null
                  ? `Còn ${formatCompactVnd(fit.remaining_liquidity_vnd)} tiền mặt (mốc ${minimumReserveMonths} tháng)`
                  : `Mốc an toàn mục tiêu ${minimumReserveMonths} tháng`}
              </p>
            </>
          ) : (
            <>
              <strong className="ax-metric-value is-muted">Chưa kiểm tra</strong>
              <p className="ax-metric-note">
                {onOpenCashflow ? (
                  <button type="button" className="stk-inline-link" onClick={onOpenCashflow}>
                    Nhập dòng tiền ngay
                  </button>
                ) : (
                  "Chọn “Nhập nhanh” ở thanh phía trên"
                )}
              </p>
            </>
          )}
        </div>

        <div className="ax-metric-cell">
          <span className="ax-metric-label">
            Mức an toàn gợi ý
            <HelpTip label="Giải thích về mức an toàn gợi ý" content={GOLD_HELP.recommendedMax} />
          </span>
          <strong className="ax-metric-value ws-num">
            {sizing.recommended_max_for_gold_vnd != null
              ? formatCompactVnd(sizing.recommended_max_for_gold_vnd)
              : "Chưa tính"}
          </strong>
          <p className="ax-metric-note">
            {sizing.recommended_max_for_gold_vnd != null
              ? sizing.suggested_tranches > 1
                ? `Nên chia làm ${sizing.suggested_tranches} đợt mua`
                : `Tối đa ${formatDecimalVi(sizing.gold_allocation_cap_pct, 0)}% vốn nhàn rỗi`
              : "Cần thông tin dòng tiền để tính hạn mức riêng"}
          </p>
        </div>
      </div>

      {/* Practical order note */}
      <p className="ax-body-copy">{order.note_vi}</p>

      {/* Alerts / Checks */}
      <div className="ax-verdict-section">
        <h4 className="ax-subsection-title">
          {combinedFlags.length > 0 ? `Điểm cần lưu ý (${combinedFlags.length})` : "Kiểm tra an toàn"}
        </h4>
        {combinedFlags.length === 0 ? (
          <p className="ax-clean-ok">
            <CheckCircle size={17} weight="fill" aria-hidden="true" />
            <span>
              Không phát hiện cảnh báo rủi ro đáng lo nào trên mức tiền hiện tại và chênh lệch mua–bán hôm nay.
            </span>
          </p>
        ) : (
          <ul className="ax-row-list">
            {combinedFlags.map(({ flag, source }, idx) => (
              <FlagListItem key={`${flag.rule_id}-${idx}`} flag={flag} source={source} />
            ))}
          </ul>
        )}
      </div>

      {/* Actionable Steps & Cashflow Stress Disclosure */}
      <div className="ax-verdict-foot">
        {analysis.actionable_steps.length > 0 && (
          <div className="ax-steps-inline">
            <strong>Gợi ý bước tiếp theo:</strong>
            <ul>
              {analysis.actionable_steps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ul>
          </div>
        )}

        {cfAnalysis && (
          <details className="ax-inline-details ax-shock-disclosure">
            <summary>
              Kiểm tra sức chịu đựng dòng tiền (giả định thu nhập giảm{" "}
              {formatDecimalVi(cfAnalysis.stress_test.income_drop_pct, 0)}%, chi tiêu tăng{" "}
              {formatDecimalVi(cfAnalysis.stress_test.expense_increase_pct, 0)}%)
            </summary>
            <dl className="ax-kv-strip">
              <div>
                <dt>Tiền dư hàng tháng hiện tại</dt>
                <dd className={`ws-num ${cfAnalysis.financial_health.monthly_surplus < 0 ? "is-danger" : ""}`}>
                  {formatVnd(cfAnalysis.financial_health.monthly_surplus)}/tháng
                </dd>
              </div>
              <div>
                <dt>Thu chi tháng khi gặp biến cố</dt>
                <dd className={`ws-num ${cfAnalysis.stress_test.stressed_monthly_surplus < 0 ? "is-danger" : "is-positive"}`}>
                  {formatVnd(cfAnalysis.stress_test.stressed_monthly_surplus)}/tháng
                </dd>
              </div>
              <div>
                <dt>Thời gian tiền mặt gồng được</dt>
                <dd className="ws-num">
                  {cfAnalysis.stress_test.deficit_runway_months != null
                    ? `${formatDecimalVi(cfAnalysis.stress_test.deficit_runway_months, 1)} tháng`
                    : "Thu vẫn đủ bù chi"}
                </dd>
              </div>
              <div>
                <dt>Vốn nhàn rỗi tối đa cho đầu tư</dt>
                <dd className="ws-num">{formatVnd(cfAnalysis.recommendation.suggested_max_investment)}</dd>
              </div>
            </dl>
          </details>
        )}
      </div>
    </div>
  );
}

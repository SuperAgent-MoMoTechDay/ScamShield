import type { GoldFullAnalysis } from "../../api/market";
import { formatVnd } from "../../data/content";
import { formatCompactVnd, formatDecimalVi } from "../../utils/formatters";
import { marketDate } from "../marketView";
import { HelpTip } from "../workspace/HelpTip";
import {
  GOLD_HELP,
  describeSpreadRegime,
  formatRatioPct,
  formatSignedRatioPct,
} from "./goldLabels";

interface GoldQuantPanelProps {
  analysis: GoldFullAnalysis;
  horizon: number;
  onChangeHorizon: (days: number) => void;
  updating?: boolean;
}

const HORIZON_OPTIONS = [
  { value: 7, label: "1 tuần (7 phiên)" },
  { value: 21, label: "1 tháng (21 phiên)" },
  { value: 63, label: "3 tháng (63 phiên)" },
];

export function GoldQuantPanel({
  analysis,
  horizon,
  onChangeHorizon,
  updating = false,
}: GoldQuantPanelProps) {
  const q = analysis.quant;
  const summary = q.summary;
  const stress = q.stress_scenario;
  const garch = q.garch;
  const cashStress = analysis.cash_stress ?? q.cash_stress ?? null;
  const isVnd = summary.currency.toUpperCase() === "VND";

  const probLossPct =
    summary.probability_of_loss_after_spread != null
      ? Math.max(0, Math.min(100, summary.probability_of_loss_after_spread * 100))
      : null;

  const spreadInfo = describeSpreadRegime(
    summary.relative_spread_z_score_20,
    summary.relative_spread_z_score_60,
    summary.spread_ratio,
  );
  const clampedZ =
    spreadInfo.zValue != null ? Math.max(-3, Math.min(3, spreadInfo.zValue)) : 0;
  const zPinLeft = ((clampedZ + 3) / 6) * 100;

  // Build 4-tier loss comparison rows
  const tiers = [
    {
      key: "spread",
      label: "Lỗ ngay nếu bán lại hôm nay (chênh lệch mua–bán)",
      help: GOLD_HELP.immediateSpreadLoss,
      ratio: summary.spread_ratio,
      amount: cashStress?.immediate_exit_loss ?? null,
      tone: "accent" as const,
      sub: `Chênh lệch ${formatRatioPct(summary.spread_ratio)}`,
    },
    {
      key: "var",
      label: `Kịch bản xấu trong ${summary.horizon} phiên (VaR 95%)`,
      help: GOLD_HELP.var95,
      ratio: summary.selected_risk.var,
      amount: cashStress?.selected_var_loss ?? null,
      tone: "warning" as const,
      sub:
        summary.selected_risk.method === "garch_monte_carlo"
          ? "Mô phỏng GARCH + Monte Carlo 5.000 kịch bản"
          : "Ước tính từ dữ liệu lịch sử",
    },
    {
      key: "cvar",
      label: `Kịch bản rất xấu trong ${summary.horizon} phiên (CVaR 95%)`,
      help: GOLD_HELP.cvar95,
      ratio: summary.selected_risk.cvar,
      amount: cashStress?.selected_cvar_loss ?? null,
      tone: "danger" as const,
      sub: "Trung bình nhóm 5% trường hợp xấu nhất",
    },
    {
      key: "stress",
      label: "Cú sốc kép trong lịch sử (giá giảm + giãn chênh lệch)",
      help: GOLD_HELP.jointStress,
      ratio: stress.loss,
      amount: cashStress?.historical_joint_stress_loss ?? null,
      tone: "danger" as const,
      sub:
        stress.status === "ok" && stress.historical_entry_date && stress.historical_exit_date
          ? `Từng xảy ra từ ${marketDate(stress.historical_entry_date)} → ${marketDate(stress.historical_exit_date)}`
          : "Chưa ghi nhận đợt sốc kép nào trong chuỗi dữ liệu",
    },
  ];

  const maxTierRatio = Math.max(
    0.05,
    ...tiers.map((t) => (t.ratio != null && t.ratio > 0 ? t.ratio : 0)),
  );

  // GARCH sparkline points
  const garchPoints = garch.status === "ok" ? garch.forecasts : [];
  const garchVols = garchPoints.map((p) => p.volatility * 100);
  const garchMin = garchVols.length ? Math.min(...garchVols) : 0;
  const garchMax = garchVols.length ? Math.max(...garchVols) : 1;
  const garchPad = Math.max((garchMax - garchMin) * 0.2, 0.08);
  const garchPath =
    garchPoints.length >= 2
      ? garchPoints
          .map((pt, idx) => {
            const x = (idx / (garchPoints.length - 1)) * 320;
            const y =
              88 -
              ((pt.volatility * 100 - (garchMin - garchPad)) /
                (garchMax - garchMin + 2 * garchPad)) *
                76;
            return `${idx === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ")
      : "";

  const formatMoney = (val: number | null | undefined) => {
    if (val == null || !Number.isFinite(val)) return "—";
    if (isVnd) return formatCompactVnd(val);
    return `${formatDecimalVi(val, 2)} ${summary.currency}`;
  };

  return (
    <div className="ax-sections">
      {/* Section 1: Holding Horizon + Probability of Loss + 4-Tier Cash Stress */}
      <section className="ax-section" aria-labelledby="gold-risk-horizon-heading">
        <div className="ax-section-head">
          <div>
            <h3 id="gold-risk-horizon-heading" className="ax-section-title">
              Rủi ro thua lỗ sau chênh lệch mua–bán
            </h3>
            <p className="market-muted">
              Nền phân tích {q.training_window.observation_count} phiên ({marketDate(q.training_window.start_date)} –{" "}
              {marketDate(q.training_window.end_date)}) · Nguồn {analysis.history_meta.source}
              {updating ? " · Đang tính lại…" : ""}
            </p>
          </div>

          <div className="market-ranges" role="group" aria-label="Chọn tầm nhìn nắm giữ vàng">
            {HORIZON_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={horizon === opt.value}
                onClick={() => onChangeHorizon(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* Probability of loss after spread bar */}
        {probLossPct != null && (
          <div className="gld-prob-card">
            <div className="stk-prob-row">
              <span className="ax-inline-label">
                <strong>
                  Khả năng vẫn lỗ nếu bán sau {summary.horizon} phiên (đã trừ chênh lệch mua–bán)
                </strong>
                <HelpTip
                  label="Giải thích về xác suất lỗ sau chênh lệch mua-bán"
                  content={GOLD_HELP.probLossAfterSpread}
                />
              </span>
              <strong
                className={`ws-num ${
                  probLossPct >= 65
                    ? "gld-text-danger"
                    : probLossPct >= 55
                      ? "gld-text-warning"
                      : "gld-text-positive"
                }`}
              >
                {formatDecimalVi(probLossPct, 1)}%
              </strong>
            </div>
            <div className="stk-meter-track" aria-hidden="true">
              <div
                className={`stk-meter-fill is-${
                  probLossPct >= 65 ? "danger" : probLossPct >= 55 ? "warning" : "positive"
                }`}
                style={{ width: `${probLossPct}%` }}
              />
            </div>
            <p className="ax-meta-text" style={{ margin: 0 }}>
              Giữ vàng càng ngắn hạn, xác suất lỗ càng cao do giá phải tăng vượt qua chênh lệch mua–bán (
              {formatRatioPct(summary.spread_ratio)}) trước khi bắt đầu có lãi.
            </p>
          </div>
        )}

        {/* 4-tier VND stress bars */}
        <div className="gld-tiers-block">
          <div className="ax-section-head">
            <span className="ax-inline-label">
              <strong className="ax-subsection-title">So sánh 4 mức thiệt hại ước tính</strong>
              <HelpTip
                label="Giải thích về 4 mức thiệt hại ước tính"
                content={GOLD_HELP.cashStressTiers}
              />
            </span>
            <span className="ax-meta-text">
              {cashStress
                ? `Quy đổi trên khoản mua ${isVnd ? formatVnd(cashStress.investment_amount) : `${formatDecimalVi(cashStress.investment_amount, 2)} ${summary.currency}`}`
                : "Nhập số tiền phía trên để quy đổi thành VND"}
            </span>
          </div>

          <div className="gld-tier-list">
            {tiers.map((tier) => {
              const barWidth =
                tier.ratio != null && tier.ratio > 0
                  ? Math.max(4, Math.min(100, (tier.ratio / maxTierRatio) * 100))
                  : 0;
              return (
                <div key={tier.key} className="gld-tier-row">
                  <div className="gld-tier-head">
                    <span className="ax-inline-label">
                      <span>{tier.label}</span>
                      <HelpTip label={`Giải thích ${tier.label}`} content={tier.help} />
                    </span>
                    <span className="gld-tier-values ws-num">
                      {tier.amount != null && <strong>-{formatMoney(tier.amount)}</strong>}
                      <span className="ax-meta-text">
                        {tier.ratio != null ? `(${formatRatioPct(tier.ratio)})` : "Chưa có dữ liệu"}
                      </span>
                    </span>
                  </div>
                  <div className="stk-meter-track" aria-hidden="true">
                    <div
                      className={`stk-meter-fill is-${barWidth > 0 ? tier.tone : "neutral"}`}
                      style={{ width: `${barWidth}%` }}
                    />
                  </div>
                  <span className="ax-meta-text">{tier.sub}</span>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Section 2: Spread Z-Score Gauge + GARCH(1,1) Volatility Forecast */}
      <section className="ax-section ax-two-col-open" aria-label="Độ rộng chênh lệch mua-bán và dự báo biến động">
        {/* Left: Spread Z-Score */}
        <div className="ax-col">
          <div className="ax-inline-label">
            <h3 className="ax-section-title">Độ rộng chênh lệch mua–bán hôm nay</h3>
            <HelpTip label="Giải thích về Z-score chênh lệch mua-bán" content={GOLD_HELP.spreadZScore} />
          </div>

          <p className="ax-status-line">
            <span className={`ax-dot is-${spreadInfo.tone}`} aria-hidden="true" />
            <strong>{spreadInfo.label}</strong>
            <span className="ax-meta-text ws-num">
              ({formatRatioPct(summary.spread_ratio)} · {isVnd ? formatCompactVnd(analysis.order_reality.spread_per_unit) : formatDecimalVi(analysis.order_reality.spread_per_unit, 2)}/{summary.weight_unit})
            </span>
          </p>

          {spreadInfo.zValue != null && (
            <div className="ax-gauge-wrap">
              <div className="stk-z-track" aria-hidden="true">
                <div className="stk-z-zone is-oversold" style={{ left: "0%", width: "25%" }} />
                <div className="stk-z-zone is-normal" style={{ left: "25%", width: "50%" }} />
                <div className="stk-z-zone is-overbought" style={{ left: "75%", width: "25%" }} />
                <div className="stk-z-pin" style={{ left: `${zPinLeft}%` }} />
              </div>
              <div className="stk-z-ticks">
                <span>Hẹp hơn bình thường</span>
                <span>Bình thường</span>
                <span>Giãn rộng bất thường</span>
              </div>
            </div>
          )}

          <p className="ax-body-copy">{spreadInfo.note}</p>

          <dl className="ax-plain-dl">
            <div>
              <dt>So với trung bình 20 phiên gần nhất</dt>
              <dd className="ws-num">
                {summary.relative_spread_z_score_20 != null
                  ? `${summary.relative_spread_z_score_20 > 0 ? "+" : ""}${formatDecimalVi(summary.relative_spread_z_score_20, 2)} σ`
                  : "Chưa đủ 20 phiên"}
              </dd>
            </div>
            <div>
              <dt>So với trung bình 60 phiên gần nhất</dt>
              <dd className="ws-num">
                {summary.relative_spread_z_score_60 != null
                  ? `${summary.relative_spread_z_score_60 > 0 ? "+" : ""}${formatDecimalVi(summary.relative_spread_z_score_60, 2)} σ`
                  : "Chưa đủ 60 phiên"}
              </dd>
            </div>
          </dl>
        </div>

        {/* Right: GARCH(1,1) Forecast */}
        <div className="ax-col">
          <div className="ax-inline-label">
            <h3 className="ax-section-title">Dự báo độ rung lắc giá (GARCH)</h3>
            <HelpTip label="Giải thích về dự báo biến động GARCH" content={GOLD_HELP.garchForecast} />
          </div>

          {garchPoints.length >= 2 ? (
            <>
              <p className="ax-status-line">
                <span>
                  Biến động dự báo mỗi phiên:{" "}
                  <strong className="ws-num">{formatDecimalVi(garchVols[0], 2)}%</strong>
                  {" → "}
                  <strong className="ws-num">{formatDecimalVi(garchVols[garchVols.length - 1], 2)}%</strong>
                </span>
              </p>

              <div className="gld-garch-box">
                <svg
                  viewBox="0 0 320 100"
                  className="gld-garch-svg"
                  role="img"
                  aria-label={`Biểu đồ dự báo độ biến động từng phiên trong ${garchPoints.length} phiên tới`}
                >
                  <line x1="0" x2="320" y1="20" y2="20" className="market-gridline" />
                  <line x1="0" x2="320" y1="54" y2="54" className="market-gridline" />
                  <line x1="0" x2="320" y1="88" y2="88" className="market-gridline" />
                  <path
                    d={garchPath}
                    fill="none"
                    stroke="var(--ws-accent)"
                    strokeWidth="2.2"
                    vectorEffect="non-scaling-stroke"
                  />
                </svg>
                <div className="gld-garch-axis">
                  <span>Phiên +1 ({formatDecimalVi(garchVols[0], 2)}%/phiên)</span>
                  <span>
                    Phiên +{garchPoints.length} ({formatDecimalVi(garchVols[garchVols.length - 1], 2)}%/phiên)
                  </span>
                </div>
              </div>
            </>
          ) : (
            <p className="market-muted">
              Chuỗi dữ liệu hiện có {garch.return_count} phiên thay đổi giá (mô hình GARCH cần tối thiểu 50 phiên).
              Hệ thống đang tự động dùng dữ liệu lịch sử để ước tính rủi ro.
            </p>
          )}

          <dl className="ax-plain-dl">
            <div>
              <dt className="ax-inline-label">
                <span>Dao động bình quân mỗi phiên (lịch sử)</span>
                <HelpTip label="Giải thích độ biến động mỗi phiên" content={GOLD_HELP.dailyVol} />
              </dt>
              <dd className="ws-num">{formatRatioPct(q.historical_risk.volatility, 2)}</dd>
            </div>
            <div>
              <dt>Mô hình rủi ro đang ưu tiên</dt>
              <dd>
                {summary.selected_risk.method === "garch_monte_carlo"
                  ? "GARCH + Monte Carlo (5.000 kịch bản)"
                  : summary.selected_risk.method === "historical"
                    ? "Thống kê lịch sử thực tế"
                    : "Chưa đủ dữ liệu"}
              </dd>
            </div>
          </dl>
        </div>
      </section>

      {/* Section 3: Historical Performance Summary */}
      <section className="ax-section" aria-labelledby="gold-hist-perf-heading">
        <div className="ax-section-head">
          <h3 id="gold-hist-perf-heading" className="ax-section-title">
            Diễn biến lịch sử & mức sụt giảm sâu nhất
          </h3>
          <span className="ax-meta-text">Tính trên giá bán ra trong chuỗi dữ liệu huấn luyện</span>
        </div>

        <div className="ax-ratio-rows">
          <div className="ax-ratio-row">
            <span className="ax-inline-label">
              <span>Thay đổi trong 21 phiên (~1 tháng)</span>
              <HelpTip label="Giải thích lợi suất 21 phiên" content={GOLD_HELP.historicalReturn} />
            </span>
            <strong className="ws-num">{formatSignedRatioPct(summary.return_21)}</strong>
          </div>
          <div className="ax-ratio-row">
            <span className="ax-inline-label">
              <span>Thay đổi trong 63 phiên (~3 tháng)</span>
              <HelpTip label="Giải thích lợi suất 63 phiên" content={GOLD_HELP.historicalReturn} />
            </span>
            <strong className="ws-num">{formatSignedRatioPct(summary.return_63)}</strong>
          </div>
          <div className="ax-ratio-row">
            <span className="ax-inline-label">
              <span>Thay đổi trong 252 phiên (~1 năm)</span>
              <HelpTip label="Giải thích lợi suất 252 phiên" content={GOLD_HELP.historicalReturn} />
            </span>
            <strong className="ws-num">{formatSignedRatioPct(summary.return_252)}</strong>
          </div>
          <div className="ax-ratio-row">
            <span className="ax-inline-label">
              <span>Mức sụt giảm sâu nhất từ đỉnh (1 năm)</span>
              <HelpTip label="Giải thích mức sụt giảm sâu nhất" content={GOLD_HELP.maxDrawdown} />
            </span>
            <strong className="ws-num gld-text-danger">
              {summary.max_drawdown_252 != null ? `-${formatRatioPct(Math.abs(summary.max_drawdown_252))}` : "—"}
            </strong>
          </div>
        </div>
      </section>
    </div>
  );
}

import type { StockAnalysis } from "../../api/market";
import { formatVnd } from "../../data/content";
import { formatDecimalVi } from "../../utils/formatters";
import { marketDate } from "../marketView";
import { HelpTip } from "../workspace/HelpTip";
import {
  BETA_PROFILE_META,
  GARCH_REGIME_META,
  RISK_TIER_META,
  RSI_ZONE_META,
  SPREAD_SIGNAL_META,
  STOCK_HELP,
  formatPct,
  formatSignedPct,
} from "./stockLabels";

interface StockQuantPanelProps {
  analysis: StockAnalysis;
}

function clamp(val: number, min: number, max: number) {
  return Math.max(min, Math.min(max, val));
}

export function StockQuantPanel({ analysis }: StockQuantPanelProps) {
  const qm = analysis.quant_metrics;
  const trend = analysis.quant_details?.trend ?? null;
  const risk = analysis.quant_details?.risk ?? null;
  const spread = analysis.quant_details?.spread_zscore ?? null;
  const garch = analysis.quant_details?.garch ?? null;
  const mc = analysis.quant_details?.monte_carlo_1m ?? null;
  const stress = analysis.stress_test_vnd;

  const riskTier = RISK_TIER_META[qm.risk_tier ?? "UNKNOWN"] ?? RISK_TIER_META.UNKNOWN;
  const betaMeta = BETA_PROFILE_META[risk?.beta_profile ?? "UNKNOWN"] ?? BETA_PROFILE_META.UNKNOWN;
  const spreadMeta = SPREAD_SIGNAL_META[spread?.signal ?? "UNKNOWN"] ?? SPREAD_SIGNAL_META.UNKNOWN;
  const garchMeta = GARCH_REGIME_META[garch?.vol_regime ?? "UNKNOWN"] ?? GARCH_REGIME_META.UNKNOWN;
  const rsiMeta = RSI_ZONE_META[trend?.rsi_zone ?? "UNKNOWN"] ?? RSI_ZONE_META.UNKNOWN;

  const mcMin = mc?.p05_return_pct != null ? Math.min(-25, mc.p05_return_pct - 3) : -25;
  const mcMax = mc?.p90_return_pct != null ? Math.max(20, mc.p90_return_pct + 3) : 20;
  const mcSpan = Math.max(mcMax - mcMin, 1);
  const mcPos = (v: number | null | undefined) =>
    v == null ? 50 : clamp(((v - mcMin) / mcSpan) * 100, 0, 100);

  const z20 = spread?.zscore_20d;
  const zPos = z20 == null ? 50 : clamp(((z20 + 3) / 6) * 100, 2, 98);

  const volValues = [
    risk?.annualized_volatility_pct ?? 0,
    garch?.forecast_21d_vol_ann_pct ?? 0,
    garch?.long_run_vol_ann_pct ?? 0,
  ];
  const volMax = Math.max(40, ...volValues) * 1.1;

  const pos52w =
    trend?.low_52w_vnd != null &&
    trend?.high_52w_vnd != null &&
    trend?.close_price_vnd != null &&
    trend.high_52w_vnd > trend.low_52w_vnd
      ? clamp(
          ((trend.close_price_vnd - trend.low_52w_vnd) / (trend.high_52w_vnd - trend.low_52w_vnd)) * 100,
          0,
          100,
        )
      : null;

  return (
    <div className="ax-sections">
      {/* Section 1: 4 Headline Risk Metrics (Astryx open band with InfoTips) */}
      <section className="ax-section" aria-labelledby="stk-risk-overview-heading">
        <h3 id="stk-risk-overview-heading" className="ax-section-title">
          Mức độ rung lắc và độ nhạy giá
        </h3>
        <div className="ax-metric-band">
          <div className="ax-metric-cell">
            <div className="ax-metric-label">
              <span>Độ êm của giá</span>
              <HelpTip label="Giải thích về độ êm của giá" content={STOCK_HELP.stabilityScore} />
            </div>
            <strong className="ax-metric-value ws-num">
              {qm.quant_stability_score != null ? `${formatDecimalVi(qm.quant_stability_score)}/100` : "—"}
            </strong>
            <p className="ax-metric-note">
              <span className={`ax-dot is-${riskTier.tone}`} aria-hidden="true" /> {riskTier.label}
            </p>
          </div>

          <div className="ax-metric-cell">
            <div className="ax-metric-label">
              <span>Độ nhạy theo VN-Index</span>
              <HelpTip label="Giải thích về hệ số Beta theo VN-Index" content={STOCK_HELP.beta} />
            </div>
            <strong className="ax-metric-value ws-num">
              {risk?.beta_vnindex != null ? `${formatDecimalVi(risk.beta_vnindex)} lần` : "—"}
            </strong>
            <p className="ax-metric-note">{betaMeta.label}</p>
          </div>

          <div className="ax-metric-cell">
            <div className="ax-metric-label">
              <span>Đợt giảm sâu nhất (1 năm)</span>
              <HelpTip label="Giải thích về đợt giảm sâu nhất từ đỉnh" content={STOCK_HELP.maxDrawdown} />
            </div>
            <strong className="ax-metric-value ws-num is-danger">
              {risk?.max_drawdown_1y_pct != null ? formatSignedPct(risk.max_drawdown_1y_pct) : "—"}
            </strong>
            <p className="ax-metric-note">
              {risk?.max_drawdown_1y_peak_date && risk?.max_drawdown_1y_trough_date
                ? `${marketDate(risk.max_drawdown_1y_peak_date)} → ${marketDate(risk.max_drawdown_1y_trough_date)}`
                : "Tính từ đỉnh gần nhất xuống đáy sau đó"}
            </p>
          </div>

          <div className="ax-metric-cell">
            <div className="ax-metric-label">
              <span>Hiệu quả so với rủi ro (1 năm)</span>
              <HelpTip
                label="Giải thích về chỉ số hiệu quả sinh lời Sharpe"
                content={STOCK_HELP.sharpe}
                align="end"
              />
            </div>
            <strong className="ax-metric-value ws-num">
              {risk?.sharpe_1y != null ? formatDecimalVi(risk.sharpe_1y) : "—"}
            </strong>
            <p className="ax-metric-note">
              {risk?.sharpe_1y == null
                ? "Chưa đủ dữ liệu"
                : risk.sharpe_1y >= 1
                  ? "Tốt hơn mức gửi tiết kiệm"
                  : risk.sharpe_1y >= 0
                    ? "Mức trung bình"
                    : "Kém hơn gửi tiết kiệm 1 năm qua"}
            </p>
          </div>
        </div>
      </section>

      {/* Section 2: 1-Month Return Forecast + Plain VND Loss Table */}
      {mc && (
        <section className="ax-section" aria-labelledby="stk-mc-heading">
          <div className="ax-section-head">
            <div className="ax-inline-label">
              <h3 id="stk-mc-heading" className="ax-section-title">
                Dự phóng vùng lãi / lỗ trong 1 tháng tới
              </h3>
              <HelpTip label="Giải thích về cách dự phóng 5.000 kịch bản" content={STOCK_HELP.monteCarlo} />
            </div>
            <span className="ax-meta-text">
              Từ {mc.n_simulations.toLocaleString("vi-VN")} kịch bản giả lập (21 phiên)
            </span>
          </div>

          <div className="ax-mc-visual">
            <div className="stk-mc-track">
              <div
                className="stk-mc-outer"
                style={{
                  left: `${mcPos(mc.p05_return_pct)}%`,
                  width: `${Math.max(2, mcPos(mc.p90_return_pct) - mcPos(mc.p05_return_pct))}%`,
                }}
              />
              <div
                className="stk-mc-inner"
                style={{
                  left: `${mcPos(mc.p25_return_pct)}%`,
                  width: `${Math.max(2, mcPos(mc.p75_return_pct) - mcPos(mc.p25_return_pct))}%`,
                }}
              />
              <div className="stk-mc-zero" style={{ left: `${mcPos(0)}%` }} title="Mốc hòa vốn 0%" />
              <div
                className="stk-mc-median"
                style={{ left: `${mcPos(mc.p50_return_pct)}%` }}
                title={`Khả năng giữa: ${formatSignedPct(mc.p50_return_pct)}`}
              />
            </div>
            <div className="stk-mc-legend">
              <div>
                <span>Kịch bản xấu (5%)</span>
                <strong className="ws-num is-danger">{formatSignedPct(mc.p05_return_pct)}</strong>
              </div>
              <div>
                <span>Kém khả quan</span>
                <strong className="ws-num">{formatSignedPct(mc.p25_return_pct)}</strong>
              </div>
              <div>
                <span>Khả năng giữa</span>
                <strong className="ws-num is-accent">{formatSignedPct(mc.p50_return_pct)}</strong>
              </div>
              <div>
                <span>Khá tích cực</span>
                <strong className="ws-num">{formatSignedPct(mc.p75_return_pct)}</strong>
              </div>
              <div>
                <span>Thuận lợi (10%)</span>
                <strong className="ws-num is-positive">{formatSignedPct(mc.p90_return_pct)}</strong>
              </div>
            </div>
          </div>

          <div className="ax-prob-row-grid">
            {[
              { label: "Khả năng lỗ hơn 5%", value: mc.prob_loss_gt_5pct, tone: "warning" },
              { label: "Khả năng lỗ hơn 10%", value: mc.prob_loss_gt_10pct, tone: "danger" },
              { label: "Khả năng lỗ hơn 15%", value: mc.prob_loss_gt_15pct, tone: "danger" },
              { label: "Khả năng lãi hơn 10%", value: mc.prob_gain_gt_10pct, tone: "positive" },
            ].map((item) => (
              <div key={item.label} className="stk-prob-item">
                <div className="stk-prob-row">
                  <span>{item.label}</span>
                  <strong className="ws-num">{formatPct(item.value)}</strong>
                </div>
                <div className="stk-meter-track" aria-hidden="true">
                  <div
                    className={`stk-meter-fill is-${item.tone}`}
                    style={{ width: `${clamp(item.value ?? 0, 0, 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>

          {/* Simplified 3-row VND Loss Table */}
          <div className="ax-table-block">
            <div className="ax-inline-label" style={{ marginBottom: "8px" }}>
              <strong>Quy đổi sang tiền VNĐ cho khoản {formatVnd(stress.intended_investment_vnd)}</strong>
              <HelpTip label="Giải thích sự khác nhau giữa ngưỡng 95% và trung bình 5% tháng xấu" content={STOCK_HELP.varVsCvar} />
            </div>
            <table className="stk-compact-table">
              <thead>
                <tr>
                  <th>Tình huống cần chuẩn bị tâm lý</th>
                  <th>Mức giảm ước tính</th>
                  <th>Số tiền tạm lỗ</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>Tháng xấu thông thường (95% số tháng không vượt quá mức này)</td>
                  <td className="ws-num">
                    {formatSignedPct(Math.min(risk?.var_95_monthly_pct ?? 0, mc.mc_var_95_pct ?? 0))}
                  </td>
                  <td className="ws-num">
                    {stress.conservative_monthly_var_loss_vnd != null
                      ? `-${formatVnd(stress.conservative_monthly_var_loss_vnd)}`
                      : "—"}
                  </td>
                </tr>
                <tr className="is-emphasis">
                  <td><strong>Trung bình 5% tháng xấu nhất (mức dùng để kiểm tra ví tiền)</strong></td>
                  <td className="ws-num">
                    <strong>
                      {formatSignedPct(Math.min(risk?.cvar_95_monthly_pct ?? 0, mc.mc_cvar_95_pct ?? 0))}
                    </strong>
                  </td>
                  <td className="ws-num is-danger">
                    <strong>
                      {stress.conservative_monthly_cvar_loss_vnd != null
                        ? `-${formatVnd(stress.conservative_monthly_cvar_loss_vnd)}`
                        : "—"}
                    </strong>
                  </td>
                </tr>
                <tr>
                  <td>Nếu lặp lại đợt giảm sâu nhất 1 năm qua</td>
                  <td className="ws-num">{formatSignedPct(risk?.max_drawdown_1y_pct)}</td>
                  <td className="ws-num is-danger">
                    {stress.historical_worst_1y_drawdown_loss_vnd != null
                      ? `-${formatVnd(stress.historical_worst_1y_drawdown_loss_vnd)}`
                      : "—"}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Section 3: Anti-FOMO & Upcoming Volatility (2 open columns, no nested boxes) */}
      <section className="ax-section" aria-label="Cảnh báo tăng nóng và độ rung lắc dự báo">
        <div className="ax-two-col-open">
          <div className="ax-col">
            <div className="ax-inline-label">
              <h3 className="ax-section-title">Cảnh báo tăng nóng so với VN-Index</h3>
              <HelpTip label="Giải thích về thước đo tăng nóng so với VN-Index" content={STOCK_HELP.fomoRadar} />
            </div>
            <p className="ax-status-line">
              <span className={`ax-dot is-${spreadMeta.tone}`} aria-hidden="true" />
              <strong>{spreadMeta.label}</strong>
              {z20 != null && (
                <span className="ax-meta-text ws-num">
                  (độ lệch 20 phiên: {z20 > 0 ? "+" : ""}
                  {formatDecimalVi(z20)}σ)
                </span>
              )}
            </p>

            <div className="ax-gauge-wrap">
              <div className="stk-z-track">
                <div className="stk-z-zone is-oversold" style={{ left: "0%", width: "16.7%" }} />
                <div className="stk-z-zone is-normal" style={{ left: "30%", width: "40%" }} />
                <div className="stk-z-zone is-overbought" style={{ left: "83.3%", width: "16.7%" }} />
                {z20 != null && <div className="stk-z-pin" style={{ left: `${zPos}%` }} />}
              </div>
              <div className="stk-z-ticks">
                <span>Giảm quá sâu (-3σ)</span>
                <span>Cùng nhịp thị trường</span>
                <span>Tăng nóng / FOMO (+3σ)</span>
              </div>
            </div>

            <dl className="ax-plain-dl">
              <div>
                <dt className="ax-inline-label">
                  <span>Nhịp mua/bán ngắn hạn (RSI)</span>
                  <HelpTip label="Giải thích về chỉ báo RSI" content={STOCK_HELP.rsi} />
                </dt>
                <dd className="ws-num">
                  {trend?.rsi_14 != null ? `${formatDecimalVi(trend.rsi_14)} · ${rsiMeta.label}` : "—"}
                </dd>
              </div>
              <div>
                <dt>Khỏe/yếu hơn VN-Index (1 tháng)</dt>
                <dd className="ws-num">{formatSignedPct(spread?.relative_return_20d_pct)}</dd>
              </div>
              <div>
                <dt>Khối lượng giao dịch so với TB 20 phiên</dt>
                <dd className="ws-num">
                  {trend?.volume_vs_ma20 != null ? `${formatDecimalVi(trend.volume_vs_ma20)} lần` : "—"}
                </dd>
              </div>
            </dl>

            {pos52w !== null && trend && (
              <div className="stk-range-52w">
                <div className="stk-prob-row">
                  <span>Vị trí giá trong 1 năm qua</span>
                  <span className="ws-num">Cách đỉnh {formatSignedPct(trend.distance_from_52w_high_pct)}</span>
                </div>
                <div className="stk-meter-track">
                  <div className="stk-meter-fill is-accent" style={{ width: `${pos52w}%` }} />
                </div>
                <div className="stk-range-52w-ends">
                  <span className="ws-num">Thấp nhất: {formatVnd(trend.low_52w_vnd ?? 0)}</span>
                  <span className="ws-num">Cao nhất: {formatVnd(trend.high_52w_vnd ?? 0)}</span>
                </div>
              </div>
            )}
          </div>

          <div className="ax-col">
            <div className="ax-inline-label">
              <h3 className="ax-section-title">Độ rung lắc dự báo 1 tháng tới</h3>
              <HelpTip label="Giải thích về dự báo độ rung lắc GARCH" content={STOCK_HELP.garchVol} align="end" />
            </div>
            <p className="ax-status-line">
              <span className={`ax-dot is-${garchMeta.tone}`} aria-hidden="true" />
              <strong>{garchMeta.label}</strong>
              {garch?.vol_regime_ratio != null && (
                <span className="ax-meta-text ws-num">
                  ({formatDecimalVi(garch.vol_regime_ratio)} lần mức dài hạn)
                </span>
              )}
            </p>

            <div className="stk-vol-bars">
              {[
                { label: "Dao động thực tế 1 năm qua", value: risk?.annualized_volatility_pct, tone: "neutral" },
                { label: "Dự báo dao động 1 tháng tới", value: garch?.forecast_21d_vol_ann_pct, tone: garchMeta.tone },
                { label: "Mức dao động bình quân dài hạn", value: garch?.long_run_vol_ann_pct, tone: "neutral" },
              ].map((row) => (
                <div key={row.label} className="stk-prob-item">
                  <div className="stk-prob-row">
                    <span>{row.label}</span>
                    <strong className="ws-num">{formatPct(row.value)}/năm</strong>
                  </div>
                  <div className="stk-meter-track" aria-hidden="true">
                    <div
                      className={`stk-meter-fill is-${row.tone}`}
                      style={{ width: `${clamp(((row.value ?? 0) / volMax) * 100, 0, 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>

            <dl className="ax-plain-dl">
              <div>
                <dt>Tăng/giảm 1 tháng gần nhất</dt>
                <dd className="ws-num">{formatSignedPct(trend?.return_1m_pct)}</dd>
              </div>
              <div>
                <dt>Tăng/giảm 3 tháng gần nhất</dt>
                <dd className="ws-num">{formatSignedPct(trend?.return_3m_pct)}</dd>
              </div>
              <div>
                <dt>Tăng/giảm 1 năm gần nhất</dt>
                <dd className="ws-num">{formatSignedPct(trend?.return_1y_pct)}</dd>
              </div>
            </dl>
          </div>
        </div>

        {/* Collapsible Technical Parameters for Advanced Users */}
        <details className="ax-inline-details" style={{ marginTop: "16px" }}>
          <summary>Xem thông số mô hình chuyên sâu (GARCH, Monte Carlo, VaR/CVaR chi tiết)</summary>
          <dl className="ax-kv-strip">
            <div>
              <dt>Mô hình GARCH(1,1)</dt>
              <dd className="ws-num">
                ω={garch?.omega ?? "—"} · α={garch?.alpha ?? "—"} · β={garch?.beta ?? "—"}
              </dd>
            </div>
            <div>
              <dt>Historical VaR / CVaR 1 tháng</dt>
              <dd className="ws-num">
                {formatSignedPct(risk?.var_95_monthly_pct)} / {formatSignedPct(risk?.cvar_95_monthly_pct)}
              </dd>
            </div>
            <div>
              <dt>Monte Carlo VaR / CVaR 1 tháng</dt>
              <dd className="ws-num">
                {formatSignedPct(mc?.mc_var_95_pct)} / {formatSignedPct(mc?.mc_cvar_95_pct)}
              </dd>
            </div>
            <div>
              <dt>Đợt giảm sâu nhất 3 năm</dt>
              <dd className="ws-num">{formatSignedPct(risk?.max_drawdown_3y_pct)}</dd>
            </div>
            <div>
              <dt>Phân phối cú sốc &amp; biên độ sàn</dt>
              <dd>
                {mc?.shock_distribution ?? "—"}
                {mc?.daily_price_limit_pct ? ` · ±${mc.daily_price_limit_pct}%` : ""}
              </dd>
            </div>
            <div>
              <dt>Tương quan VN-Index / Sortino</dt>
              <dd className="ws-num">
                {risk?.correlation_vnindex != null ? formatDecimalVi(risk.correlation_vnindex) : "—"} /{" "}
                {risk?.sortino_1y != null ? formatDecimalVi(risk.sortino_1y) : "—"}
              </dd>
            </div>
          </dl>
        </details>
      </section>
    </div>
  );
}

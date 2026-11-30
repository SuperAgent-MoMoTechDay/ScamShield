import {
  ArrowRight,
  CheckSquare,
  Info,
  Sparkle,
  Square,
  Wallet,
  WarningCircle,
  WarningOctagon,
} from "@phosphor-icons/react";
import type {
  VentureAnalyzePayload,
  VentureReport,
  VentureVerdict,
} from "../../api/venture";
import { formatVnd } from "../../data/content";
import { formatDecimalVi } from "../../utils/formatters";
import { ReportSummary } from "../reports/ReportSummary";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";

interface VentureReportViewProps {
  report: VentureReport;
  inputSnapshot: VentureAnalyzePayload | null;
  archetypeLabels: Record<string, string>;
  breakingPointLabels: Record<
    string,
    { label: string; unit: "vnd" | "pct" | "num" | "months" }
  >;
  unitEconLabels: Record<string, { label: string; unit: "vnd" | "pct" | "num" }>;
  isDirtyAfterReport: boolean;
  onRerunForm: () => void;
  memoBusy: boolean;
  memoError: string | null;
  memoCached: boolean;
  onGenerateMemo: () => void;
  checkedSteps: Record<string, boolean>;
  onToggleStep: (step: string) => void;
  onOpenCashflow: () => void;
  onNavigate: (path: string) => void;
}

const VERDICT_META: Record<
  VentureVerdict,
  { tone: BadgeTone; badge: string; headline: string; summary: string }
> = {
  SCAM_BLOCK: {
    tone: "danger",
    badge: "Ngắt mạch dấu hiệu lừa đảo",
    headline: "Phát hiện dấu hiệu bẫy tài chính — đã ngắt mạch mô phỏng",
    summary:
      "Hệ thống khóa ngân sách thử nghiệm về 0 ₫ và không dựng kịch bản lợi nhuận. Không chuyển tiền đặt cọc hay nạp tiền theo yêu cầu đối tác.",
  },
  HIGH_RISK_AVOID: {
    tone: "danger",
    badge: "Rủi ro cao, nên tránh",
    headline: "Xác suất lỗ cao hoặc vượt biên an toàn dòng tiền hiện tại",
    summary:
      "Theo giả định đang dùng, cấu trúc vốn/giá hiện tại có biên an toàn mỏng. Nên điều chỉnh giả định hoặc giảm mạnh quy mô trước khi bỏ tiền.",
  },
  CAUTION_MICRO_TEST: {
    tone: "warning",
    badge: "Chỉ nên thử nghiệm nhỏ",
    headline: "Cần kiểm chứng thực tế với ngân sách giới hạn trước khi mở rộng",
    summary:
      "Phương án có thể thử ở quy mô nhỏ, nhưng cần kiểm chứng nhu cầu khách hàng và ngưỡng hòa vốn trước khi cam kết chi phí cố định.",
  },
  VIABLE_WITH_GUARDRAILS: {
    tone: "positive",
    badge: "Khả thi có điều kiện",
    headline: "Cấu trúc kinh tế cân bằng trong bộ giả định đang dùng",
    summary:
      "Kết quả mô phỏng khả quan theo giả định đầu vào. Vẫn nên giữ trần vốn thử nghiệm và mốc dừng lỗ rõ ràng.",
  },
};

const MEMO_STANCE_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  AVOID_SCAM: { label: "Cảnh báo ngắt mạch", tone: "danger" },
  AVOID: { label: "Khuyến nghị dừng", tone: "danger" },
  CAUTIOUS: { label: "Thận trọng kiểm chứng", tone: "warning" },
  CONSTRUCTIVE: { label: "Khả thi có điều kiện", tone: "positive" },
};

const SEVERITY_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  critical: { label: "Nghiêm trọng", tone: "danger" },
  high: { label: "Cao", tone: "danger" },
  medium: { label: "Cần lưu ý", tone: "warning" },
  low: { label: "Lưu ý", tone: "neutral" },
};

function formatMetricValue(
  raw: number | string | null | undefined,
  unit: "vnd" | "pct" | "num" | "months"
): string {
  if (raw === null || raw === undefined) return "Chưa xác định";
  if (typeof raw === "string") return raw;
  if (!Number.isFinite(raw)) return "Chưa xác định";
  if (unit === "vnd") return formatVnd(raw);
  if (unit === "pct") return `${formatDecimalVi(raw)}%`;
  if (unit === "months") return `${formatDecimalVi(raw)} tháng`;
  return raw.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
}

export function VentureReportView({
  report,
  inputSnapshot,
  archetypeLabels,
  breakingPointLabels,
  unitEconLabels,
  isDirtyAfterReport,
  onRerunForm,
  memoBusy,
  memoError,
  memoCached,
  onGenerateMemo,
  checkedSteps,
  onToggleStep,
  onOpenCashflow,
  onNavigate,
}: VentureReportViewProps) {
  const verdictMeta = VERDICT_META[report.verdict] ?? {
    tone: "warning" as BadgeTone,
    badge: report.verdict,
    headline: "Đã hoàn tất phân tích phương án",
    summary: "Xem giả định, kết quả mô phỏng và kế hoạch kiểm chứng bên dưới.",
  };

  const isScamBlock =
    report.verdict === "SCAM_BLOCK" ||
    Boolean(report.ml_classification?.is_scam_blocked);

  const mc = report.polymorphic_simulation?.monte_carlo_summary ?? null;
  const unitEconEntries = Object.entries(
    report.polymorphic_simulation?.deterministic_unit_economics ?? {}
  );
  const breakingEntries = Object.entries(
    report.polymorphic_simulation?.breaking_points ?? {}
  );
  const resolvedParams = Object.entries(
    report.market_intelligence?.resolved_parameters ?? {}
  );
  const assumedParamSet = new Set(
    report.market_intelligence?.assumed_parameters ?? []
  );

  const archetypeLabel =
    report.ml_classification?.archetype_label ||
    (report.ml_classification?.archetype
      ? archetypeLabels[report.ml_classification.archetype] ??
        report.ml_classification.archetype
      : "Chưa phân loại");

  const playbook = report.validation_playbook;
  const fieldCheckSteps = playbook?.field_check_steps ?? [];
  const completedSteps = fieldCheckSteps.filter((s) => checkedSteps[s]).length;
  const cfStress = report.cashflow_stress_test;

  return (
    <div className="wa-report">
      {/* Dirty Assumption Warning Banner */}
      {isDirtyAfterReport && (
        <div className="ws-callout is-warning" role="status">
          <WarningCircle size={18} weight="fill" aria-hidden="true" />
          <div className="ws-callout-body">
            <strong>Chưa chạy lại với thay đổi này.</strong>
            <span>
              Báo cáo bên dưới vẫn phản ánh bộ giả định của lần chạy trước. Mở
              khung giả định và bấm “Chạy lại phương án” để cập nhật kết quả.
            </span>
            <div className="ws-callout-actions">
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                onClick={onRerunForm}
              >
                Chỉnh sửa &amp; chạy lại phương án
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 1. Conclusion */}
      <ReportSummary
        verdictLabel={verdictMeta.badge}
        verdictTone={verdictMeta.tone}
        headline={verdictMeta.headline}
        summary={verdictMeta.summary}
        score={report.risk_score}
        scoreLabel="Điểm rủi ro"
        scoreScaleHint="Theo bộ quy tắc & mô phỏng hiện hành"
        metaBadges={[
          { label: archetypeLabel, tone: "neutral" },
          ...(report.ml_classification?.sub_category_label
            ? [{ label: report.ml_classification.sub_category_label, tone: "neutral" as BadgeTone }]
            : []),
        ]}
        stats={[
          {
            label: "Quy tắc cảnh báo",
            value: String(report.triggered_rules.length),
          },
          {
            label: "Ngân sách thử tối đa",
            value:
              typeof playbook?.max_test_budget_vnd === "number"
                ? formatVnd(playbook.max_test_budget_vnd)
                : "Chưa xác định",
          },
        ]}
      />

      {/* SCAM_BLOCK Priority Alert: Reasons, Evidence Quotes & Trap Mechanism */}
      {isScamBlock && (
        <section className="wa-section" aria-labelledby="va-scam-heading">
          <h2 id="va-scam-heading" className="ws-section-heading">
            Lý do ngắt mạch và dấu hiệu cần xác minh
          </h2>
          <div className="ws-surface ws-surface-pad" style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
            <div className="ws-callout is-danger">
              <WarningOctagon size={20} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>
                  {report.ml_classification?.scam_scheme_label ??
                    "Mô hình có dấu hiệu bẫy tài chính / lừa đảo"}
                </strong>
                <span>
                  {playbook?.scam_block_reason ||
                    report.forensic_analysis?.trap_mechanism_explanation ||
                    "Xuất hiện cam kết lợi nhuận bất thường hoặc yêu cầu nạp tiền trước để mở khóa."}
                </span>
              </div>
            </div>

            {report.forensic_analysis?.evidence_quotes &&
              report.forensic_analysis.evidence_quotes.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
                  <span className="ws-label">Trích đoạn kích hoạt cảnh báo</span>
                  {report.forensic_analysis.evidence_quotes.map((q, idx) => (
                    <blockquote key={idx} className="wa-evidence-quote">
                      {q}
                    </blockquote>
                  ))}
                </div>
              )}

            {report.ecosystem_links?.recommended_contract_checker && (
              <div>
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={() => onNavigate("/fraud-detection")}
                >
                  <span>Chuyển sang Kiểm tra hợp đồng nếu có văn bản cam kết</span>
                  <ArrowRight size={15} weight="bold" aria-hidden="true" />
                </button>
              </div>
            )}
          </div>
        </section>
      )}

      {/* 2. Key Assumptions: User Inputs vs Benchmark Interpolations */}
      <section className="wa-section" aria-labelledby="va-assumptions-heading">
        <div>
          <h2 id="va-assumptions-heading" className="ws-section-heading">
            Giả định đang dùng trong báo cáo này
          </h2>
          <p className="ws-section-sub">
            Phân tách dữ liệu bạn trực tiếp nhập với tham số nội suy từ chuẩn ngành tham khảo.
          </p>
        </div>

        <div className="ws-surface">
          <div className="ws-surface-head">
            <h3 className="ws-section-title">Đầu vào từ bạn</h3>
            <StatusBadge tone="accent">Dữ liệu nhập</StatusBadge>
          </div>
          <dl className="wa-dl-grid">
            <div className="wa-dl-row">
              <dt>Vốn dự định đầu tư</dt>
              <dd className="ws-num">
                {inputSnapshot
                  ? formatVnd(inputSnapshot.capital_vnd)
                  : "Theo phiên đã lưu"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Thời gian vận hành</dt>
              <dd className="ws-num">
                {inputSnapshot ? `${inputSnapshot.weekly_hours} giờ / tuần` : "—"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Nhóm mô hình nhận diện</dt>
              <dd>{archetypeLabel}</dd>
            </div>
            <div className="wa-dl-row">
              <dt>Ngách đối chiếu</dt>
              <dd>
                {report.market_intelligence?.data_tier_used
                  ? `${report.ml_classification?.sub_category_label ?? "Chưa xác định"} (${report.market_intelligence.data_tier_used})`
                  : report.ml_classification?.sub_category_label ?? "Chưa xác định"}
              </dd>
            </div>
          </dl>

          {resolvedParams.length > 0 && (
            <div style={{ borderTop: "1px solid var(--ws-line)" }}>
              <div className="ws-surface-head">
                <h3 className="ws-section-title">Tham số sử dụng cho tính toán</h3>
                <StatusBadge tone="neutral">Kết hợp nhập tay &amp; chuẩn ngành</StatusBadge>
              </div>
              <div className="wa-table-scroll" style={{ border: 0, borderRadius: 0 }}>
                <table className="wa-table">
                  <thead>
                    <tr>
                      <th>Tham số</th>
                      <th>Nguồn</th>
                      <th className="is-num">Giá trị</th>
                    </tr>
                  </thead>
                  <tbody>
                    {resolvedParams.map(([key, val]) => {
                      const isAssumed = assumedParamSet.has(key);
                      const labelMeta = unitEconLabels[key];
                      return (
                        <tr key={key}>
                          <td>{labelMeta?.label ?? key}</td>
                          <td>
                            <StatusBadge tone={isAssumed ? "warning" : "accent"}>
                              {isAssumed ? "Ước lượng chuẩn ngành" : "Từ đầu vào của bạn"}
                            </StatusBadge>
                          </td>
                          <td className="is-num">
                            {labelMeta
                              ? formatMetricValue(val, labelMeta.unit)
                              : val.toLocaleString("vi-VN")}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* 3. Simulation & Breaking Points (skipped when SCAM_BLOCK) */}
      {!isScamBlock && (
        <section className="wa-section" aria-labelledby="va-sim-heading">
          <div className="wa-section-head">
            <div>
              <h2 id="va-sim-heading" className="ws-section-heading">
                Kết quả mô phỏng và điểm gãy
              </h2>
              <p className="ws-section-sub">
                Kết quả theo giả định đang dùng. Chỉ hiển thị các thống kê tổng hợp
                mà máy chủ trả về, không dựng thêm biểu đồ giả định.
              </p>
            </div>
            {mc && (
              <StatusBadge tone="neutral">
                {mc.n_simulations.toLocaleString("vi-VN")} kịch bản ·{" "}
                {mc.horizon_months} tháng
              </StatusBadge>
            )}
          </div>

          {!report.polymorphic_simulation || !mc ? (
            <div className="ws-surface ws-surface-pad">
              <div className="ws-callout">
                <Info size={18} weight="fill" aria-hidden="true" />
                <span>
                  Báo cáo này chưa có dữ liệu mô phỏng định lượng. Bạn vẫn có thể
                  xem các quy tắc rủi ro, kế hoạch kiểm chứng và bản phản biện bên dưới.
                </span>
              </div>
            </div>
          ) : (
            <>
              <div className="wa-metric-strip">
                <div className="wa-metric-cell">
                  <span>Xác suất lỗ sau {mc.horizon_months} tháng</span>
                  <strong
                    className={
                      mc.prob_loss_pct >= 50
                        ? "is-danger"
                        : mc.prob_loss_pct >= 25
                          ? "is-warning"
                          : "is-positive"
                    }
                  >
                    {formatDecimalVi(mc.prob_loss_pct)}%
                  </strong>
                  <small>Tỷ lệ kịch bản có lãi ròng âm</small>
                </div>

                <div className="wa-metric-cell">
                  <span>Lãi/lỗ trung vị (P50)</span>
                  <strong
                    className={
                      mc.p50_net_profit_vnd >= 0 ? "is-positive" : "is-danger"
                    }
                  >
                    {formatVnd(mc.p50_net_profit_vnd)}
                  </strong>
                  <small>Khoảng P05 → P90 xem bảng dưới</small>
                </div>

                <div className="wa-metric-cell">
                  <span>Mức lỗ rủi ro VaR 95%</span>
                  <strong className="is-danger">
                    {formatVnd(mc.mc_var_95_loss_vnd)}
                  </strong>
                  <small>CVaR 95%: {formatVnd(mc.mc_cvar_95_loss_vnd)}</small>
                </div>

                <div className="wa-metric-cell">
                  <span>Thu nhập quy đổi theo giờ (P50)</span>
                  <strong>{formatVnd(mc.effective_hourly_wage_p50_vnd)} / giờ</strong>
                  <small>Vốn bị khóa: {formatVnd(mc.locked_capital_vnd)}</small>
                </div>
              </div>

              {/* Percentile Range Table (Honest summary without inventing histogram bars) */}
              <div className="wa-table-scroll">
                <table className="wa-table">
                  <thead>
                    <tr>
                      <th>Kịch bản phân vị</th>
                      <th>Diễn giải</th>
                      <th className="is-num">Lãi / lỗ ròng ({mc.horizon_months} tháng)</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td>
                        <strong>P05 (Bất lợi)</strong>
                      </td>
                      <td>Chỉ 5% kịch bản thấp hơn mức này</td>
                      <td className="is-num">{formatVnd(mc.p05_net_profit_vnd)}</td>
                    </tr>
                    <tr>
                      <td>
                        <strong>P50 (Trung vị)</strong>
                      </td>
                      <td>Mức giữa của {mc.n_simulations.toLocaleString("vi-VN")} kịch bản</td>
                      <td className="is-num">{formatVnd(mc.p50_net_profit_vnd)}</td>
                    </tr>
                    <tr>
                      <td>
                        <strong>P90 (Thuận lợi)</strong>
                      </td>
                      <td>Top 10% kịch bản tốt nhất theo giả định</td>
                      <td className="is-num">{formatVnd(mc.p90_net_profit_vnd)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>

              {breakingEntries.length > 0 && (
                <div className="wa-table-scroll">
                  <table className="wa-table">
                    <thead>
                      <tr>
                        <th>Điểm gãy hòa vốn / ngưỡng chịu đựng</th>
                        <th className="is-num">Ngưỡng tính toán</th>
                      </tr>
                    </thead>
                    <tbody>
                      {breakingEntries.map(([key, val]) => {
                        const meta = breakingPointLabels[key];
                        return (
                          <tr key={key}>
                            <td>{meta?.label ?? key}</td>
                            <td className="is-num">
                              {meta
                                ? formatMetricValue(val, meta.unit)
                                : String(val ?? "Chưa xác định")}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {unitEconEntries.length > 0 && (
                <div className="wa-table-scroll">
                  <table className="wa-table">
                    <thead>
                      <tr>
                        <th>Chỉ tiêu kinh tế đơn vị</th>
                        <th className="is-num">Giá trị ước tính</th>
                      </tr>
                    </thead>
                    <tbody>
                      {unitEconEntries.map(([key, val]) => {
                        const meta = unitEconLabels[key];
                        return (
                          <tr key={key}>
                            <td>{meta?.label ?? key}</td>
                            <td className="is-num">
                              {meta
                                ? formatMetricValue(val, meta.unit)
                                : String(val ?? "Chưa xác định")}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </section>
      )}

      {/* 4. Opportunity Cost Comparison */}
      {!isScamBlock && report.opportunity_cost_comparison.length > 0 && (
        <section className="wa-section" aria-labelledby="va-oppcost-heading">
          <div>
            <h2 id="va-oppcost-heading" className="ws-section-heading">
              So sánh chi phí cơ hội
            </h2>
            <p className="ws-section-sub">
              Đối chiếu lợi nhuận tháng kỳ vọng, rủi ro lỗ VaR 95% và thời gian bỏ ra với các lựa chọn thay thế.
            </p>
          </div>

          <div className="wa-table-scroll">
            <table className="wa-table">
              <thead>
                <tr>
                  <th>Phương án so sánh</th>
                  <th className="is-num">Thu nhập / lãi dự kiến mỗi tháng</th>
                  <th className="is-num">Rủi ro lỗ VaR 95%</th>
                  <th className="is-num">Thời gian / tháng</th>
                </tr>
              </thead>
              <tbody>
                {report.opportunity_cost_comparison.map((row, idx) => (
                  <tr key={`${row.option}-${idx}`}>
                    <td>
                      <strong>{row.option}</strong>
                    </td>
                    <td className="is-num">{formatVnd(row.monthly_return_vnd)}</td>
                    <td className="is-num">{formatVnd(row.var_95_loss_vnd)}</td>
                    <td className="is-num">
                      {row.hours_per_month.toLocaleString("vi-VN")} giờ
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* 5. Independent AI Critique Memo (Separate state: idle / loading / ready / error) */}
      <section className="wa-section" aria-labelledby="va-memo-heading">
        <div className="wa-section-head">
          <div>
            <h2 id="va-memo-heading" className="ws-section-heading">
              Phản biện phương án (Devil&apos;s Advocate)
            </h2>
            <p className="ws-section-sub">
              Khối nhận xét độc lập dựa trên số liệu đã tính; lỗi tạo bản phản biện không ảnh hưởng kết quả định lượng.
            </p>
          </div>
          {!report.ai_memo && !memoBusy && (
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={onGenerateMemo}
            >
              <Sparkle size={15} weight="regular" aria-hidden="true" />
              <span>Tạo bản phản biện</span>
            </button>
          )}
        </div>

        <div className="ws-surface ws-surface-pad">
          {memoBusy ? (
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }} role="status">
              <span className="ws-spinner" aria-hidden="true" />
              <span>Đang tạo bản phản biện dựa trên số liệu mô phỏng...</span>
            </div>
          ) : memoError ? (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>Chưa tạo được bản phản biện.</strong>
                <span>{memoError}</span>
                <div className="ws-callout-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={onGenerateMemo}
                  >
                    Thử tạo lại bản phản biện
                  </button>
                </div>
              </div>
            </div>
          ) : report.ai_memo ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <div className="wa-summary-badges">
                {(() => {
                  const meta = MEMO_STANCE_MAP[report.ai_memo.stance_badge] ?? {
                    label: report.ai_memo.stance_badge,
                    tone: "neutral" as BadgeTone,
                  };
                  return <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>;
                })()}
                {memoCached && (
                  <StatusBadge tone="neutral">Bản đã lưu bộ nhớ đệm</StatusBadge>
                )}
              </div>

              <h3 className="ws-section-title">{report.ai_memo.headline}</h3>

              {report.ai_memo.devil_advocate_critique.length > 0 && (
                <div>
                  <span className="ws-label" style={{ display: "block", marginBottom: "6px" }}>
                    Điểm yếu và rủi ro cần phản biện
                  </span>
                  <ul className="wa-rail-list" style={{ fontSize: "14px", color: "var(--ws-ink)" }}>
                    {report.ai_memo.devil_advocate_critique.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

              {report.ai_memo.survival_conditions.length > 0 && (
                <div>
                  <span className="ws-label" style={{ display: "block", marginBottom: "6px" }}>
                    Điều kiện cần đạt để tiếp tục
                  </span>
                  <ul className="wa-rail-list" style={{ fontSize: "14px", color: "var(--ws-ink)" }}>
                    {report.ai_memo.survival_conditions.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

              {report.ai_memo.cashflow_verdict_note && (
                <div className="ws-callout">
                  <Info size={17} weight="fill" aria-hidden="true" />
                  <span>{report.ai_memo.cashflow_verdict_note}</span>
                </div>
              )}

              {report.ai_memo.next_48h_action && (
                <div className="ws-callout is-accent">
                  <Info size={17} weight="fill" aria-hidden="true" />
                  <div className="ws-callout-body">
                    <strong>Hành động kiểm chứng đề xuất trong 48 giờ tới</strong>
                    <span>{report.ai_memo.next_48h_action}</span>
                  </div>
                </div>
              )}

              {report.ai_memo.disclaimer && (
                <p className="ws-field-hint" style={{ margin: 0 }}>
                  {report.ai_memo.disclaimer}
                </p>
              )}
            </div>
          ) : (
            <p className="ws-section-sub" style={{ margin: 0 }}>
              Chưa tạo bản phản biện cho phiên bản kết quả này. Bấm “Tạo bản phản
              biện” ở góc trên khi bạn muốn xem nhận xét phản biện chi tiết.
            </p>
          )}
        </div>
      </section>

      {/* 6. Rules & Validation Playbook */}
      <section className="wa-section" aria-labelledby="va-playbook-heading">
        <div className="wa-section-head">
          <div>
            <h2 id="va-playbook-heading" className="ws-section-heading">
              Quy tắc rủi ro và kế hoạch kiểm chứng
            </h2>
            <p className="ws-section-sub">
              Chỉ hiển thị các cảnh báo và bước kiểm chứng trả về từ kết quả phân tích.
            </p>
          </div>
          {fieldCheckSteps.length > 0 && (
            <span className="ws-field-hint ws-num">
              Đã đánh dấu {completedSteps} / {fieldCheckSteps.length} bước
            </span>
          )}
        </div>

        {report.triggered_rules.length > 0 && (
          <div className="ws-surface">
            <div className="ws-surface-head">
              <h3 className="ws-section-title">
                Quy tắc rủi ro kích hoạt ({report.triggered_rules.length})
              </h3>
            </div>
            <ul className="wa-finding-list">
              {report.triggered_rules.map((rule, idx) => {
                const sev = SEVERITY_MAP[rule.severity] ?? {
                  label: rule.severity,
                  tone: "neutral" as BadgeTone,
                };
                return (
                  <li key={`${rule.rule_id}-${idx}`} className="wa-finding-row">
                    <div className="wa-message-item">
                      <div className="wa-finding-meta">
                        <StatusBadge tone={sev.tone}>{sev.label}</StatusBadge>
                        <span className="ws-field-hint">{rule.rule_id}</span>
                      </div>
                      <span className="wa-finding-title">{rule.title}</span>
                      <p className="wa-finding-detail">{rule.detail}</p>
                      {rule.verification_item && (
                        <span className="ws-field-hint">
                          Cần kiểm tra: {rule.verification_item}
                        </span>
                      )}
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        <div className="ws-surface">
          <div className="ws-surface-head">
            <h3 className="ws-section-title">Ngân sách thử nghiệm &amp; bước kiểm chứng</h3>
          </div>

          <dl className="wa-dl-grid">
            <div className="wa-dl-row">
              <dt>Ngân sách thử nghiệm tối đa</dt>
              <dd className="ws-num">
                {typeof playbook?.max_test_budget_vnd === "number"
                  ? formatVnd(playbook.max_test_budget_vnd)
                  : "Chưa xác định"}
              </dd>
            </div>
            <div className="wa-dl-row">
              <dt>Vốn được bảo toàn khi thử nhỏ</dt>
              <dd className="ws-num">
                {typeof playbook?.capital_preserved_vnd === "number"
                  ? formatVnd(playbook.capital_preserved_vnd)
                  : "Chưa xác định"}
              </dd>
            </div>
            {playbook?.kill_criteria && (
              <div className="wa-dl-row" style={{ gridColumn: "1 / -1", borderRight: 0 }}>
                <dt>Ngưỡng dừng lỗ / dừng thử nghiệm</dt>
                <dd>{playbook.kill_criteria}</dd>
              </div>
            )}
          </dl>

          {playbook?.hidden_cost_warnings &&
            playbook.hidden_cost_warnings.length > 0 && (
              <div className="ws-surface-pad" style={{ borderTop: "1px solid var(--ws-line)" }}>
                <span className="ws-label" style={{ display: "block", marginBottom: "6px" }}>
                  Chi phí ẩn cần tính trước
                </span>
                <ul className="wa-rail-list" style={{ fontSize: "14px", color: "var(--ws-ink)" }}>
                  {playbook.hidden_cost_warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

          {fieldCheckSteps.length > 0 && (
            <ul
              className="wa-checklist"
              style={{ borderTop: "1px solid var(--ws-line)" }}
            >
              {fieldCheckSteps.map((step) => {
                const checked = Boolean(checkedSteps[step]);
                return (
                  <li key={step} className="wa-checklist-item">
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={checked}
                      className={`wa-checklist-btn ${checked ? "is-checked" : ""}`}
                      onClick={() => onToggleStep(step)}
                    >
                      {checked ? (
                        <CheckSquare size={19} weight="fill" aria-hidden="true" />
                      ) : (
                        <Square size={19} weight="regular" aria-hidden="true" />
                      )}
                      <span>{step}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>

      {/* 7. Cashflow Stress Test */}
      <section className="wa-section" aria-labelledby="va-cashflow-heading">
        <div className="wa-section-head">
          <h2 id="va-cashflow-heading" className="ws-section-heading">
            Tác động lên dòng tiền cá nhân
          </h2>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={onOpenCashflow}
          >
            <Wallet size={15} weight="regular" aria-hidden="true" />
            <span>
              {cfStress?.cashflow_provided
                ? "Cập nhật hồ sơ dòng tiền"
                : "Nhập hồ sơ dòng tiền"}
            </span>
          </button>
        </div>

        <div className="ws-surface">
          {!cfStress || !cfStress.cashflow_provided ? (
            <div className="ws-surface-pad">
              <p className="ws-section-sub" style={{ margin: 0 }}>
                {cfStress?.note ||
                  "Chưa có dữ liệu dòng tiền cá nhân trong lượt phân tích này. Nhập 6 chỉ số dòng tiền để kiểm tra sức chịu tải khi lỗ vốn."}
              </p>
            </div>
          ) : (
            <>
              <dl className="wa-dl-grid">
                <div className="wa-dl-row">
                  <dt>Thanh khoản trước khi đầu tư</dt>
                  <dd className="ws-num">
                    {typeof cfStress.liquidity_before_invest_vnd === "number"
                      ? formatVnd(cfStress.liquidity_before_invest_vnd)
                      : "—"}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>Thanh khoản còn lại sau khi bỏ vốn</dt>
                  <dd className="ws-num">
                    {typeof cfStress.remaining_liquidity_after_invest_vnd ===
                    "number"
                      ? formatVnd(cfStress.remaining_liquidity_after_invest_vnd)
                      : "—"}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>Dự phòng sau bỏ vốn</dt>
                  <dd className="ws-num">
                    {typeof cfStress.post_invest_runway_months === "number"
                      ? `${formatDecimalVi(cfStress.post_invest_runway_months)} tháng`
                      : "—"}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>Dự phòng ở kịch bản xấu (VaR 95%)</dt>
                  <dd
                    className={
                      typeof cfStress.worst_case_runway_months_at_var95 ===
                        "number" &&
                      cfStress.worst_case_runway_months_at_var95 <
                        (cfStress.minimum_reserve_months ?? 2)
                        ? "ws-num is-danger"
                        : "ws-num"
                    }
                  >
                    {typeof cfStress.worst_case_runway_months_at_var95 ===
                    "number"
                      ? `${formatDecimalVi(
                          cfStress.worst_case_runway_months_at_var95
                        )} tháng`
                      : "—"}
                  </dd>
                </div>
              </dl>
              {cfStress.note && (
                <div
                  className="ws-surface-pad"
                  style={{ borderTop: "1px solid var(--ws-line)" }}
                >
                  <p className="ws-section-sub" style={{ margin: 0 }}>
                    {cfStress.note}
                  </p>
                </div>
              )}
            </>
          )}
        </div>
      </section>
    </div>
  );
}

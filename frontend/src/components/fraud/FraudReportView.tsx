import { useEffect, useMemo, useState, type FormEvent } from "react";
import {
  ArrowSquareOut,
  Buildings,
  CaretDown,
  CaretUp,
  CheckSquare,
  SlidersHorizontal,
  Square,
  Wallet,
  WarningCircle,
} from "@phosphor-icons/react";
import type {
  FraudAnalysis,
  FraudCompanyVerification,
  FraudDocumentType,
  FraudReport,
} from "../../api/fraud";
import { formatVnd } from "../../data/content";
import type { ComputedCashflowSummary } from "../../utils/cashflow";
import { formatDecimalVi, safeUrl } from "../../utils/formatters";
import { ReportSummary } from "../reports/ReportSummary";
import { FindingList } from "../reports/FindingList";
import type { ReportFindingItem } from "../reports/EvidencePanel";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";

export interface FraudKvField {
  label: string;
  value: string | null;
  tone?: "alert" | "warn" | "safe";
}

export interface FraudReevalFieldDef {
  path: string;
  label: string;
  kind: "text" | "number" | "boolean";
  placeholder?: string;
}

interface FraudReportViewProps {
  report: FraudReport;
  reportDocType: FraudDocumentType;
  docTypeLabel: string;
  activeAnalysis: FraudAnalysis | null;
  sortedRules: FraudReport["risk"]["triggered_rules"];
  llmFindings: FraudReport["risk"]["llm_risk_findings"];
  companyVerification: FraudCompanyVerification | null;
  missingInfoList: string[];
  extractedSections: Array<{ title: string; fields: FraudKvField[] }>;
  commitment: { label: string; amountVnd: number } | null;
  cashflowSummary: ComputedCashflowSummary | null;
  checkedItems: Record<string, boolean>;
  onToggleChecklist: (item: string) => void;
  onOpenCashflow: () => void;
  formatMissingFieldLabel: (field: string) => string;
  reevalOpen: boolean;
  reevalFields: FraudReevalFieldDef[];
  reevalInitialValues: Record<string, string>;
  reevalDraft: Record<string, string>;
  reevalBusy: boolean;
  reevalError: string | null;
  onToggleReeval: () => void;
  onChangeReevalField: (path: string, value: string) => void;
  onSubmitReeval: (event: FormEvent<HTMLFormElement>) => void;
}

const VERDICT_META: Record<
  string,
  { tone: BadgeTone; badge: string; headline: string; summary: string }
> = {
  SAFE: {
    tone: "positive",
    badge: "Chưa phát hiện rủi ro nổi bật",
    headline: "Chưa phát hiện rủi ro nổi bật trong dữ liệu đã kiểm tra",
    summary:
      "Bộ quy tắc kiểm tra không ghi nhận dấu hiệu gian lận trọng yếu từ dữ liệu hiện có. Đây không phải cam kết an toàn tuyệt đối; vẫn cần đối chiếu bản gốc và thông tin pháp nhân trước khi ký.",
  },
  MEDIUM: {
    tone: "warning",
    badge: "Cần xác minh bổ sung",
    headline: "Có điều khoản thiếu minh bạch hoặc cần kiểm chứng thêm",
    summary:
      "Tài liệu còn dữ kiện thiếu hoặc điều khoản bất lợi cần làm rõ. Hoàn tất danh mục xác minh trước khi đặt cọc hay chuyển tiền.",
  },
  HIGH: {
    tone: "danger",
    badge: "Rủi ro cao",
    headline: "Phát hiện nhiều dấu hiệu bất thường cần kiểm tra độc lập",
    summary:
      "Hợp đồng kích hoạt các quy tắc rủi ro cao. Không nên đặt cọc hoặc chuyển khoản trước khi đối chiếu độc lập bên đối tác và sửa điều khoản.",
  },
  CRITICAL: {
    tone: "danger",
    badge: "Rủi ro nghiêm trọng",
    headline: "Cảnh báo nghiêm trọng: có dấu hiệu lừa đảo hoặc vi phạm pháp luật",
    summary:
      "Xuất hiện quy tắc nghiêm trọng hoặc cảnh báo liên quan đến đối tác. Khuyến nghị tạm dừng giao dịch và không chuyển tiền.",
  },
};

const SEVERITY_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  critical: { label: "Nghiêm trọng", tone: "danger" },
  high: { label: "Rủi ro cao", tone: "danger" },
  medium: { label: "Cần lưu ý", tone: "warning" },
  low: { label: "Thấp", tone: "neutral" },
};

const COMPANY_EXISTS_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  active: { label: "Đang hoạt động", tone: "positive" },
  inactive: { label: "Ngừng hoạt động / giải thể", tone: "danger" },
  not_found: { label: "Không tìm thấy hồ sơ", tone: "danger" },
  mismatch: { label: "MST không khớp tên công ty", tone: "danger" },
  unknown: { label: "Chưa đủ dữ liệu xác minh", tone: "neutral" },
};

const SCAM_ALERT_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  none: { label: "Chưa ghi nhận cảnh báo công khai", tone: "neutral" },
  warning: { label: "Có phản ánh / cảnh báo", tone: "warning" },
  high: { label: "Cảnh báo lừa đảo nghiêm trọng", tone: "danger" },
};

export function FraudReportView({
  report,
  docTypeLabel,
  activeAnalysis,
  sortedRules,
  llmFindings,
  companyVerification,
  missingInfoList,
  extractedSections,
  commitment,
  cashflowSummary,
  checkedItems,
  onToggleChecklist,
  onOpenCashflow,
  formatMissingFieldLabel,
  reevalOpen,
  reevalFields,
  reevalInitialValues,
  reevalDraft,
  reevalBusy,
  reevalError,
  onToggleReeval,
  onChangeReevalField,
  onSubmitReeval,
}: FraudReportViewProps) {
  const [extractedOpen, setExtractedOpen] = useState(true);

  const verdictInfo = VERDICT_META[report.risk.verdict] ?? {
    tone: "warning" as BadgeTone,
    badge: report.risk.verdict,
    headline: "Đã hoàn tất rà soát rủi ro hợp đồng",
    summary: "Xem chi tiết các điểm cần kiểm tra và bằng chứng đối chiếu bên dưới.",
  };

  const ruleFindings = useMemo<ReportFindingItem[]>(
    () =>
      sortedRules.map((rule, idx) => {
        const sev = SEVERITY_MAP[rule.severity] ?? {
          label: rule.severity,
          tone: "neutral" as BadgeTone,
        };
        return {
          id: `rule-${rule.rule_id}-${idx}`,
          origin: "rule",
          severityLabel: sev.label,
          severityTone: sev.tone,
          title: rule.title,
          detail: rule.detail,
          ruleId: rule.rule_id,
          evidenceQuote: null,
          sourcePage: null,
          evidenceFields: rule.evidence_fields ?? [],
          verificationItem: rule.verification_item ?? null,
          countedInScore: true,
        };
      }),
    [sortedRules]
  );

  const mappedLlmFindings = useMemo<ReportFindingItem[]>(
    () =>
      llmFindings.map((item, idx) => {
        const sev = SEVERITY_MAP[item.severity] ?? {
          label: item.severity,
          tone: "neutral" as BadgeTone,
        };
        return {
          id: `llm-${idx}-${item.category ?? "finding"}`,
          origin: "llm",
          severityLabel: sev.label,
          severityTone: sev.tone,
          title: item.category
            ? `${item.category}`
            : `Nhận xét điều khoản #${idx + 1}`,
          detail: item.description,
          category: item.category,
          evidenceQuote: item.evidence_text ?? item.evidence ?? null,
          sourcePage: item.source_page ?? null,
          requiresVerification: item.requires_verification,
          countedInScore: item.counted_in_score,
        };
      }),
    [llmFindings]
  );

  const allFindings = useMemo(
    () => [...ruleFindings, ...mappedLlmFindings],
    [ruleFindings, mappedLlmFindings]
  );

  const [selectedFindingId, setSelectedFindingId] = useState<string | null>(
    () => allFindings[0]?.id ?? null
  );

  useEffect(() => {
    setSelectedFindingId(allFindings[0]?.id ?? null);
  }, [report, allFindings]);

  const verificationOrigin =
    activeAnalysis?.verification_origin ??
    (report.meta?.include_web && companyVerification
      ? "backend_lookup"
      : companyVerification
        ? "client_supplied"
        : "none");

  const completedChecklistCount = report.verification_checklist.filter(
    (item) => checkedItems[item]
  ).length;

  const changedFieldCount = useMemo(() => {
    return reevalFields.filter(
      (f) => (reevalDraft[f.path] ?? "") !== (reevalInitialValues[f.path] ?? "")
    ).length;
  }, [reevalDraft, reevalFields, reevalInitialValues]);

  return (
    <div className="wa-report">
      {/* 1. Conclusion First + Subordinate Score */}
      <ReportSummary
        verdictLabel={verdictInfo.badge}
        verdictTone={verdictInfo.tone}
        headline={verdictInfo.headline}
        summary={verdictInfo.summary}
        score={report.risk.risk_score}
        scoreLabel="Điểm rủi ro"
        scoreScaleHint="Theo quy tắc hiện hành (không phải tỷ lệ %)"
        metaBadges={[
          { label: docTypeLabel, tone: "neutral" },
          ...(missingInfoList.length > 0
            ? [
                {
                  label: `Thiếu ${missingInfoList.length} dữ kiện`,
                  tone: "warning" as BadgeTone,
                },
              ]
            : []),
        ]}
        stats={[
          { label: "Quy tắc kích hoạt", value: String(ruleFindings.length) },
          { label: "Nhận xét AI", value: String(mappedLlmFindings.length) },
          {
            label: "Checklist xác minh",
            value: `${completedChecklistCount}/${report.verification_checklist.length}`,
          },
        ]}
        actions={
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            aria-expanded={reevalOpen}
            onClick={onToggleReeval}
          >
            <SlidersHorizontal size={15} weight="regular" aria-hidden="true" />
            <span>{reevalOpen ? "Đóng chỉnh sửa dữ kiện" : "Bổ sung / sửa dữ kiện"}</span>
          </button>
        }
      />

      {/* Optional Re-evaluation Editor with Before/After Diff Preview */}
      {reevalOpen && (
        <section
          className="ws-surface ws-surface-pad"
          aria-labelledby="fd-reeval-heading"
        >
          <div style={{ marginBottom: "16px" }}>
            <h3 id="fd-reeval-heading" className="ws-section-title">
              Chỉnh sửa dữ kiện và đánh giá lại
            </h3>
            <p className="ws-section-sub">
              Nếu OCR đọc thiếu hoặc bạn đã đàm phán lại điều khoản, cập nhật
              giá trị bên dưới để chấm điểm lại theo bộ quy tắc. Thao tác này tạo
              phiên bản đánh giá mới theo API hiện hành.
            </p>
          </div>

          {reevalError && (
            <div className="ws-callout is-danger" role="alert" style={{ marginBottom: "16px" }}>
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <span>{reevalError}</span>
            </div>
          )}

          <form
            onSubmit={onSubmitReeval}
            style={{ display: "flex", flexDirection: "column", gap: "16px" }}
          >
            <div className="wa-reeval-grid">
              {reevalFields.map((field) => {
                const initialVal = reevalInitialValues[field.path] ?? "";
                const currentVal = reevalDraft[field.path] ?? "";
                const isModified = currentVal !== initialVal;
                return (
                  <div key={field.path} className="ws-field">
                    <label
                      htmlFor={`reeval-${field.path}`}
                      className="ws-label"
                    >
                      {field.label}
                    </label>
                    {field.kind === "boolean" ? (
                      <select
                        id={`reeval-${field.path}`}
                        className="ws-select"
                        value={currentVal}
                        onChange={(e) =>
                          onChangeReevalField(field.path, e.target.value)
                        }
                        disabled={reevalBusy}
                      >
                        <option value="">Chưa rõ / không nêu</option>
                        <option value="true">Có</option>
                        <option value="false">Không</option>
                      </select>
                    ) : (
                      <input
                        id={`reeval-${field.path}`}
                        type="text"
                        inputMode={field.kind === "number" ? "numeric" : "text"}
                        className="ws-input"
                        placeholder={field.placeholder}
                        value={currentVal}
                        onChange={(e) =>
                          onChangeReevalField(field.path, e.target.value)
                        }
                        disabled={reevalBusy}
                      />
                    )}
                    {isModified && (
                      <span className="wa-diff-chip">
                        Trước: {initialVal || "trống"} → Sau:{" "}
                        {currentVal || "trống"}
                      </span>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="wa-form-footer">
              <span className="ws-field-hint">
                {changedFieldCount > 0
                  ? `Đang thay đổi ${changedFieldCount} trường so với bản hiện tại.`
                  : "Chưa có thay đổi nào so với dữ kiện hiện tại."}
              </span>
              <div style={{ display: "flex", gap: "8px" }}>
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={onToggleReeval}
                  disabled={reevalBusy}
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  className="ws-btn ws-btn-primary ws-btn-sm"
                  disabled={reevalBusy}
                >
                  {reevalBusy ? "Đang đánh giá lại..." : "Đánh giá lại dữ kiện"}
                </button>
              </div>
            </div>
          </form>
        </section>
      )}

      {/* 2. Findings + Evidence Panel (2 Columns >=1280px, inline on smaller screens) */}
      <section className="wa-section" aria-labelledby="fd-findings-heading">
        <div className="wa-section-head">
          <div>
            <h2 id="fd-findings-heading" className="ws-section-heading">
              Điểm cần kiểm tra và bằng chứng
            </h2>
            <p className="ws-section-sub">
              Chọn từng mục để xem trích đoạn đối chiếu, nguồn nhận định và hành động cần xác minh.
            </p>
          </div>
        </div>

        <FindingList
          ruleFindings={ruleFindings}
          llmFindings={mappedLlmFindings}
          selectedId={selectedFindingId}
          onSelect={setSelectedFindingId}
          documentLabel={docTypeLabel}
          formatFieldLabel={formatMissingFieldLabel}
        />
      </section>

      {/* 3. Company Verification (Explicitly separates backend_lookup vs client_supplied vs none) */}
      <section className="wa-section" aria-labelledby="fd-company-heading">
        <div className="wa-section-head">
          <h2 id="fd-company-heading" className="ws-section-heading">
            Xác minh doanh nghiệp đối tác
          </h2>
          <StatusBadge
            tone={
              verificationOrigin === "backend_lookup"
                ? "accent"
                : verificationOrigin === "client_supplied"
                  ? "warning"
                  : "neutral"
            }
            icon={<Buildings size={13} weight="regular" aria-hidden="true" />}
          >
            {verificationOrigin === "backend_lookup"
              ? "Tra cứu công khai từ hệ thống"
              : verificationOrigin === "client_supplied"
                ? "Dữ liệu nhập tay — chưa xác minh ngoài"
                : "Chưa đối chiếu bên ngoài"}
          </StatusBadge>
        </div>

        <div className="ws-surface ws-surface-pad">
          {companyVerification ? (
            <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              {verificationOrigin === "client_supplied" && (
                <div className="ws-callout is-warning">
                  <WarningCircle size={18} weight="fill" aria-hidden="true" />
                  <span>
                    Thông tin doanh nghiệp dưới đây do phía client cung cấp, không
                    phải kết quả xác minh độc lập từ tra cứu công khai của hệ thống.
                  </span>
                </div>
              )}

              <dl className="wa-dl-grid">
                <div className="wa-dl-row">
                  <dt>Tên pháp nhân</dt>
                  <dd className={companyVerification.company_name ? "" : "is-missing"}>
                    {companyVerification.company_name ?? "Chưa xác định trong tài liệu"}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>Mã số thuế</dt>
                  <dd className={companyVerification.tax_id ? "ws-num" : "is-missing"}>
                    {companyVerification.tax_id ?? "Không ghi nhận"}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>Trạng thái tồn tại</dt>
                  <dd>
                    {(() => {
                      const st = companyVerification.exists_status ?? "unknown";
                      const meta = COMPANY_EXISTS_MAP[st] ?? {
                        label: st,
                        tone: "neutral" as BadgeTone,
                      };
                      // Client-supplied data never shows positive verified badge
                      const safeTone =
                        verificationOrigin === "client_supplied" &&
                        meta.tone === "positive"
                          ? "neutral"
                          : meta.tone;
                      return (
                        <StatusBadge tone={safeTone}>{meta.label}</StatusBadge>
                      );
                    })()}
                  </dd>
                </div>
                <div className="wa-dl-row">
                  <dt>Cảnh báo lừa đảo công khai</dt>
                  <dd>
                    {(() => {
                      const lvl = companyVerification.scam_alert_level ?? "none";
                      const meta = SCAM_ALERT_MAP[lvl] ?? {
                        label: lvl,
                        tone: "neutral" as BadgeTone,
                      };
                      return (
                        <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>
                      );
                    })()}
                  </dd>
                </div>
              </dl>

              {companyVerification.summary && (
                <p
                  style={{
                    margin: 0,
                    fontSize: "14px",
                    lineHeight: "22px",
                    color: "var(--ws-ink-secondary)",
                    maxWidth: "70ch",
                  }}
                >
                  {companyVerification.summary}
                </p>
              )}

              {companyVerification.scam_alerts &&
                companyVerification.scam_alerts.length > 0 && (
                  <div className="ws-callout is-danger">
                    <WarningCircle size={18} weight="fill" aria-hidden="true" />
                    <div className="ws-callout-body">
                      <strong>Ghi nhận phản ánh / cảnh báo liên quan:</strong>
                      <ul style={{ margin: "4px 0 0", paddingLeft: "18px" }}>
                        {companyVerification.scam_alerts.map((alert, i) => (
                          <li key={i}>{alert}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}

              {companyVerification.sources &&
                companyVerification.sources.length > 0 && (
                  <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
                    <span className="ws-label" style={{ fontSize: "13px" }}>
                      Nguồn đối chiếu
                    </span>
                    <ul className="wa-rail-list">
                      {companyVerification.sources.map((src, i) => {
                        const href = safeUrl(src);
                        return (
                          <li key={i}>
                            {href ? (
                              <a
                                href={href}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="wa-source-link"
                              >
                                <span>{src}</span>
                                <ArrowSquareOut size={14} weight="regular" aria-hidden="true" />
                              </a>
                            ) : (
                              <span>{src}</span>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </div>
                )}
            </div>
          ) : (
            <p className="ws-section-sub" style={{ margin: 0 }}>
              {report.meta?.include_web === false
                ? "Bạn đã tắt tùy chọn đối chiếu doanh nghiệp công khai cho lượt kiểm tra này."
                : "Chưa có dữ liệu xác minh doanh nghiệp trong kết quả trả về (có thể tài liệu không ghi tên pháp nhân/MST hoặc hệ thống tra cứu chưa tìm thấy)."}
            </p>
          )}
        </div>
      </section>

      {/* 4. Cashflow Impact Comparison (only when commitment amount is present) */}
      {commitment && (
        <section className="wa-section" aria-labelledby="fd-cashflow-heading">
          <div className="wa-section-head">
            <h2 id="fd-cashflow-heading" className="ws-section-heading">
              Đối chiếu với dòng tiền cá nhân
            </h2>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={onOpenCashflow}
            >
              <Wallet size={15} weight="regular" aria-hidden="true" />
              <span>{cashflowSummary ? "Cập nhật dòng tiền" : "Nhập dòng tiền"}</span>
            </button>
          </div>

          <div className="ws-surface ws-surface-pad">
            <dl className="wa-dl-grid">
              <div className="wa-dl-row">
                <dt>{commitment.label} ghi trong hợp đồng</dt>
                <dd className="ws-num">{formatVnd(commitment.amountVnd)}</dd>
              </div>
              {cashflowSummary ? (
                <>
                  <div className="wa-dl-row">
                    <dt>Hạn mức đầu tư gợi ý (giữ 6 tháng dự phòng)</dt>
                    <dd
                      className={
                        commitment.amountVnd <= cashflowSummary.suggestedMaxInvestment
                          ? "ws-num is-positive"
                          : "ws-num is-danger"
                      }
                    >
                      {formatVnd(cashflowSummary.suggestedMaxInvestment)}
                    </dd>
                  </div>
                  <div className="wa-dl-row">
                    <dt>Quỹ dự phòng theo bản dòng tiền đã lưu</dt>
                    <dd className="ws-num">
                      {formatDecimalVi(cashflowSummary.emergencyRunwayMonths)}{" "}
                      tháng
                    </dd>
                  </div>
                  <div className="wa-dl-row">
                    <dt>Đánh giá vượt ngưỡng</dt>
                    <dd
                      className={
                        commitment.amountVnd <= cashflowSummary.suggestedMaxInvestment
                          ? "is-positive"
                          : "is-danger"
                      }
                    >
                      {commitment.amountVnd <= cashflowSummary.suggestedMaxInvestment
                        ? "Trong hạn mức gợi ý theo hồ sơ dòng tiền đã lưu"
                        : `Vượt hạn mức gợi ý ${formatVnd(
                            commitment.amountVnd -
                              cashflowSummary.suggestedMaxInvestment
                          )}`}
                    </dd>
                  </div>
                </>
              ) : (
                <div className="wa-dl-row">
                  <dt>Hồ sơ dòng tiền đã lưu</dt>
                  <dd className="is-missing">
                    Chưa có hồ sơ dòng tiền để đối chiếu sức chịu tải.
                  </dd>
                </div>
              )}
            </dl>
          </div>
        </section>
      )}

      {/* 5. Verification Checklist (explicitly states local check does not change risk score) */}
      <section className="wa-section" aria-labelledby="fd-checklist-heading">
        <div className="wa-section-head">
          <div>
            <h2 id="fd-checklist-heading" className="ws-section-heading">
              Danh mục cần tự xác minh
            </h2>
            <p className="ws-section-sub">
              Đánh dấu tiến độ tự kiểm tra của bạn (chỉ lưu cục bộ trong phiên xem,
              không tự động giảm điểm rủi ro).
            </p>
          </div>
          <span className="ws-field-hint ws-num">
            Đã đánh dấu {completedChecklistCount} /{" "}
            {report.verification_checklist.length}
          </span>
        </div>

        <div className="ws-surface">
          {report.verification_checklist.length === 0 ? (
            <div className="ws-surface-pad">
              <p className="ws-section-sub" style={{ margin: 0 }}>
                Không có mục checklist bổ sung từ báo cáo này.
              </p>
            </div>
          ) : (
            <ul className="wa-checklist">
              {report.verification_checklist.map((item) => {
                const checked = Boolean(checkedItems[item]);
                return (
                  <li key={item} className="wa-checklist-item">
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={checked}
                      className={`wa-checklist-btn ${checked ? "is-checked" : ""}`}
                      onClick={() => onToggleChecklist(item)}
                    >
                      {checked ? (
                        <CheckSquare size={19} weight="fill" aria-hidden="true" />
                      ) : (
                        <Square size={19} weight="regular" aria-hidden="true" />
                      )}
                      <span>{item}</span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      </section>

      {/* 6. Extracted Document Data & Missing Fields */}
      <section className="wa-section" aria-labelledby="fd-extracted-heading">
        <div className="wa-section-head">
          <h2 id="fd-extracted-heading" className="ws-section-heading">
            Dữ kiện đã đọc từ hợp đồng
          </h2>
          <button
            type="button"
            className="ws-btn ws-btn-ghost ws-btn-sm"
            aria-expanded={extractedOpen}
            onClick={() => setExtractedOpen((prev) => !prev)}
          >
            <span>{extractedOpen ? "Thu gọn" : "Mở xem dữ kiện"}</span>
            {extractedOpen ? (
              <CaretUp size={15} weight="bold" aria-hidden="true" />
            ) : (
              <CaretDown size={15} weight="bold" aria-hidden="true" />
            )}
          </button>
        </div>

        {missingInfoList.length > 0 && (
          <div className="ws-callout is-warning">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Thông tin chưa thấy trong hợp đồng ({missingInfoList.length}):</strong>
              <span>
                {missingInfoList.map(formatMissingFieldLabel).join(" · ")}
              </span>
            </div>
          </div>
        )}

        {extractedOpen && (
          <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
            {extractedSections.map((section) => (
              <div key={section.title} className="ws-surface">
                <div className="ws-surface-head">
                  <h3 className="ws-section-title">{section.title}</h3>
                </div>
                <dl className="wa-dl-grid">
                  {section.fields.map((field) => (
                    <div key={field.label} className="wa-dl-row">
                      <dt>{field.label}</dt>
                      <dd
                        className={
                          field.value === null
                            ? "is-missing"
                            : field.tone === "alert"
                              ? "is-danger"
                              : field.tone === "warn"
                                ? "is-warning"
                                : field.tone === "safe"
                                  ? "is-positive"
                                  : ""
                        }
                      >
                        {field.value ?? "Chưa thể hiện trong tài liệu"}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

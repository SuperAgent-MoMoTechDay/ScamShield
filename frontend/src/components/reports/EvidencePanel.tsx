import { FileText, Scales, Sparkle } from "@phosphor-icons/react";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";

export interface ReportFindingItem {
  id: string;
  origin: "rule" | "llm";
  severityLabel: string;
  severityTone: BadgeTone;
  title: string;
  detail: string;
  ruleId?: string;
  category?: string;
  evidenceQuote?: string | null;
  sourcePage?: number | null;
  evidenceFields?: string[];
  verificationItem?: string | null;
  requiresVerification?: boolean;
  countedInScore?: boolean;
}

interface EvidencePanelProps {
  finding: ReportFindingItem | null;
  documentLabel?: string;
  formatFieldLabel?: (field: string) => string;
  inline?: boolean;
}

export function EvidencePanel({
  finding,
  documentLabel,
  formatFieldLabel,
  inline = false,
}: EvidencePanelProps) {
  if (!finding) {
    return (
      <aside
        className={inline ? "" : "wa-evidence-panel"}
        aria-label="Bằng chứng của mục đang chọn"
      >
        <h3 className="ws-section-title">Bằng chứng đối chiếu</h3>
        <p className="wa-evidence-missing">
          Chọn một mục trong danh sách điểm cần kiểm tra để xem trích đoạn nguyên văn,
          nguồn nhận định và bước xác minh tương ứng.
        </p>
      </aside>
    );
  }

  const quote = finding.evidenceQuote?.trim() || null;
  const pageText =
    typeof finding.sourcePage === "number" && finding.sourcePage > 0
      ? `Trang ${finding.sourcePage}`
      : "Chưa có vị trí trong tài liệu";

  const originLabel =
    finding.origin === "rule" ? "Quy tắc kiểm tra" : "Nhận xét AI";

  const content = (
    <>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
        <div className="wa-summary-badges">
          <StatusBadge tone={finding.severityTone}>
            {finding.severityLabel}
          </StatusBadge>
          <StatusBadge
            tone="neutral"
            icon={
              finding.origin === "rule" ? (
                <Scales size={12} weight="regular" aria-hidden="true" />
              ) : (
                <Sparkle size={12} weight="regular" aria-hidden="true" />
              )
            }
          >
            {originLabel}
          </StatusBadge>
          {finding.origin === "llm" && finding.countedInScore === false && (
            <StatusBadge tone="neutral">Không tính vào điểm rủi ro</StatusBadge>
          )}
        </div>

        {!inline && <h3 className="ws-section-title">{finding.title}</h3>}
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: "6px" }}>
        <span className="ws-label" style={{ fontSize: "13px" }}>
          Trích đoạn đối chiếu
        </span>
        {quote ? (
          <blockquote className="wa-evidence-quote">{quote}</blockquote>
        ) : (
          <p className="wa-evidence-missing">
            Chưa có trích đoạn để đối chiếu nhận định này.
          </p>
        )}
      </div>

      <dl className="wa-evidence-meta-list">
        <dt>Vị trí tài liệu</dt>
        <dd>
          <span
            style={{
              display: "inline-flex",
              alignItems: "flex-start",
              gap: "6px",
            }}
          >
            <FileText
              size={14}
              weight="regular"
              style={{ flexShrink: 0, marginTop: "3px", color: "var(--ws-muted)" }}
              aria-hidden="true"
            />
            <span>
              {documentLabel ? `${documentLabel} · ` : ""}
              {pageText}
            </span>
          </span>
        </dd>

        <dt>Nguồn nhận định</dt>
        <dd>
          {originLabel}
          {finding.ruleId ? ` (${finding.ruleId})` : ""}
        </dd>

        {finding.evidenceFields && finding.evidenceFields.length > 0 && (
          <>
            <dt>Dữ kiện liên quan</dt>
            <dd>
              {finding.evidenceFields
                .map((f) => (formatFieldLabel ? formatFieldLabel(f) : f))
                .join(", ")}
            </dd>
          </>
        )}

        <dt>Việc cần làm</dt>
        <dd>
          {finding.verificationItem?.trim()
            ? finding.verificationItem
            : finding.requiresVerification
              ? "Đối chiếu lại bản gốc hợp đồng và xác minh độc lập trước khi ký hoặc chuyển tiền."
              : "Rà soát lại điều khoản liên quan trong tài liệu gốc."}
        </dd>
      </dl>
    </>
  );

  if (inline) {
    return (
      <div
        className="wa-evidence-inline"
        aria-label={`Bằng chứng cho ${finding.title}`}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
          {content}
        </div>
      </div>
    );
  }

  return (
    <aside
      className="wa-evidence-panel"
      aria-label="Bằng chứng của mục đang chọn"
    >
      {content}
    </aside>
  );
}

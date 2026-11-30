import { Scales, Sparkle } from "@phosphor-icons/react";
import { StatusBadge } from "../workspace/StatusBadge";
import { EvidencePanel, type ReportFindingItem } from "./EvidencePanel";

interface FindingListProps {
  ruleFindings: ReportFindingItem[];
  llmFindings: ReportFindingItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  documentLabel?: string;
  formatFieldLabel?: (field: string) => string;
  emptyTitle?: string;
  emptyDescription?: string;
}

export function FindingList({
  ruleFindings,
  llmFindings,
  selectedId,
  onSelect,
  documentLabel,
  formatFieldLabel,
  emptyTitle = "Chưa ghi nhận điểm rủi ro nổi bật trong dữ liệu đã kiểm tra",
  emptyDescription = "Bộ quy tắc kiểm tra và rà soát AI chưa phát hiện dấu hiệu vi phạm cụ thể. Bạn vẫn nên đối chiếu bản gốc tài liệu và checklist xác minh bên dưới.",
}: FindingListProps) {
  const allFindings = [...ruleFindings, ...llmFindings];
  const selectedFinding =
    allFindings.find((item) => item.id === selectedId) ?? allFindings[0] ?? null;

  if (allFindings.length === 0) {
    return (
      <div className="ws-surface ws-empty-state">
        <h3>{emptyTitle}</h3>
        <p>{emptyDescription}</p>
      </div>
    );
  }

  const renderGroup = (
    heading: string,
    items: ReportFindingItem[],
    countLabel: string
  ) => {
    if (items.length === 0) return null;
    return (
      <div className="wa-finding-list-wrap">
        <div className="wa-finding-group-head">
          <span>{heading}</span>
          <span className="ws-field-hint">{countLabel}</span>
        </div>
        <ul className="wa-finding-list">
          {items.map((item) => {
            const isSelected = selectedFinding?.id === item.id;
            return (
              <li key={item.id} className="wa-finding-row">
                <button
                  type="button"
                  className={`wa-finding-btn ${isSelected ? "is-selected" : ""}`}
                  aria-pressed={isSelected}
                  onClick={() => onSelect(item.id)}
                >
                  <div className="wa-finding-meta">
                    <StatusBadge tone={item.severityTone}>
                      {item.severityLabel}
                    </StatusBadge>
                    <StatusBadge
                      tone="neutral"
                      icon={
                        item.origin === "rule" ? (
                          <Scales size={12} weight="regular" aria-hidden="true" />
                        ) : (
                          <Sparkle size={12} weight="regular" aria-hidden="true" />
                        )
                      }
                    >
                      {item.origin === "rule" ? "Quy tắc kiểm tra" : "Nhận xét AI"}
                    </StatusBadge>
                    {item.origin === "llm" && item.countedInScore === false && (
                      <StatusBadge tone="neutral">Không tính vào điểm</StatusBadge>
                    )}
                    {typeof item.sourcePage === "number" && item.sourcePage > 0 && (
                      <span className="ws-field-hint">Trang {item.sourcePage}</span>
                    )}
                  </div>

                  <span className="wa-finding-title">{item.title}</span>
                  <p className="wa-finding-detail">{item.detail}</p>
                </button>

                {isSelected && (
                  <EvidencePanel
                    finding={item}
                    documentLabel={documentLabel}
                    formatFieldLabel={formatFieldLabel}
                    inline
                  />
                )}
              </li>
            );
          })}
        </ul>
      </div>
    );
  };

  return (
    <div className="wa-findings-split">
      <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
        {renderGroup(
          "Quy tắc kiểm tra (tính vào điểm rủi ro)",
          ruleFindings,
          `${ruleFindings.length} mục`
        )}
        {renderGroup(
          "Nhận xét bổ sung từ AI",
          llmFindings,
          `${llmFindings.length} mục`
        )}
      </div>

      <EvidencePanel
        finding={selectedFinding}
        documentLabel={documentLabel}
        formatFieldLabel={formatFieldLabel}
      />
    </div>
  );
}

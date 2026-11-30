import {
  Buildings,
  FileMagnifyingGlass,
  FileText,
  Lightbulb,
} from "@phosphor-icons/react";
import type { WorkspaceModuleKey } from "../../utils/workspaceRouting";

export interface CaseRowItem {
  id: string;
  module: WorkspaceModuleKey;
  conversationId: string;
  analysisId: string | null;
  title: string;
  preview: string;
  updatedAtLabel: string;
  sortTime: number;
  hasSavedReport: boolean;
  archived?: boolean;
  targetUrl: string;
}

const MODULE_META: Record<
  WorkspaceModuleKey,
  { label: string; icon: typeof FileMagnifyingGlass }
> = {
  fraud: { label: "Hợp đồng", icon: FileMagnifyingGlass },
  "real-estate": { label: "Bất động sản", icon: Buildings },
  venture: { label: "Khởi nghiệp", icon: Lightbulb },
};

interface CaseListProps {
  items: CaseRowItem[];
  onOpenCase: (item: CaseRowItem) => void;
}

export function CaseList({ items, onOpenCase }: CaseListProps) {
  return (
    <div>
      <div className="ws-case-head-row" aria-hidden="true">
        <span>Hồ sơ</span>
        <span>Trạng thái</span>
        <span className="ws-case-head-time">Cập nhật</span>
      </div>

      <ul className="ws-case-list">
        {items.map((item) => {
          const meta = MODULE_META[item.module];
          const Icon = meta.icon;
          return (
            <li key={item.id} className="ws-case-row">
              <button
                type="button"
                className="ws-case-row-btn"
                onClick={() => onOpenCase(item)}
                title={item.title}
              >
                <span className="ws-case-main">
                  <span className="ws-case-title">{item.title}</span>
                  <span className="ws-case-meta-line">
                    <span className="ws-case-module-tag">
                      <Icon size={14} weight="regular" aria-hidden="true" />
                      <span>{meta.label}</span>
                    </span>
                    {item.preview && (
                      <>
                        <span className="ws-case-dot" aria-hidden="true">
                          ·
                        </span>
                        <span className="ws-case-preview">{item.preview}</span>
                      </>
                    )}
                  </span>
                </span>

                <span className="ws-case-mobile-foot">
                  <span
                    className={`ws-case-status ${
                      item.hasSavedReport ? "" : "is-empty"
                    }`}
                  >
                    {item.hasSavedReport && (
                      <FileText size={14} weight="regular" aria-hidden="true" />
                    )}
                    <span>
                      {item.hasSavedReport ? "Có báo cáo" : "Chưa có báo cáo"}
                    </span>
                  </span>

                  <span className="ws-case-time">{item.updatedAtLabel}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

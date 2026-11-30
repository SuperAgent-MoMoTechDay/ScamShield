import {
  CloudCheck,
  FileText,
  Plus,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { FraudAnalysis, FraudConversation } from "../api/fraud";
import { formatVietnamDateTime } from "../utils/formatters";
import type { AuthMode } from "./AuthView";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { StatusBadge } from "./workspace/StatusBadge";

interface FraudConversationPanelProps {
  session: AuthSession | null;
  conversationsCount: number;
  activeConversation: FraudConversation | null;
  activeAnalysis: FraudAnalysis | null;
  activeAnalysisId: string | null;
  analysisLoading: boolean;
  analysisError: string | null;
  syncState: HistorySyncState;
  onOpenDrawer: () => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onDetachConversation: () => void;
  onSelectAnalysisId: (analysisId: string) => void;
  onRetrySync: () => void;
  onDismissSync: () => void;
}

const OPERATION_LABELS: Record<string, string> = {
  analyze_file: "Tệp hợp đồng",
  analyze_text: "Văn bản dán trực tiếp",
  evaluate: "Đánh giá lại dữ kiện",
};

const DOC_TYPE_LABELS: Record<string, string> = {
  investment_contract: "HĐ đầu tư",
  employment_contract: "HĐ lao động",
  rental_contract: "HĐ thuê nhà",
  real_estate: "Hồ sơ BĐS",
};

const VERIFICATION_ORIGIN_LABELS: Record<string, string> = {
  backend_lookup: "Tra cứu doanh nghiệp từ hệ thống",
  client_supplied: "Dữ liệu đối chiếu nhập tay (chưa xác minh ngoài)",
  none: "Chưa đối chiếu doanh nghiệp bên ngoài",
};

export function FraudConversationPanel({
  activeConversation,
  activeAnalysis,
  activeAnalysisId,
  analysisLoading,
  analysisError,
  syncState,
  onDetachConversation,
  onSelectAnalysisId,
  onRetrySync,
  onDismissSync,
}: FraudConversationPanelProps) {
  const showContextBar = Boolean(
    activeConversation || syncState.status !== "idle"
  );
  const showAnalysisStrip = Boolean(
    analysisLoading || analysisError || activeAnalysis
  );

  if (!showContextBar && !showAnalysisStrip) {
    return null;
  }

  return (
    <div>
      {showContextBar && (
        <div
          className="wa-context-bar"
          aria-label="Ngữ cảnh hồ sơ kiểm tra hợp đồng"
        >
          <div className="wa-context-left">
            {activeConversation && (
              <div className="wa-active-case">
                <strong title={activeConversation.title}>
                  {activeConversation.title}
                </strong>
                <span>
                  Cập nhật {formatVietnamDateTime(activeConversation.updated_at)}
                </span>
              </div>
            )}
          </div>

          <div className="wa-context-right">
            {syncState.status === "syncing" && (
              <StatusBadge tone="neutral">
                <span className="ws-spinner" style={{ width: "12px", height: "12px" }} aria-hidden="true" />
                <span>{syncState.message}</span>
              </StatusBadge>
            )}

            {syncState.status === "synced" && (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                <StatusBadge
                  tone="neutral"
                  icon={<CloudCheck size={13} weight="regular" aria-hidden="true" />}
                >
                  {syncState.message}
                </StatusBadge>
                <button
                  type="button"
                  className="ws-btn-icon"
                  style={{ width: "26px", height: "26px" }}
                  aria-label="Ẩn thông báo lưu"
                  onClick={onDismissSync}
                >
                  <X size={13} weight="bold" aria-hidden="true" />
                </button>
              </span>
            )}

            {syncState.status === "error" && (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                <StatusBadge
                  tone="warning"
                  icon={<WarningCircle size={13} weight="fill" aria-hidden="true" />}
                >
                  {syncState.message}
                </StatusBadge>
                {syncState.canRetry && (
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={onRetrySync}
                  >
                    Thử lưu lại
                  </button>
                )}
                <button
                  type="button"
                  className="ws-btn-icon"
                  style={{ width: "26px", height: "26px" }}
                  aria-label="Đóng thông báo lỗi lưu"
                  onClick={onDismissSync}
                >
                  <X size={13} weight="bold" aria-hidden="true" />
                </button>
              </span>
            )}

            {activeConversation && (
              <button
                type="button"
                className="ws-btn ws-btn-ghost ws-btn-sm"
                onClick={onDetachConversation}
              >
                <Plus size={15} weight="bold" aria-hidden="true" />
                <span>Phiên mới</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Saved Analysis Version Status Strip (explicitly separated from risk verdict) */}
      {(analysisLoading || analysisError || activeAnalysis) && (
        <div className="wa-sync-strip">
          {analysisLoading ? (
            <div className="ws-callout" role="status">
              <span className="ws-spinner" aria-hidden="true" />
              <span>Đang tải báo cáo đã lưu...</span>
            </div>
          ) : analysisError ? (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <span>{analysisError}</span>
                <div className="ws-callout-actions">
                  {activeAnalysisId && (
                    <button
                      type="button"
                      className="ws-btn ws-btn-secondary ws-btn-sm"
                      onClick={() => onSelectAnalysisId(activeAnalysisId)}
                    >
                      Thử tải lại
                    </button>
                  )}
                  <button
                    type="button"
                    className="ws-btn ws-btn-ghost ws-btn-sm"
                    onClick={onDetachConversation}
                  >
                    Tạo phiên mới
                  </button>
                </div>
              </div>
            </div>
          ) : activeAnalysis?.status === "processing" ? (
            <div className="ws-callout" role="status">
              <span className="ws-spinner" aria-hidden="true" />
              <div className="ws-callout-body">
                <span>
                  Bản phân tích đang xử lý trên máy chủ (tạo lúc{" "}
                  {formatVietnamDateTime(activeAnalysis.created_at)}).
                </span>
                <div className="ws-callout-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() => onSelectAnalysisId(activeAnalysis.id)}
                  >
                    Kiểm tra lại
                  </button>
                </div>
              </div>
            </div>
          ) : activeAnalysis?.status === "failed" ? (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <span>
                  Bản phân tích đã lưu thất bại
                  {activeAnalysis.error?.message
                    ? `: ${activeAnalysis.error.message}`
                    : "."}
                </span>
              </div>
            </div>
          ) : activeAnalysis?.status === "completed" ? (
            <div className="ws-callout" role="status">
              <FileText size={18} weight="regular" aria-hidden="true" />
              <div className="ws-callout-body">
                <span>
                  <strong>Phiên bản báo cáo đã lưu:</strong>{" "}
                  {DOC_TYPE_LABELS[activeAnalysis.document_type] ??
                    activeAnalysis.document_type}{" "}
                  ·{" "}
                  {OPERATION_LABELS[activeAnalysis.operation] ??
                    activeAnalysis.operation}{" "}
                  ·{" "}
                  {VERIFICATION_ORIGIN_LABELS[activeAnalysis.verification_origin] ??
                    activeAnalysis.verification_origin}{" "}
                  (
                  {formatVietnamDateTime(
                    activeAnalysis.completed_at ?? activeAnalysis.created_at
                  )}
                  )
                </span>
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}

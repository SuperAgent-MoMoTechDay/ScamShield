import {
  CheckCircle,
  ClockCounterClockwise,
  CloudCheck,
  Plus,
  SignIn,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { FraudAnalysis, FraudConversation } from "../api/fraud";
import type { AuthMode } from "./AuthView";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { formatVietnamDateTime } from "./RealEstateHistoryDrawer";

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
  evaluate: "Chấm điểm lại thông tin",
};

const DOC_TYPE_LABELS: Record<string, string> = {
  investment_contract: "HĐ đầu tư",
  employment_contract: "HĐ lao động",
  rental_contract: "HĐ thuê nhà",
  real_estate: "Hồ sơ BĐS",
};

const VERIFICATION_ORIGIN_LABELS: Record<string, string> = {
  backend_lookup: "Đã xác minh doanh nghiệp",
  client_supplied: "Đã đối chiếu pháp nhân",
  none: "Chấm điểm điều khoản hợp đồng",
};

export function FraudConversationPanel({
  session,
  conversationsCount,
  activeConversation,
  activeAnalysis,
  activeAnalysisId,
  analysisLoading,
  analysisError,
  syncState,
  onOpenDrawer,
  onOpenAuth,
  onDetachConversation,
  onSelectAnalysisId,
  onRetrySync,
  onDismissSync,
}: FraudConversationPanelProps) {
  return (
    <div className="re-history-shell">
      <div className="re-context-bar" aria-label="Ngữ cảnh phiên kiểm tra và lịch sử">
        <div className="re-context-left">
          <button
            type="button"
            className="re-history-trigger"
            onClick={onOpenDrawer}
          >
            <ClockCounterClockwise size={17} weight="bold" aria-hidden="true" />
            <span>Lịch sử rà soát</span>
            {session && conversationsCount > 0 && (
              <span className="re-count-pill">{conversationsCount}</span>
            )}
          </button>

          {activeConversation ? (
            <div className="re-active-conv-meta">
              <strong title={activeConversation.title}>
                {activeConversation.title}
              </strong>
              <span className="re-active-time">
                Cập nhật {formatVietnamDateTime(activeConversation.updated_at)}
              </span>
            </div>
          ) : session ? (
            <span className="re-context-hint">
              Phiên kiểm tra mới, lịch sử tự động lưu vào tài khoản sau khi có kết quả
            </span>
          ) : (
            <span className="re-context-hint">
              Chế độ khách.{" "}
              <button
                type="button"
                className="re-inline-link-btn"
                onClick={() => onOpenAuth("login")}
              >
                <SignIn size={14} weight="bold" aria-hidden="true" />
                <span>Đăng nhập để lưu &amp; mở lịch sử</span>
              </button>
            </span>
          )}
        </div>

        <div className="re-context-right">
          {syncState.status === "syncing" && (
            <span className="re-sync-pill is-syncing" role="status">
              <span className="re-spinner-tiny" aria-hidden="true" />
              <span>{syncState.message}</span>
            </span>
          )}

          {syncState.status === "synced" && (
            <span className="re-sync-pill is-synced" role="status">
              <CloudCheck size={15} weight="fill" aria-hidden="true" />
              <span>{syncState.message}</span>
              <button
                type="button"
                className="re-sync-close"
                aria-label="Ẩn trạng thái đồng bộ"
                onClick={onDismissSync}
              >
                <X size={12} weight="bold" />
              </button>
            </span>
          )}

          {syncState.status === "error" && (
            <span className="re-sync-pill is-error" role="status">
              <WarningCircle size={15} weight="fill" aria-hidden="true" />
              <span>{syncState.message}</span>
              {syncState.canRetry && (
                <button
                  type="button"
                  className="re-sync-retry"
                  onClick={onRetrySync}
                >
                  Thử lại
                </button>
              )}
              <button
                type="button"
                className="re-sync-close"
                aria-label="Đóng cảnh báo đồng bộ"
                onClick={onDismissSync}
              >
                <X size={12} weight="bold" />
              </button>
            </span>
          )}

          {activeConversation && (
            <button
              type="button"
              className="re-context-btn"
              onClick={onDetachConversation}
              title="Chuyển sang phiên rà soát mới"
            >
              <Plus size={15} weight="bold" aria-hidden="true" />
              <span>Phiên mới</span>
            </button>
          )}
        </div>
      </div>

      {/* Saved Analysis Loading / Status Feedback */}
      {activeConversation &&
        (analysisLoading || analysisError || activeAnalysis) && (
          <div className="re-analysis-status-strip">
            {analysisLoading ? (
              <div className="re-analysis-state is-loading" role="status">
                <span className="re-spinner-dark" aria-hidden="true" />
                <span>Đang tải báo cáo đã lưu...</span>
              </div>
            ) : analysisError ? (
              <div className="re-analysis-state is-error" role="alert">
                <WarningCircle size={17} weight="fill" aria-hidden="true" />
                <span>{analysisError}</span>
                {activeAnalysisId && (
                  <button
                    type="button"
                    className="re-inline-retry"
                    onClick={() => onSelectAnalysisId(activeAnalysisId)}
                  >
                    Thử tải lại
                  </button>
                )}
              </div>
            ) : activeAnalysis?.status === "processing" ? (
              <div className="re-analysis-state is-loading" role="status">
                <span className="re-spinner-dark" aria-hidden="true" />
                <span>
                  Bản phân tích đang xử lý trên hệ thống (tạo lúc{" "}
                  {formatVietnamDateTime(activeAnalysis.created_at)}).
                </span>
                <button
                  type="button"
                  className="re-inline-retry"
                  onClick={() => onSelectAnalysisId(activeAnalysis.id)}
                >
                  Kiểm tra lại
                </button>
              </div>
            ) : activeAnalysis?.status === "failed" ? (
              <div className="re-analysis-state is-error" role="alert">
                <WarningCircle size={17} weight="fill" aria-hidden="true" />
                <span>
                  Bản phân tích lưu trữ thất bại
                  {activeAnalysis.error?.message
                    ? `: ${activeAnalysis.error.message}`
                    : "."}
                </span>
              </div>
            ) : activeAnalysis?.status === "completed" ? (
              <div className="re-analysis-state is-completed">
                <CheckCircle size={16} weight="fill" aria-hidden="true" />
                <span>
                  Báo cáo đã lưu:{" "}
                  {DOC_TYPE_LABELS[activeAnalysis.document_type] ??
                    activeAnalysis.document_type}
                  ,{" "}
                  {OPERATION_LABELS[activeAnalysis.operation] ??
                    activeAnalysis.operation}
                  ,{" "}
                  {VERIFICATION_ORIGIN_LABELS[
                    activeAnalysis.verification_origin
                  ] ?? activeAnalysis.verification_origin}{" "}
                  (
                  {formatVietnamDateTime(
                    activeAnalysis.completed_at ?? activeAnalysis.created_at
                  )}
                  )
                </span>
              </div>
            ) : null}
          </div>
        )}
    </div>
  );
}

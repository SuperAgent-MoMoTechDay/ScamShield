import {
  ArrowsClockwise,
  CaretDown,
  CaretUp,
  ChatCircleText,
  CloudCheck,
  FileMagnifyingGlass,
  FileText,
  Plus,
  Robot,
  User,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type {
  VentureAnalysis,
  VentureConversation,
  VentureMessage,
} from "../api/venture";
import { formatVietnamDateTime } from "../utils/formatters";
import type { AuthMode } from "./AuthView";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { StatusBadge, type BadgeTone } from "./workspace/StatusBadge";

interface VentureConversationPanelProps {
  session: AuthSession | null;
  conversationsCount: number;
  activeConversation: VentureConversation | null;
  messages: VentureMessage[];
  messagesLoading: boolean;
  messagesLoadingMore: boolean;
  messagesError: string | null;
  messagesNextPageToken: string | null;
  messagesExpanded: boolean;
  activeAnalysis: VentureAnalysis | null;
  activeAnalysisId: string | null;
  analysisLoading: boolean;
  analysisError: string | null;
  syncState: HistorySyncState;
  /** When true, VentureReportHeader already shows title/metadata/sync; render only expandable messages here. */
  embeddedHeaderMode?: boolean;
  onOpenDrawer: () => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onToggleMessages: () => void;
  onDetachConversation: () => void;
  onRefreshConversation: () => void;
  onLoadMoreMessages: () => void;
  onSelectAnalysisId: (analysisId: string) => void;
  onRetrySync: () => void;
  onDismissSync: () => void;
}

const MESSAGE_TYPE_LABELS: Record<string, string> = {
  text: "Trao đổi",
  analysis_result: "Kết quả mô phỏng",
  memo_result: "Bản phản biện",
};

const MESSAGE_STATUS_LABELS: Record<string, { label: string; tone: BadgeTone }> = {
  pending: { label: "Đang chờ", tone: "neutral" },
  streaming: { label: "Đang phản hồi", tone: "accent" },
  completed: { label: "Hoàn tất", tone: "neutral" },
  failed: { label: "Thất bại", tone: "danger" },
};

const CASHFLOW_SOURCE_LABELS: Record<string, string> = {
  saved_profile: "dùng hồ sơ dòng tiền đã lưu",
  request: "dùng dòng tiền nhập kèm",
  none: "chưa gắn hồ sơ dòng tiền",
};

export function VentureConversationPanel({
  activeConversation,
  messages,
  messagesLoading,
  messagesLoadingMore,
  messagesError,
  messagesNextPageToken,
  messagesExpanded,
  activeAnalysis,
  activeAnalysisId,
  analysisLoading,
  analysisError,
  syncState,
  embeddedHeaderMode = false,
  onToggleMessages,
  onDetachConversation,
  onRefreshConversation,
  onLoadMoreMessages,
  onSelectAnalysisId,
  onRetrySync,
  onDismissSync,
}: VentureConversationPanelProps) {
  const showContextBar = Boolean(
    !embeddedHeaderMode && (activeConversation || syncState.status !== "idle")
  );
  const showAnalysisStrip = Boolean(
    !embeddedHeaderMode && (analysisLoading || analysisError || activeAnalysis)
  );
  const showMessages = Boolean(activeConversation && messagesExpanded);

  if (!showContextBar && !showAnalysisStrip && !showMessages) {
    return null;
  }

  return (
    <div>
      {showContextBar && (
        <div
          className="wa-context-bar"
          aria-label="Ngữ cảnh hồ sơ tư vấn khởi nghiệp"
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
              <>
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  aria-expanded={messagesExpanded}
                  onClick={onToggleMessages}
                >
                  <ChatCircleText size={15} weight="regular" aria-hidden="true" />
                  <span>Trao đổi trong phương án ({messages.length})</span>
                  {messagesExpanded ? (
                    <CaretUp size={13} weight="bold" aria-hidden="true" />
                  ) : (
                    <CaretDown size={13} weight="bold" aria-hidden="true" />
                  )}
                </button>
                <button
                  type="button"
                  className="ws-btn ws-btn-ghost ws-btn-sm"
                  onClick={onDetachConversation}
                >
                  <Plus size={15} weight="bold" aria-hidden="true" />
                  <span>Tách phiên mới</span>
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {showAnalysisStrip && (
        <div className="wa-sync-strip">
          {analysisLoading ? (
            <div className="ws-callout" role="status">
              <span className="ws-spinner" aria-hidden="true" />
              <span>Đang tải phiên bản kịch bản đã lưu...</span>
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
                  {activeAnalysis.error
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
                  <strong>Phiên bản kịch bản đã lưu:</strong> hoàn tất lúc{" "}
                  {formatVietnamDateTime(
                    activeAnalysis.completed_at ?? activeAnalysis.created_at
                  )}{" "}
                  ·{" "}
                  {CASHFLOW_SOURCE_LABELS[activeAnalysis.cashflow_source] ??
                    activeAnalysis.cashflow_source}
                </span>
              </div>
            </div>
          ) : null}
        </div>
      )}

      {activeConversation && messagesExpanded && (
        <section
          className="ws-surface wa-messages-panel"
          aria-labelledby="va-messages-title"
        >
          <div className="ws-surface-head">
            <div>
              <h2 id="va-messages-title" className="ws-section-title">
                Trao đổi &amp; phiên bản trong phương án — {activeConversation.title}
              </h2>
              <p className="ws-section-sub">
                {messages.length} mục đã ghi nhận trong phương án này
              </p>
            </div>
            <button
              type="button"
              className="ws-btn-icon"
              onClick={onRefreshConversation}
              disabled={messagesLoading}
              aria-label="Tải lại lịch sử trao đổi"
              title="Tải lại"
            >
              <ArrowsClockwise size={16} weight="regular" aria-hidden="true" />
            </button>
          </div>

          {messagesError && (
            <div className="ws-surface-pad">
              <div className="ws-callout is-danger" role="alert">
                <WarningCircle size={17} weight="fill" aria-hidden="true" />
                <div className="ws-callout-body">
                  <span>{messagesError}</span>
                  <div className="ws-callout-actions">
                    <button
                      type="button"
                      className="ws-btn ws-btn-secondary ws-btn-sm"
                      onClick={onRefreshConversation}
                    >
                      Thử lại
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {messagesLoading && messages.length === 0 ? (
            <div
              className="ws-surface-pad"
              style={{
                display: "flex",
                alignItems: "center",
                gap: "10px",
                color: "var(--ws-muted)",
              }}
              role="status"
            >
              <span className="ws-spinner" aria-hidden="true" />
              <span>Đang tải lịch sử trao đổi...</span>
            </div>
          ) : messages.length === 0 ? (
            <div className="ws-surface-pad">
              <p className="ws-section-sub" style={{ margin: 0 }}>
                Hồ sơ này chưa có lịch sử trao đổi hoặc phiên bản phân tích nào.
              </p>
            </div>
          ) : (
            <ol className="wa-message-list">
              {messages.map((msg) => {
                const statusMeta = MESSAGE_STATUS_LABELS[msg.status] ?? {
                  label: msg.status,
                  tone: "neutral" as BadgeTone,
                };
                return (
                  <li key={msg.id} className="wa-message-item">
                    <div className="wa-message-head">
                      <span className="wa-message-author">
                        {msg.role === "user" ? (
                          <User size={15} weight="regular" aria-hidden="true" />
                        ) : (
                          <Robot size={15} weight="regular" aria-hidden="true" />
                        )}
                        <strong>
                          {msg.role === "user" ? "Bạn" : "ScamShield"}
                        </strong>
                        <StatusBadge tone="neutral">
                          {MESSAGE_TYPE_LABELS[msg.type] ?? msg.type}
                        </StatusBadge>
                        {msg.status !== "completed" && (
                          <StatusBadge tone={statusMeta.tone}>
                            {statusMeta.label}
                          </StatusBadge>
                        )}
                      </span>
                      <span className="ws-field-hint ws-num">
                        {formatVietnamDateTime(msg.created_at)}
                      </span>
                    </div>

                    {msg.content && (
                      <p className="wa-message-body">{msg.content}</p>
                    )}

                    {msg.analysis_ids.length > 0 && (
                      <div className="wa-chip-row">
                        {msg.analysis_ids.map((analysisId, idx) => {
                          const isCurrent = analysisId === activeAnalysisId;
                          return (
                            <button
                              key={analysisId}
                              type="button"
                              className={`ws-btn ws-btn-sm ${
                                isCurrent ? "ws-btn-primary" : "ws-btn-secondary"
                              }`}
                              onClick={() => onSelectAnalysisId(analysisId)}
                            >
                              <FileMagnifyingGlass size={14} weight="regular" aria-hidden="true" />
                              <span>
                                {isCurrent
                                  ? `Đang xem phiên bản #${idx + 1}`
                                  : `Mở phiên bản #${idx + 1}`}
                              </span>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </li>
                );
              })}
            </ol>
          )}

          {messagesNextPageToken && (
            <div className="ws-surface-pad" style={{ borderTop: "1px solid var(--ws-line)" }}>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                disabled={messagesLoadingMore}
                onClick={onLoadMoreMessages}
              >
                {messagesLoadingMore
                  ? "Đang tải thêm..."
                  : "Tải thêm lịch sử trao đổi"}
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

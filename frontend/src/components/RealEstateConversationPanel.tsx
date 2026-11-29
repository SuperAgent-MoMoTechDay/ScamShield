import {
  ArrowsClockwise,
  CaretDown,
  CaretUp,
  ChatCircleText,
  CheckCircle,
  ClockCounterClockwise,
  CloudCheck,
  FileMagnifyingGlass,
  Paperclip,
  Plus,
  Robot,
  SignIn,
  User,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type {
  RealEstateAnalysis,
  RealEstateConversation,
  RealEstateMessage,
} from "../api/realEstate";
import type { AuthMode } from "./AuthView";
import { formatVietnamDateTime } from "./RealEstateHistoryDrawer";

export type HistorySyncState =
  | { status: "idle" }
  | { status: "syncing"; message: string }
  | { status: "synced"; message: string; conversationId: string }
  | { status: "error"; message: string; canRetry: boolean };

interface RealEstateConversationPanelProps {
  session: AuthSession | null;
  conversationsCount: number;
  activeConversation: RealEstateConversation | null;
  messages: RealEstateMessage[];
  messagesLoading: boolean;
  messagesLoadingMore: boolean;
  messagesError: string | null;
  messagesNextPageToken: string | null;
  messagesExpanded: boolean;
  activeAnalysis: RealEstateAnalysis | null;
  activeAnalysisId: string | null;
  analysisLoading: boolean;
  analysisError: string | null;
  syncState: HistorySyncState;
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
  document_upload: "Tải hồ sơ",
  analysis_result: "Kết quả thẩm định",
};

const MESSAGE_STATUS_LABELS: Record<string, { label: string; tone: string }> = {
  pending: { label: "Đang chờ", tone: "neutral" },
  streaming: { label: "Đang phản hồi", tone: "info" },
  completed: { label: "Hoàn tất", tone: "safe" },
  failed: { label: "Thất bại", tone: "high" },
};

function formatAttachmentBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function RealEstateConversationPanel({
  session,
  conversationsCount,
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
  onOpenDrawer,
  onOpenAuth,
  onToggleMessages,
  onDetachConversation,
  onRefreshConversation,
  onLoadMoreMessages,
  onSelectAnalysisId,
  onRetrySync,
  onDismissSync,
}: RealEstateConversationPanelProps) {
  return (
    <div className="re-history-shell">
      {/* Compact Top Context & Sync Bar */}
      <div className="re-context-bar" aria-label="Ngữ cảnh hội thoại và lịch sử">
        <div className="re-context-left">
          <button
            type="button"
            className="re-history-trigger"
            onClick={onOpenDrawer}
          >
            <ClockCounterClockwise size={17} weight="bold" aria-hidden="true" />
            <span>Lịch sử hội thoại</span>
            {session && conversationsCount > 0 && (
              <span className="re-count-pill">{conversationsCount}</span>
            )}
          </button>

          {activeConversation ? (
            <div className="re-active-conv-meta">
              <span className="re-active-dot" aria-hidden="true" />
              <strong title={activeConversation.title}>
                {activeConversation.title}
              </strong>
              <span className="re-active-time">
                Cập nhật {formatVietnamDateTime(activeConversation.updated_at)}
              </span>
            </div>
          ) : session ? (
            <span className="re-context-hint">
              Phiên mới — kết quả thẩm định sẽ hiển thị trước, sau đó tự động
              đồng bộ phiên lên Firebase
            </span>
          ) : (
            <span className="re-context-hint">
              Đang dùng chế độ khách ·{" "}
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
            <>
              <button
                type="button"
                className="re-context-btn"
                aria-expanded={messagesExpanded}
                onClick={onToggleMessages}
              >
                <ChatCircleText size={15} weight="bold" aria-hidden="true" />
                <span>
                  Tin nhắn ({messages.length})
                </span>
                {messagesExpanded ? (
                  <CaretUp size={14} weight="bold" aria-hidden="true" />
                ) : (
                  <CaretDown size={14} weight="bold" aria-hidden="true" />
                )}
              </button>
              <button
                type="button"
                className="re-context-btn"
                onClick={onDetachConversation}
                title="Chuyển sang phiên thẩm định mới"
              >
                <Plus size={15} weight="bold" aria-hidden="true" />
                <span>Phiên mới</span>
              </button>
            </>
          )}
        </div>
      </div>

      {/* Saved Analysis Loading / Status Feedback (when loading from History) */}
      {activeConversation && (analysisLoading || analysisError || activeAnalysis) && (
        <div className="re-analysis-status-strip">
          {analysisLoading ? (
            <div className="re-analysis-state is-loading" role="status">
              <span className="re-spinner-dark" aria-hidden="true" />
              <span>
                Đang tải báo cáo phân tích đã lưu
                {activeAnalysisId ? ` (${activeAnalysisId.slice(0, 12)})` : ""}...
              </span>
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
                Bản phân tích này đang được xử lý trên hệ thống (tạo lúc{" "}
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
                {activeAnalysis.error
                  ? ` [${activeAnalysis.error.code}]: ${activeAnalysis.error.message}`
                  : "."}
              </span>
            </div>
          ) : activeAnalysis?.status === "completed" ? (
            <div className="re-analysis-state is-completed">
              <CheckCircle size={16} weight="fill" aria-hidden="true" />
              <span>
                Đang xem báo cáo đã lưu · Hoàn tất lúc{" "}
                {formatVietnamDateTime(
                  activeAnalysis.completed_at ?? activeAnalysis.created_at
                )}{" "}
                ·{" "}
                {activeAnalysis.include_web
                  ? "Có tra cứu web"
                  : "Không tra cứu web"}
              </span>
            </div>
          ) : null}
        </div>
      )}

      {/* Expandable Conversation Messages Timeline */}
      {activeConversation && messagesExpanded && (
        <section
          className="dash-panel re-messages-panel"
          aria-labelledby="re-messages-title"
        >
          <div className="dash-panel-head">
            <div className="dash-panel-title-wrap">
              <ChatCircleText
                size={18}
                weight="bold"
                className="dash-panel-icon"
                aria-hidden="true"
              />
              <h2 id="re-messages-title" className="dash-panel-title">
                Lịch sử tin nhắn &amp; bản phân tích trong hội thoại
              </h2>
            </div>

            <div className="re-messages-head-right">
              <span className="dash-panel-tag">{messages.length} tin nhắn</span>
              <button
                type="button"
                className="re-icon-btn"
                onClick={onRefreshConversation}
                disabled={messagesLoading}
                aria-label="Tải lại tin nhắn hội thoại"
                title="Tải lại tin nhắn"
              >
                <ArrowsClockwise
                  size={15}
                  weight="bold"
                  className={messagesLoading ? "re-spin-icon" : ""}
                />
              </button>
            </div>
          </div>

          <div className="re-panel-body re-messages-body">
            {messagesError && (
              <div className="re-drawer-error" role="alert">
                <WarningCircle size={17} weight="fill" aria-hidden="true" />
                <div>
                  <span>{messagesError}</span>
                  <button
                    type="button"
                    className="re-inline-retry"
                    onClick={onRefreshConversation}
                  >
                    Thử lại
                  </button>
                </div>
              </div>
            )}

            {messagesLoading && messages.length === 0 ? (
              <div className="re-drawer-loading" role="status">
                <span className="re-spinner-dark" aria-hidden="true" />
                <span>Đang tải lịch sử tin nhắn...</span>
              </div>
            ) : messages.length === 0 ? (
              <p className="re-muted-note">
                Hội thoại này chưa có tin nhắn hoặc bản phân tích nào được ghi
                trên Firebase. Bạn có thể tải hồ sơ bên dưới để thẩm định ngay.
              </p>
            ) : (
              <ol className="re-message-list">
                {messages.map((msg) => {
                  const statusMeta = MESSAGE_STATUS_LABELS[msg.status] ?? {
                    label: msg.status,
                    tone: "neutral",
                  };
                  const sortedAttachments = [...msg.attachments].sort(
                    (a, b) => a.order - b.order
                  );
                  return (
                    <li
                      key={msg.id}
                      className={`re-message-card is-${msg.role}`}
                    >
                      <div className="re-message-head">
                        <div className="re-message-author">
                          <span className="re-message-avatar" aria-hidden="true">
                            {msg.role === "user" ? (
                              <User size={14} weight="bold" />
                            ) : (
                              <Robot size={14} weight="bold" />
                            )}
                          </span>
                          <strong>
                            {msg.role === "user" ? "Bạn" : "ScamShield AI"}
                          </strong>
                          <span className="re-message-type">
                            {MESSAGE_TYPE_LABELS[msg.type] ?? msg.type}
                          </span>
                          {msg.status !== "completed" && (
                            <span
                              className={`re-status-pill is-${statusMeta.tone}`}
                            >
                              {statusMeta.label}
                            </span>
                          )}
                        </div>
                        <span className="re-message-time">
                          {formatVietnamDateTime(msg.created_at)}
                        </span>
                      </div>

                      {msg.content && (
                        <p className="re-message-content">{msg.content}</p>
                      )}

                      {sortedAttachments.length > 0 && (
                        <div className="re-message-attachments">
                          {sortedAttachments.map((att) => (
                            <span
                              key={att.attachment_id}
                              className="re-attachment-chip"
                            >
                              <Paperclip
                                size={13}
                                weight="bold"
                                aria-hidden="true"
                              />
                              <span>{att.filename}</span>
                              <small>
                                ({formatAttachmentBytes(att.size_bytes)})
                              </small>
                            </span>
                          ))}
                        </div>
                      )}

                      {msg.analysis_ids.length > 0 && (
                        <div className="re-message-analyses">
                          {msg.analysis_ids.map((analysisId, idx) => {
                            const isCurrent = analysisId === activeAnalysisId;
                            return (
                              <button
                                key={analysisId}
                                type="button"
                                className={`re-analysis-chip-btn ${
                                  isCurrent ? "is-active" : ""
                                }`}
                                onClick={() => onSelectAnalysisId(analysisId)}
                              >
                                <FileMagnifyingGlass
                                  size={14}
                                  weight="bold"
                                  aria-hidden="true"
                                />
                                <span>
                                  {isCurrent
                                    ? `Đang xem báo cáo #${idx + 1}`
                                    : `Mở báo cáo phân tích #${idx + 1}`}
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
              <button
                type="button"
                className="re-load-more-btn"
                disabled={messagesLoadingMore}
                onClick={onLoadMoreMessages}
              >
                {messagesLoadingMore
                  ? "Đang tải thêm tin nhắn..."
                  : "Tải thêm tin nhắn trong hội thoại"}
              </button>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

import { useState, type FormEvent } from "react";
import {
  Archive,
  ArrowsClockwise,
  FileText,
  Plus,
  SignIn,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { VentureConversation } from "../api/venture";
import { formatVietnamDateTime } from "../utils/formatters";
import type { AuthMode } from "./AuthView";
import { StatusBadge } from "./workspace/StatusBadge";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";

interface VentureHistoryDrawerProps {
  open: boolean;
  session: AuthSession | null;
  conversations: VentureConversation[];
  activeConversationId: string | null;
  loading: boolean;
  loadingMore: boolean;
  creating: boolean;
  error: string | null;
  nextPageToken: string | null;
  onClose: () => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onRefresh: () => void;
  onLoadMore: () => void;
  onCreateConversation: (title?: string) => Promise<void>;
  onSelectConversation: (conversation: VentureConversation) => void;
}

export function VentureHistoryDrawer({
  open,
  session,
  conversations,
  activeConversationId,
  loading,
  loadingMore,
  creating,
  error,
  nextPageToken,
  onClose,
  onOpenAuth,
  onRefresh,
  onLoadMore,
  onCreateConversation,
  onSelectConversation,
}: VentureHistoryDrawerProps) {
  const [newTitle, setNewTitle] = useState("");
  const [showCreateForm, setShowCreateForm] = useState(false);

  const handleCreateSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (creating) return;
    await onCreateConversation(newTitle.trim() || undefined);
    setNewTitle("");
    setShowCreateForm(false);
  };

  return (
    <WorkspaceDialog
      open={open}
      onClose={onClose}
      labelledBy="va-history-drawer-title"
      placement="drawer-right"
      panelClassName="wa-drawer"
    >
      <div className="wa-drawer-head">
        <div>
          <h2 id="va-history-drawer-title">Lịch sử phương án khởi nghiệp</h2>
          <p>Các phương án đã lưu riêng theo tài khoản của bạn</p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "4px" }}>
          {session && (
            <button
              type="button"
              className="ws-btn-icon"
              onClick={onRefresh}
              disabled={loading}
              aria-label="Làm mới danh sách hồ sơ tư vấn"
              title="Làm mới danh sách"
            >
              <ArrowsClockwise size={17} weight="regular" aria-hidden="true" />
            </button>
          )}
          <button
            type="button"
            className="ws-btn-icon"
            onClick={onClose}
            aria-label="Đóng ngăn lịch sử"
          >
            <X size={17} weight="bold" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="wa-drawer-body">
        {!session ? (
          <div className="ws-empty-state" style={{ padding: "16px 0" }}>
            <h3>Đăng nhập để lưu các phương án khởi nghiệp</h3>
            <p>
              Các phiên phân tích giả định, kịch bản mô phỏng và bản phản biện
              được lưu riêng theo tài khoản để bạn đối chiếu lại.
            </p>
            <button
              type="button"
              className="ws-btn ws-btn-primary ws-btn-sm"
              onClick={() => {
                onClose();
                onOpenAuth("login");
              }}
            >
              <SignIn size={16} weight="regular" aria-hidden="true" />
              <span>Đăng nhập</span>
            </button>
          </div>
        ) : (
          <>
            {showCreateForm ? (
              <form
                onSubmit={handleCreateSubmit}
                style={{ display: "flex", flexDirection: "column", gap: "10px" }}
              >
                <div className="ws-field">
                  <label htmlFor="va-new-conv-title" className="ws-label">
                    Tên phương án mới (tối đa 200 ký tự)
                  </label>
                  <input
                    id="va-new-conv-title"
                    type="text"
                    maxLength={200}
                    className="ws-input"
                    placeholder="VD: Kịch bản mở xe cà phê 10 triệu"
                    value={newTitle}
                    onChange={(event) => setNewTitle(event.target.value)}
                    disabled={creating}
                    autoFocus
                  />
                </div>
                <div style={{ display: "flex", gap: "8px" }}>
                  <button
                    type="submit"
                    className="ws-btn ws-btn-primary ws-btn-sm"
                    disabled={creating}
                  >
                    {creating ? "Đang tạo..." : "Tạo hồ sơ"}
                  </button>
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    disabled={creating}
                    onClick={() => {
                      setShowCreateForm(false);
                      setNewTitle("");
                    }}
                  >
                    Hủy
                  </button>
                </div>
              </form>
            ) : (
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm ws-btn-full"
                onClick={() => setShowCreateForm(true)}
              >
                <Plus size={15} weight="bold" aria-hidden="true" />
                <span>Tạo phiên tư vấn phương án mới</span>
              </button>
            )}

            {error && (
              <div className="ws-callout is-danger" role="alert">
                <WarningCircle size={18} weight="fill" aria-hidden="true" />
                <div className="ws-callout-body">
                  <span>{error}</span>
                  <div className="ws-callout-actions">
                    <button
                      type="button"
                      className="ws-btn ws-btn-secondary ws-btn-sm"
                      onClick={onRefresh}
                    >
                      Thử lại
                    </button>
                  </div>
                </div>
              </div>
            )}

            {loading && conversations.length === 0 ? (
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "10px",
                  padding: "16px 0",
                  fontSize: "14px",
                  color: "var(--ws-muted)",
                }}
                role="status"
              >
                <span className="ws-spinner" aria-hidden="true" />
                <span>Đang tải danh sách hồ sơ...</span>
              </div>
            ) : conversations.length === 0 ? (
              <div className="ws-empty-state" style={{ padding: "16px 0" }}>
                <h3>Bạn chưa có phương án đã lưu.</h3>
                <p>
                  Sau khi chạy phân tích phương án kinh doanh, phiên làm việc sẽ
                  tự động được lưu tại đây.
                </p>
              </div>
            ) : (
              <ul className="wa-drawer-conv-list">
                {conversations.map((conv) => {
                  const isActive = conv.id === activeConversationId;
                  const hasSavedAnalysis = Boolean(
                    conv.active_analysis_id || conv.latest_analysis_id
                  );
                  return (
                    <li key={conv.id} className="wa-drawer-conv-row">
                      <button
                        type="button"
                        className={`wa-drawer-conv-btn ${
                          isActive ? "is-active" : ""
                        }`}
                        aria-current={isActive ? "true" : undefined}
                        onClick={() => onSelectConversation(conv)}
                      >
                        <span className="wa-drawer-conv-title">
                          {conv.title}
                        </span>
                        {conv.last_message_preview && (
                          <p className="wa-drawer-conv-preview">
                            {conv.last_message_preview}
                          </p>
                        )}
                        <div className="wa-drawer-conv-meta">
                          <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                            <span
                              className={`ws-case-status ${
                                hasSavedAnalysis ? "" : "is-empty"
                              }`}
                              style={{ paddingTop: 0 }}
                            >
                              {hasSavedAnalysis && (
                                <FileText size={13} weight="regular" aria-hidden="true" />
                              )}
                              <span>
                                {hasSavedAnalysis ? "Có báo cáo" : "Chưa có báo cáo"}
                              </span>
                            </span>
                            {conv.archived && (
                              <StatusBadge
                                tone="neutral"
                                icon={<Archive size={12} weight="regular" aria-hidden="true" />}
                              >
                                Đã lưu trữ
                              </StatusBadge>
                            )}
                          </div>
                          <span className="ws-num">
                            {formatVietnamDateTime(conv.updated_at)}
                          </span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}

            {nextPageToken && (
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm ws-btn-full"
                disabled={loadingMore}
                onClick={onLoadMore}
              >
                {loadingMore ? "Đang tải thêm..." : "Tải thêm hồ sơ cũ hơn"}
              </button>
            )}
          </>
        )}
      </div>
    </WorkspaceDialog>
  );
}

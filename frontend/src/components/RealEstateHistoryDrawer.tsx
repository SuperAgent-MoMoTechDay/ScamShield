import { useEffect, useState, type FormEvent } from "react";
import {
  Archive,
  ArrowsClockwise,
  ChatCircleText,
  ClockCounterClockwise,
  FileText,
  Plus,
  SignIn,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { RealEstateConversation } from "../api/realEstate";
import type { AuthMode } from "./AuthView";

interface RealEstateHistoryDrawerProps {
  open: boolean;
  session: AuthSession | null;
  conversations: RealEstateConversation[];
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
  onSelectConversation: (conversation: RealEstateConversation) => void;
}

export function formatVietnamDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function RealEstateHistoryDrawer({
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
}: RealEstateHistoryDrawerProps) {
  const [newTitle, setNewTitle] = useState("");
  const [showCreateForm, setShowCreateForm] = useState(false);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const handleCreateSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (creating) return;
    await onCreateConversation(newTitle.trim() || undefined);
    setNewTitle("");
    setShowCreateForm(false);
  };

  return (
    <div
      className="re-drawer-overlay"
      role="presentation"
      onClick={onClose}
    >
      <aside
        className="re-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="re-history-drawer-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="re-drawer-head">
          <div className="re-drawer-title-wrap">
            <ClockCounterClockwise
              size={20}
              weight="bold"
              className="re-drawer-icon"
              aria-hidden="true"
            />
            <div>
              <h2 id="re-history-drawer-title" className="re-drawer-title">
                Lịch sử thẩm định BĐS
              </h2>
              <span className="re-drawer-sub">
                Đồng bộ theo tài khoản Firebase
              </span>
            </div>
          </div>

          <div className="re-drawer-head-actions">
            {session && (
              <button
                type="button"
                className="re-icon-btn"
                onClick={onRefresh}
                disabled={loading}
                aria-label="Làm mới danh sách hội thoại"
                title="Làm mới danh sách"
              >
                <ArrowsClockwise
                  size={16}
                  weight="bold"
                  className={loading ? "re-spin-icon" : ""}
                />
              </button>
            )}
            <button
              type="button"
              className="re-icon-btn"
              onClick={onClose}
              aria-label="Đóng ngăn lịch sử"
            >
              <X size={16} weight="bold" />
            </button>
          </div>
        </div>

        <div className="re-drawer-body">
          {!session ? (
            <div className="re-drawer-guest">
              <span className="re-drawer-guest-icon" aria-hidden="true">
                <ClockCounterClockwise size={26} weight="duotone" />
              </span>
              <h3>Đăng nhập để lưu và mở lại lịch sử thẩm định</h3>
              <p>
                Hội thoại và các báo cáo thẩm định bất động sản được bảo vệ theo
                tài khoản cá nhân của bạn trên Firebase.
              </p>
              <button
                type="button"
                className="btn btn-primary re-drawer-login-btn"
                onClick={() => {
                  onClose();
                  onOpenAuth("login");
                }}
              >
                <SignIn size={16} weight="bold" aria-hidden="true" />
                <span>Đăng nhập tài khoản</span>
              </button>
            </div>
          ) : (
            <>
              {/* Create new conversation */}
              <div className="re-drawer-create-wrap">
                {showCreateForm ? (
                  <form
                    className="re-drawer-create-form"
                    onSubmit={handleCreateSubmit}
                  >
                    <label
                      htmlFor="re-new-conv-title"
                      className="re-drawer-label"
                    >
                      Tên hội thoại mới (tối đa 200 ký tự)
                    </label>
                    <input
                      id="re-new-conv-title"
                      type="text"
                      maxLength={200}
                      className="re-drawer-input"
                      placeholder="VD: Đặt cọc căn hộ Q2 — Để trống dùng tên mặc định"
                      value={newTitle}
                      onChange={(event) => setNewTitle(event.target.value)}
                      disabled={creating}
                      autoFocus
                    />
                    <div className="re-drawer-create-actions">
                      <button
                        type="submit"
                        className="btn btn-primary btn-sm re-drawer-submit-btn"
                        disabled={creating}
                      >
                        {creating ? "Đang tạo..." : "Tạo hội thoại"}
                      </button>
                      <button
                        type="button"
                        className="re-drawer-cancel-btn"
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
                    className="re-drawer-new-btn"
                    onClick={() => setShowCreateForm(true)}
                  >
                    <Plus size={16} weight="bold" aria-hidden="true" />
                    <span>Tạo hội thoại bất động sản mới</span>
                  </button>
                )}
              </div>

              {error && (
                <div className="re-drawer-error" role="alert">
                  <WarningCircle size={17} weight="fill" aria-hidden="true" />
                  <div>
                    <span>{error}</span>
                    <button
                      type="button"
                      className="re-inline-retry"
                      onClick={onRefresh}
                    >
                      Thử lại
                    </button>
                  </div>
                </div>
              )}

              {loading && conversations.length === 0 ? (
                <div className="re-drawer-loading" role="status">
                  <span className="re-spinner-dark" aria-hidden="true" />
                  <span>Đang tải danh sách hội thoại...</span>
                </div>
              ) : conversations.length === 0 ? (
                <div className="re-drawer-empty">
                  <ChatCircleText size={28} weight="duotone" aria-hidden="true" />
                  <strong>Chưa có hội thoại nào được lưu</strong>
                  <p>
                    Khi bạn thẩm định hồ sơ BĐS, hệ thống sẽ tự động tạo phiên
                    lịch sử sau khi hiển thị kết quả — hoặc bạn có thể tạo mới
                    ngay phía trên.
                  </p>
                </div>
              ) : (
                <ul className="re-conv-list">
                  {conversations.map((conv) => {
                    const isActive = conv.id === activeConversationId;
                    const hasSavedAnalysis = Boolean(
                      conv.active_analysis_id || conv.latest_analysis_id
                    );
                    return (
                      <li key={conv.id}>
                        <button
                          type="button"
                          className={`re-conv-item ${isActive ? "is-active" : ""}`}
                          aria-current={isActive ? "true" : undefined}
                          onClick={() => onSelectConversation(conv)}
                        >
                          <div className="re-conv-top">
                            <strong className="re-conv-title">
                              {conv.title}
                            </strong>
                            <span className="re-conv-time">
                              {formatVietnamDateTime(conv.updated_at)}
                            </span>
                          </div>

                          {conv.last_message_preview && (
                            <p className="re-conv-preview">
                              {conv.last_message_preview}
                            </p>
                          )}

                          <div className="re-conv-badges">
                            {hasSavedAnalysis ? (
                              <span className="re-status-pill is-safe">
                                <FileText
                                  size={12}
                                  weight="bold"
                                  aria-hidden="true"
                                />
                                <span>Có báo cáo phân tích</span>
                              </span>
                            ) : (
                              <span className="re-status-pill is-neutral">
                                Chưa có báo cáo lưu
                              </span>
                            )}
                            {conv.archived && (
                              <span className="re-status-pill is-neutral">
                                <Archive
                                  size={12}
                                  weight="bold"
                                  aria-hidden="true"
                                />
                                <span>Đã lưu trữ</span>
                              </span>
                            )}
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
                  className="re-load-more-btn"
                  disabled={loadingMore}
                  onClick={onLoadMore}
                >
                  {loadingMore ? "Đang tải thêm..." : "Tải thêm hội thoại cũ hơn"}
                </button>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

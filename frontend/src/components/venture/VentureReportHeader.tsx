import { useEffect, useRef, useState } from "react";
import {
  ChatCircleDots,
  ChatCircleText,
  ClockCounterClockwise,
  CloudCheck,
  DotsThree,
  GitBranch,
  Lightbulb,
  PencilSimple,
  Printer,
  WarningCircle,
  X,
} from "@phosphor-icons/react";
import type {
  VentureAnalysis,
  VentureAnalyzePayload,
  VentureConversation,
  VentureReport,
} from "../../api/venture";
import { formatVnd } from "../../data/content";
import { formatVietnamDateTime } from "../../utils/formatters";
import { deriveReportDisplayTitle } from "../../utils/ventureReportHelpers";
import type { HistorySyncState } from "../RealEstateConversationPanel";

interface VentureReportHeaderProps {
  report: VentureReport;
  inputSnapshot: VentureAnalyzePayload | null;
  archetypeLabel: string;
  activeConversation: VentureConversation | null;
  activeAnalysis: VentureAnalysis | null;
  activeAnalysisId: string | null;
  analysisLoading: boolean;
  analysisError: string | null;
  syncState: HistorySyncState;
  hasSession: boolean;
  conversationsCount: number;
  messagesCount: number;
  messagesExpanded: boolean;
  intakeExpanded: boolean;
  isDirtyAfterReport: boolean;
  updating?: boolean;
  updatingElapsedSeconds?: number;
  updateError?: string | null;
  onCancelUpdate?: () => void;
  onDismissUpdateError?: () => void;
  onToggleIntake: () => void;
  onOpenChatbot: () => void;
  onOpenHistory: () => void;
  onToggleMessages: () => void;
  onPrint: () => void;
  onDetachConversation: () => void;
  onResetAll: () => void;
  onSelectAnalysisId: (analysisId: string) => void;
  onRetrySync: () => void;
  onDismissSync: () => void;
}

const CASHFLOW_SOURCE_SHORT: Record<string, string> = {
  saved_profile: "Có đối chiếu hồ sơ dòng tiền",
  request: "Có đối chiếu dòng tiền nhập kèm",
  none: "Chưa gắn hồ sơ dòng tiền",
};

export function VentureReportHeader({
  report,
  inputSnapshot,
  archetypeLabel,
  activeConversation,
  activeAnalysis,
  activeAnalysisId,
  analysisLoading,
  analysisError,
  syncState,
  hasSession,
  conversationsCount,
  messagesCount,
  messagesExpanded,
  intakeExpanded,
  isDirtyAfterReport,
  updating = false,
  updatingElapsedSeconds = 0,
  updateError = null,
  onCancelUpdate,
  onDismissUpdateError,
  onToggleIntake,
  onOpenChatbot,
  onOpenHistory,
  onToggleMessages,
  onPrint,
  onDetachConversation,
  onResetAll,
  onSelectAnalysisId,
  onRetrySync,
  onDismissSync,
}: VentureReportHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuWrapRef = useRef<HTMLDivElement | null>(null);
  const menuBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!menuOpen) return;

    const handlePointerDown = (event: MouseEvent) => {
      if (
        menuWrapRef.current &&
        !menuWrapRef.current.contains(event.target as Node)
      ) {
        setMenuOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuBtnRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [menuOpen]);

  const displayTitle = deriveReportDisplayTitle({
    conversationTitle: activeConversation?.title,
    report,
    inputSnapshot,
  });

  const subCategory = report.ml_classification?.sub_category_label?.trim();
  const timestampIso =
    activeAnalysis?.completed_at ||
    activeAnalysis?.created_at ||
    activeConversation?.updated_at ||
    null;

  const cashflowSourceText = activeAnalysis
    ? CASHFLOW_SOURCE_SHORT[activeAnalysis.cashflow_source] ?? null
    : null;

  const runMenuAction = (fn: () => void) => {
    setMenuOpen(false);
    fn();
  };

  const showHeaderDirtyBanner = isDirtyAfterReport && !intakeExpanded;

  return (
    <header className="va-report-header">
      <div className="va-report-header-main">
        <div className="va-report-header-copy">
          <p className="va-report-eyebrow">
            <span className="va-hide-sm">Tư vấn khởi nghiệp</span>
            <span className="va-hide-sm" aria-hidden="true">·</span>
            <span className={subCategory && subCategory !== archetypeLabel ? "va-hide-sm" : undefined}>
              {archetypeLabel}
            </span>
            {subCategory && subCategory !== archetypeLabel && (
              <>
                <span className="va-hide-sm" aria-hidden="true">·</span>
                <span>{subCategory}</span>
              </>
            )}
          </p>
          <h1 className="va-report-title">{displayTitle}</h1>
        </div>

        <div className="va-header-actions" role="toolbar" aria-label="Thao tác báo cáo">
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm va-action-btn"
            aria-expanded={intakeExpanded}
            disabled={updating}
            onClick={onToggleIntake}
          >
            <PencilSimple size={15} weight="regular" aria-hidden="true" />
            <span>{intakeExpanded ? "Ẩn khung sửa" : "Sửa thông tin"}</span>
          </button>

          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm va-action-btn va-ai-trigger-btn"
            onClick={onOpenChatbot}
          >
            <ChatCircleDots size={15} weight="regular" aria-hidden="true" />
            <span>Hỏi AI</span>
          </button>

          <div className="va-overflow-wrap" ref={menuWrapRef}>
            <button
              ref={menuBtnRef}
              type="button"
              className="ws-btn ws-btn-ghost ws-btn-sm va-action-btn va-overflow-trigger"
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              aria-label="Thao tác khác cho báo cáo"
              onClick={() => setMenuOpen((prev) => !prev)}
            >
              <DotsThree size={18} weight="bold" aria-hidden="true" />
              <span className="va-hide-sm">Thêm</span>
            </button>

            {menuOpen && (
              <div
                className="va-overflow-menu"
                role="menu"
                aria-label="Thao tác khác"
              >
                <button
                  type="button"
                  role="menuitem"
                  className="va-overflow-item"
                  onClick={() => runMenuAction(onOpenHistory)}
                >
                  <ClockCounterClockwise
                    size={16}
                    weight="regular"
                    aria-hidden="true"
                  />
                  <span>
                    Lịch sử phương án
                    {hasSession && conversationsCount > 0
                      ? ` (${conversationsCount})`
                      : ""}
                  </span>
                </button>

                {activeConversation && (
                  <button
                    type="button"
                    role="menuitem"
                    className="va-overflow-item"
                    onClick={() => runMenuAction(onToggleMessages)}
                  >
                    <ChatCircleText
                      size={16}
                      weight="regular"
                      aria-hidden="true"
                    />
                    <span>
                      {messagesExpanded
                        ? `Ẩn trao đổi trong phương án (${messagesCount})`
                        : `Trao đổi trong phương án (${messagesCount})`}
                    </span>
                  </button>
                )}

                <button
                  type="button"
                  role="menuitem"
                  className="va-overflow-item"
                  onClick={() => runMenuAction(onPrint)}
                >
                  <Printer size={16} weight="regular" aria-hidden="true" />
                  <span>In báo cáo</span>
                </button>

                <div className="va-overflow-sep" role="separator" />

                {activeConversation && (
                  <button
                    type="button"
                    role="menuitem"
                    className="va-overflow-item"
                    onClick={() => runMenuAction(onDetachConversation)}
                  >
                    <GitBranch size={16} weight="regular" aria-hidden="true" />
                    <span className="va-overflow-item-copy">
                      <strong>Tách sang phiên mới</strong>
                      <small>Giữ thông tin đã nhập, không nối vào hồ sơ này</small>
                    </span>
                  </button>
                )}

                <button
                  type="button"
                  role="menuitem"
                  className="va-overflow-item"
                  onClick={() => runMenuAction(onResetAll)}
                >
                  <Lightbulb size={16} weight="regular" aria-hidden="true" />
                  <span>Bắt đầu phương án khác</span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Compact single metadata strip */}
      <div className="va-report-meta" aria-label="Thông tin tóm tắt phiên phân tích">
        <span className="va-meta-item ws-num">
          {inputSnapshot
            ? `Vốn ${formatVnd(inputSnapshot.capital_vnd)}`
            : "Vốn dự định: Chưa có bản ghi đầu vào"}
        </span>

        {inputSnapshot && (
          <span className="va-meta-item ws-num">
            {inputSnapshot.weekly_hours} giờ/tuần
          </span>
        )}

        {timestampIso && (
          <span className="va-meta-item ws-num va-hide-sm">
            Cập nhật {formatVietnamDateTime(timestampIso)}
          </span>
        )}

        {cashflowSourceText && (
          <span className="va-meta-item va-hide-sm">{cashflowSourceText}</span>
        )}

        {syncState.status === "synced" && (
          <span className="va-meta-item va-meta-saved" role="status">
            <CloudCheck size={14} weight="regular" aria-hidden="true" />
            <span>Đã lưu</span>
          </span>
        )}

        {syncState.status === "syncing" && (
          <span className="va-meta-item va-meta-syncing" role="status">
            <span className="ws-spinner va-mini-spinner" aria-hidden="true" />
            <span>{syncState.message}</span>
          </span>
        )}

        {activeConversation && (
          <button
            type="button"
            className="va-meta-link va-hide-sm"
            aria-expanded={messagesExpanded}
            onClick={onToggleMessages}
          >
            <ChatCircleText size={14} weight="regular" aria-hidden="true" />
            <span>
              {messagesExpanded
                ? "Ẩn trao đổi trong phương án"
                : `Trao đổi trong phương án (${messagesCount})`}
            </span>
          </button>
        )}
      </div>

      {/* Priority status banners — rendered only for updating/stale/error/processing states */}
      {(updating ||
        Boolean(updateError) ||
        showHeaderDirtyBanner ||
        syncState.status === "error" ||
        analysisLoading ||
        Boolean(analysisError) ||
        activeAnalysis?.status === "processing" ||
        activeAnalysis?.status === "failed") && (
        <div className="va-header-alerts">
          {updating && (
            <div className="ws-callout is-accent va-updating-banner" role="status" aria-live="polite">
              <span className="ws-spinner" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>
                  Đang cập nhật phân tích theo thông tin mới
                  {updatingElapsedSeconds > 0 ? ` (${updatingElapsedSeconds}s)` : "..."}
                </strong>
                <span>
                  Báo cáo hiện tại vẫn được giữ nguyên để bạn tiếp tục đọc. Các thao tác tính lại đang tạm khóa để tránh gửi trùng.
                </span>
                {onCancelUpdate && (
                  <div className="ws-callout-actions">
                    <button
                      type="button"
                      className="ws-btn ws-btn-secondary ws-btn-sm"
                      onClick={onCancelUpdate}
                    >
                      Dừng cập nhật
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {!updating && updateError && (
            <div className="ws-callout is-danger" role="alert">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>Không thể cập nhật phân tích lúc này.</strong>
                <span>
                  {updateError} Dữ liệu báo cáo đang xem bên dưới vẫn được giữ nguyên.
                </span>
                {onDismissUpdateError && (
                  <div className="ws-callout-actions">
                    <button
                      type="button"
                      className="ws-btn ws-btn-ghost ws-btn-sm"
                      onClick={onDismissUpdateError}
                    >
                      <X size={14} weight="bold" aria-hidden="true" />
                      <span>Đóng</span>
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {showHeaderDirtyBanner && !updating && (
            <div className="ws-callout is-warning va-dirty-banner" role="status">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>Kết quả bên dưới chưa cập nhật theo thay đổi mới.</strong>
                <span>
                  Bạn đã chỉnh thông tin đầu vào nhưng chưa chạy lại phân tích.
                  Các con số hiện tại vẫn thuộc lần chạy trước.
                </span>
                {!intakeExpanded && (
                  <div className="ws-callout-actions">
                    <button
                      type="button"
                      className="ws-btn ws-btn-primary ws-btn-sm"
                      onClick={onToggleIntake}
                    >
                      Mở khung sửa &amp; chạy lại
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {syncState.status === "error" && (
            <div className="ws-callout is-warning" role="alert">
              <WarningCircle size={18} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <span>{syncState.message}</span>
                <div className="ws-callout-actions">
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
                    className="ws-btn ws-btn-ghost ws-btn-sm"
                    onClick={onDismissSync}
                  >
                    <X size={14} weight="bold" aria-hidden="true" />
                    <span>Đóng</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {analysisLoading && (
            <div className="ws-callout" role="status">
              <span className="ws-spinner" aria-hidden="true" />
              <span>Đang tải phiên bản báo cáo đã lưu...</span>
            </div>
          )}

          {analysisError && (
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
                    Tách sang phiên mới
                  </button>
                </div>
              </div>
            </div>
          )}

          {!analysisLoading &&
            !analysisError &&
            activeAnalysis?.status === "processing" && (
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
            )}

          {!analysisLoading &&
            !analysisError &&
            activeAnalysis?.status === "failed" && (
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
            )}
        </div>
      )}
    </header>
  );
}

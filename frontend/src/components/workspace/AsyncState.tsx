import { useEffect, useState, type ReactNode } from "react";
import { CheckCircle, WarningCircle } from "@phosphor-icons/react";
import mascotLogo from "../../assets/mascot.png";
import { WorkspaceDialog } from "./WorkspaceDialog";

export function WorkspaceSkeletonRows({ rows = 5 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Đang tải danh sách hồ sơ">
      {Array.from({ length: rows }).map((_, idx) => (
        <div key={idx} className="ws-skeleton-row" aria-hidden="true">
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            <div className="ws-skeleton-bar" style={{ width: "74%" }} />
            <div className="ws-skeleton-bar" style={{ width: "48%" }} />
          </div>
          <div className="ws-skeleton-bar" style={{ width: "86px" }} />
          <div
            className="ws-skeleton-bar"
            style={{ width: "94px", justifySelf: "end" }}
          />
        </div>
      ))}
    </div>
  );
}

interface WorkspaceEmptyStateProps {
  title: string;
  description: string;
  action?: ReactNode;
}

export function WorkspaceEmptyState({
  title,
  description,
  action,
}: WorkspaceEmptyStateProps) {
  return (
    <div className="ws-empty-state">
      <h3>{title}</h3>
      <p>{description}</p>
      {action && <div style={{ marginTop: "6px" }}>{action}</div>}
    </div>
  );
}

interface WorkspaceErrorCalloutProps {
  title?: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  secondaryAction?: ReactNode;
}

export function WorkspaceErrorCallout({
  title,
  message,
  onRetry,
  retryLabel = "Thử lại",
  secondaryAction,
}: WorkspaceErrorCalloutProps) {
  return (
    <div className="ws-callout is-danger" role="alert">
      <WarningCircle size={20} weight="fill" aria-hidden="true" />
      <div className="ws-callout-body">
        {title && <strong>{title}</strong>}
        <span>{message}</span>
        {(onRetry || secondaryAction) && (
          <div className="ws-callout-actions">
            {onRetry && (
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={onRetry}
              >
                {retryLabel}
              </button>
            )}
            {secondaryAction}
          </div>
        )}
      </div>
    </div>
  );
}

export interface WaitingStep {
  id: string;
  label: string;
  speech: string;
  /** Elapsed seconds after which this step becomes active (client-side cadence while waiting for response) */
  afterSeconds: number;
}

export interface ServerWaitingStep {
  id: string;
  label: string;
  state: "pending" | "running" | "completed" | "skipped" | "error";
  cache_hit?: boolean;
}

interface WorkspaceWaitingPanelProps {
  open?: boolean;
  title: string;
  description?: string;
  steps?: WaitingStep[];
  /** Truthful mode: shows live spinner + elapsed time without advancing fake timed steps. */
  honestMode?: boolean;
  serverSteps?: ServerWaitingStep[];
  onStopWaiting?: () => void;
}

const DEFAULT_STEPS: WaitingStep[] = [
  {
    id: "prepare",
    label: "Tiếp nhận dữ liệu đầu vào",
    speech: "ScamShield đang tiến hành tiếp nhận và kiểm tra dữ liệu bạn gửi lên...",
    afterSeconds: 0,
  },
  {
    id: "analyze",
    label: "Phân tích và đối chiếu quy tắc",
    speech: "ScamShield đang tiến hành chạy bước phân tích chi tiết và rà soát rủi ro...",
    afterSeconds: 4,
  },
  {
    id: "summarize",
    label: "Tổng hợp báo cáo kết quả",
    speech: "ScamShield đang tiến hành tổng hợp báo cáo và các mục cần bạn xác minh...",
    afterSeconds: 10,
  },
];

export function WorkspaceWaitingPanel({
  open = true,
  title,
  description,
  steps,
  honestMode = false,
  serverSteps,
  onStopWaiting,
}: WorkspaceWaitingPanelProps) {
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    if (!open) {
      setElapsedSeconds(0);
      return;
    }
    setElapsedSeconds(0);
    const interval = window.setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(interval);
  }, [open]);

  const liveProgress = Boolean(serverSteps?.length);
  const effectiveSteps =
    liveProgress
      ? serverSteps!.map(step => ({...step, speech: step.label, afterSeconds: 0}))
      : steps && steps.length > 0
      ? steps
      : description
        ? [
            {
              id: "default-step",
              label: title,
              speech: `ScamShield đang tiến hành: ${description}`,
              afterSeconds: 0,
            },
          ]
        : DEFAULT_STEPS;

  let activeStepIndex = 0;
  for (let i = 0; i < effectiveSteps.length; i += 1) {
    if (!liveProgress && elapsedSeconds >= effectiveSteps[i].afterSeconds) {
      activeStepIndex = i;
    }
  }
  if (liveProgress) {
    const running = serverSteps!.findIndex(step => step.state === "running");
    activeStepIndex = running >= 0 ? running : Math.max(0, serverSteps!.findIndex(step => step.state === "pending"));
  }
  const activeStep = effectiveSteps[activeStepIndex] ?? effectiveSteps[0];

  return (
    <WorkspaceDialog
      open={open}
      onClose={() => {
        /* Explicit stop button required while analysis is running */
      }}
      closeDisabled
      labelledBy="ws-waiting-dialog-title"
      panelClassName="ws-waiting-dialog"
    >
      <div className="ws-waiting-dialog-head">
        <h2 id="ws-waiting-dialog-title" className="ws-waiting-dialog-title">
          {title}
        </h2>
        <span className="ws-waiting-elapsed ws-num">
          {honestMode || liveProgress
            ? elapsedSeconds > 0
              ? `Đã chờ ${elapsedSeconds}s`
              : "Đang gửi yêu cầu..."
            : `Bước ${activeStepIndex + 1} / ${effectiveSteps.length}${
                elapsedSeconds > 0 ? ` · ${elapsedSeconds}s` : ""
              }`}
        </span>
      </div>

      {/* Mascot & Live Speech Bubble */}
      <div className="ws-mascot-stage" role="status" aria-live="polite">
        <div className="ws-mascot-avatar-wrap" aria-hidden="true">
          <img
            src={mascotLogo}
            alt=""
            className="ws-mascot-avatar"
          />
        </div>

        <div className="ws-mascot-bubble">
          <span className="ws-mascot-speaker">
            <span className="ws-mascot-dot" aria-hidden="true" />
            <span>ScamShield</span>
          </span>
          <p key={honestMode ? "honest-status" : activeStep.id} className="ws-mascot-speech">
            {liveProgress ? activeStep.label : honestMode
              ? description ||
                "Đang gửi mô tả tới máy chủ để kiểm tra rủi ro và chuẩn bị phản hồi phù hợp..."
              : activeStep.speech}
          </p>
        </div>
      </div>

      {/* Step-by-Step Progress List (hidden in honestMode when server does not stream step progress) */}
      {(liveProgress || !honestMode) && (
        <ol className="ws-waiting-steps" aria-label="Các bước xử lý">
          {effectiveSteps.map((step, idx) => {
            const liveState = serverSteps?.[idx]?.state;
            const state = liveProgress
              ? liveState === "completed" ? "done" : liveState === "running" ? "active" : liveState
              : idx < activeStepIndex
                ? "done"
                : idx === activeStepIndex
                  ? "active"
                  : "pending";
            return (
              <li key={step.id} className={`ws-waiting-step is-${state}`} data-state={liveState}>
                <span className="ws-waiting-step-icon" aria-hidden="true">
                  {state === "done" ? (
                    <CheckCircle size={17} weight="fill" />
                  ) : state === "active" ? (
                    <span className="ws-spinner ws-spinner-sm" />
                  ) : (
                    <span className="ws-waiting-step-num">{idx + 1}</span>
                  )}
                </span>
                <span className="ws-waiting-step-label">
                  {step.label}{serverSteps?.[idx]?.cache_hit ? " · dùng cache còn hạn" : ""}
                  {liveState === "skipped" ? " · bỏ qua" : liveState === "error" ? " · lỗi, dùng phần dữ liệu còn lại" : ""}
                </span>
              </li>
            );
          })}
        </ol>
      )}

      <div className="ws-waiting-bar-track" aria-hidden="true">
        <div className="ws-waiting-bar-indeterminate" />
      </div>

      <div className="ws-waiting-dialog-foot">
        <p className="ws-waiting-note">
          {liveProgress
            ? "Tiến độ do máy chủ gửi. Dừng chờ ngắt nhận phản hồi trên trình duyệt; tác vụ phía máy chủ có thể vẫn tiếp tục."
            : honestMode
            ? "Đang chờ phản hồi thực tế từ máy chủ (không tự đánh dấu hoàn tất theo đồng hồ). Bạn có thể dừng chờ bất cứ lúc nào."
            : "Các bước hiển thị theo trình tự xử lý của máy chủ. Dừng chờ chỉ ngừng theo dõi phản hồi trên trình duyệt."}
        </p>

        {onStopWaiting && (
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={onStopWaiting}
          >
            Dừng chờ kết quả
          </button>
        )}
      </div>
    </WorkspaceDialog>
  );
}

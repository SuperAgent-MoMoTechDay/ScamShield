import { useEffect } from "react";
import { ArrowLeft, Sparkle, UserCircle } from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { AuthMode } from "./AuthView";

interface WorkspaceViewProps {
  session: AuthSession | null;
  onBack: () => void;
  onOpenAuth: (mode?: AuthMode) => void;
}

export function WorkspaceView({
  session,
  onBack,
  onOpenAuth,
}: WorkspaceViewProps) {
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, []);

  return (
    <div className="workspace-page">
      <div className="auth-contours" aria-hidden="true">
        <span className="auth-contour auth-contour-1" />
        <span className="auth-contour auth-contour-2" />
        <span className="auth-contour auth-contour-3" />
      </div>

      <div className="container workspace-shell">
        <div className="auth-topbar">
          <button type="button" className="auth-back-btn" onClick={onBack}>
            <ArrowLeft size={18} weight="bold" aria-hidden="true" />
            <span>Quay lại trang chủ</span>
          </button>

          <div className="workspace-topbar-right">
            <button
              type="button"
              className="wordmark auth-wordmark-btn"
              onClick={onBack}
              aria-label="ScamSheild trang chủ"
            >
              <span className="wordmark-text">
                Scam<span className="wordmark-accent">Sheild</span>
              </span>
            </button>
          </div>
        </div>

        <main id="main-content" className="workspace-card">
          <div className="workspace-badge">
            <Sparkle size={16} weight="fill" aria-hidden="true" />
            <span>Không gian làm việc ScamSheild</span>
          </div>

          <h1 className="workspace-title">
            Bắt đầu rà soát hợp đồng &amp; dòng tiền.
          </h1>

          <p className="workspace-lead">
            Trang sử dụng tính năng chính đang được thiết lập. Bạn đã chuyển
            sang trang làm việc riêng tách biệt khỏi Landing Page.
          </p>

          <div className="workspace-actions">
            {session ? (
              <div className="workspace-session-pill">
                <UserCircle size={18} weight="fill" aria-hidden="true" />
                <span>Đang đăng nhập: {session.account.Name}</span>
              </div>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => onOpenAuth("login")}
              >
                <UserCircle size={18} weight="bold" aria-hidden="true" />
                <span>Đăng nhập tài khoản</span>
              </button>
            )}

            <button
              type="button"
              className="btn btn-secondary"
              onClick={onBack}
            >
              Quay về trang giới thiệu
            </button>
          </div>
        </main>
      </div>
    </div>
  );
}

import { useEffect, useRef, useState } from "react";
import { Header } from "./components/Header";
import { Hero } from "./components/Hero";
import { ScamDemo } from "./components/ScamDemo";
import { HowItWorks } from "./components/HowItWorks";
import { PersonalFinance } from "./components/PersonalFinance";
import { ControlAndLimits } from "./components/ControlAndLimits";
import { FaqSection } from "./components/FaqSection";
import { FinalCtaFooter } from "./components/FinalCtaFooter";
import { AuthView, type AuthMode } from "./components/AuthView";
import { WorkspaceView } from "./components/WorkspaceView";
import { PersonalCashflowModal } from "./components/PersonalCashflowModal";
import {
  AuthApiError,
  clearStoredSession,
  getCurrentUser,
  loadStoredSession,
  refreshAuthSession,
  saveStoredSession,
  type AuthSession,
} from "./api/auth";

type AppView =
  | { kind: "landing" }
  | { kind: "auth"; mode: AuthMode }
  | { kind: "workspace" };

function getViewFromHash(hash: string): AppView {
  if (hash === "#dang-nhap") return { kind: "auth", mode: "login" };
  if (hash === "#dang-ky") return { kind: "auth", mode: "register" };
  if (hash === "#su-dung") return { kind: "workspace" };
  return { kind: "landing" };
}

export function App() {
  const demoHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const [view, setView] = useState<AppView>(() =>
    getViewFromHash(window.location.hash)
  );
  const [session, setSession] = useState<AuthSession | null>(() =>
    loadStoredSession()
  );
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [cashflowModalOpen, setCashflowModalOpen] = useState(false);

  useEffect(() => {
    const syncFromHash = () => {
      setView(getViewFromHash(window.location.hash));
    };
    window.addEventListener("hashchange", syncFromHash);
    window.addEventListener("popstate", syncFromHash);
    return () => {
      window.removeEventListener("hashchange", syncFromHash);
      window.removeEventListener("popstate", syncFromHash);
    };
  }, []);

  useEffect(() => {
    const stored = loadStoredSession();
    if (!stored) return;

    let cancelled = false;
    (async () => {
      try {
        const profile = await getCurrentUser(stored.idToken);
        if (cancelled) return;
        const nextSession: AuthSession = {
          ...stored,
          uid: profile.uid,
          account: profile.account,
        };
        setSession(nextSession);
        saveStoredSession(nextSession);
      } catch (err) {
        if (cancelled) return;
        if (err instanceof AuthApiError && err.status === 401) {
          try {
            const refreshed = await refreshAuthSession(stored.refreshToken);
            if (cancelled) return;
            setSession(refreshed);
            saveStoredSession(refreshed);
          } catch {
            if (cancelled) return;
            clearStoredSession();
            setSession(null);
          }
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!authNotice) return;
    const timer = window.setTimeout(() => setAuthNotice(null), 4200);
    return () => window.clearTimeout(timer);
  }, [authNotice]);

  const openAuth = (mode: AuthMode = "login") => {
    const nextHash = mode === "register" ? "#dang-ky" : "#dang-nhap";
    if (window.location.hash !== nextHash) {
      window.history.pushState(null, "", nextHash);
    }
    setView({ kind: "auth", mode });
  };

  const openWorkspace = () => {
    const nextHash = "#su-dung";
    if (window.location.hash !== nextHash) {
      window.history.pushState(null, "", nextHash);
    }
    setView({ kind: "workspace" });
  };

  const goToLanding = () => {
    if (
      window.location.hash === "#dang-nhap" ||
      window.location.hash === "#dang-ky" ||
      window.location.hash === "#su-dung"
    ) {
      window.history.pushState(null, "", window.location.pathname + window.location.search);
    }
    setView({ kind: "landing" });
  };

  const handleAuthenticated = (nextSession: AuthSession, mode: AuthMode) => {
    setSession(nextSession);
    saveStoredSession(nextSession);
    setAuthNotice(
      mode === "register"
        ? `Đăng ký thành công. Chào mừng ${nextSession.account.Name}!`
        : `Đăng nhập thành công. Xin chào ${nextSession.account.Name}!`
    );
    goToLanding();
  };

  const handleLogout = () => {
    clearStoredSession();
    setSession(null);
    setCashflowModalOpen(false);
    setAuthNotice("Bạn đã đăng xuất khỏi tài khoản ScamSheild.");
  };

  const handleSessionUpdate = (nextSession: AuthSession, notice?: string) => {
    setSession(nextSession);
    saveStoredSession(nextSession);
    if (notice) {
      setAuthNotice(notice);
    }
  };

  const handleSessionExpired = () => {
    clearStoredSession();
    setSession(null);
    setCashflowModalOpen(false);
    setAuthNotice("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
    openAuth("login");
  };

  const handleJumpToDemo = () => {
    const demoSection = document.getElementById("trai-nghiem");
    const prefersReduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    if (demoSection) {
      demoSection.scrollIntoView({
        behavior: prefersReduced ? "auto" : "smooth",
        block: "start",
      });
    }

    window.setTimeout(
      () => {
        demoHeadingRef.current?.focus({ preventScroll: true });
      },
      prefersReduced ? 0 : 420
    );
  };

  if (view.kind === "auth") {
    return (
      <div className="page-shell">
        <a href="#main-content" className="skip-link">
          Chuyển tới biểu mẫu xác thực
        </a>
        <AuthView
          mode={view.mode}
          onModeChange={openAuth}
          onBack={goToLanding}
          onAuthenticated={handleAuthenticated}
        />
      </div>
    );
  }

  if (view.kind === "workspace") {
    return (
      <div className="page-shell">
        <a href="#main-content" className="skip-link">
          Chuyển tới không gian làm việc
        </a>
        <WorkspaceView
          session={session}
          onBack={goToLanding}
          onOpenAuth={openAuth}
        />
      </div>
    );
  }

  return (
    <div className="page-shell">
      <a href="#main-content" className="skip-link">
        Chuyển tới nội dung chính
      </a>

      <Header
        session={session}
        onOpenAuth={openAuth}
        onOpenWorkspace={openWorkspace}
        onOpenCashflowModal={() => setCashflowModalOpen(true)}
        onLogout={handleLogout}
      />

      {cashflowModalOpen && session && (
        <PersonalCashflowModal
          session={session}
          onClose={() => setCashflowModalOpen(false)}
          onSessionUpdate={handleSessionUpdate}
          onSessionExpired={handleSessionExpired}
          onLogout={handleLogout}
        />
      )}

      {authNotice && (
        <div className="auth-toast" role="status" aria-live="polite">
          <span>{authNotice}</span>
          <button
            type="button"
            className="auth-toast-close"
            aria-label="Đóng thông báo"
            onClick={() => setAuthNotice(null)}
          >
            ×
          </button>
        </div>
      )}

      <main id="main-content">
        <Hero onJumpToDemo={handleJumpToDemo} />
        <ScamDemo demoHeadingRef={demoHeadingRef} />
        <HowItWorks />
        <PersonalFinance
          session={session}
          onOpenCashflow={() => setCashflowModalOpen(true)}
        />
        <ControlAndLimits />
        <FaqSection />
      </main>

      <FinalCtaFooter onJumpToDemo={handleJumpToDemo} />
    </div>
  );
}

export default App;

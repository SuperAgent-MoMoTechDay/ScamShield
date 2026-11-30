import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { Header } from "./components/Header";
import { Hero } from "./components/Hero";
import { EcosystemModules } from "./components/EcosystemModules";
import { UniqueSellingPoints } from "./components/UniqueSellingPoints";
import { ScamDemo } from "./components/ScamDemo";
import { RealEstateReview } from "./components/RealEstateReview";
import { HowItWorks } from "./components/HowItWorks";
import { PersonalFinance } from "./components/PersonalFinance";
import { ControlAndLimits } from "./components/ControlAndLimits";
import { FaqSection } from "./components/FaqSection";
import { FinalCtaFooter } from "./components/FinalCtaFooter";
import { AuthView, type AuthMode } from "./components/AuthView";
import { PersonalCashflowModal } from "./components/PersonalCashflowModal";
import { DashboardPage } from "./components/DashboardPage";
import { FraudDetectionPage } from "./components/FraudDetectionPage";
import { RealEstatePage } from "./components/RealEstatePage";
import { VentureAdvisorPage } from "./components/VentureAdvisorPage";
import {
  AuthApiError,
  clearStoredSession,
  getCurrentUser,
  loadStoredSession,
  refreshAuthSession,
  saveStoredSession,
  type AuthSession,
} from "./api/auth";

const StockPage = lazy(() => import("./components/StockPage").then(({ StockPage }) => ({ default: StockPage })));
const GoldPage = lazy(() => import("./components/GoldPage").then(({ GoldPage }) => ({ default: GoldPage })));

function getAuthModeFromHash(hash: string): AuthMode | null {
  if (hash === "#dang-nhap") return "login";
  if (hash === "#dang-ky") return "register";
  return null;
}

function isDashboardRoute(pathname: string): boolean {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return normalized === "/dashboard";
}

function isRealEstateRoute(pathname: string): boolean {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return normalized === "/real-estate";
}

function isFraudDetectionRoute(pathname: string): boolean {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return normalized === "/fraud-detection";
}

function isVentureAdvisorRoute(pathname: string): boolean {
  const normalized = pathname.replace(/\/+$/, "") || "/";
  return normalized === "/venture-advisor";
}

export function App() {
  const demoHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const [pathname, setPathname] = useState<string>(
    () => window.location.pathname
  );
  const [authMode, setAuthMode] = useState<AuthMode | null>(() =>
    getAuthModeFromHash(window.location.hash)
  );
  const [session, setSession] = useState<AuthSession | null>(() =>
    loadStoredSession()
  );
  const [cashflowModalOpen, setCashflowModalOpen] = useState(false);
  const [authNotice, setAuthNotice] = useState<string | null>(null);

  useEffect(() => {
    const syncLocation = () => {
      setPathname(window.location.pathname);
      setAuthMode(getAuthModeFromHash(window.location.hash));
    };
    window.addEventListener("hashchange", syncLocation);
    window.addEventListener("popstate", syncLocation);
    return () => {
      window.removeEventListener("hashchange", syncLocation);
      window.removeEventListener("popstate", syncLocation);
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
            setCashflowModalOpen(false);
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

  const navigateTo = (nextPath: string) => {
    if (window.location.pathname !== nextPath || window.location.hash) {
      window.history.pushState(null, "", nextPath);
    }
    setPathname(nextPath);
    setAuthMode(null);
    setCashflowModalOpen(false);
    window.scrollTo({ top: 0, behavior: "auto" });
  };

  const openAuth = (mode: AuthMode = "login") => {
    const nextHash = mode === "register" ? "#dang-ky" : "#dang-nhap";
    if (window.location.hash !== nextHash) {
      window.history.pushState(
        null,
        "",
        window.location.pathname + window.location.search + nextHash
      );
    }
    setCashflowModalOpen(false);
    setAuthMode(mode);
  };

  const closeAuth = () => {
    if (window.location.hash === "#dang-nhap" || window.location.hash === "#dang-ky") {
      window.history.pushState(null, "", window.location.pathname + window.location.search);
    }
    setAuthMode(null);
  };

  const handleAuthenticated = (nextSession: AuthSession, mode: AuthMode) => {
    setSession(nextSession);
    saveStoredSession(nextSession);
    setAuthNotice(
      mode === "register"
        ? `Đăng ký thành công. Chào mừng ${nextSession.account.Name}!`
        : `Đăng nhập thành công. Xin chào ${nextSession.account.Name}!`
    );
    closeAuth();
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

  const handleLogout = () => {
    clearStoredSession();
    setSession(null);
    setCashflowModalOpen(false);
    setAuthNotice("Bạn đã đăng xuất khỏi tài khoản ScamShield.");
  };

  const handleOpenCashflow = () => {
    if (!session) {
      openAuth("login");
      return;
    }
    setCashflowModalOpen(true);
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

  if (authMode) {
    return (
      <div className="page-shell">
        <a href="#main-content" className="skip-link">
          Chuyển tới biểu mẫu xác thực
        </a>
        <AuthView
          mode={authMode}
          onModeChange={openAuth}
          onBack={closeAuth}
          onAuthenticated={handleAuthenticated}
        />
      </div>
    );
  }

  const marketRoute = pathname.replace(/\/+$/, "");
  const MarketPage = marketRoute === "/stock" ? StockPage : marketRoute === "/gold" ? GoldPage : null;

  if (
    isDashboardRoute(pathname) ||
    isRealEstateRoute(pathname) ||
    isFraudDetectionRoute(pathname) ||
    isVentureAdvisorRoute(pathname) ||
    MarketPage
  ) {
    const isRealEstate = isRealEstateRoute(pathname);
    const isFraudDetection = isFraudDetectionRoute(pathname);
    const isVentureAdvisor = isVentureAdvisorRoute(pathname);
    return (
      <div className="page-shell">
        <a href="#main-content" className="skip-link">
          {MarketPage
            ? "Chuyển tới nội dung thị trường"
            : isRealEstate
            ? "Chuyển tới nội dung thẩm định BĐS"
            : isFraudDetection
              ? "Chuyển tới nội dung phát hiện gian lận"
              : isVentureAdvisor
                ? "Chuyển tới nội dung tư vấn khởi nghiệp"
                : "Chuyển tới nội dung Dashboard"}
        </a>

        {MarketPage ? (
          <Suspense fallback={<main id="main-content" className="container"><p role="status">Đang mở trang thị trường…</p></main>}>
            <MarketPage
              session={session}
              onNavigate={navigateTo}
              onOpenAuth={openAuth}
              onOpenCashflow={handleOpenCashflow}
              onLogout={handleLogout}
            />
          </Suspense>
        ) : isRealEstate ? (
          <RealEstatePage
            session={session}
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onSessionUpdate={handleSessionUpdate}
            onLogout={handleLogout}
          />
        ) : isFraudDetection ? (
          <FraudDetectionPage
            session={session}
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onSessionUpdate={handleSessionUpdate}
            onLogout={handleLogout}
          />
        ) : isVentureAdvisor ? (
          <VentureAdvisorPage
            session={session}
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onSessionUpdate={handleSessionUpdate}
            onLogout={handleLogout}
          />
        ) : (
          <DashboardPage
            session={session}
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onLogout={handleLogout}
          />
        )}

        {session && cashflowModalOpen && (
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
        onOpenCashflow={handleOpenCashflow}
        onNavigateDashboard={() => navigateTo("/dashboard")}
        onLogout={handleLogout}
      />

      {session && cashflowModalOpen && (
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
        <EcosystemModules />
        <UniqueSellingPoints />
        <ScamDemo demoHeadingRef={demoHeadingRef} />
        <RealEstateReview
          onNavigateRealEstate={() => navigateTo("/real-estate")}
        />
        <HowItWorks />
        <PersonalFinance
          session={session}
          onOpenCashflow={handleOpenCashflow}
        />
        <ControlAndLimits />
        <FaqSection />
      </main>

      <FinalCtaFooter onJumpToDemo={handleJumpToDemo} />
    </div>
  );
}

export default App;

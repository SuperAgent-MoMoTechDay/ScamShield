import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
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
import { FinalCtaFooter, SiteFooter } from "./components/FinalCtaFooter";
import { IntroductionPage } from "./components/IntroductionPage";
import { AboutPage } from "./components/AboutPage";
import { AuthView, type AuthMode } from "./components/AuthView";
import { ChatbotPage, type ChatbotRouteParams } from "./components/ChatbotPage";
import { ChatbotWidget } from "./components/chatbot/ChatbotWidget";
import {
  CashflowCornerNudge,
  CashflowOnboardingModal,
} from "./components/CashflowPrompt";
import { PersonalCashflowModal } from "./components/PersonalCashflowModal";
import { DashboardPage } from "./components/DashboardPage";
import { FraudDetectionPage } from "./components/FraudDetectionPage";
import { RealEstatePage } from "./components/RealEstatePage";
import { VentureAdvisorV2Page } from "./components/VentureAdvisorV2Page";
import { PublicOrderPage } from "./components/venture-v2/PublicOrderPage";
import { VentureAdvisorPage } from "./components/VentureAdvisorPage";
import { WorkspaceShell } from "./components/WorkspaceShell";
import type { ActivePageReport, ImportableFirebaseModule } from "./api/chatbot";
import {
  AuthApiError,
  clearStoredSession,
  getCurrentUser,
  loadStoredSession,
  refreshAuthSession,
  saveStoredSession,
  type AuthSession,
} from "./api/auth";
import {
  buildCaseUrl,
  normalizePathname,
  parseCaseQuery,
  splitUrlParts,
  type WorkspaceModuleKey,
} from "./utils/workspaceRouting";

const StockPage = lazy(() => import("./components/StockPage").then(({ StockPage }) => ({ default: StockPage })));
const GoldPage = lazy(() => import("./components/GoldPage").then(({ GoldPage }) => ({ default: GoldPage })));

function getAuthModeFromHash(hash: string): AuthMode | null {
  if (hash === "#dang-nhap") return "login";
  if (hash === "#dang-ky") return "register";
  return null;
}

function isDashboardRoute(pathname: string): boolean {
  return normalizePathname(pathname) === "/dashboard";
}

function isRealEstateRoute(pathname: string): boolean {
  return normalizePathname(pathname) === "/real-estate";
}

function isFraudDetectionRoute(pathname: string): boolean {
  return normalizePathname(pathname) === "/fraud-detection";
}

function isVentureAdvisorRoute(pathname: string): boolean {
  const normalized = normalizePathname(pathname);
  return normalized === "/venture-advisor" || normalized === "/venture-advisor-v2";
}

function isChatbotRoute(pathname: string): boolean {
  return normalizePathname(pathname) === "/chatbot";
}

function isIntroductionRoute(pathname: string): boolean {
  return normalizePathname(pathname) === "/introduction";
}

function isAboutRoute(pathname: string): boolean {
  return normalizePathname(pathname) === "/about";
}

function parseChatbotQuery(search: string): ChatbotRouteParams {
  const params = new URLSearchParams(search);
  const safeId = (val: string | null): string | null => {
    const cleaned = val?.trim() ?? "";
    if (!cleaned || cleaned.length > 160) return null;
    return /^[A-Za-z0-9._:-]+$/.test(cleaned) ? cleaned : null;
  };
  const rawModule = params.get("importModule")?.trim() ?? "";
  const importModule: ImportableFirebaseModule | null =
    rawModule === "real-estate" || rawModule === "fraud" || rawModule === "venture"
      ? rawModule
      : null;

  return {
    conversationId: safeId(params.get("conversation")),
    importModule,
    importConversationId: safeId(params.get("importConversation")),
    importAnalysisId: safeId(params.get("importAnalysis")),
    importTitle: params.get("importTitle")?.trim().slice(0, 160) || null,
  };
}

const CASHFLOW_ONBOARDING_KEY = "scamshield_cashflow_onboarding_uid";
const CASHFLOW_NUDGE_DISMISSED_KEY = "scamshield_cashflow_nudge_dismissed";

function loadPendingOnboardingUid(): string | null {
  try {
    return window.sessionStorage.getItem(CASHFLOW_ONBOARDING_KEY);
  } catch {
    return null;
  }
}

function savePendingOnboardingUid(uid: string | null): void {
  try {
    if (uid) {
      window.sessionStorage.setItem(CASHFLOW_ONBOARDING_KEY, uid);
    } else {
      window.sessionStorage.removeItem(CASHFLOW_ONBOARDING_KEY);
    }
  } catch {
    // Ignore storage errors in private browsing mode
  }
}

function loadDismissedNudgePaths(uid: string | null): string[] {
  if (!uid) return [];
  try {
    const raw = window.sessionStorage.getItem(CASHFLOW_NUDGE_DISMISSED_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as { uid?: string; paths?: unknown };
    if (parsed.uid !== uid || !Array.isArray(parsed.paths)) return [];
    return parsed.paths.filter((item): item is string => typeof item === "string");
  } catch {
    return [];
  }
}

function saveDismissedNudgePaths(uid: string | null, paths: string[]): void {
  try {
    if (!uid || paths.length === 0) {
      window.sessionStorage.removeItem(CASHFLOW_NUDGE_DISMISSED_KEY);
    } else {
      window.sessionStorage.setItem(
        CASHFLOW_NUDGE_DISMISSED_KEY,
        JSON.stringify({ uid, paths })
      );
    }
  } catch {
    // Ignore storage errors in private browsing mode
  }
}

export function App() {
  const demoHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const [pathname, setPathname] = useState<string>(() =>
    normalizePathname(window.location.pathname)
  );
  const [search, setSearch] = useState<string>(() => window.location.search);
  const [authMode, setAuthMode] = useState<AuthMode | null>(() =>
    getAuthModeFromHash(window.location.hash)
  );
  const [session, setSession] = useState<AuthSession | null>(() =>
    loadStoredSession()
  );
  const [cashflowModalOpen, setCashflowModalOpen] = useState(false);
  const [pendingCashflowAfterAuth, setPendingCashflowAfterAuth] = useState(false);
  const [pendingOnboardingUid, setPendingOnboardingUid] = useState<string | null>(
    () => loadPendingOnboardingUid()
  );
  const [dismissedNudgePaths, setDismissedNudgePaths] = useState<string[]>(() =>
    loadDismissedNudgePaths(loadStoredSession()?.uid ?? null)
  );
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [chatbotPopupOpen, setChatbotPopupOpen] = useState(false);
  const [activePageReport, setActivePageReport] = useState<ActivePageReport | null>(
    null
  );
  const [chatbotAttachTick, setChatbotAttachTick] = useState(0);

  const handleOpenChatbotPopup = useCallback((report?: ActivePageReport | null) => {
    if (report !== undefined) {
      setActivePageReport(report);
    }
    setChatbotAttachTick((tick) => tick + 1);
    setChatbotPopupOpen(true);
  }, []);

  useEffect(() => {
    const syncLocation = () => {
      setPathname(normalizePathname(window.location.pathname));
      setSearch(window.location.search);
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
        if (profile.account.PersonalCashflow) {
          setPendingOnboardingUid(null);
          savePendingOnboardingUid(null);
        }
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

  const navigateTo = useCallback((nextTarget: string) => {
    const parts = splitUrlParts(nextTarget);
    const nextUrl = `${parts.pathname}${parts.search}${parts.hash}`;
    const currentUrl = `${normalizePathname(window.location.pathname)}${window.location.search}${window.location.hash}`;

    if (currentUrl !== nextUrl) {
      window.history.pushState(null, "", nextUrl);
    }

    const pathChanged = normalizePathname(window.location.pathname) !== pathname;
    setPathname(parts.pathname);
    setSearch(parts.search);
    setAuthMode(getAuthModeFromHash(parts.hash));
    setCashflowModalOpen(false);
    if (pathChanged) {
      window.scrollTo({ top: 0, behavior: "auto" });
    }
  }, [pathname]);

  const syncCaseQueryUrl = useCallback(
    (
      module: WorkspaceModuleKey,
      conversationId: string | null,
      analysisId: string | null,
      options?: { replace?: boolean }
    ) => {
      const nextUrl = buildCaseUrl(module, { conversationId, analysisId });
      const parts = splitUrlParts(nextUrl);
      const currentUrl = `${normalizePathname(window.location.pathname)}${window.location.search}`;
      if (currentUrl !== nextUrl) {
        if (options?.replace) {
          window.history.replaceState(null, "", nextUrl);
        } else {
          window.history.pushState(null, "", nextUrl);
        }
      }
      setPathname(parts.pathname);
      setSearch(parts.search);
    },
    []
  );

  const syncChatbotConversationUrl = useCallback(
    (conversationId: string | null, replace = false) => {
      const nextUrl = conversationId
        ? `/chatbot?conversation=${encodeURIComponent(conversationId)}`
        : "/chatbot";
      const parts = splitUrlParts(nextUrl);
      const currentUrl = `${normalizePathname(window.location.pathname)}${window.location.search}`;
      if (currentUrl !== nextUrl) {
        if (replace) {
          window.history.replaceState(null, "", nextUrl);
        } else {
          window.history.pushState(null, "", nextUrl);
        }
      }
      setPathname(parts.pathname);
      setSearch(parts.search);
    },
    []
  );

  const openAuth = useCallback((mode: AuthMode = "login") => {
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
  }, []);

  const closeAuth = useCallback(() => {
    if (
      window.location.hash === "#dang-nhap" ||
      window.location.hash === "#dang-ky"
    ) {
      window.history.pushState(
        null,
        "",
        window.location.pathname + window.location.search
      );
    }
    setAuthMode(null);
  }, []);

  const handleAuthenticated = (nextSession: AuthSession, mode: AuthMode) => {
    setSession(nextSession);
    saveStoredSession(nextSession);
    setDismissedNudgePaths(loadDismissedNudgePaths(nextSession.uid));
    setAuthNotice(
      mode === "register"
        ? `Đăng ký thành công. Chào mừng ${nextSession.account.Name}!`
        : `Đăng nhập thành công. Xin chào ${nextSession.account.Name}!`
    );
    navigateTo("/dashboard");
    if (pendingCashflowAfterAuth) {
      setPendingCashflowAfterAuth(false);
      setPendingOnboardingUid(null);
      savePendingOnboardingUid(null);
      setCashflowModalOpen(true);
    } else if (mode === "register" && !nextSession.account.PersonalCashflow) {
      setPendingOnboardingUid(nextSession.uid);
      savePendingOnboardingUid(nextSession.uid);
    } else {
      setPendingOnboardingUid(null);
      savePendingOnboardingUid(null);
    }
  };

  const handleSessionUpdate = useCallback(
    (nextSession: AuthSession, notice?: string) => {
      setSession(nextSession);
      saveStoredSession(nextSession);
      if (nextSession.account.PersonalCashflow) {
        setPendingOnboardingUid(null);
        savePendingOnboardingUid(null);
      }
      if (notice) {
        setAuthNotice(notice);
      }
    },
    []
  );

  const handleSessionExpired = useCallback(() => {
    clearStoredSession();
    setSession(null);
    setCashflowModalOpen(false);
    setPendingOnboardingUid(null);
    savePendingOnboardingUid(null);
    setDismissedNudgePaths([]);
    saveDismissedNudgePaths(null, []);
    setAuthNotice("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
    openAuth("login");
  }, [openAuth]);

  const handleLogout = useCallback(() => {
    clearStoredSession();
    setSession(null);
    setCashflowModalOpen(false);
    setPendingCashflowAfterAuth(false);
    setPendingOnboardingUid(null);
    savePendingOnboardingUid(null);
    setDismissedNudgePaths([]);
    saveDismissedNudgePaths(null, []);
    setAuthNotice("Bạn đã đăng xuất khỏi tài khoản ScamShield.");
    setChatbotPopupOpen(false);
    navigateTo("/");
  }, [navigateTo]);

  const handleDismissOnboarding = useCallback(() => {
    setPendingOnboardingUid(null);
    savePendingOnboardingUid(null);
  }, []);

  const handleSetupCashflowFromOnboarding = useCallback(() => {
    setPendingOnboardingUid(null);
    savePendingOnboardingUid(null);
    setCashflowModalOpen(true);
  }, []);

  const handleDismissCornerNudge = useCallback(() => {
    const uid = session?.uid ?? null;
    setDismissedNudgePaths((prev) => {
      if (prev.includes(pathname)) return prev;
      const next = [...prev, pathname];
      saveDismissedNudgePaths(uid, next);
      return next;
    });
  }, [pathname, session?.uid]);

  const handleOpenCashflow = useCallback(() => {
    if (!session) {
      setPendingCashflowAfterAuth(true);
      openAuth("login");
      return;
    }
    setCashflowModalOpen(true);
  }, [openAuth, session]);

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

  const caseQuery = useMemo(() => parseCaseQuery(search), [search]);
  const chatbotQuery = useMemo(() => parseChatbotQuery(search), [search]);

  const authReturnLabel = useMemo(() => {
    if (isDashboardRoute(pathname)) return "Quay lại Tổng quan";
    if (isChatbotRoute(pathname)) return "Quay lại Trợ lý AI";
    if (isFraudDetectionRoute(pathname)) return "Quay lại Kiểm tra hợp đồng";
    if (isRealEstateRoute(pathname)) return "Quay lại Thẩm định BĐS";
    if (isVentureAdvisorRoute(pathname)) return "Quay lại Tư vấn khởi nghiệp";
    if (pathname === "/stock") return "Quay lại Phân tích cổ phiếu";
    if (pathname === "/gold") return "Quay lại Thị trường vàng";
    if (isIntroductionRoute(pathname)) return "Quay lại Giới thiệu";
    if (isAboutRoute(pathname)) return "Quay lại About";
    return "Quay lại trang chủ";
  }, [pathname]);

  useEffect(() => {
    if (isIntroductionRoute(pathname)) {
      document.title = "Giới thiệu — ScamShield";
    } else if (isAboutRoute(pathname)) {
      document.title = "About — ScamShield";
    } else if (isVentureAdvisorRoute(pathname)) {
      document.title = "Tư vấn khởi nghiệp — ScamShield";
    } else {
      document.title = "ScamShield – AI Investment & Financial Risk Intelligence";
    }
  }, [pathname]);

  const MarketPage = pathname === "/stock" ? StockPage : pathname === "/gold" ? GoldPage : null;
  const isFeatureRoute = Boolean(
    isChatbotRoute(pathname) ||
      isRealEstateRoute(pathname) ||
      isFraudDetectionRoute(pathname) ||
      isVentureAdvisorRoute(pathname) ||
      MarketPage
  );
  const isWorkspacePage = Boolean(isDashboardRoute(pathname) || isFeatureRoute);
  const hasCashflow = Boolean(session?.account.PersonalCashflow);
  const showOnboardingModal = Boolean(
    session &&
      !hasCashflow &&
      !authMode &&
      !cashflowModalOpen &&
      isDashboardRoute(pathname) &&
      pendingOnboardingUid === session.uid
  );
  const hideChatbotWidget = Boolean(
    isVentureAdvisorRoute(pathname) || pathname.startsWith("/venture-order/") || authMode || isChatbotRoute(pathname) || cashflowModalOpen || showOnboardingModal
  );
  const showCashflowCornerNudge = Boolean(
    session &&
      !hasCashflow &&
      !authMode &&
      !cashflowModalOpen &&
      !showOnboardingModal &&
      !chatbotPopupOpen &&
      isFeatureRoute &&
      !dismissedNudgePaths.includes(pathname)
  );

  let pageContent: ReactNode;

  if (pathname.startsWith("/venture-order/")) {
    pageContent = <PublicOrderPage token={pathname.slice("/venture-order/".length)} />;
  } else if (authMode) {
    pageContent = (
      <div className="page-shell workspace-theme">
        <a href="#main-content" className="skip-link">
          Chuyển tới biểu mẫu xác thực
        </a>
        <AuthView
          mode={authMode}
          returnLabel={authReturnLabel}
          onModeChange={openAuth}
          onBack={() => {
            setPendingCashflowAfterAuth(false);
            closeAuth();
          }}
          onAuthenticated={handleAuthenticated}
        />
      </div>
    );
  } else if (isWorkspacePage) {
    const isChatbot = isChatbotRoute(pathname);
    const isRealEstate = isRealEstateRoute(pathname);
    const isFraudDetection = isFraudDetectionRoute(pathname);
    const isVentureAdvisor = isVentureAdvisorRoute(pathname);
    pageContent = (
      <div className="page-shell workspace-theme">
        <a href="#main-content" className="skip-link">
          {MarketPage
            ? "Chuyển tới nội dung thị trường"
            : isChatbot
              ? "Chuyển tới khung trò chuyện AI"
              : isRealEstate
                ? "Chuyển tới nội dung thẩm định BĐS"
                : isFraudDetection
                  ? "Chuyển tới nội dung kiểm tra hợp đồng"
                  : isVentureAdvisor
                    ? "Chuyển tới nội dung tư vấn khởi nghiệp"
                    : "Chuyển tới nội dung Tổng quan"}
        </a>

        {MarketPage ? (
          <Suspense
            fallback={
              <WorkspaceShell
                activeNav={pathname === "/stock" ? "stocks" : "gold"}
                title={pathname === "/stock" ? "Phân tích cổ phiếu" : "Thị trường vàng"}
                subtitle={
                  pathname === "/stock"
                    ? "Đang tải dữ liệu thị trường và bảng danh mục cổ phiếu..."
                    : "Đang tải dữ liệu giá vàng và diễn biến thị trường..."
                }
                session={session}
                onNavigate={navigateTo}
                onOpenAuth={openAuth}
                onOpenCashflow={handleOpenCashflow}
                onLogout={handleLogout}
              >
                <div className="ws-page-loading" role="status" aria-live="polite">
                  <div className="ws-page-loading-head">
                    <span className="ws-spinner" aria-hidden="true" />
                    <span>
                      {pathname === "/stock"
                        ? "Đang tải trang Phân tích cổ phiếu..."
                        : "Đang tải trang Thị trường vàng..."}
                    </span>
                  </div>
                  <div className="ws-page-loading-grid" aria-hidden="true">
                    <div className="ws-page-loading-card">
                      <span className="ws-skeleton-bar" style={{ width: "38%" }} />
                      <span className="ws-skeleton-bar is-lg" style={{ width: "62%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "84%" }} />
                    </div>
                    <div className="ws-page-loading-card">
                      <span className="ws-skeleton-bar" style={{ width: "44%" }} />
                      <span className="ws-skeleton-bar is-lg" style={{ width: "54%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "76%" }} />
                    </div>
                    <div className="ws-page-loading-card">
                      <span className="ws-skeleton-bar" style={{ width: "34%" }} />
                      <span className="ws-skeleton-bar is-lg" style={{ width: "58%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "80%" }} />
                    </div>
                  </div>
                  <div className="ws-page-loading-list" aria-hidden="true">
                    <div className="ws-skeleton-row">
                      <span className="ws-skeleton-bar" style={{ width: "52%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "70%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "60%" }} />
                    </div>
                    <div className="ws-skeleton-row">
                      <span className="ws-skeleton-bar" style={{ width: "68%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "55%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "75%" }} />
                    </div>
                    <div className="ws-skeleton-row">
                      <span className="ws-skeleton-bar" style={{ width: "46%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "64%" }} />
                      <span className="ws-skeleton-bar" style={{ width: "50%" }} />
                    </div>
                  </div>
                </div>
              </WorkspaceShell>
            }
          >
            {pathname === "/stock" ? (
              <StockPage
                session={session}
                onNavigate={navigateTo}
                onOpenAuth={openAuth}
                onOpenCashflow={handleOpenCashflow}
                onLogout={handleLogout}
                onActiveReportChange={setActivePageReport}
                onOpenChatbot={handleOpenChatbotPopup}
              />
            ) : (
              <GoldPage
                session={session}
                onNavigate={navigateTo}
                onOpenAuth={openAuth}
                onOpenCashflow={handleOpenCashflow}
                onLogout={handleLogout}
                onActiveReportChange={setActivePageReport}
                onOpenChatbot={handleOpenChatbotPopup}
              />
            )}
          </Suspense>
        ) : isChatbot ? (
          <ChatbotPage
            session={session}
            routeParams={chatbotQuery}
            onSyncConversationUrl={syncChatbotConversationUrl}
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onLogout={handleLogout}
          />
        ) : isRealEstate ? (
          <RealEstatePage
            session={session}
            routeConversationId={caseQuery.conversationId}
            routeAnalysisId={caseQuery.analysisId}
            onSyncRouteCase={(convId, analysisId, replace) =>
              syncCaseQueryUrl("real-estate", convId, analysisId, { replace })
            }
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onSessionUpdate={handleSessionUpdate}
            onLogout={handleLogout}
            onActiveReportChange={setActivePageReport}
            onOpenChatbot={handleOpenChatbotPopup}
          />
        ) : isFraudDetection ? (
          <FraudDetectionPage
            session={session}
            routeConversationId={caseQuery.conversationId}
            routeAnalysisId={caseQuery.analysisId}
            onSyncRouteCase={(convId, analysisId, replace) =>
              syncCaseQueryUrl("fraud", convId, analysisId, { replace })
            }
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onSessionUpdate={handleSessionUpdate}
            onLogout={handleLogout}
            onActiveReportChange={setActivePageReport}
            onOpenChatbot={handleOpenChatbotPopup}
          />
        ) : isVentureAdvisor && caseQuery.conversationId ? (
          <VentureAdvisorPage
            session={session}
            routeConversationId={caseQuery.conversationId}
            routeAnalysisId={caseQuery.analysisId}
            onSyncRouteCase={(convId, analysisId, replace) =>
              syncCaseQueryUrl("venture", convId, analysisId, { replace })
            }
            onNavigate={navigateTo}
            onOpenAuth={openAuth}
            onOpenCashflow={handleOpenCashflow}
            onSessionUpdate={handleSessionUpdate}
            onLogout={handleLogout}
            onActiveReportChange={setActivePageReport}
            onOpenChatbot={handleOpenChatbotPopup}
          />
        ) : isVentureAdvisor ? (
          <VentureAdvisorV2Page
            session={session}
            search={search}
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
          />
        )}

        {session && (
          <CashflowOnboardingModal
            open={showOnboardingModal}
            userName={session.account.Name}
            onSetupNow={handleSetupCashflowFromOnboarding}
            onDismiss={handleDismissOnboarding}
          />
        )}

        <CashflowCornerNudge
          open={showCashflowCornerNudge}
          featurePath={pathname}
          hasChatbotWidget={!hideChatbotWidget}
          hasBottomToast={Boolean(authNotice)}
          onSetupNow={handleOpenCashflow}
          onDismiss={handleDismissCornerNudge}
        />

        {authNotice && (
          <div className="ws-toast" role="status" aria-live="polite">
            <span>{authNotice}</span>
            <button
              type="button"
              className="ws-toast-close"
              aria-label="Đóng thông báo"
              onClick={() => setAuthNotice(null)}
            >
              ×
            </button>
          </div>
        )}
      </div>
    );
  } else {
    const isIntroduction = isIntroductionRoute(pathname);
    const isAbout = isAboutRoute(pathname);

    pageContent = (
      <div className="page-shell">
        <a href="#main-content" className="skip-link">
          Chuyển tới nội dung chính
        </a>

        <Header
          currentPath={pathname}
          session={session}
          onNavigate={navigateTo}
          onOpenAuth={openAuth}
          onOpenCashflow={handleOpenCashflow}
          onLogout={handleLogout}
        />

        {session && cashflowModalOpen && (
          <PersonalCashflowModal
            session={session}
            onClose={() => setCashflowModalOpen(false)}
            onSessionUpdate={handleSessionUpdate}
            onSessionExpired={handleSessionExpired}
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

        {isIntroduction ? (
          <>
            <IntroductionPage
              session={session}
              onNavigate={navigateTo}
              onOpenAuth={openAuth}
            />
            <SiteFooter
              currentPath={pathname}
              isAuthenticated={Boolean(session)}
              onNavigate={navigateTo}
            />
          </>
        ) : isAbout ? (
          <>
            <AboutPage
              session={session}
              onNavigate={navigateTo}
              onOpenAuth={openAuth}
            />
            <SiteFooter
              currentPath={pathname}
              isAuthenticated={Boolean(session)}
              onNavigate={navigateTo}
            />
          </>
        ) : (
          <>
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

            <FinalCtaFooter
              currentPath={pathname}
              isAuthenticated={Boolean(session)}
              onNavigate={navigateTo}
              onJumpToDemo={handleJumpToDemo}
            />
          </>
        )}
      </div>
    );
  }

  return (
    <>
      {pageContent}
      <ChatbotWidget
        open={chatbotPopupOpen}
        hidden={hideChatbotWidget}
        quietLauncher={Boolean(
          isVentureAdvisorRoute(pathname) && activePageReport?.module === "venture"
        )}
        onOpenChange={setChatbotPopupOpen}
        session={session}
        currentPath={pathname}
        activePageReport={isWorkspacePage ? activePageReport : null}
        attachRequestTick={chatbotAttachTick}
        onNavigate={navigateTo}
        onOpenAuth={openAuth}
        onOpenCashflow={handleOpenCashflow}
      />
    </>
  );
}

export default App;

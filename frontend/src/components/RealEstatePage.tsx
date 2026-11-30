import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import {
  Buildings,
  CaretDown,
  ChatCircleDots,
  ClockCounterClockwise,
  DownloadSimple,
  Printer,
  SignIn,
  WarningCircle,
} from "@phosphor-icons/react";
import { AuthApiError, type AuthSession } from "../api/auth";
import { executeWithTokenRefresh } from "../api/cashflow";
import {
  buildChatbotReportUrl,
  savePendingChatbotReport,
  type ActivePageReport,
} from "../api/chatbot";
import {
  analyzeRealEstate,
  buildRealEstateConversationTitle,
  createRealEstateConversation,
  getRealEstateAnalysis,
  isSupportedRealEstateFile,
  listRealEstateConversations,
  listRealEstateMessages,
  MAX_REAL_ESTATE_BYTES,
  MAX_REAL_ESTATE_FILES,
  RealEstateApiError,
  type RealEstateAnalysis,
  type RealEstateConversation,
  type RealEstateMessage,
  type RealEstateReport,
} from "../api/realEstate";
import { computeCashflowSummary } from "../utils/cashflow";
import { describeHistoryError, formatVietnamDateTime } from "../utils/formatters";
import type { AuthMode } from "./AuthView";
import {
  RealEstateConversationPanel,
  type HistorySyncState,
} from "./RealEstateConversationPanel";
import { RealEstateHistoryDrawer } from "./RealEstateHistoryDrawer";
import { WorkspaceShell, type CommandCaseItem } from "./WorkspaceShell";
import {
  WorkspaceWaitingPanel,
  type WaitingStep,
} from "./workspace/AsyncState";
import {
  RealEstateIntakeForm,
  type RealEstateQueuedFile,
} from "./real-estate/RealEstateIntakeForm";
import { RealEstateReportView } from "./real-estate/RealEstateReportView";

interface RealEstatePageProps {
  session: AuthSession | null;
  routeConversationId?: string | null;
  routeAnalysisId?: string | null;
  onSyncRouteCase?: (
    conversationId: string | null,
    analysisId: string | null,
    replace?: boolean
  ) => void;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onSessionUpdate: (session: AuthSession, notice?: string) => void;
  onLogout: () => void;
  onActiveReportChange?: (report: ActivePageReport | null) => void;
  onOpenChatbot?: (report?: ActivePageReport | null) => void;
}

const DOCUMENT_TYPE_LABELS: Record<string, string> = {
  land_certificate: "Giấy chứng nhận quyền sử dụng đất (Sổ đỏ / Sổ hồng)",
  deposit_contract: "Hợp đồng đặt cọc",
  sale_contract: "Hợp đồng mua bán / chuyển nhượng",
  project_document: "Hồ sơ dự án bất động sản",
  other: "Hồ sơ bất động sản khác",
};

const FIELD_LABELS: Record<string, string> = {
  document_type: "Loại tài liệu",
  "property_info.property_type": "Loại bất động sản",
  "property_info.address": "Địa chỉ thửa đất",
  "property_info.parcel_number": "Số thửa đất",
  "property_info.map_sheet_number": "Số tờ bản đồ",
  "property_info.area_m2": "Tổng diện tích",
  "property_info.residential_area_m2": "Diện tích đất ở",
  "property_info.land_use_type": "Mục đích sử dụng đất",
  "property_info.land_use_expiry": "Thời hạn sử dụng đất",
  "property_info.coordinates_vn2000": "Tọa độ VN2000",
  "legal_info.owner_name": "Chủ sử dụng / Chủ sở hữu",
  "legal_info.ownership_type": "Hình thức sở hữu",
  "legal_info.ownership_verified": "Xác minh chủ sở hữu",
  "legal_info.mortgage_status": "Tình trạng thế chấp",
  "legal_info.dispute_status": "Tình trạng tranh chấp",
  "legal_info.planning_status": "Tình trạng quy hoạch",
  "legal_info.transfer_eligibility": "Điều kiện chuyển nhượng",
  "investment_info.asking_price_vnd": "Giá chuyển nhượng",
  "investment_info.deposit_vnd": "Tiền đặt cọc",
  "investment_info.payment_deadline": "Hạn thanh toán",
  "investment_info.notarization_deadline": "Hạn ký công chứng",
  "investment_info.penalty_terms": "Điều khoản phạt cọc",
  "company_verification.exists_status": "Trạng thái tồn tại DN",
  "company_verification.tax_id_matches_name": "Đối chiếu MST & Tên DN",
  "company_verification.company_status": "Tình trạng hoạt động DN",
  "company_verification.scam_alert_level": "Mức cảnh báo lừa đảo DN",
  "company_verification.scam_alerts": "Nguồn phản ánh / cảnh báo DN",
};

function formatFieldLabel(key: string): string {
  return FIELD_LABELS[key] ?? key;
}

function createQueuedFile(file: File): RealEstateQueuedFile {
  const isImage =
    file.type.startsWith("image/") || /\.(png|jpe?g)$/i.test(file.name);
  return {
    id: `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 8)}`,
    file,
    previewUrl: isImage ? URL.createObjectURL(file) : null,
  };
}

function mergeById<T extends { id: string }>(prev: T[], next: T[]): T[] {
  const seen = new Set(prev.map((item) => item.id));
  const merged = [...prev];
  for (const item of next) {
    if (!seen.has(item.id)) {
      seen.add(item.id);
      merged.push(item);
    }
  }
  return merged;
}

function waitWithAbort(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

export function RealEstatePage({
  session,
  routeConversationId = null,
  routeAnalysisId = null,
  onSyncRouteCase,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onSessionUpdate,
  onLogout,
  onActiveReportChange,
  onOpenChatbot,
}: RealEstatePageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const reportTopRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const historyListAbortRef = useRef<AbortController | null>(null);
  const conversationAbortRef = useRef<AbortController | null>(null);
  const analysisAbortRef = useRef<AbortController | null>(null);
  const syncAbortRef = useRef<AbortController | null>(null);
  const queuedRef = useRef<RealEstateQueuedFile[]>([]);
  const mountedRef = useRef(true);
  const sessionRef = useRef<AuthSession | null>(session);
  const activeConversationIdRef = useRef<string | null>(null);
  const lastHandledRouteKeyRef = useRef<string | null>(null);
  const localSessionReportsRef = useRef<Map<string, RealEstateReport>>(new Map());
  const analysisCacheRef = useRef<Map<string, RealEstateAnalysis>>(new Map());
  const pendingSyncRef = useRef<{
    report: RealEstateReport;
    title: string;
    conversationId?: string;
    analysisId?: string;
  } | null>(null);

  const [queuedFiles, setQueuedFiles] = useState<RealEstateQueuedFile[]>([]);
  const [includeWeb, setIncludeWeb] = useState(true);
  const [isDragging, setIsDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<RealEstateReport | null>(null);
  const [intakeExpanded, setIntakeExpanded] = useState(false);
  const [checkedItems, setCheckedItems] = useState<Record<string, boolean>>({});

  // Conversation History state (non-blocking)
  const [historyDrawerOpen, setHistoryDrawerOpen] = useState(false);
  const [conversations, setConversations] = useState<RealEstateConversation[]>(
    []
  );
  const [conversationsNextPageToken, setConversationsNextPageToken] = useState<
    string | null
  >(null);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [conversationsLoadingMore, setConversationsLoadingMore] =
    useState(false);
  const [conversationsError, setConversationsError] = useState<string | null>(
    null
  );
  const [creatingConversation, setCreatingConversation] = useState(false);

  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [messages, setMessages] = useState<RealEstateMessage[]>([]);
  const [messagesNextPageToken, setMessagesNextPageToken] = useState<
    string | null
  >(null);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messagesLoadingMore, setMessagesLoadingMore] = useState(false);
  const [messagesError, setMessagesError] = useState<string | null>(null);
  const [messagesExpanded, setMessagesExpanded] = useState(false);

  const [activeAnalysis, setActiveAnalysis] =
    useState<RealEstateAnalysis | null>(null);
  const [activeAnalysisId, setActiveAnalysisId] = useState<string | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);

  const [syncState, setSyncState] = useState<HistorySyncState>({
    status: "idle",
  });

  useEffect(() => {
    queuedRef.current = queuedFiles;
  }, [queuedFiles]);

  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  useEffect(() => {
    mountedRef.current = true;
    document.title = "Thẩm định BĐS - ScamShield";
    return () => {
      mountedRef.current = false;
      document.title =
        "ScamShield - Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
      abortRef.current?.abort();
      historyListAbortRef.current?.abort();
      conversationAbortRef.current?.abort();
      analysisAbortRef.current?.abort();
      syncAbortRef.current?.abort();
      queuedRef.current.forEach((item) => {
        if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
      });
    };
  }, []);

  useEffect(() => {
    if (report) {
      setIntakeExpanded(false);
    }
  }, [report]);

  const runAuthedHistoryCall = useCallback(
    async <T,>(
      activeSession: AuthSession,
      action: (idToken: string) => Promise<T>
    ): Promise<{ data: T; session: AuthSession }> => {
      const outcome = await executeWithTokenRefresh(activeSession, action);
      if (mountedRef.current && outcome.session !== activeSession) {
        onSessionUpdate(outcome.session);
      }
      return outcome;
    },
    [onSessionUpdate]
  );

  const fetchConversations = useCallback(
    async (options?: { append?: boolean; pageToken?: string | null }) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      const isAppend = Boolean(options?.append);
      if (!isAppend) {
        historyListAbortRef.current?.abort();
      }
      const controller = new AbortController();
      if (!isAppend) {
        historyListAbortRef.current = controller;
      }

      if (isAppend) {
        setConversationsLoadingMore(true);
      } else {
        setConversationsLoading(true);
        setConversationsError(null);
      }

      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          listRealEstateConversations(token, {
            limit: 20,
            pageToken: options?.pageToken ?? null,
            signal: controller.signal,
          })
        );
        if (!mountedRef.current || controller.signal.aborted) return;

        setConversations((prev) =>
          isAppend ? mergeById(prev, data.items) : data.items
        );
        setConversationsNextPageToken(data.next_page_token);
        setConversationsError(null);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        setConversationsError(
          describeHistoryError(err, "Chưa tải được lịch sử hồ sơ BĐS.")
        );
      } finally {
        if (!mountedRef.current) return;
        if (isAppend) {
          setConversationsLoadingMore(false);
        } else {
          setConversationsLoading(false);
        }
      }
    },
    [runAuthedHistoryCall]
  );

  const sessionUid = session?.uid ?? null;

  useEffect(() => {
    historyListAbortRef.current?.abort();
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    syncAbortRef.current?.abort();
    localSessionReportsRef.current.clear();
    analysisCacheRef.current.clear();
    pendingSyncRef.current = null;
    lastHandledRouteKeyRef.current = null;

    setConversations([]);
    setConversationsNextPageToken(null);
    setConversationsError(null);
    setActiveConversationId(null);
    setMessages([]);
    setMessagesNextPageToken(null);
    setMessagesError(null);
    setMessagesExpanded(false);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });

    if (sessionUid) {
      void fetchConversations();
    }
  }, [sessionUid, fetchConversations]);

  const loadSavedAnalysis = useCallback(
    async (
      conversationId: string,
      analysisId: string,
      options?: {
        bypassCache?: boolean;
        scrollToReport?: boolean;
        syncUrl?: boolean;
      }
    ) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      if (options?.syncUrl) {
        onSyncRouteCase?.(conversationId, analysisId, false);
      }

      const cacheKey = `${activeSession.uid}:${conversationId}:${analysisId}`;
      const cached = !options?.bypassCache
        ? analysisCacheRef.current.get(cacheKey)
        : undefined;

      setActiveAnalysisId(analysisId);
      setAnalysisError(null);

      if (cached) {
        setActiveAnalysis(cached);
        if (cached.status === "completed" && cached.result) {
          setReport(cached.result);
          setCheckedItems({});
          if (options?.scrollToReport) {
            window.requestAnimationFrame(() => {
              reportTopRef.current?.scrollIntoView({
                behavior: "auto",
                block: "start",
              });
            });
          }
        }
        return;
      }

      analysisAbortRef.current?.abort();
      const controller = new AbortController();
      analysisAbortRef.current = controller;
      setAnalysisLoading(true);

      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          getRealEstateAnalysis(token, conversationId, analysisId, {
            signal: controller.signal,
          })
        );
        if (
          !mountedRef.current ||
          controller.signal.aborted ||
          activeConversationIdRef.current !== conversationId
        ) {
          return;
        }

        if (data.status === "completed") {
          analysisCacheRef.current.set(cacheKey, data);
        }

        setActiveAnalysis(data);
        if (data.status === "completed" && data.result) {
          setReport(data.result);
          setCheckedItems({});
          if (options?.scrollToReport) {
            window.requestAnimationFrame(() => {
              reportTopRef.current?.scrollIntoView({
                behavior: "auto",
                block: "start",
              });
            });
          }
        } else {
          setReport(null);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (
          !mountedRef.current ||
          activeConversationIdRef.current !== conversationId
        ) {
          return;
        }
        setAnalysisError(
          describeHistoryError(
            err,
            "Không thể tải báo cáo thẩm định đã lưu trong hồ sơ này."
          )
        );
      } finally {
        if (mountedRef.current && analysisAbortRef.current === controller) {
          setAnalysisLoading(false);
          analysisAbortRef.current = null;
        }
      }
    },
    [onSyncRouteCase, runAuthedHistoryCall]
  );

  const openConversation = useCallback(
    async (
      conversation: RealEstateConversation,
      options?: {
        closeDrawer?: boolean;
        explicitAnalysisId?: string | null;
        syncUrl?: boolean;
      }
    ) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

      if (options?.closeDrawer) {
        setHistoryDrawerOpen(false);
      }

      conversationAbortRef.current?.abort();
      analysisAbortRef.current?.abort();
      syncAbortRef.current?.abort();
      const controller = new AbortController();
      conversationAbortRef.current = controller;

      activeConversationIdRef.current = conversation.id;
      setActiveConversationId(conversation.id);
      setMessages([]);
      setMessagesNextPageToken(null);
      setMessagesError(null);
      setMessagesLoading(true);
      setActiveAnalysis(null);
      setActiveAnalysisId(null);
      setAnalysisError(null);
      setSyncState({ status: "idle" });

      const targetAnalysisId =
        options?.explicitAnalysisId ??
        conversation.active_analysis_id ??
        conversation.latest_analysis_id ??
        null;

      if (options?.syncUrl) {
        onSyncRouteCase?.(conversation.id, targetAnalysisId, false);
      }

      const inSessionReport = localSessionReportsRef.current.get(
        conversation.id
      );
      if (!targetAnalysisId) {
        setReport(inSessionReport ?? null);
        setCheckedItems({});
      }

      if (targetAnalysisId) {
        void loadSavedAnalysis(conversation.id, targetAnalysisId, {
          scrollToReport: true,
        });
      }

      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          listRealEstateMessages(token, conversation.id, {
            limit: 20,
            signal: controller.signal,
          })
        );
        if (
          !mountedRef.current ||
          controller.signal.aborted ||
          activeConversationIdRef.current !== conversation.id
        ) {
          return;
        }

        setMessages(data.items);
        setMessagesNextPageToken(data.next_page_token);
        setMessagesExpanded(false);

        if (!targetAnalysisId) {
          let fallbackAnalysisId: string | null = null;
          for (let i = data.items.length - 1; i >= 0; i -= 1) {
            const ids = data.items[i].analysis_ids;
            if (ids && ids.length > 0) {
              fallbackAnalysisId = ids[ids.length - 1];
              break;
            }
          }
          if (fallbackAnalysisId) {
            void loadSavedAnalysis(conversation.id, fallbackAnalysisId, {
              scrollToReport: true,
            });
          }
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (
          !mountedRef.current ||
          activeConversationIdRef.current !== conversation.id
        ) {
          return;
        }
        setMessagesError(
          describeHistoryError(
            err,
            "Không thể tải lịch sử trao đổi của hồ sơ BĐS này."
          )
        );
      } finally {
        if (mountedRef.current && conversationAbortRef.current === controller) {
          setMessagesLoading(false);
          conversationAbortRef.current = null;
        }
      }
    },
    [loadSavedAnalysis, onSyncRouteCase, runAuthedHistoryCall]
  );

  // Sync deep-link query (?conversation=<id>&analysis=<id>)
  useEffect(() => {
    if (!sessionUid) return;
    const routeKey = `${sessionUid}:${routeConversationId ?? ""}:${routeAnalysisId ?? ""}`;
    if (lastHandledRouteKeyRef.current === routeKey) return;

    if (!routeConversationId) {
      lastHandledRouteKeyRef.current = routeKey;
      return;
    }

    lastHandledRouteKeyRef.current = routeKey;
    const existing = conversations.find((c) => c.id === routeConversationId);

    if (existing) {
      void openConversation(existing, {
        explicitAnalysisId: routeAnalysisId,
        syncUrl: false,
      });
      return;
    }

    const synthetic: RealEstateConversation = {
      id: routeConversationId,
      title: `Hồ sơ BĐS ${routeConversationId.slice(0, 10)}`,
      created_at: "",
      updated_at: "",
      last_message_preview: "",
      active_analysis_id: routeAnalysisId,
      latest_analysis_id: routeAnalysisId,
      archived: false,
      schema_version: 1,
    };
    void openConversation(synthetic, {
      explicitAnalysisId: routeAnalysisId,
      syncUrl: false,
    });
  }, [
    conversations,
    openConversation,
    routeAnalysisId,
    routeConversationId,
    sessionUid,
  ]);

  const handleLoadMoreMessages = async () => {
    const activeSession = sessionRef.current;
    const convId = activeConversationIdRef.current;
    if (
      !activeSession ||
      !convId ||
      !messagesNextPageToken ||
      messagesLoadingMore
    ) {
      return;
    }

    setMessagesLoadingMore(true);
    setMessagesError(null);
    try {
      const { data } = await runAuthedHistoryCall(activeSession, (token) =>
        listRealEstateMessages(token, convId, {
          limit: 20,
          pageToken: messagesNextPageToken,
        })
      );
      if (!mountedRef.current || activeConversationIdRef.current !== convId) {
        return;
      }
      setMessages((prev) => mergeById(prev, data.items));
      setMessagesNextPageToken(data.next_page_token);
    } catch (err) {
      if (!mountedRef.current) return;
      setMessagesError(
        describeHistoryError(err, "Không thể tải thêm lịch sử trao đổi.")
      );
    } finally {
      if (mountedRef.current) {
        setMessagesLoadingMore(false);
      }
    }
  };

  const handleCreateConversation = async (title?: string) => {
    const activeSession = sessionRef.current;
    if (!activeSession || creatingConversation) return;

    setCreatingConversation(true);
    setConversationsError(null);
    try {
      const { data: created } = await runAuthedHistoryCall(
        activeSession,
        (token) => createRealEstateConversation(token, title)
      );
      if (!mountedRef.current) return;

      setConversations((prev) => [
        created,
        ...prev.filter((item) => item.id !== created.id),
      ]);
      activeConversationIdRef.current = created.id;
      setActiveConversationId(created.id);
      setMessages([]);
      setMessagesNextPageToken(null);
      setMessagesError(null);
      setMessagesExpanded(false);
      setActiveAnalysis(null);
      setActiveAnalysisId(null);
      setAnalysisError(null);
      setReport(null);
      setCheckedItems({});
      setHistoryDrawerOpen(false);
      onSyncRouteCase?.(created.id, null, false);
      setSyncState({
        status: "synced",
        message: "Đã tạo phiên thẩm định mới",
        conversationId: created.id,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tạo phiên thẩm định mới lúc này.")
      );
    } finally {
      if (mountedRef.current) {
        setCreatingConversation(false);
      }
    }
  };

  const reconcileBackendPersistence = useCallback(
    async (
      activeSession: AuthSession,
      conversationId: string,
      analysisId: string,
      analyzedReport: RealEstateReport,
      derivedTitle: string
    ) => {
      syncAbortRef.current?.abort();
      const controller = new AbortController();
      syncAbortRef.current = controller;

      localSessionReportsRef.current.set(conversationId, analyzedReport);
      pendingSyncRef.current = {
        report: analyzedReport,
        title: derivedTitle,
        conversationId,
        analysisId,
      };
      activeConversationIdRef.current = conversationId;
      setActiveConversationId(conversationId);
      setActiveAnalysisId(analysisId);

      const nowIso = new Date().toISOString();
      setConversations((prev) => {
        const existing = prev.find((item) => item.id === conversationId);
        if (existing) {
          const updated: RealEstateConversation = {
            ...existing,
            updated_at: nowIso,
            latest_analysis_id: analysisId,
            active_analysis_id: analysisId,
          };
          return [updated, ...prev.filter((item) => item.id !== conversationId)];
        }
        const optimistic: RealEstateConversation = {
          id: conversationId,
          title: derivedTitle,
          created_at: nowIso,
          updated_at: nowIso,
          last_message_preview: "",
          latest_analysis_id: analysisId,
          active_analysis_id: analysisId,
          archived: false,
          schema_version: 1,
        };
        return [optimistic, ...prev];
      });

      setSyncState({
        status: "syncing",
        message: "Đang lưu báo cáo vào lịch sử...",
      });

      const pollDelaysMs = [500, 1200, 2200];
      let latestSession = activeSession;
      let persistedAnalysis: RealEstateAnalysis | null = null;
      let lastError: unknown = null;

      for (const delay of pollDelaysMs) {
        try {
          await waitWithAbort(delay, controller.signal);
          const { data, session: nextSession } = await runAuthedHistoryCall(
            latestSession,
            (token) =>
              getRealEstateAnalysis(token, conversationId, analysisId, {
                signal: controller.signal,
              })
          );
          latestSession = nextSession;
          persistedAnalysis = data;
          break;
        } catch (err) {
          if (err instanceof DOMException && err.name === "AbortError") {
            return;
          }
          lastError = err;
          if (!(err instanceof AuthApiError && err.status === 404)) {
            break;
          }
        }
      }

      if (!mountedRef.current || controller.signal.aborted) return;

      if (persistedAnalysis) {
        const cacheKey = `${latestSession.uid}:${conversationId}:${analysisId}`;
        if (persistedAnalysis.status === "completed") {
          analysisCacheRef.current.set(cacheKey, persistedAnalysis);
        }
        pendingSyncRef.current = null;
        if (activeConversationIdRef.current === conversationId) {
          setActiveAnalysis(persistedAnalysis);
        }
        onSyncRouteCase?.(conversationId, analysisId, true);

        void (async () => {
          try {
            const [convRes, msgRes] = await Promise.allSettled([
              runAuthedHistoryCall(latestSession, (token) =>
                listRealEstateConversations(token, {
                  limit: 20,
                  signal: controller.signal,
                })
              ),
              runAuthedHistoryCall(latestSession, (token) =>
                listRealEstateMessages(token, conversationId, {
                  limit: 20,
                  signal: controller.signal,
                })
              ),
            ]);
            if (!mountedRef.current || controller.signal.aborted) return;
            if (convRes.status === "fulfilled") {
              setConversations(convRes.value.data.items);
              setConversationsNextPageToken(convRes.value.data.next_page_token);
            }
            if (
              msgRes.status === "fulfilled" &&
              activeConversationIdRef.current === conversationId
            ) {
              setMessages(msgRes.value.data.items);
              setMessagesNextPageToken(msgRes.value.data.next_page_token);
              setMessagesError(null);
            }
          } catch {
            // Keep optimistic state silently
          }
        })();

        setSyncState({
          status: "synced",
          message: "Đã lưu báo cáo vào lịch sử",
          conversationId,
        });
        return;
      }

      const isNotFound =
        lastError instanceof AuthApiError && lastError.status === 404;
      setSyncState({
        status: "error",
        message: isNotFound
          ? "Đã có kết quả. Chưa lưu được vào lịch sử."
          : describeHistoryError(
              lastError,
              "Đã có kết quả. Chưa đồng bộ được vào lịch sử."
            ),
        canRetry: true,
      });
    },
    [onSyncRouteCase, runAuthedHistoryCall]
  );

  const syncConversationAfterAnalysis = useCallback(
    async (
      activeSession: AuthSession,
      analyzedReport: RealEstateReport,
      derivedTitle: string
    ) => {
      if (activeConversationIdRef.current) {
        localSessionReportsRef.current.set(
          activeConversationIdRef.current,
          analyzedReport
        );
        return;
      }

      pendingSyncRef.current = { report: analyzedReport, title: derivedTitle };
      setSyncState({
        status: "syncing",
        message: "Đang lưu phiên vào lịch sử...",
      });

      try {
        const { data: created } = await runAuthedHistoryCall(
          activeSession,
          (token) => createRealEstateConversation(token, derivedTitle)
        );
        if (!mountedRef.current) return;

        localSessionReportsRef.current.set(created.id, analyzedReport);
        pendingSyncRef.current = null;
        setConversations((prev) => [
          created,
          ...prev.filter((item) => item.id !== created.id),
        ]);
        activeConversationIdRef.current = created.id;
        setActiveConversationId(created.id);
        onSyncRouteCase?.(created.id, null, true);
        setSyncState({
          status: "synced",
          message: "Đã lưu phiên vào lịch sử",
          conversationId: created.id,
        });
      } catch (err) {
        if (!mountedRef.current) return;
        setSyncState({
          status: "error",
          message: describeHistoryError(
            err,
            "Đã có kết quả. Chưa lưu được vào lịch sử."
          ),
          canRetry: true,
        });
      }
    },
    [onSyncRouteCase, runAuthedHistoryCall]
  );

  const handleRetrySync = () => {
    const activeSession = sessionRef.current;
    const pending = pendingSyncRef.current;
    if (!activeSession || !pending) return;
    if (pending.conversationId && pending.analysisId) {
      void reconcileBackendPersistence(
        activeSession,
        pending.conversationId,
        pending.analysisId,
        pending.report,
        pending.title
      );
      return;
    }
    void syncConversationAfterAnalysis(
      activeSession,
      pending.report,
      pending.title
    );
  };

  const handleDetachConversation = () => {
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    syncAbortRef.current?.abort();
    activeConversationIdRef.current = null;
    pendingSyncRef.current = null;
    lastHandledRouteKeyRef.current = `${sessionUid ?? ""}::`;
    setActiveConversationId(null);
    setMessages([]);
    setMessagesNextPageToken(null);
    setMessagesError(null);
    setMessagesExpanded(false);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });
    setReport(null);
    setCheckedItems({});
    onSyncRouteCase?.(null, null, false);
  };

  const activeConversation = useMemo(
    () => conversations.find((item) => item.id === activeConversationId) ?? null,
    [conversations, activeConversationId]
  );

  const totalBytes = useMemo(
    () => queuedFiles.reduce((sum, item) => sum + item.file.size, 0),
    [queuedFiles]
  );

  const cashflowSummary = useMemo(() => {
    const cashflow = session?.account.PersonalCashflow;
    return cashflow ? computeCashflowSummary(cashflow) : null;
  }, [session]);

  const appendFiles = (incoming: File[]) => {
    if (!incoming.length) return;
    setError(null);

    const invalidType = incoming.find((file) => !isSupportedRealEstateFile(file));
    if (invalidType) {
      setError(
        `Tệp "${invalidType.name}" không đúng định dạng. Chỉ hỗ trợ PDF, PNG và JPEG.`
      );
      return;
    }

    const emptyFile = incoming.find((file) => file.size === 0);
    if (emptyFile) {
      setError(`Tệp "${emptyFile.name}" đang bị rỗng. Vui lòng chọn tệp hợp lệ.`);
      return;
    }

    if (queuedFiles.length + incoming.length > MAX_REAL_ESTATE_FILES) {
      setError(
        `Tối đa ${MAX_REAL_ESTATE_FILES} tệp/trang mỗi lần thẩm định (hiện có ${queuedFiles.length} tệp).`
      );
      return;
    }

    const incomingBytes = incoming.reduce((sum, file) => sum + file.size, 0);
    if (totalBytes + incomingBytes > MAX_REAL_ESTATE_BYTES) {
      setError("Tổng dung lượng hồ sơ không được vượt quá 20 MB.");
      return;
    }

    setQueuedFiles((prev) => [...prev, ...incoming.map(createQueuedFile)]);
  };

  const handleFileInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files ?? []);
    appendFiles(selected);
    event.target.value = "";
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (!busy) setIsDragging(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    if (busy) return;
    appendFiles(Array.from(event.dataTransfer.files ?? []));
  };

  const handleRemoveFile = (id: string) => {
    setQueuedFiles((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
    setError(null);
  };

  const handleMoveFile = (index: number, direction: -1 | 1) => {
    const targetIndex = index + direction;
    if (targetIndex < 0 || targetIndex >= queuedFiles.length) return;
    setQueuedFiles((prev) => {
      const next = [...prev];
      const [moved] = next.splice(index, 1);
      next.splice(targetIndex, 0, moved);
      return next;
    });
  };

  const handleClearFiles = () => {
    queuedFiles.forEach((item) => {
      if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
    });
    setQueuedFiles([]);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleResetAll = () => {
    abortRef.current?.abort();
    handleClearFiles();
    handleDetachConversation();
    window.scrollTo({ top: 0, behavior: "auto" });
  };

  const handleStopWaiting = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setBusy(false);
    setError(
      "Đã dừng chờ phản hồi trên trình duyệt. Danh sách tệp đã chọn vẫn được giữ nguyên."
    );
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (busy || queuedFiles.length === 0) return;

    const filesToAnalyze = queuedFiles.map((item) => item.file);
    const submitSession = sessionRef.current;
    const targetConversationId = activeConversationIdRef.current;

    abortRef.current?.abort();
    syncAbortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setError(null);
    setReport(null);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setCheckedItems({});
    setSyncState({ status: "idle" });
    setBusy(true);

    try {
      const {
        report: result,
        conversationId: persistedConversationId,
        analysisId: persistedAnalysisId,
      } = await analyzeRealEstate(filesToAnalyze, includeWeb, {
        signal: controller.signal,
        idToken: submitSession?.idToken,
        conversationId: targetConversationId,
      });

      setReport(result);
      setBusy(false);
      if (abortRef.current === controller) {
        abortRef.current = null;
      }

      window.requestAnimationFrame(() => {
        reportTopRef.current?.scrollIntoView({
          behavior: "auto",
          block: "start",
        });

        const activeSession = sessionRef.current;
        if (activeSession) {
          const derivedTitle = buildRealEstateConversationTitle(
            result,
            filesToAnalyze[0]?.name
          );
          if (persistedConversationId && persistedAnalysisId) {
            void reconcileBackendPersistence(
              activeSession,
              persistedConversationId,
              persistedAnalysisId,
              result,
              derivedTitle
            );
          } else {
            void syncConversationAfterAnalysis(
              activeSession,
              result,
              derivedTitle
            );
          }
        }
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      if (err instanceof RealEstateApiError) {
        setError(err.message);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Không thể hoàn tất thẩm định hồ sơ. Vui lòng thử lại.");
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
      setBusy(false);
    }
  };

  const handleExportJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `scamshield-real-estate-report-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const toggleChecklistItem = (item: string) => {
    setCheckedItems((prev) => ({
      ...prev,
      [item]: !prev[item],
    }));
  };

  const commandCases = useMemo<CommandCaseItem[]>(
    () =>
      conversations.map((conv) => ({
        id: conv.id,
        label: conv.title,
        hint: `BĐS · ${formatVietnamDateTime(conv.updated_at)}`,
        onSelect: () => void openConversation(conv, { syncUrl: true }),
      })),
    [conversations, openConversation]
  );

  const docTypeLabel = report
    ? DOCUMENT_TYPE_LABELS[report.document.document_type] ??
      report.document.document_type
    : "Hồ sơ bất động sản";

  const waitingSteps = useMemo<WaitingStep[]>(() => {
    const steps: WaitingStep[] = [
      {
        id: "re-read",
        label: "Đọc các trang sổ đỏ và hồ sơ đính kèm",
        speech:
          "ScamShield đang tiến hành đọc từng trang sổ đỏ, hợp đồng đặt cọc và hồ sơ bạn vừa tải lên...",
        afterSeconds: 0,
      },
      {
        id: "re-extract",
        label: "Trích xuất thông tin thửa đất và giao dịch",
        speech:
          "ScamShield đang tiến hành trích xuất số tờ, số thửa, diện tích, chủ sở hữu và điều khoản đặt cọc...",
        afterSeconds: 4,
      },
    ];

    if (includeWeb) {
      steps.push({
        id: "re-planning",
        label: "Tra cứu nguồn quy hoạch và chủ đầu tư",
        speech:
          "ScamShield đang tiến hành tìm nguồn quy hoạch công khai và đối chiếu thông tin doanh nghiệp liên quan...",
        afterSeconds: 9,
      });
    }

    steps.push(
      {
        id: "re-legal",
        label: "Kiểm tra 5 nhóm pháp lý cốt lõi",
        speech:
          "ScamShield đang tiến hành kiểm tra 5 nhóm pháp lý cốt lõi và rà soát mâu thuẫn giữa các trang...",
        afterSeconds: includeWeb ? 15 : 9,
      },
      {
        id: "re-summary",
        label: "Hoàn thiện báo cáo thẩm định BĐS",
        speech:
          "ScamShield đang tiến hành tổng hợp điểm cần xử lý và lập danh mục xác minh thực địa cho bạn...",
        afterSeconds: includeWeb ? 21 : 15,
      }
    );

    return steps;
  }, [includeWeb]);

  const currentChatbotReport = useMemo<ActivePageReport | null>(() => {
    if (!report) return null;
    const title =
      activeConversation?.title ||
      report.document?.property_info?.address ||
      "Báo cáo Thẩm định BĐS";
    return {
      module: "real-estate",
      title,
      conversationId: activeConversationId,
      analysisId: activeAnalysisId,
      report: report as unknown as Record<string, unknown>,
    };
  }, [activeAnalysisId, activeConversation?.title, activeConversationId, report]);

  useEffect(() => {
    onActiveReportChange?.(currentChatbotReport);
  }, [currentChatbotReport, onActiveReportChange]);

  useEffect(() => {
    return () => {
      onActiveReportChange?.(null);
    };
  }, [onActiveReportChange]);

  return (
    <WorkspaceShell
      activeNav="real-estate"
      title="Thẩm định BĐS"
      subtitle="Đọc sổ đỏ, hợp đồng đặt cọc, kiểm tra 5 nhóm pháp lý và đối chiếu nguồn quy hoạch công khai."
      breadcrumbCaseTitle={activeConversation?.title ?? null}
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      loadedCasesForSearch={commandCases}
      topbarActions={
        <>
          <button
            type="button"
            className="ws-btn ws-btn-ghost ws-btn-sm"
            onClick={() => setHistoryDrawerOpen(true)}
          >
            <ClockCounterClockwise size={16} weight="regular" aria-hidden="true" />
            <span>
              Lịch sử
              {session && conversations.length > 0
                ? ` (${conversations.length})`
                : ""}
            </span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => {
              if (onOpenChatbot) {
                onOpenChatbot(currentChatbotReport);
                return;
              }
              if (currentChatbotReport) {
                savePendingChatbotReport(currentChatbotReport);
                onNavigate(
                  buildChatbotReportUrl({
                    module: "real-estate",
                    conversationId: currentChatbotReport.conversationId,
                    analysisId: currentChatbotReport.analysisId,
                    title: currentChatbotReport.title,
                  })
                );
              } else {
                onNavigate("/chatbot");
              }
            }}
          >
            <ChatCircleDots size={15} weight="regular" aria-hidden="true" />
            <span>Hỏi AI</span>
          </button>
          {report && (
            <>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={handleExportJson}
              >
                <DownloadSimple size={15} weight="regular" aria-hidden="true" />
                <span>Tải JSON</span>
              </button>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={() => window.print()}
              >
                <Printer size={15} weight="regular" aria-hidden="true" />
                <span>In báo cáo</span>
              </button>
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                onClick={handleResetAll}
              >
                <Buildings size={15} weight="bold" aria-hidden="true" />
                <span>Thẩm định hồ sơ khác</span>
              </button>
            </>
          )}
        </>
      }
    >
      {!session && routeConversationId && (
        <div className="ws-callout is-accent" style={{ marginBottom: "16px" }}>
          <WarningCircle size={19} weight="fill" aria-hidden="true" />
          <div className="ws-callout-body">
            <strong>Hồ sơ BĐS này yêu cầu đăng nhập để mở lại.</strong>
            <span>
              Đăng nhập bằng tài khoản sở hữu hồ sơ để tải đúng báo cáo từ đường
              dẫn hiện tại.
            </span>
            <div className="ws-callout-actions">
              <button
                type="button"
                className="ws-btn ws-btn-primary ws-btn-sm"
                onClick={() => onOpenAuth("login")}
              >
                <SignIn size={15} weight="regular" aria-hidden="true" />
                <span>Đăng nhập để mở hồ sơ</span>
              </button>
            </div>
          </div>
        </div>
      )}

      <RealEstateConversationPanel
        session={session}
        conversationsCount={conversations.length}
        activeConversation={activeConversation}
        messages={messages}
        messagesLoading={messagesLoading}
        messagesLoadingMore={messagesLoadingMore}
        messagesError={messagesError}
        messagesNextPageToken={messagesNextPageToken}
        messagesExpanded={messagesExpanded}
        activeAnalysis={activeAnalysis}
        activeAnalysisId={activeAnalysisId}
        analysisLoading={analysisLoading}
        analysisError={analysisError}
        syncState={syncState}
        onOpenDrawer={() => setHistoryDrawerOpen(true)}
        onOpenAuth={onOpenAuth}
        onToggleMessages={() => setMessagesExpanded((prev) => !prev)}
        onDetachConversation={handleDetachConversation}
        onRefreshConversation={() => {
          if (activeConversation) {
            void openConversation(activeConversation);
          }
        }}
        onLoadMoreMessages={() => void handleLoadMoreMessages()}
        onSelectAnalysisId={(analysisId) => {
          if (activeConversationId) {
            void loadSavedAnalysis(activeConversationId, analysisId, {
              bypassCache: true,
              scrollToReport: true,
              syncUrl: true,
            });
          }
        }}
        onRetrySync={handleRetrySync}
        onDismissSync={() => setSyncState({ status: "idle" })}
      />

      <RealEstateHistoryDrawer
        open={historyDrawerOpen}
        session={session}
        conversations={conversations}
        activeConversationId={activeConversationId}
        loading={conversationsLoading}
        loadingMore={conversationsLoadingMore}
        creating={creatingConversation}
        error={conversationsError}
        nextPageToken={conversationsNextPageToken}
        onClose={() => setHistoryDrawerOpen(false)}
        onOpenAuth={onOpenAuth}
        onRefresh={() => void fetchConversations()}
        onLoadMore={() =>
          void fetchConversations({
            append: true,
            pageToken: conversationsNextPageToken,
          })
        }
        onCreateConversation={handleCreateConversation}
        onSelectConversation={(conv) =>
          void openConversation(conv, { closeDrawer: true, syncUrl: true })
        }
      />

      {/* Intake or Compact Source Bar */}
      {report && !intakeExpanded ? (
        <div className="wa-source-bar" aria-label="Tóm tắt tài liệu BĐS đang xem">
          <div className="wa-source-bar-copy">
            <strong>{docTypeLabel}</strong>
            <span>{report.page_count} trang đã phân tích</span>
          </div>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => setIntakeExpanded(true)}
          >
            <span>Mở lại khung tải tài liệu</span>
            <CaretDown size={14} weight="bold" aria-hidden="true" />
          </button>
        </div>
      ) : (
        <RealEstateIntakeForm
          queuedFiles={queuedFiles}
          totalBytes={totalBytes}
          isDragging={isDragging}
          fileInputRef={fileInputRef}
          includeWeb={includeWeb}
          onChangeIncludeWeb={setIncludeWeb}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onFileInputChange={handleFileInputChange}
          onMoveFile={handleMoveFile}
          onRemoveFile={handleRemoveFile}
          onClearFiles={handleClearFiles}
          busy={busy}
          error={error}
          hasReport={Boolean(report)}
          onCollapseIntake={() => setIntakeExpanded(false)}
          onSubmit={handleSubmit}
        />
      )}

      {/* Analysis Progress Pop-up with Mascot Dialogue */}
      <WorkspaceWaitingPanel
        open={busy}
        title="Đang thẩm định hồ sơ BĐS"
        steps={waitingSteps}
        onStopWaiting={handleStopWaiting}
      />

      {report && !busy && (
        <div
          ref={reportTopRef}
          className="wa-report-anchor"
          style={{ marginTop: intakeExpanded ? "24px" : "0" }}
        >
          <RealEstateReportView
            report={report}
            docTypeLabel={docTypeLabel}
            cashflowSummary={cashflowSummary}
            checkedItems={checkedItems}
            onToggleChecklist={toggleChecklistItem}
            onOpenCashflow={onOpenCashflow}
            formatFieldLabel={formatFieldLabel}
          />
        </div>
      )}
    </WorkspaceShell>
  );
}

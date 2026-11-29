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
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  Buildings,
  CaretDown,
  CaretUp,
  CheckCircle,
  CheckSquare,
  CloudArrowUp,
  Compass,
  DownloadSimple,
  FileImage,
  FilePdf,
  FileText,
  GlobeHemisphereEast,
  Info,
  ListChecks,
  MagnifyingGlass,
  MapPin,
  Printer,
  Scales,
  ShieldCheck,
  ShieldWarning,
  Sparkle,
  Square,
  Trash,
  Wallet,
  Warning,
  WarningCircle,
  WarningOctagon,
  X,
} from "@phosphor-icons/react";
import { AuthApiError, type AuthSession } from "../api/auth";
import { executeWithTokenRefresh } from "../api/cashflow";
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
  type CompanyVerificationResult,
  type RealEstateAnalysis,
  type RealEstateConversation,
  type RealEstateMessage,
  type RealEstateReport,
} from "../api/realEstate";
import { formatVnd } from "../data/content";
import { computeCashflowSummary } from "../utils/cashflow";
import type { AuthMode } from "./AuthView";
import {
  RealEstateConversationPanel,
  type HistorySyncState,
} from "./RealEstateConversationPanel";
import { RealEstateHistoryDrawer } from "./RealEstateHistoryDrawer";
import { WorkspaceShell } from "./WorkspaceShell";
import "./RealEstatePage.css";

interface RealEstatePageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onSessionUpdate: (session: AuthSession, notice?: string) => void;
  onLogout: () => void;
}

interface QueuedFile {
  id: string;
  file: File;
  previewUrl: string | null;
}

const DOCUMENT_TYPE_LABELS: Record<string, string> = {
  land_certificate: "Giấy chứng nhận quyền sử dụng đất (Sổ đỏ / Sổ hồng)",
  deposit_contract: "Hợp đồng đặt cọc",
  sale_contract: "Hợp đồng mua bán / chuyển nhượng",
  project_document: "Hồ sơ dự án bất động sản",
  other: "Hồ sơ bất động sản khác",
};

const VERDICT_META: Record<
  string,
  {
    tone: "safe" | "medium" | "high" | "critical";
    badge: string;
    headline: string;
    summary: string;
  }
> = {
  SAFE: {
    tone: "safe",
    badge: "Mức rủi ro thấp",
    headline: "Chưa phát hiện dấu hiệu rủi ro rõ rệt trong nội dung đã đọc",
    summary:
      "Bộ quy tắc kiểm tra tự động chưa ghi nhận vi phạm trọng yếu. Bạn vẫn cần hoàn tất danh mục xác minh thực tế trước khi đặt cọc.",
  },
  MEDIUM: {
    tone: "medium",
    badge: "Cần kiểm tra bổ sung",
    headline: "Hồ sơ có điểm cần làm rõ trước khi xuống tiền",
    summary:
      "Phát hiện một số mục thiếu thông tin hoặc cần kiểm chứng thêm. Nên đối chiếu bản gốc và bổ sung điều khoản rõ ràng trước khi ký.",
  },
  HIGH: {
    tone: "high",
    badge: "Rủi ro cao",
    headline: "Phát hiện nhiều dấu hiệu rủi ro cao trên hồ sơ",
    summary:
      "Hồ sơ xuất hiện điều khoản bất lợi hoặc dữ kiện pháp lý đáng lo ngại. Không nên đặt cọc khi chưa xác minh độc lập.",
  },
  CRITICAL: {
    tone: "critical",
    badge: "Rủi ro nghiêm trọng",
    headline: "Cảnh báo rủi ro nghiêm trọng: nên tạm dừng giao dịch",
    summary:
      "Phát hiện mâu thuẫn cốt lõi hoặc cảnh báo lừa đảo nghiêm trọng. Khuyến nghị tạm dừng chuyển tiền và kiểm chứng tại cơ quan chức năng.",
  },
};

const SEVERITY_META: Record<
  string,
  { label: string; tone: "low" | "medium" | "high" | "critical" }
> = {
  critical: { label: "Nghiêm trọng", tone: "critical" },
  high: { label: "Cao", tone: "high" },
  medium: { label: "Trung bình", tone: "medium" },
  low: { label: "Lưu ý", tone: "low" },
};

const LEGAL_STATUS_FIELDS = [
  { key: "ownership_verified", label: "Chủ sử dụng / Quyền sở hữu" },
  { key: "mortgage_status", label: "Tình trạng thế chấp" },
  { key: "dispute_status", label: "Tình trạng tranh chấp / kê biên" },
  { key: "planning_status", label: "Quy hoạch thửa đất" },
  { key: "transfer_eligibility", label: "Điều kiện chuyển nhượng" },
] as const;

const LEGAL_STATUS_META: Record<
  string,
  { label: string; tone: "safe" | "medium" | "high" | "neutral" }
> = {
  verified: { label: "Đã xác nhận", tone: "safe" },
  warning: { label: "Cảnh báo trong hồ sơ", tone: "high" },
  unknown: { label: "Chưa rõ / Mâu thuẫn", tone: "medium" },
  not_checked: { label: "Cần xác minh thực tế", tone: "neutral" },
};

const PLANNING_STATUS_META: Record<
  string,
  {
    tone: "safe" | "info" | "medium" | "neutral";
    shortLabel: string;
    description: string;
  }
> = {
  decision_reference_matched: {
    tone: "safe",
    shortLabel: "Khớp quyết định",
    description:
      "Tìm thấy nguồn chính thức khớp số quyết định, ngày ban hành và tên dự án ghi trong hồ sơ. Hãy xác nhận thêm phạm vi áp dụng cho đúng thửa đất.",
  },
  sources_found: {
    tone: "info",
    shortLabel: "Có nguồn tham khảo",
    description:
      "Tìm được nguồn thông tin quy hoạch để đối chiếu. Cần kiểm tra trực tiếp ranh giới và số tờ/số thửa của bất động sản.",
  },
  no_sources: {
    tone: "medium",
    shortLabel: "Chưa có nguồn",
    description:
      "Chưa tìm được nguồn quy hoạch phù hợp trên web. Tình trạng quy hoạch của thửa đất vẫn cần xác minh tại cơ quan địa phương.",
  },
  missing_location: {
    tone: "neutral",
    shortLabel: "Thiếu địa chỉ",
    description:
      "Chưa đọc đủ địa chỉ thửa đất hoặc thông tin quyết định quy hoạch để thực hiện tra cứu.",
  },
  unavailable: {
    tone: "medium",
    shortLabel: "Tra cứu gián đoạn",
    description:
      "Dịch vụ tra cứu quy hoạch đang tạm gián đoạn. Kết quả trích xuất hồ sơ và đánh giá rủi ro vẫn đầy đủ.",
  },
  disabled: {
    tone: "neutral",
    shortLabel: "Đã tắt tra cứu",
    description:
      "Bạn đã tắt tùy chọn tra cứu quy hoạch và xác minh doanh nghiệp trực tuyến cho lượt rà soát này.",
  },
};

const COMPANY_EXISTS_META: Record<
  string,
  { label: string; tone: "safe" | "medium" | "high" | "neutral" }
> = {
  active: { label: "Đang hoạt động", tone: "safe" },
  inactive: { label: "Ngừng hoạt động / Giải thể", tone: "high" },
  mismatch: { label: "Sai lệch MST & Tên DN", tone: "high" },
  not_found: { label: "Không tìm thấy công khai", tone: "medium" },
  unknown: { label: "Chưa xác định", tone: "neutral" },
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

const SUPPORTED_GUIDE = [
  {
    title: "Sổ đỏ / Sổ hồng (GCN)",
    detail: "Đọc số tờ, số thửa, diện tích, tỷ lệ đất ở, thời hạn sử dụng & tọa độ VN2000.",
  },
  {
    title: "Hợp đồng đặt cọc",
    detail: "Kiểm tra tỷ lệ cọc > 30%, hạn thanh toán trước công chứng, điều khoản phạt cọc.",
  },
  {
    title: "Hợp đồng mua bán / chuyển nhượng",
    detail: "Rà soát thông tin chủ sử dụng, mâu thuẫn dữ kiện giữa các trang và nghĩa vụ pháp lý.",
  },
  {
    title: "Hồ sơ dự án",
    detail: "Đối chiếu số quyết định quy hoạch chính thức và kiểm tra pháp nhân chủ đầu tư.",
  },
];

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function safeUrl(value: string): string | undefined {
  try {
    const parsed = new URL(value);
    if (
      (parsed.protocol === "http:" || parsed.protocol === "https:") &&
      !parsed.username &&
      !parsed.password
    ) {
      return parsed.href;
    }
  } catch {
    return undefined;
  }
  return undefined;
}

function getHostname(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

function isOfficialDomain(url: string): boolean {
  const host = getHostname(url).toLowerCase();
  return (
    host === "chinhphu.vn" ||
    host.endsWith(".gov.vn") ||
    host.endsWith(".chinhphu.vn")
  );
}

function formatFieldLabel(key: string): string {
  return FIELD_LABELS[key] ?? key;
}

function formatNumber(value: number): string {
  return value.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
}

function makeFileId(file: File): string {
  return `${file.name}-${file.size}-${file.lastModified}-${Math.random().toString(36).slice(2, 8)}`;
}

function createQueuedFile(file: File): QueuedFile {
  const isImage =
    file.type.startsWith("image/") ||
    /\.(png|jpe?g)$/i.test(file.name);
  return {
    id: makeFileId(file),
    file,
    previewUrl: isImage ? URL.createObjectURL(file) : null,
  };
}

function describeHistoryError(err: unknown, fallback: string): string {
  if (err instanceof AuthApiError) {
    if (err.status === 404) {
      return "Không tìm thấy hội thoại hoặc báo cáo phân tích này trên hệ thống.";
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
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
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onSessionUpdate,
  onLogout,
}: RealEstatePageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const reportTopRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const historyListAbortRef = useRef<AbortController | null>(null);
  const conversationAbortRef = useRef<AbortController | null>(null);
  const analysisAbortRef = useRef<AbortController | null>(null);
  const syncAbortRef = useRef<AbortController | null>(null);
  const queuedRef = useRef<QueuedFile[]>([]);
  const mountedRef = useRef(true);
  const sessionRef = useRef<AuthSession | null>(session);
  const activeConversationIdRef = useRef<string | null>(null);
  const localSessionReportsRef = useRef<Map<string, RealEstateReport>>(new Map());
  const analysisCacheRef = useRef<Map<string, RealEstateAnalysis>>(new Map());
  const pendingSyncRef = useRef<{
    report: RealEstateReport;
    title: string;
    conversationId?: string;
    analysisId?: string;
  } | null>(null);

  const [queuedFiles, setQueuedFiles] = useState<QueuedFile[]>([]);
  const [includeWeb, setIncludeWeb] = useState(true);
  const [isDragging, setIsDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progressStage, setProgressStage] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<RealEstateReport | null>(null);
  const [intakeExpanded, setIntakeExpanded] = useState(false);
  const [checkedItems, setCheckedItems] = useState<Record<string, boolean>>({});
  const [showCoordinates, setShowCoordinates] = useState(false);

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
    document.title = "Thẩm định Bất động sản - ScamShield Financial Intelligence";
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

  useEffect(() => {
    if (!busy) {
      setProgressStage(0);
      return;
    }
    setProgressStage(1);
    const t1 = window.setTimeout(() => setProgressStage(2), 4500);
    const t2 = window.setTimeout(() => setProgressStage(3), 11000);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [busy]);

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

  // Background-fetch conversation history when user is logged in (never blocks intake/analyze)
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
          describeHistoryError(
            err,
            "Không thể tải danh sách hội thoại bất động sản lúc này."
          )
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
    // Reset user-scoped history state whenever account signs out or switches
    historyListAbortRef.current?.abort();
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    syncAbortRef.current?.abort();
    localSessionReportsRef.current.clear();
    analysisCacheRef.current.clear();
    pendingSyncRef.current = null;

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

  // Load a single saved analysis via GET /api/real-estate/conversations/{id}/analyses/{analysis_id}
  const loadSavedAnalysis = useCallback(
    async (
      conversationId: string,
      analysisId: string,
      options?: { bypassCache?: boolean; scrollToReport?: boolean }
    ) => {
      const activeSession = sessionRef.current;
      if (!activeSession) return;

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
          setShowCoordinates(false);
          if (options?.scrollToReport) {
            window.requestAnimationFrame(() => {
              reportTopRef.current?.scrollIntoView({
                behavior: "smooth",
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
          setShowCoordinates(false);
          if (options?.scrollToReport) {
            window.requestAnimationFrame(() => {
              reportTopRef.current?.scrollIntoView({
                behavior: "smooth",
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
            "Không thể tải báo cáo phân tích đã lưu trong hội thoại này."
          )
        );
      } finally {
        if (mountedRef.current && analysisAbortRef.current === controller) {
          setAnalysisLoading(false);
          analysisAbortRef.current = null;
        }
      }
    },
    [runAuthedHistoryCall]
  );

  // Open a conversation from history: loads GET .../messages and (if present) GET .../analyses/{analysis_id}
  const openConversation = useCallback(
    async (
      conversation: RealEstateConversation,
      options?: { closeDrawer?: boolean }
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
        conversation.active_analysis_id || conversation.latest_analysis_id;

      // Immediately restore any in-session report if there is no persisted analysis yet
      const inSessionReport = localSessionReportsRef.current.get(
        conversation.id
      );
      if (!targetAnalysisId) {
        setReport(inSessionReport ?? null);
        setCheckedItems({});
        setShowCoordinates(false);
      }

      // Kick off analysis fetch in parallel with messages if the conversation already points to one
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
        setMessagesExpanded(data.items.length > 0);

        // Fallback: if conversation metadata didn't carry latest_analysis_id, check message analysis_ids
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
            "Không thể tải lịch sử tin nhắn của hội thoại này."
          )
        );
      } finally {
        if (mountedRef.current && conversationAbortRef.current === controller) {
          setMessagesLoading(false);
          conversationAbortRef.current = null;
        }
      }
    },
    [loadSavedAnalysis, runAuthedHistoryCall]
  );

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
        describeHistoryError(err, "Không thể tải thêm tin nhắn cũ hơn.")
      );
    } finally {
      if (mountedRef.current) {
        setMessagesLoadingMore(false);
      }
    }
  };

  // Manual creation from drawer: POST /api/real-estate/conversations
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
      setShowCoordinates(false);
      setHistoryDrawerOpen(false);
      setSyncState({
        status: "synced",
        message: "Đã tạo hội thoại mới trên Firebase",
        conversationId: created.id,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tạo hội thoại mới lúc này.")
      );
    } finally {
      if (mountedRef.current) {
        setCreatingConversation(false);
      }
    }
  };

  // Reconcile backend BackgroundTasks persistence (Conversation + Messages + Analyses) without blocking UI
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

      // Show optimistic conversation entry immediately so the context bar reflects the saved session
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
        message: "Đang lưu lịch sử & báo cáo lên Firebase...",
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
          // Retry while backend BackgroundTasks finishes writing to Firestore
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

        // Refresh real Firestore conversations & messages in the background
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
            // Keep existing optimistic state silently
          }
        })();

        setSyncState({
          status: "synced",
          message: "Đã lưu hội thoại & báo cáo lên Firebase",
          conversationId,
        });
        return;
      }

      // Never disrupt or clear the displayed report; show a quiet retryable badge
      const isNotFound =
        lastError instanceof AuthApiError && lastError.status === 404;
      setSyncState({
        status: "error",
        message: isNotFound
          ? "Chưa xác nhận được báo cáo trên Firebase (kiểm tra cấu hình ADC/Firestore ở backend). Báo cáo bên dưới vẫn đầy đủ."
          : describeHistoryError(
              lastError,
              "Chưa xác nhận đồng bộ lịch sử lên Firebase (báo cáo bên dưới vẫn đầy đủ)."
            ),
        canRetry: true,
      });
    },
    [runAuthedHistoryCall]
  );

  // Fallback when backend /analyze did not return persistence headers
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
        message: "Đang lưu phiên vào lịch sử Firebase...",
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
        setSyncState({
          status: "synced",
          message: "Đã lưu phiên vào lịch sử Firebase",
          conversationId: created.id,
        });
      } catch (err) {
        if (!mountedRef.current) return;
        setSyncState({
          status: "error",
          message: describeHistoryError(
            err,
            "Chưa đồng bộ được lịch sử lên Firebase (báo cáo bên dưới vẫn đầy đủ)."
          ),
          canRetry: true,
        });
      }
    },
    [runAuthedHistoryCall]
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
    setShowCoordinates(false);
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

    const nextCount = queuedFiles.length + incoming.length;
    if (nextCount > MAX_REAL_ESTATE_FILES) {
      setError(
        `Tối đa ${MAX_REAL_ESTATE_FILES} tệp/trang mỗi lần thẩm định (hiện đang có ${queuedFiles.length} tệp).`
      );
      return;
    }

    const incomingBytes = incoming.reduce((sum, file) => sum + file.size, 0);
    if (totalBytes + incomingBytes > MAX_REAL_ESTATE_BYTES) {
      setError("Tổng dung lượng hồ sơ không được vượt quá 20 MB.");
      return;
    }

    const nextQueued = incoming.map(createQueuedFile);
    setQueuedFiles((prev) => [...prev, ...nextQueued]);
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
    const dropped = Array.from(event.dataTransfer.files ?? []);
    appendFiles(dropped);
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
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const handleCancelAnalyze = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setBusy(false);
    setError("Đã hủy lượt thẩm định hồ sơ.");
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
    setShowCoordinates(false);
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

      // 1. Render analysis results to the user IMMEDIATELY without waiting on Firebase
      setReport(result);
      setBusy(false);
      if (abortRef.current === controller) {
        abortRef.current = null;
      }

      // 2. Scroll to report and ONLY AFTER paint, reconcile Firebase history asynchronously
      window.requestAnimationFrame(() => {
        reportTopRef.current?.scrollIntoView({
          behavior: "smooth",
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

  const verdictMeta = report
    ? VERDICT_META[report.risk.verdict] ?? {
        tone: "medium" as const,
        badge: report.risk.verdict,
        headline: "Đã hoàn tất rà soát hồ sơ bất động sản",
        summary: "Xem chi tiết các dữ kiện trích xuất và mục cần xác minh bên dưới.",
      }
    : null;

  const planningMeta = report
    ? PLANNING_STATUS_META[report.planning.status] ?? {
        tone: "neutral" as const,
        shortLabel: report.planning.status,
        description: "Trạng thái tra cứu quy hoạch chưa xác định.",
      }
    : null;

  const completedChecklistCount = report
    ? report.verification_checklist.filter((item) => checkedItems[item]).length
    : 0;

  const sizePct = Math.min(100, (totalBytes / MAX_REAL_ESTATE_BYTES) * 100);

  return (
    <WorkspaceShell
      activeNav="real-estate"
      title="Thẩm định hồ sơ bất động sản"
      subtitle="Đọc sổ đỏ, hợp đồng đặt cọc đa trang, kiểm tra 5 hạng mục pháp lý và đối chiếu nguồn quy hoạch chính thức"
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      topbarActions={
        report ? (
          <div className="re-topbar-tools">
            <button
              type="button"
              className="dash-home-link"
              onClick={handleExportJson}
              title="Tải xuống báo cáo định dạng JSON"
            >
              <DownloadSimple size={16} weight="bold" aria-hidden="true" />
              <span>Xuất JSON</span>
            </button>
            <button
              type="button"
              className="dash-home-link"
              onClick={() => window.print()}
              title="In hoặc lưu báo cáo PDF"
            >
              <Printer size={16} weight="bold" aria-hidden="true" />
              <span>In báo cáo</span>
            </button>
            <button
              type="button"
              className="btn btn-primary btn-sm dash-new-check-btn"
              onClick={handleResetAll}
            >
              <CloudArrowUp size={16} weight="bold" aria-hidden="true" />
              <span>Thẩm định hồ sơ khác</span>
            </button>
          </div>
        ) : undefined
      }
    >
      {/* Non-blocking Conversation History Context & Messages Bar */}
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
        onLoadMoreMessages={() => {
          void handleLoadMoreMessages();
        }}
        onSelectAnalysisId={(analysisId) => {
          if (activeConversation) {
            void loadSavedAnalysis(activeConversation.id, analysisId, {
              bypassCache: activeAnalysis?.status === "processing",
              scrollToReport: true,
            });
          }
        }}
        onRetrySync={handleRetrySync}
        onDismissSync={() => setSyncState({ status: "idle" })}
      />

      {/* Adaptive Document Workbench: Collapses into Compact Source Bar when report is ready */}
      {report && !intakeExpanded ? (
        <div className="re-source-bar" aria-label="Tóm tắt hồ sơ bất động sản đang xem">
          <div className="re-source-bar-left">
            <span className="re-source-bar-icon" aria-hidden="true">
              <Buildings size={18} weight="duotone" />
            </span>
            <div className="re-source-bar-copy">
              <strong>
                {DOCUMENT_TYPE_LABELS[report.document.document_type] ??
                  report.document.document_type}
              </strong>
              <span>
                {report.page_count} trang đã phân tích
                {report.document.property_info.address
                  ? `, ${report.document.property_info.address}`
                  : ""}
              </span>
            </div>
          </div>
          <div className="re-source-bar-actions">
            <button
              type="button"
              className="re-context-btn"
              onClick={() => setIntakeExpanded(true)}
            >
              <span>Mở lại khung tải hồ sơ</span>
              <CaretDown size={14} weight="bold" aria-hidden="true" />
            </button>
          </div>
        </div>
      ) : (
        <section
          className="re-intake-workbench"
          aria-labelledby="re-upload-heading"
        >
          <form className="re-upload-card" onSubmit={handleSubmit}>
            <div className="re-card-header">
              <div className="re-card-title-group">
                <h2 id="re-upload-heading" className="re-card-title">
                  Tải hồ sơ bất động sản theo đúng thứ tự trang
                </h2>
                <p className="re-card-lead">
                  Hỗ trợ bản scan PDF hoặc ảnh chụp rõ nét của sổ đỏ, hợp đồng đặt cọc, hợp đồng chuyển nhượng và hồ sơ dự án.
                </p>
              </div>
              <div className="re-source-bar-actions">
                {queuedFiles.length > 0 && !busy && (
                  <button
                    type="button"
                    className="re-text-danger-btn"
                    onClick={handleClearFiles}
                  >
                    <Trash size={15} weight="bold" aria-hidden="true" />
                    <span>Xóa tất cả</span>
                  </button>
                )}
                {report && (
                  <button
                    type="button"
                    className="re-context-btn"
                    onClick={() => setIntakeExpanded(false)}
                  >
                    <span>Thu gọn</span>
                    <CaretUp size={14} weight="bold" aria-hidden="true" />
                  </button>
                )}
              </div>
            </div>

            {/* Integrated 4-Column Supported Document Scope Strip */}
            <div
              className="re-scope-strip is-four"
              aria-label="Các loại hồ sơ bất động sản hỗ trợ"
            >
              {SUPPORTED_GUIDE.map((item) => (
                <div key={item.title} className="re-scope-item">
                  <strong>{item.title}</strong>
                  <p>{item.detail}</p>
                </div>
              ))}
            </div>

            <div
              className={`re-dropzone ${isDragging ? "is-dragging" : ""} ${
                busy ? "is-disabled" : ""
              }`}
              onDragOver={handleDragOver}
              onDragLeave={handleDragLeave}
              onDrop={handleDrop}
              onClick={() => {
                if (!busy) fileInputRef.current?.click();
              }}
              role="button"
              tabIndex={busy ? -1 : 0}
              aria-label="Chọn hoặc kéo thả tệp PDF, PNG, JPEG để thẩm định"
              onKeyDown={(event) => {
                if (!busy && (event.key === "Enter" || event.key === " ")) {
                  event.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
            >
              <input
                ref={fileInputRef}
                id="re-file-input"
                type="file"
                className="re-sr-input"
                accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
                multiple
                disabled={busy}
                onChange={handleFileInputChange}
              />
              <span className="re-dropzone-icon" aria-hidden="true">
                <CloudArrowUp size={28} weight="duotone" />
              </span>
              <div className="re-dropzone-copy">
                <strong>
                  Kéo thả hồ sơ vào đây hoặc nhấn để chọn tệp từ thiết bị
                </strong>
                <span>
                  Hỗ trợ PDF, PNG, JPEG. Tối đa {MAX_REAL_ESTATE_FILES} trang,
                  tổng dung lượng không quá 20 MB.
                </span>
              </div>
            </div>

            {/* Quota Bar */}
            {queuedFiles.length > 0 && (
              <div className="re-quota-bar" aria-label="Hạn mức tệp tải lên">
                <div className="re-quota-row">
                  <span>
                    Đã chọn{" "}
                    <strong>
                      {queuedFiles.length}/{MAX_REAL_ESTATE_FILES}
                    </strong>{" "}
                    tệp
                  </span>
                  <span>
                    Dung lượng:{" "}
                    <strong>{formatFileSize(totalBytes)}</strong> / 20 MB
                  </span>
                </div>
                <div className="re-quota-track" aria-hidden="true">
                  <div
                    className={`re-quota-fill ${sizePct > 85 ? "is-near-limit" : ""}`}
                    style={{ width: `${sizePct}%` }}
                  />
                </div>
              </div>
            )}

            {/* Ordered File List */}
            {queuedFiles.length > 0 && (
              <div className="re-queue-wrap">
                <div className="re-queue-head">
                  <span>Thứ tự trang sẽ gửi lên AI phân tích</span>
                  <small>Dùng mũi tên để sắp xếp đúng thứ tự Trang 1 đến N</small>
                </div>
                <ol className="re-file-queue">
                  {queuedFiles.map((item, index) => {
                    const isPdf =
                      item.file.type === "application/pdf" ||
                      item.file.name.toLowerCase().endsWith(".pdf");
                    return (
                      <li key={item.id} className="re-file-row">
                        <span className="re-file-order" aria-label={`Thứ tự ${index + 1}`}>
                          {index + 1}.
                        </span>

                        <div className="re-file-thumb" aria-hidden="true">
                          {item.previewUrl ? (
                            <img src={item.previewUrl} alt="" />
                          ) : isPdf ? (
                            <FilePdf size={22} weight="duotone" />
                          ) : (
                            <FileImage size={22} weight="duotone" />
                          )}
                        </div>

                        <div className="re-file-meta">
                          <strong title={item.file.name}>{item.file.name}</strong>
                          <span>
                            {isPdf ? "PDF" : "Ảnh"} ({formatFileSize(item.file.size)})
                          </span>
                        </div>

                        <div className="re-file-actions">
                          <button
                            type="button"
                            className="re-icon-btn"
                            disabled={busy || index === 0}
                            aria-label={`Đưa ${item.file.name} lên trước`}
                            title="Đưa lên trước"
                            onClick={() => handleMoveFile(index, -1)}
                          >
                            <ArrowUp size={15} weight="bold" />
                          </button>
                          <button
                            type="button"
                            className="re-icon-btn"
                            disabled={busy || index === queuedFiles.length - 1}
                            aria-label={`Đưa ${item.file.name} xuống sau`}
                            title="Đưa xuống sau"
                            onClick={() => handleMoveFile(index, 1)}
                          >
                            <ArrowDown size={15} weight="bold" />
                          </button>
                          <button
                            type="button"
                            className="re-icon-btn is-danger"
                            disabled={busy}
                            aria-label={`Xóa ${item.file.name}`}
                            title="Xóa tệp"
                            onClick={() => handleRemoveFile(item.id)}
                          >
                            <X size={15} weight="bold" />
                          </button>
                        </div>
                      </li>
                    );
                  })}
                </ol>
              </div>
            )}

            {/* Options & Privacy */}
            <div className="re-options-box">
              <label className="re-checkbox-row">
                <input
                  type="checkbox"
                  checked={includeWeb}
                  disabled={busy}
                  onChange={(event) => setIncludeWeb(event.target.checked)}
                />
                <span className="re-checkbox-copy">
                  <strong>
                    Tra cứu quy hoạch chính thức &amp; xác minh pháp nhân trên web
                  </strong>
                  <small>
                    Hệ thống chỉ gửi địa chỉ, số tờ/số thửa, số quyết định quy
                    hoạch hoặc tên doanh nghiệp, không đưa tên chủ sở hữu cá nhân
                    vào truy vấn quy hoạch.
                  </small>
                </span>
              </label>

              <p className="re-privacy-note">
                <Info size={16} weight="fill" aria-hidden="true" />
                <span>
                  Hồ sơ được xử lý tạm thời và tự động xóa khỏi máy chủ ngay sau
                  khi trả kết quả. Khuyến nghị che số CCCD hoặc dữ liệu nhạy cảm
                  không cần thiết trước khi tải lên.
                </span>
              </p>
            </div>

            {error && (
              <div className="re-error-banner" role="alert">
                <WarningCircle size={19} weight="fill" aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            <div className="re-submit-row">
              <div className="re-submit-group">
                <button
                  type="submit"
                  className="btn btn-primary re-submit-btn"
                  disabled={busy || queuedFiles.length === 0}
                >
                  <MagnifyingGlass size={18} weight="bold" aria-hidden="true" />
                  <span>
                    {busy
                      ? "Đang thẩm định hồ sơ..."
                      : queuedFiles.length > 0
                        ? `Bắt đầu thẩm định (${queuedFiles.length} tệp)`
                        : "Bắt đầu thẩm định hồ sơ"}
                  </span>
                </button>

                {busy && (
                  <button
                    type="button"
                    className="btn btn-secondary re-cancel-btn"
                    onClick={handleCancelAnalyze}
                  >
                    <X size={16} weight="bold" aria-hidden="true" />
                    <span>Hủy phân tích</span>
                  </button>
                )}
              </div>

              <p className="re-caution-inline">
                <ShieldCheck size={16} weight="duotone" aria-hidden="true" />
                <span>
                  Kết quả AI hỗ trợ rà soát sớm, không thay thế xác nhận tại Văn phòng Đăng ký đất đai hay công chứng viên.
                </span>
              </p>
            </div>
          </form>

          {/* Light Editorial Stepper + Report Skeleton Shimmer while Processing */}
          {busy && (
            <div className="re-progress-shell" role="status" aria-live="polite">
              <div className="re-progress-box">
                <div className="re-progress-head">
                  <span>Hệ thống đang thẩm định hồ sơ bất động sản</span>
                  <span className="re-progress-pulse">
                    <span className="re-spinner-tiny" aria-hidden="true" />
                    <span>Bước {Math.max(1, progressStage)}/3</span>
                  </span>
                </div>
                <ol className="re-progress-steps">
                  <li
                    className={
                      progressStage > 1
                        ? "is-done"
                        : progressStage === 1
                          ? "is-active"
                          : ""
                    }
                  >
                    <span className="re-progress-indicator" aria-hidden="true">
                      {progressStage > 1 ? "✓" : "1"}
                    </span>
                    <p>Đọc nội dung tài liệu và trích xuất dữ kiện thửa đất, giao dịch</p>
                  </li>
                  <li
                    className={
                      progressStage > 2
                        ? "is-done"
                        : progressStage === 2
                          ? "is-active"
                          : ""
                    }
                  >
                    <span className="re-progress-indicator" aria-hidden="true">
                      {progressStage > 2 ? "✓" : "2"}
                    </span>
                    <p>Kiểm định bộ quy tắc pháp lý, tiền cọc và điều khoản chuyển nhượng</p>
                  </li>
                  <li className={progressStage >= 3 ? "is-active" : ""}>
                    <span className="re-progress-indicator" aria-hidden="true">
                      3
                    </span>
                    <p>
                      {includeWeb
                        ? "Đối chiếu nguồn quy hoạch chính thức và xác minh pháp nhân"
                        : "Tổng hợp điểm rủi ro và danh mục xác minh trước khi đặt cọc"}
                    </p>
                  </li>
                </ol>
              </div>

              <div className="re-skeleton-report" aria-hidden="true">
                <div className="re-skeleton-banner" />
                <div className="re-skeleton-cols">
                  <div className="re-skeleton-panel" />
                  <div className="re-skeleton-panel" />
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {/* Report Results */}
      {report && verdictMeta && planningMeta && (
        <div ref={reportTopRef} className="re-report-shell">
          {/* 1. Executive Risk Summary Banner */}
          <section
            id="re-sec-overview"
            className={`re-hero-verdict is-${verdictMeta.tone}`}
            aria-labelledby="re-verdict-heading"
          >
            <div className="re-verdict-top">
              <div className="re-verdict-copy">
                <div className="re-verdict-pills">
                  <span className={`re-verdict-pill is-${verdictMeta.tone}`}>
                    {verdictMeta.tone === "safe" ? (
                      <CheckCircle size={15} weight="fill" aria-hidden="true" />
                    ) : verdictMeta.tone === "critical" ||
                      verdictMeta.tone === "high" ? (
                      <WarningOctagon size={15} weight="fill" aria-hidden="true" />
                    ) : (
                      <Warning size={15} weight="fill" aria-hidden="true" />
                    )}
                    <span>{verdictMeta.badge}</span>
                  </span>
                  <span className="re-doc-pill">
                    <FileText size={14} weight="bold" aria-hidden="true" />
                    <span>
                      {DOCUMENT_TYPE_LABELS[report.document.document_type] ??
                        report.document.document_type}
                    </span>
                  </span>
                  <span className="re-doc-pill">
                    <span>{report.page_count} trang đã phân tích</span>
                  </span>
                </div>

                <h2 id="re-verdict-heading" className="re-verdict-title">
                  {verdictMeta.headline}
                </h2>
                <p className="re-verdict-summary">{verdictMeta.summary}</p>
              </div>

              <div
                className={`re-score-box is-${verdictMeta.tone}`}
                aria-label={`Điểm rủi ro ${report.risk.risk_score} trên 100`}
              >
                <span className="re-score-label">Điểm rủi ro tổng hợp</span>
                <div className="re-score-value">
                  <strong>{report.risk.risk_score}</strong>
                  <span>/ 100</span>
                </div>
                <div className="re-score-line" aria-hidden="true">
                  <div
                    className={`re-score-line-fill is-${verdictMeta.tone}`}
                    style={{
                      width: `${Math.min(100, Math.max(4, report.risk.risk_score))}%`,
                    }}
                  />
                </div>
                <div className="re-score-scale" aria-hidden="true">
                  <span>0 (An toàn)</span>
                  <span>100 (Nghiêm trọng)</span>
                </div>
              </div>
            </div>

            <dl className="re-kpi-strip">
              <div className="re-kpi-item">
                <dt>Quy tắc kích hoạt</dt>
                <dd
                  className={
                    report.risk.triggered_rules.length > 0
                      ? "is-warn"
                      : "is-positive"
                  }
                >
                  {report.risk.triggered_rules.length} quy tắc
                </dd>
                <span className="re-kpi-note">
                  {
                    report.risk.triggered_rules.filter(
                      (r) => r.severity === "high" || r.severity === "critical"
                    ).length
                  }{" "}
                  mức cao / nghiêm trọng
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Phát hiện từ AI đọc hồ sơ</dt>
                <dd>{report.risk.llm_risk_findings.length} mục</dd>
                <span className="re-kpi-note">
                  Trích dẫn theo trang và câu chữ gốc
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Đối chiếu quy hoạch</dt>
                <dd
                  className={
                    planningMeta.tone === "safe"
                      ? "is-positive"
                      : planningMeta.tone === "medium"
                        ? "is-warn"
                        : ""
                  }
                >
                  {planningMeta.shortLabel}
                </dd>
                <span className="re-kpi-note">
                  {report.planning.sources.length} nguồn thu thập
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Mục cần xác minh</dt>
                <dd>
                  {completedChecklistCount}/{report.verification_checklist.length}
                </dd>
                <span className="re-kpi-note">
                  {report.document.missing_information.length} trường còn thiếu
                </span>
              </div>
            </dl>
          </section>

          {/* Optional Personal Cashflow Cross-Check */}
          {cashflowSummary &&
            (typeof report.document.investment_info.deposit_vnd === "number" ||
              typeof report.document.investment_info.asking_price_vnd ===
                "number") && (
              <CashflowCrossCheck
                depositVnd={report.document.investment_info.deposit_vnd}
                askingPriceVnd={report.document.investment_info.asking_price_vnd}
                suggestedMaxInvestment={cashflowSummary.suggestedMaxInvestment}
                liquidity={session!.account.PersonalCashflow!.liquidity}
                onOpenCashflow={onOpenCashflow}
              />
            )}

          {/* Report Anchor Navigation */}
          <nav className="re-anchor-bar" aria-label="Điều hướng nhanh trong báo cáo">
            <a href="#re-sec-risks" className="re-anchor-link">
              Cảnh báo rủi ro ({report.risk.triggered_rules.length + report.risk.llm_risk_findings.length})
            </a>
            <a href="#re-sec-extracted" className="re-anchor-link">
              Dữ kiện hồ sơ
            </a>
            <a href="#re-sec-legal" className="re-anchor-link">
              Pháp lý &amp; Quy hoạch
            </a>
            <a href="#re-sec-checklist" className="re-anchor-link">
              Checklist xác minh ({completedChecklistCount}/{report.verification_checklist.length})
            </a>
          </nav>

          {/* Main 2-Column Report Grid */}
          <div className="re-report-grid">
            {/* LEFT COLUMN: Risk Findings & Extracted Data */}
            <div className="re-report-main">
              {/* Panel A: Triggered Rules + LLM Risk Findings */}
              <section
                id="re-sec-risks"
                className="dash-panel"
                aria-labelledby="re-risks-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <ShieldWarning
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="re-risks-title" className="dash-panel-title">
                      Cảnh báo rủi ro &amp; Quy tắc kích hoạt
                    </h2>
                  </div>
                  <span className="dash-panel-tag">
                    {report.risk.triggered_rules.length} quy tắc ·{" "}
                    {report.risk.llm_risk_findings.length} phát hiện AI
                  </span>
                </div>

                <div className="re-panel-body">
                  {/* Deterministic Rules */}
                  <div className="re-subblock">
                    <h3 className="re-subblock-title">
                      <Scales size={16} weight="bold" aria-hidden="true" />
                      <span>Bộ quy tắc kiểm định pháp lý &amp; giao dịch</span>
                    </h3>

                    {report.risk.triggered_rules.length === 0 ? (
                      <div className="re-empty-safe">
                        <CheckCircle size={20} weight="fill" aria-hidden="true" />
                        <p>
                          Không có quy tắc rủi ro tự động nào bị kích hoạt trên
                          các trường dữ liệu đã trích xuất.
                        </p>
                      </div>
                    ) : (
                      <ul className="re-rule-list">
                        {report.risk.triggered_rules.map((rule) => {
                          const sev = SEVERITY_META[
                            rule.severity.toLowerCase()
                          ] ?? { label: rule.severity, tone: "medium" as const };
                          return (
                            <li
                              key={rule.rule_id}
                              className={`re-rule-card is-${sev.tone}`}
                            >
                              <div className="re-rule-top">
                                <span className="re-rule-id">{rule.rule_id}</span>
                                <span className={`re-sev-badge is-${sev.tone}`}>
                                  {sev.label}
                                </span>
                              </div>
                              <h4 className="re-rule-title">{rule.title}</h4>
                              <p className="re-rule-detail">{rule.detail}</p>

                              {rule.evidence_fields &&
                                rule.evidence_fields.length > 0 && (
                                  <div className="re-chip-row">
                                    {rule.evidence_fields.map((field) => (
                                      <span key={field} className="re-field-chip">
                                        {formatFieldLabel(field)}
                                      </span>
                                    ))}
                                  </div>
                                )}

                              {rule.verification_item && (
                                <p className="re-rule-action">
                                  <strong>Khuyến nghị:</strong>{" "}
                                  {rule.verification_item}
                                </p>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>

                  {/* LLM Findings */}
                  <div className="re-subblock">
                    <h3 className="re-subblock-title">
                      <Sparkle size={16} weight="bold" aria-hidden="true" />
                      <span>Phát hiện chi tiết từ AI đọc hồ sơ</span>
                    </h3>

                    {report.risk.llm_risk_findings.length === 0 ? (
                      <p className="re-muted-note">
                        AI không ghi nhận dấu hiệu bất thường bổ sung nào ngoài
                        các mục trên.
                      </p>
                    ) : (
                      <ul className="re-finding-list">
                        {report.risk.llm_risk_findings.map((finding, index) => {
                          const sev = SEVERITY_META[
                            finding.severity.toLowerCase()
                          ] ?? {
                            label: finding.severity,
                            tone: "medium" as const,
                          };
                          return (
                            <li
                              key={`${finding.category}-${index}`}
                              className={`re-finding-card is-${sev.tone}`}
                            >
                              <div className="re-finding-head">
                                <div className="re-finding-meta-left">
                                  <strong>{finding.category}</strong>
                                  {finding.source_page !== null &&
                                    finding.source_page !== undefined && (
                                      <span className="re-page-tag">
                                        Trang {finding.source_page}
                                      </span>
                                    )}
                                  {finding.counted_in_score === false && (
                                    <span
                                      className="re-dedup-tag"
                                      title="Nội dung trùng chủ đề với quy tắc RE-* ở trên nên không cộng điểm 2 lần"
                                    >
                                      Đã gộp điểm quy tắc
                                    </span>
                                  )}
                                </div>
                                <span className={`re-sev-badge is-${sev.tone}`}>
                                  {sev.label}
                                </span>
                              </div>
                              <p className="re-finding-desc">
                                {finding.description}
                              </p>
                              {finding.evidence_text && (
                                <blockquote className="re-quote">
                                  “{finding.evidence_text}”
                                </blockquote>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </div>
                </div>
              </section>

              {/* Panel B: Extracted Document Data */}
              <ExtractedDocumentPanel
                report={report}
                showCoordinates={showCoordinates}
                onToggleCoordinates={() => setShowCoordinates((prev) => !prev)}
              />
            </div>

            {/* RIGHT COLUMN: Legal Matrix, Planning, Company Verification, Checklist */}
            <div className="re-report-side">
              {/* Panel C: 5 Legal Status Checks */}
              <section
                id="re-sec-legal"
                className="dash-panel"
                aria-labelledby="re-legal-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <Buildings
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="re-legal-title" className="dash-panel-title">
                      Tình trạng 5 hạng mục pháp lý
                    </h2>
                  </div>
                  <span className="dash-panel-tag">5 hạng mục</span>
                </div>

                <div className="re-panel-body">
                  <dl className="re-legal-matrix">
                    {LEGAL_STATUS_FIELDS.map(({ key, label }) => {
                      const rawStatus = String(
                        report.document.legal_info[key] ?? "not_checked"
                      );
                      const statusMeta = LEGAL_STATUS_META[rawStatus] ?? {
                        label: rawStatus,
                        tone: "neutral" as const,
                      };
                      return (
                        <div key={key} className="re-legal-row">
                          <dt>{label}</dt>
                          <dd>
                            <span
                              className={`re-status-pill is-${statusMeta.tone}`}
                            >
                              {statusMeta.label}
                            </span>
                          </dd>
                        </div>
                      );
                    })}
                  </dl>
                  <p className="re-panel-footnote">
                    Chỉ đọc ảnh hoặc PDF không thể khẳng định hiện trạng thế chấp,
                    tranh chấp hay quy hoạch tại thời điểm giao dịch. Hệ thống
                    chủ động giữ trạng thái “Cần xác minh thực tế”.
                  </p>
                </div>
              </section>

              {/* Panel D: Planning Sources */}
              <section
                className="dash-panel"
                aria-labelledby="re-planning-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <Compass
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="re-planning-title" className="dash-panel-title">
                      Đối chiếu nguồn quy hoạch
                    </h2>
                  </div>
                  <span className={`re-status-pill is-${planningMeta.tone}`}>
                    {planningMeta.shortLabel}
                  </span>
                </div>

                <div className="re-panel-body">
                  <p className="re-planning-summary">
                    {planningMeta.description}
                  </p>

                  {report.document.planning_reference && (
                    <div className="re-planning-ref-box">
                      <span className="re-planning-ref-label">
                        Quyết định ghi trong hồ sơ
                      </span>
                      <strong>
                        {report.document.planning_reference.decision_number}
                      </strong>
                      <span>
                        Ngày ban hành:{" "}
                        {report.document.planning_reference.issue_date}. Dự án:{" "}
                        {report.document.planning_reference.project_name}
                      </span>
                    </div>
                  )}

                  {report.planning.sources.length > 0 && (
                    <ul className="re-source-list">
                      {report.planning.sources.map((source) => {
                        const href = safeUrl(source.url);
                        const official = isOfficialDomain(source.url);
                        return (
                          <li
                            key={source.url}
                            className={`re-source-item ${
                              source.decision_reference_matched
                                ? "is-matched"
                                : ""
                            }`}
                          >
                            <div className="re-source-top">
                              <span
                                className={`re-status-pill ${
                                  source.decision_reference_matched
                                    ? "is-safe"
                                    : "is-neutral"
                                }`}
                              >
                                {source.decision_reference_matched
                                  ? "Khớp số QĐ & ngày ban hành"
                                  : "Nguồn tham khảo"}
                              </span>
                              {official && (
                                <span className="re-official-tag">
                                  Cổng chính thức
                                </span>
                              )}
                            </div>

                            {href ? (
                              <a
                                href={href}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="re-source-link"
                              >
                                <span>{source.title}</span>
                                <ArrowUpRight
                                  size={15}
                                  weight="bold"
                                  aria-hidden="true"
                                />
                              </a>
                            ) : (
                              <strong className="re-source-title">
                                {source.title}
                              </strong>
                            )}

                            <p className="re-source-snippet">{source.snippet}</p>
                            <span className="re-source-host">
                              {getHostname(source.url)}
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </section>

              {/* Panel E: Company Verification (if present) */}
              {report.risk.company_verification && (
                <CompanyVerificationPanel
                  verification={report.risk.company_verification}
                />
              )}

              {/* Panel F: Interactive Verification Checklist */}
              <section
                id="re-sec-checklist"
                className="dash-panel"
                aria-labelledby="re-checklist-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <ListChecks
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="re-checklist-title" className="dash-panel-title">
                      Checklist xác minh trước khi đặt cọc
                    </h2>
                  </div>
                  <span className="dash-panel-tag">
                    {completedChecklistCount}/{report.verification_checklist.length}
                  </span>
                </div>

                <div className="re-panel-body">
                  <div className="re-checklist-progress" aria-hidden="true">
                    <div
                      className="re-checklist-progress-fill"
                      style={{
                        width: `${
                          report.verification_checklist.length > 0
                            ? Math.round(
                                (completedChecklistCount /
                                  report.verification_checklist.length) *
                                  100
                              )
                            : 0
                        }%`,
                      }}
                    />
                  </div>
                  <p className="re-muted-note">
                    Đánh dấu từng mục sau khi bạn đã tự kiểm chứng bản gốc tại
                    văn phòng công chứng hoặc cơ quan đăng ký đất đai.
                  </p>
                  <ol className="re-checklist">
                    {report.verification_checklist.map((item) => {
                      const done = Boolean(checkedItems[item]);
                      return (
                        <li
                          key={item}
                          className={`re-checklist-item ${done ? "is-done" : ""}`}
                        >
                          <button
                            type="button"
                            className="re-checklist-btn"
                            aria-pressed={done}
                            onClick={() => toggleChecklistItem(item)}
                          >
                            <span className="re-check-icon" aria-hidden="true">
                              {done ? (
                                <CheckSquare size={20} weight="fill" />
                              ) : (
                                <Square size={20} weight="regular" />
                              )}
                            </span>
                            <span>{item}</span>
                          </button>
                        </li>
                      );
                    })}
                  </ol>
                </div>
              </section>
            </div>
          </div>
        </div>
      )}

      {/* Slide-over Conversation History Drawer */}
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
        onRefresh={() => {
          void fetchConversations();
        }}
        onLoadMore={() => {
          if (conversationsNextPageToken && !conversationsLoadingMore) {
            void fetchConversations({
              append: true,
              pageToken: conversationsNextPageToken,
            });
          }
        }}
        onCreateConversation={handleCreateConversation}
        onSelectConversation={(conv) => {
          void openConversation(conv, { closeDrawer: true });
        }}
      />
    </WorkspaceShell>
  );
}

function ExtractedDocumentPanel({
  report,
  showCoordinates,
  onToggleCoordinates,
}: {
  report: RealEstateReport;
  showCoordinates: boolean;
  onToggleCoordinates: () => void;
}) {
  const { property_info: prop, legal_info: legal, investment_info: inv } =
    report.document;

  const residentialRatioPct =
    typeof prop.area_m2 === "number" &&
    prop.area_m2 > 0 &&
    typeof prop.residential_area_m2 === "number" &&
    prop.residential_area_m2 >= 0
      ? (prop.residential_area_m2 / prop.area_m2) * 100
      : null;

  const depositRatioPct =
    typeof inv.asking_price_vnd === "number" &&
    inv.asking_price_vnd > 0 &&
    typeof inv.deposit_vnd === "number" &&
    inv.deposit_vnd >= 0
      ? (inv.deposit_vnd / inv.asking_price_vnd) * 100
      : null;

  const coordinates = Array.isArray(prop.coordinates_vn2000)
    ? prop.coordinates_vn2000.filter(
        (pair): pair is [number, number] =>
          Array.isArray(pair) &&
          pair.length >= 2 &&
          typeof pair[0] === "number" &&
          typeof pair[1] === "number"
      )
    : [];

  const propertyRows: Array<{ label: string; value: string; note?: string }> = [
    ...(prop.property_type
      ? [{ label: "Loại bất động sản", value: String(prop.property_type) }]
      : []),
    ...(prop.address
      ? [{ label: "Địa chỉ thửa đất", value: String(prop.address) }]
      : []),
    ...(prop.parcel_number || prop.map_sheet_number
      ? [
          {
            label: "Số thửa / Tờ bản đồ",
            value: [
              prop.parcel_number ? `Thửa ${prop.parcel_number}` : null,
              prop.map_sheet_number ? `Tờ ${prop.map_sheet_number}` : null,
            ]
              .filter(Boolean)
              .join(" · "),
          },
        ]
      : []),
    ...(typeof prop.area_m2 === "number"
      ? [{ label: "Tổng diện tích", value: `${formatNumber(prop.area_m2)} m²` }]
      : []),
    ...(typeof prop.residential_area_m2 === "number"
      ? [
          {
            label: "Diện tích đất ở",
            value: `${formatNumber(prop.residential_area_m2)} m²`,
            note:
              residentialRatioPct !== null
                ? `${residentialRatioPct.toFixed(1).replace(".", ",")}% tổng diện tích`
                : undefined,
          },
        ]
      : []),
    ...(prop.land_use_type
      ? [{ label: "Mục đích sử dụng đất", value: String(prop.land_use_type) }]
      : []),
    ...(prop.land_use_expiry
      ? [{ label: "Thời hạn sử dụng đất", value: String(prop.land_use_expiry) }]
      : []),
    ...(legal.owner_name
      ? [{ label: "Chủ sử dụng / Chủ sở hữu", value: String(legal.owner_name) }]
      : []),
    ...(legal.ownership_type
      ? [{ label: "Hình thức sở hữu", value: String(legal.ownership_type) }]
      : []),
  ];

  const investmentRows: Array<{
    label: string;
    value: string;
    warn?: boolean;
    note?: string;
  }> = [
    ...(typeof inv.asking_price_vnd === "number"
      ? [{ label: "Giá chuyển nhượng", value: formatVnd(inv.asking_price_vnd) }]
      : []),
    ...(typeof inv.deposit_vnd === "number"
      ? [
          {
            label: "Số tiền đặt cọc",
            value: formatVnd(inv.deposit_vnd),
            warn: depositRatioPct !== null && depositRatioPct > 30,
            note:
              depositRatioPct !== null
                ? `${depositRatioPct.toFixed(1).replace(".", ",")}% giá trị hợp đồng`
                : undefined,
          },
        ]
      : []),
    ...(inv.payment_deadline
      ? [{ label: "Hạn thanh toán", value: String(inv.payment_deadline) }]
      : []),
    ...(inv.notarization_deadline
      ? [{ label: "Hạn ký công chứng", value: String(inv.notarization_deadline) }]
      : []),
    ...(inv.penalty_terms
      ? [{ label: "Điều khoản phạt cọc", value: String(inv.penalty_terms) }]
      : []),
  ];

  return (
    <section
      id="re-sec-extracted"
      className="dash-panel"
      aria-labelledby="re-extracted-title"
    >
      <div className="dash-panel-head">
        <div className="dash-panel-title-wrap">
          <FileText
            size={19}
            weight="bold"
            className="dash-panel-icon"
            aria-hidden="true"
          />
          <h2 id="re-extracted-title" className="dash-panel-title">
            Dữ kiện trích xuất từ hồ sơ
          </h2>
        </div>
        <span className="dash-panel-tag">
          {DOCUMENT_TYPE_LABELS[report.document.document_type] ??
            report.document.document_type}
        </span>
      </div>

      <div className="re-panel-body">
        {/* Property & Ownership Info */}
        <div className="re-subblock">
          <h3 className="re-subblock-title">
            <MapPin size={16} weight="bold" aria-hidden="true" />
            <span>Thông tin thửa đất &amp; Chủ sở hữu</span>
          </h3>

          {propertyRows.length > 0 ? (
            <dl className="re-dl-grid">
              {propertyRows.map((row) => (
                <div key={row.label} className="re-dl-cell">
                  <dt>{row.label}</dt>
                  <dd>{row.value}</dd>
                  {row.note && <span className="re-dl-note">{row.note}</span>}
                </div>
              ))}
            </dl>
          ) : (
            <p className="re-muted-note">
              Chưa trích xuất được thông tin định danh thửa đất. Hãy thử ảnh rõ
              nét hơn hoặc bổ sung trang thông tin thửa đất.
            </p>
          )}

          {coordinates.length > 0 && (
            <div className="re-coords-wrap">
              <button
                type="button"
                className="re-coords-toggle"
                aria-expanded={showCoordinates}
                onClick={onToggleCoordinates}
              >
                <span>
                  Tọa độ VN2000 đã trích xuất ({coordinates.length} đỉnh thửa)
                </span>
                <span>{showCoordinates ? "Thu gọn" : "Xem bảng tọa độ"}</span>
              </button>
              {showCoordinates && (
                <div className="re-coords-table-wrap">
                  <table className="re-coords-table">
                    <thead>
                      <tr>
                        <th>Đỉnh</th>
                        <th>X (m)</th>
                        <th>Y (m)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {coordinates.map((pair, idx) => (
                        <tr key={idx}>
                          <td>{idx + 1}</td>
                          <td>{pair[0]}</td>
                          <td>{pair[1]}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Transaction / Investment Info */}
        {investmentRows.length > 0 && (
          <div className="re-subblock">
            <h3 className="re-subblock-title">
              <Wallet size={16} weight="bold" aria-hidden="true" />
              <span>Điều khoản tài chính &amp; Giao dịch</span>
            </h3>
            <dl className="re-dl-grid">
              {investmentRows.map((row) => (
                <div
                  key={row.label}
                  className={`re-dl-cell ${row.warn ? "is-warn" : ""}`}
                >
                  <dt>{row.label}</dt>
                  <dd>{row.value}</dd>
                  {row.note && (
                    <span
                      className={`re-dl-note ${row.warn ? "is-warn" : ""}`}
                    >
                      {row.note}
                    </span>
                  )}
                </div>
              ))}
            </dl>
          </div>
        )}

        {/* Missing Information */}
        {report.document.missing_information.length > 0 && (
          <div className="re-subblock">
            <h3 className="re-subblock-title">
              <Info size={16} weight="bold" aria-hidden="true" />
              <span>
                Thông tin còn thiếu hoặc chưa xác minh trong hồ sơ (
                {report.document.missing_information.length})
              </span>
            </h3>
            <div className="re-chip-row">
              {report.document.missing_information.map((field) => (
                <span key={field} className="re-missing-chip">
                  {formatFieldLabel(field)}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function CompanyVerificationPanel({
  verification,
}: {
  verification: CompanyVerificationResult;
}) {
  const existsMeta = COMPANY_EXISTS_META[
    (verification.exists_status ?? "unknown").toLowerCase()
  ] ?? { label: verification.exists_status ?? "Chưa xác định", tone: "neutral" as const };

  const alertLevel = (verification.scam_alert_level ?? "none").toLowerCase();

  return (
    <section className="dash-panel" aria-labelledby="re-company-title">
      <div className="dash-panel-head">
        <div className="dash-panel-title-wrap">
          <GlobeHemisphereEast
            size={19}
            weight="bold"
            className="dash-panel-icon"
            aria-hidden="true"
          />
          <h2 id="re-company-title" className="dash-panel-title">
            Xác minh pháp nhân / Chủ đầu tư
          </h2>
        </div>
        <span className={`re-status-pill is-${existsMeta.tone}`}>
          {existsMeta.label}
        </span>
      </div>

      <div className="re-panel-body">
        {verification.company_name && (
          <div className="re-company-head">
            <strong>{verification.company_name}</strong>
            {verification.tax_id && <span>MST: {verification.tax_id}</span>}
            {verification.company_status && (
              <span>Trạng thái: {verification.company_status}</span>
            )}
          </div>
        )}

        {(alertLevel === "high" || alertLevel === "warning") && (
          <div
            className={`re-company-alert ${
              alertLevel === "high" ? "is-critical" : "is-warn"
            }`}
          >
            <WarningOctagon size={18} weight="fill" aria-hidden="true" />
            <div>
              <strong>
                {alertLevel === "high"
                  ? "Cảnh báo lừa đảo nghiêm trọng đối với doanh nghiệp"
                  : "Ghi nhận phản ánh tiêu cực / tranh chấp"}
              </strong>
              {verification.scam_alerts && verification.scam_alerts.length > 0 && (
                <ul>
                  {verification.scam_alerts.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}

        <p className="re-company-summary">{verification.summary}</p>

        {verification.sources.length > 0 && (
          <div className="re-company-sources">
            {verification.sources.map((src) => {
              const href = safeUrl(src);
              if (!href) return null;
              return (
                <a
                  key={src}
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="re-source-pill-link"
                >
                  <span>{getHostname(href)}</span>
                  <ArrowUpRight size={13} weight="bold" aria-hidden="true" />
                </a>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

function CashflowCrossCheck({
  depositVnd,
  askingPriceVnd,
  suggestedMaxInvestment,
  liquidity,
  onOpenCashflow,
}: {
  depositVnd: number | null;
  askingPriceVnd: number | null;
  suggestedMaxInvestment: number;
  liquidity: number;
  onOpenCashflow: () => void;
}) {
  const targetAmount =
    typeof depositVnd === "number" && depositVnd > 0
      ? depositVnd
      : typeof askingPriceVnd === "number" && askingPriceVnd > 0
        ? askingPriceVnd
        : null;

  if (targetAmount === null) return null;

  const label =
    typeof depositVnd === "number" && depositVnd > 0
      ? "Tiền đặt cọc trong hợp đồng"
      : "Giá trị chuyển nhượng trong hồ sơ";

  const exceedsLiquidity = targetAmount > liquidity;
  const exceedsSafeLimit = targetAmount > suggestedMaxInvestment;
  const tone = exceedsLiquidity || exceedsSafeLimit ? "warn" : "safe";

  return (
    <section
      className={`re-cashflow-banner is-${tone}`}
      aria-label="Đối chiếu với hồ sơ dòng tiền cá nhân"
    >
      <div className="re-cashflow-copy">
        <span className="re-cashflow-icon" aria-hidden="true">
          <Wallet size={20} weight="fill" />
        </span>
        <div>
          <strong>
            Đối chiếu dòng tiền cá nhân: {label} ({formatVnd(targetAmount)})
          </strong>
          <p>
            {exceedsLiquidity
              ? `Khoản tiền này vượt thanh khoản sẵn có hiện tại (${formatVnd(liquidity)}). Hạn mức đầu tư an toàn gợi ý của bạn là ${formatVnd(suggestedMaxInvestment)}.`
              : exceedsSafeLimit
                ? `Khoản tiền này vượt hạn mức đầu tư an toàn gợi ý (${formatVnd(suggestedMaxInvestment)}) để giữ nguyên quỹ dự phòng 6 tháng.`
                : `Khoản tiền này nằm trong hạn mức đầu tư an toàn gợi ý (${formatVnd(suggestedMaxInvestment)}) của hồ sơ dòng tiền cá nhân.`}
          </p>
        </div>
      </div>
      <button
        type="button"
        className="re-cashflow-btn"
        onClick={onOpenCashflow}
      >
        Xem hồ sơ dòng tiền
      </button>
    </section>
  );
}

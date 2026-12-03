import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import {
  ChatCircleDots,
  ClockCounterClockwise,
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
  MIN_VENTURE_IDEA_LENGTH,
  VentureApiError,
  analyzeVentureIdea,
  buildVentureConversationTitle,
  createVentureConversation,
  generateVentureMemo,
  getVentureAnalysis,
  getVentureBenchmarks,
  listVentureConversations,
  listVentureMessages,
  type VentureAnalysis,
  type VentureAnalyzePayload,
  type VentureAssumptionAdjustments,
  type VentureBenchmarkItem,
  type VentureBenchmarksResponse,
  type VentureClarificationAnswer,
  type VentureConversation,
  type VentureExploratoryOffer,
  type VentureMarketReference,
  type VentureMessage,
  type VentureReport,
  type VentureUserOverrides,
} from "../api/venture";
import { formatVnd } from "../data/content";
import { describeHistoryError, formatVietnamDateTime } from "../utils/formatters";
import type { AuthMode } from "./AuthView";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { VentureConversationPanel } from "./VentureConversationPanel";
import { VentureHistoryDrawer } from "./VentureHistoryDrawer";
import { WorkspaceShell, type CommandCaseItem } from "./WorkspaceShell";
import { WorkspaceWaitingPanel, type ServerWaitingStep } from "./workspace/AsyncState";
import {
  VentureIntakeForm,
  type VentureSampleIdea,
} from "./venture/VentureIntakeForm";
import "./VentureAdvisorPage.css";
import { VentureReportHeader } from "./venture/VentureReportHeader";
import { VentureReportView } from "./venture/VentureReportView";

interface VentureAdvisorPageProps {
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
  onSessionUpdate: (nextSession: AuthSession, notice?: string) => void;
  onLogout: () => void;
  onActiveReportChange?: (report: ActivePageReport | null) => void;
  onOpenChatbot?: (report?: ActivePageReport | null) => void;
}

const DRAFT_STORAGE_KEY = "scamshield_venture_draft_v1";

const SAMPLE_IDEAS: VentureSampleIdea[] = [
  {
    id: "sample-coffee",
    label: "Xe cà phê mang đi (10 triệu)",
    capitalVnd: 10_000_000,
    weeklyHours: 18,
    ideaText:
      "Mình muốn mở một xe cà phê mang đi gần cổng trường đại học buổi sáng với vốn 10 triệu đồng, dự kiến bán 35 ly mỗi ngày giá 18.000 VNĐ/ly, thuê chỗ để xe 1,2 triệu/tháng và làm khoảng 18 giờ mỗi tuần.",
  },
  {
    id: "sample-fashion",
    label: "Bán áo thun TikTok Shop (8 triệu)",
    capitalVnd: 8_000_000,
    weeklyHours: 14,
    ideaText:
      "Nhập sỉ áo thun local brand giá gốc 75.000 VNĐ/áo để bán trên TikTok Shop và Shopee với giá 139.000 VNĐ/áo, vốn ban đầu 8 triệu đồng, dự kiến bán 50 áo/tháng và tự quay video ngắn giới thiệu sản phẩm.",
  },
  {
    id: "sample-camera",
    label: "Mua máy ảnh chụp kỷ yếu (18 triệu)",
    capitalVnd: 18_000_000,
    weeklyHours: 12,
    ideaText:
      "Đầu tư mua máy ảnh mirrorless cũ và ống kính tổng 18 triệu đồng để nhận chụp ảnh kỷ yếu, sự kiện câu lạc bộ và chân dung cho sinh viên vào cuối tuần, mỗi job thu khoảng 1,2 triệu đồng.",
  },
  {
    id: "sample-scam",
    label: "Ví dụ lời mời nạp tiền làm đơn hàng (5 triệu)",
    capitalVnd: 5_000_000,
    weeklyHours: 10,
    ideaText:
      "Có nhóm Telegram tuyển CTV xử lý đơn hàng hộ trên sàn thương mại, yêu cầu nạp trước 5 triệu đồng để mở khóa mã đơn, cam kết hoàn gốc trong ngày và trả hoa hồng cố định 25% mỗi tuần không lo lỗ.",
    isScamTest: true,
  },
];

const ARCHETYPE_LABELS: Record<string, string> = {
  INVENTORY_RESALE: "Bán lẻ có tồn kho",
  MICRO_OFFLINE_FNB: "Quán ăn, đồ uống / Xe đẩy",
  CREATOR_AFFILIATE: "Làm nội dung và tiếp thị nhận hoa hồng",
  TOOL_SKILL_INVEST: "Đầu tư thiết bị & Kỹ năng",
  PASSIVE_POOL_CRYPTO: "Góp vốn sinh lời / Tiền mã hóa",
};

const BREAKING_POINT_LABELS: Record<
  string,
  { label: string; unit: "vnd" | "pct" | "num" | "months" }
> = {
  min_daily_revenue_vnd: { label: "Doanh thu tối thiểu mỗi ngày để hòa vốn", unit: "vnd" },
  min_monthly_orders_to_cover_deadstock: { label: "Số đơn mỗi tháng cần bán để bù hàng tồn", unit: "num" },
  estimated_capital_recovery_months: { label: "Thời gian dự kiến thu hồi vốn", unit: "months" },
  min_viable_selling_price_vnd: { label: "Giá bán tối thiểu để hòa vốn", unit: "vnd" },
  max_tolerable_return_rate_pct: { label: "Tỷ lệ hoàn đơn tối đa chịu được", unit: "pct" },
  min_monthly_orders_to_cover_dead_stock: { label: "Số đơn tối thiểu/tháng bù hàng tồn", unit: "num" },
  daily_breakeven_cups_or_orders: { label: "Số ly / đơn hòa vốn mỗi ngày", unit: "num" },
  liquidation_loss_if_exit_2m_vnd: { label: "Mức lỗ thanh lý ước tính nếu dừng sau 2 tháng", unit: "vnd" },
  expected_zero_or_low_income_months_in_3m: { label: "Số tháng thu nhập rất thấp (trong 3 tháng đầu)", unit: "months" },
  prob_low_income_first_2_months_pct: { label: "Xác suất thu nhập thấp trong 2 tháng đầu", unit: "pct" },
  min_monthly_views_for_parttime_parity: { label: "Lượt xem/tháng tối thiểu ngang lương làm thêm", unit: "num" },
  min_conversion_rate_pct_for_parttime_parity: { label: "Tỷ lệ người mua tối thiểu để ngang lương làm thêm", unit: "pct" },
  max_drawdown_p95_pct: { label: "Mức giảm vốn tối đa ở ngưỡng 95% tình huống", unit: "pct" },
  var_95_drawdown_loss_vnd: { label: "Mức lỗ ở ngưỡng 95% tình huống", unit: "vnd" },
  payback_jobs_count: { label: "Số đơn việc cần nhận để thu hồi vốn", unit: "num" },
  economic_payback_jobs_after_salvage: { label: "Số đơn việc để thu hồi vốn sau thanh lý thiết bị", unit: "num" },
  payback_months_p50: { label: "Thời gian thu hồi vốn ở mức trung vị", unit: "months" },
  min_monthly_jobs_for_6m_payback: { label: "Số đơn việc tối thiểu/tháng để hoàn vốn trong 6 tháng", unit: "num" },
};

const UNIT_ECON_LABELS: Record<
  string,
  { label: string; unit: "vnd" | "pct" | "num" }
> = {
  gross_margin_per_unit_vnd: { label: "Chênh lệch giá bán và giá vốn mỗi sản phẩm", unit: "vnd" },
  gross_margin_pct: { label: "Tỷ lệ tiền còn lại sau giá vốn (chưa trừ chi phí khác)", unit: "pct" },
  at_user_price_vnd: { label: "Giá bán dự kiến", unit: "vnd" },
  naive_gross_profit_per_unit_vnd: { label: "Tiền còn lại mỗi sản phẩm trước phí bán hàng", unit: "vnd" },
  at_market_p50_price_vnd: { label: "Giá bán ở mức trung vị thị trường", unit: "vnd" },
  net_profit_at_market_p50_vnd: { label: "Lãi ước tính mỗi sản phẩm theo giá trung vị thị trường", unit: "vnd" },
  estimated_initial_batch_units: { label: "Số sản phẩm nhập ban đầu ước tính", unit: "num" },
  expected_monthly_units: { label: "Số sản phẩm dự kiến bán / tháng", unit: "num" },
  videos_per_month: { label: "Số video dự kiến mỗi tháng", unit: "num" },
  median_views_per_video: { label: "Lượt xem trung vị mỗi video", unit: "num" },
  avg_order_value_vnd: { label: "Giá trị trung bình mỗi đơn hàng", unit: "vnd" },
  commission_rate_pct: { label: "Tỷ lệ hoa hồng ước tính", unit: "pct" },
  expected_commission_per_order_vnd: { label: "Hoa hồng ước tính mỗi đơn hàng", unit: "vnd" },
  monthly_prop_sample_cost_vnd: { label: "Chi phí đồ quay và hàng mẫu / tháng", unit: "vnd" },
  capital_committed_vnd: { label: "Số tiền dành cho đầu tư", unit: "vnd" },
  expected_monthly_return_pct: { label: "Tỷ lệ lãi ước tính mỗi tháng", unit: "pct" },
  monthly_volatility_pct: { label: "Mức biến động giá trị vốn mỗi tháng", unit: "pct" },
  illiquidity_or_dispute_risk_pct: { label: "Khả năng khó rút vốn hoặc tranh chấp", unit: "pct" },
  unit_cost_vnd: { label: "Giá vốn mỗi sản phẩm / suất", unit: "vnd" },
  expected_price_vnd: { label: "Giá bán dự kiến", unit: "vnd" },
  naive_gross_margin_vnd: { label: "Chênh lệch giá bán và giá vốn mỗi sản phẩm", unit: "vnd" },
  real_net_profit_per_unit_vnd: { label: "Lãi ròng ước tính sau phí sàn & hoàn đơn / sản phẩm", unit: "vnd" },
  real_net_margin_pct: { label: "Tỷ lệ lãi ròng ước tính sau chi phí", unit: "pct" },
  net_at_market_p50_vnd: { label: "Lãi ước tính sau chi phí theo giá trung vị thị trường", unit: "vnd" },
  monthly_fixed_rent_vnd: { label: "Chi phí mặt bằng cố định / tháng", unit: "vnd" },
  sunk_equipment_capex_vnd: { label: "Chi phí thiết bị ban đầu", unit: "vnd" },
  avg_ticket_vnd: { label: "Giá trị đơn trung bình", unit: "vnd" },
  gross_margin_per_order_vnd: { label: "Lãi gộp ước tính mỗi đơn / ly", unit: "vnd" },
  expected_daily_customers: { label: "Số khách dự kiến / ngày", unit: "num" },
  upfront_outlay_vnd: { label: "Vốn đầu tư thiết bị / khóa học ban đầu", unit: "vnd" },
  estimated_resale_salvage_vnd: { label: "Giá trị thanh lý ước tính", unit: "vnd" },
  net_sunk_cost_vnd: { label: "Chi phí ước tính không thu hồi được nếu dừng", unit: "vnd" },
  expected_job_fee_vnd: { label: "Tiền thu dự kiến mỗi đơn việc", unit: "vnd" },
  job_fee_vnd: { label: "Tiền thu dự kiến mỗi đơn việc", unit: "vnd" },
  jobs_per_month: { label: "Số đơn việc dự kiến mỗi tháng", unit: "num" },
  variable_cost_per_job_vnd: { label: "Chi phí phát sinh mỗi đơn việc", unit: "vnd" },
  net_profit_per_job_vnd: { label: "Lãi ước tính sau chi phí mỗi đơn việc", unit: "vnd" },
  expected_jobs_per_month: { label: "Số đơn việc dự kiến mỗi tháng", unit: "num" },
};

function formatNumberInput(value: string): string {
  const digits = value.replace(/[^\d]/g, "");
  if (!digits) return "";
  return Number(digits).toLocaleString("vi-VN");
}

function parseOptionalNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const cleaned = Number(trimmed.replace(/\./g, "").replace(/,/g, "."));
  return Number.isFinite(cleaned) && cleaned >= 0 ? cleaned : null;
}

function mergeById<T extends { id: string }>(prev: T[], incoming: T[]): T[] {
  const seen = new Set(prev.map((item) => item.id));
  const merged = [...prev];
  for (const item of incoming) {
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

function loadDraft(): {
  ideaText: string;
  capitalInput: string;
  weeklyHours: number;
} {
  try {
    const raw = window.sessionStorage.getItem(DRAFT_STORAGE_KEY);
    if (!raw) {
      return { ideaText: "", capitalInput: "10.000.000", weeklyHours: 15 };
    }
    const parsed = JSON.parse(raw) as Partial<{
      ideaText: string;
      capitalInput: string;
      weeklyHours: number;
    }>;
    return {
      ideaText: typeof parsed.ideaText === "string" ? parsed.ideaText : "",
      capitalInput:
        typeof parsed.capitalInput === "string" && parsed.capitalInput.trim()
          ? parsed.capitalInput
          : "10.000.000",
      weeklyHours:
        typeof parsed.weeklyHours === "number" &&
        parsed.weeklyHours >= 1 &&
        parsed.weeklyHours <= 50
          ? parsed.weeklyHours
          : 15,
    };
  } catch {
    return { ideaText: "", capitalInput: "10.000.000", weeklyHours: 15 };
  }
}

export function VentureAdvisorPage({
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
}: VentureAdvisorPageProps) {
  const initialDraft = useMemo(() => loadDraft(), []);

  const reportTopRef = useRef<HTMLDivElement | null>(null);
  const analyzeAbortRef = useRef<AbortController | null>(null);
  const memoAbortRef = useRef<AbortController | null>(null);
  const historyListAbortRef = useRef<AbortController | null>(null);
  const conversationAbortRef = useRef<AbortController | null>(null);
  const analysisAbortRef = useRef<AbortController | null>(null);
  const syncAbortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);
  const sessionRef = useRef<AuthSession | null>(session);
  const activeConversationIdRef = useRef<string | null>(null);
  const activeAnalysisIdRef = useRef<string | null>(null);
  const lastHandledRouteKeyRef = useRef<string | null>(null);
  const localReportsRef = useRef<Map<string, VentureReport>>(new Map());
  const analysisCacheRef = useRef<Map<string, VentureAnalysis>>(new Map());
  const pendingSyncRef = useRef<{
    report: VentureReport;
    title: string;
    conversationId?: string;
    analysisId?: string;
  } | null>(null);

  // Core Form Inputs
  const [ideaText, setIdeaText] = useState(initialDraft.ideaText);
  const [capitalInput, setCapitalInput] = useState(initialDraft.capitalInput);
  const [weeklyHours, setWeeklyHours] = useState(initialDraft.weeklyHours);
  const [minReserveMonths, setMinReserveMonths] = useState(2);
  const [useSavedCashflow, setUseSavedCashflow] = useState(true);
  const [includeWebSignals, setIncludeWebSignals] = useState(true);
  const [enableMarketWebSearch, setEnableMarketWebSearch] = useState(true);
  const [autoMemoAfterResult, setAutoMemoAfterResult] = useState(false);

  // Optional Economic Overrides
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [ovUnitCost, setOvUnitCost] = useState("");
  const [ovExpectedPrice, setOvExpectedPrice] = useState("");
  const [ovMonthlyUnits, setOvMonthlyUnits] = useState("");
  const [ovDailyCustomers, setOvDailyCustomers] = useState("");
  const [ovFixedRent, setOvFixedRent] = useState("");
  const [ovCapex, setOvCapex] = useState("");
  const [ovPromisedPct, setOvPromisedPct] = useState("");

  // 7-Step Clarification Answers, Assumption Adjustments & Search Snapshot Reuse
  const [clarificationAnswers, setClarificationAnswers] = useState<
    VentureClarificationAnswer[]
  >([]);
  const [assumptionAdjustments, setAssumptionAdjustments] =
    useState<VentureAssumptionAdjustments>({});
  const [marketSearchSnapshot, setMarketSearchSnapshot] =
    useState<VentureMarketReference | null>(null);

  // Tier 1 Benchmarks Catalog
  const [benchmarksData, setBenchmarksData] =
    useState<VentureBenchmarksResponse | null>(null);
  const [benchmarksLoading, setBenchmarksLoading] = useState(false);
  const [benchmarksError, setBenchmarksError] = useState<string | null>(null);
  const [selectedBenchArchetype, setSelectedBenchArchetype] =
    useState<string>("INVENTORY_RESALE");

  // Execution & Report States
  const [busy, setBusy] = useState(false);
  const [analysisSteps, setAnalysisSteps] = useState<ServerWaitingStep[]>([]);
  const [busyElapsedSeconds, setBusyElapsedSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<VentureReport | null>(null);
  const [lastInputSnapshot, setLastInputSnapshot] =
    useState<VentureAnalyzePayload | null>(null);
  const [lastSubmittedSignature, setLastSubmittedSignature] = useState<
    string | null
  >(null);
  const [intakeExpanded, setIntakeExpanded] = useState(false);
  const [reportFocusTrigger, setReportFocusTrigger] = useState(0);

  // Independent AI Memo state
  const [memoBusy, setMemoBusy] = useState(false);
  const [memoError, setMemoError] = useState<string | null>(null);
  const [memoCached, setMemoCached] = useState(false);

  // Conversation History States
  const [historyDrawerOpen, setHistoryDrawerOpen] = useState(false);
  const [conversations, setConversations] = useState<VentureConversation[]>([]);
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
  const [messages, setMessages] = useState<VentureMessage[]>([]);
  const [messagesNextPageToken, setMessagesNextPageToken] = useState<
    string | null
  >(null);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messagesLoadingMore, setMessagesLoadingMore] = useState(false);
  const [messagesError, setMessagesError] = useState<string | null>(null);
  const [messagesExpanded, setMessagesExpanded] = useState(false);

  const [activeAnalysis, setActiveAnalysis] = useState<VentureAnalysis | null>(
    null
  );
  const [activeAnalysisId, setActiveAnalysisId] = useState<string | null>(null);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [syncState, setSyncState] = useState<HistorySyncState>({
    status: "idle",
  });

  useEffect(() => {
    if (!busy) {
      setBusyElapsedSeconds(0);
      return;
    }
    setBusyElapsedSeconds(0);
    const id = window.setInterval(() => {
      setBusyElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [busy]);

  // Persist non-sensitive draft across auth transitions
  useEffect(() => {
    try {
      window.sessionStorage.setItem(
        DRAFT_STORAGE_KEY,
        JSON.stringify({ ideaText, capitalInput, weeklyHours })
      );
    } catch {
      // Ignore storage errors
    }
  }, [ideaText, capitalInput, weeklyHours]);

  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  useEffect(() => {
    activeAnalysisIdRef.current = activeAnalysisId;
  }, [activeAnalysisId]);

  useEffect(() => {
    mountedRef.current = true;
    document.title = "Tư vấn khởi nghiệp - ScamShield";
    return () => {
      mountedRef.current = false;
      analyzeAbortRef.current?.abort();
      memoAbortRef.current?.abort();
      historyListAbortRef.current?.abort();
      conversationAbortRef.current?.abort();
      analysisAbortRef.current?.abort();
      syncAbortRef.current?.abort();
      document.title =
        "ScamShield - Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setBenchmarksLoading(true);
    setBenchmarksError(null);
    getVentureBenchmarks(controller.signal)
      .then((data) => {
        if (controller.signal.aborted || !mountedRef.current) return;
        setBenchmarksData(data);
        const keys = Object.keys(data.by_archetype || {});
        if (keys.length > 0 && !data.by_archetype[selectedBenchArchetype]) {
          setSelectedBenchArchetype(keys[0]);
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        setBenchmarksError(
          err instanceof Error
            ? err.message
            : "Không thể tải danh mục chuẩn ngành lúc này."
        );
      })
      .finally(() => {
        if (!controller.signal.aborted && mountedRef.current) {
          setBenchmarksLoading(false);
        }
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const buildFormSignature = useCallback(
    (overrides?: {
      ovUnitCost?: string;
      ovExpectedPrice?: string;
      ovMonthlyUnits?: string;
      ovDailyCustomers?: string;
      ovFixedRent?: string;
      ovCapex?: string;
      ovPromisedPct?: string;
    }) =>
      JSON.stringify({
        ideaText: ideaText.trim(),
        capitalInput: capitalInput.trim(),
        weeklyHours,
        minReserveMonths,
        useSavedCashflow,
        includeWebSignals,
        enableMarketWebSearch,
        ovUnitCost: (overrides?.ovUnitCost ?? ovUnitCost).trim(),
        ovExpectedPrice: (overrides?.ovExpectedPrice ?? ovExpectedPrice).trim(),
        ovMonthlyUnits: (overrides?.ovMonthlyUnits ?? ovMonthlyUnits).trim(),
        ovDailyCustomers: (overrides?.ovDailyCustomers ?? ovDailyCustomers).trim(),
        ovFixedRent: (overrides?.ovFixedRent ?? ovFixedRent).trim(),
        ovCapex: (overrides?.ovCapex ?? ovCapex).trim(),
        ovPromisedPct: (overrides?.ovPromisedPct ?? ovPromisedPct).trim(),
      }),
    [
      ideaText,
      capitalInput,
      weeklyHours,
      minReserveMonths,
      useSavedCashflow,
      includeWebSignals,
      enableMarketWebSearch,
      ovUnitCost,
      ovExpectedPrice,
      ovMonthlyUnits,
      ovDailyCustomers,
      ovFixedRent,
      ovCapex,
      ovPromisedPct,
    ]
  );

  const currentFormSignature = useMemo(() => buildFormSignature(), [buildFormSignature]);

  const isDirtyAfterReport = Boolean(
    report &&
      lastSubmittedSignature &&
      currentFormSignature !== lastSubmittedSignature
  );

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
          listVentureConversations(token, {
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
          describeHistoryError(err, "Chưa tải được lịch sử tư vấn khởi nghiệp.")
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
    localReportsRef.current.clear();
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

  const restoreInputsFromSnapshot = useCallback(
    (snapshot?: VentureAnalyzePayload | null) => {
      if (!snapshot) {
        setLastInputSnapshot(null);
        setLastSubmittedSignature(null);
        return;
      }
      setLastInputSnapshot(snapshot);
      const nextIdea = typeof snapshot.idea_text === "string" ? snapshot.idea_text : ideaText;
      const nextCapital =
        typeof snapshot.capital_vnd === "number"
          ? Math.round(snapshot.capital_vnd).toLocaleString("vi-VN")
          : capitalInput;
      const nextHours =
        typeof snapshot.weekly_hours === "number" ? snapshot.weekly_hours : weeklyHours;
      const nextReserve =
        typeof snapshot.minimum_reserve_months === "number"
          ? snapshot.minimum_reserve_months
          : minReserveMonths;

      setIdeaText(nextIdea);
      setCapitalInput(nextCapital);
      setWeeklyHours(nextHours);
      setMinReserveMonths(nextReserve);

      const ov = snapshot.user_overrides;
      const nextOvUnitCost =
        ov?.unit_cost_vnd != null ? formatNumberInput(String(ov.unit_cost_vnd)) : "";
      const nextOvExpectedPrice =
        ov?.expected_price_vnd != null ? formatNumberInput(String(ov.expected_price_vnd)) : "";
      const nextOvMonthlyUnits =
        ov?.expected_monthly_units != null ? String(ov.expected_monthly_units) : "";
      const nextOvDailyCustomers =
        ov?.expected_daily_customers != null ? String(ov.expected_daily_customers) : "";
      const nextOvFixedRent =
        ov?.monthly_fixed_rent_vnd != null
          ? formatNumberInput(String(ov.monthly_fixed_rent_vnd))
          : "";
      const nextOvCapex =
        ov?.sunk_equipment_capex_vnd != null
          ? formatNumberInput(String(ov.sunk_equipment_capex_vnd))
          : "";
      const nextOvPromisedPct =
        ov?.promised_return_pct_per_month != null
          ? String(ov.promised_return_pct_per_month)
          : "";

      setOvUnitCost(nextOvUnitCost);
      setOvExpectedPrice(nextOvExpectedPrice);
      setOvMonthlyUnits(nextOvMonthlyUnits);
      setOvDailyCustomers(nextOvDailyCustomers);
      setOvFixedRent(nextOvFixedRent);
      setOvCapex(nextOvCapex);
      setOvPromisedPct(nextOvPromisedPct);
      setClarificationAnswers(
        Array.isArray(snapshot.clarification_answers)
          ? snapshot.clarification_answers
          : []
      );
      setAssumptionAdjustments(snapshot.assumption_adjustments ?? {});

      setLastSubmittedSignature(
        JSON.stringify({
          ideaText: nextIdea.trim(),
          capitalInput: nextCapital.trim(),
          weeklyHours: nextHours,
          minReserveMonths: nextReserve,
          useSavedCashflow,
          includeWebSignals,
          enableMarketWebSearch,
          ovUnitCost: nextOvUnitCost.trim(),
          ovExpectedPrice: nextOvExpectedPrice.trim(),
          ovMonthlyUnits: nextOvMonthlyUnits.trim(),
          ovDailyCustomers: nextOvDailyCustomers.trim(),
          ovFixedRent: nextOvFixedRent.trim(),
          ovCapex: nextOvCapex.trim(),
          ovPromisedPct: nextOvPromisedPct.trim(),
        })
      );
    },
    [
      capitalInput,
      enableMarketWebSearch,
      ideaText,
      includeWebSignals,
      minReserveMonths,
      useSavedCashflow,
      weeklyHours,
    ]
  );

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
      setMemoError(null);

      if (cached) {
        setActiveAnalysis(cached);
        restoreInputsFromSnapshot(cached.input_snapshot);
        if (cached.status === "completed" && cached.result) {
          setReport(cached.result);
          if (cached.result.clarification?.answered?.length) {
            setClarificationAnswers(cached.result.clarification.answered);
          }
          setMarketSearchSnapshot(
            cached.result.market_reference ??
              cached.result.market_intelligence?.external_search_snapshot ??
              null
          );
          setIntakeExpanded(false);

          if (options?.scrollToReport) {
            setReportFocusTrigger((n) => n + 1);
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
          getVentureAnalysis(token, conversationId, analysisId, {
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
        restoreInputsFromSnapshot(data.input_snapshot);

        if (data.status === "completed" && data.result) {
          setReport(data.result);
          if (data.result.clarification?.answered?.length) {
            setClarificationAnswers(data.result.clarification.answered);
          }
          setMarketSearchSnapshot(
            data.result.market_reference ??
              data.result.market_intelligence?.external_search_snapshot ??
              null
          );
          setIntakeExpanded(false);

          if (options?.scrollToReport) {
            setReportFocusTrigger((n) => n + 1);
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
            "Không thể tải báo cáo tư vấn đã lưu trong hồ sơ này."
          )
        );
      } finally {
        if (mountedRef.current && analysisAbortRef.current === controller) {
          setAnalysisLoading(false);
          analysisAbortRef.current = null;
        }
      }
    },
    [onSyncRouteCase, restoreInputsFromSnapshot, runAuthedHistoryCall]
  );

  const openConversation = useCallback(
    async (
      conversation: VentureConversation,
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

      const inSessionReport = localReportsRef.current.get(conversation.id);
      if (!targetAnalysisId) {
        setReport(inSessionReport ?? null);

      }

      if (targetAnalysisId) {
        void loadSavedAnalysis(conversation.id, targetAnalysisId, {
          scrollToReport: true,
        });
      }

      try {
        const { data } = await runAuthedHistoryCall(activeSession, (token) =>
          listVentureMessages(token, conversation.id, {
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
            "Không thể tải lịch sử trao đổi của hồ sơ tư vấn này."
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

  // Deep-link sync (?conversation=<id>&analysis=<id>)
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

    const synthetic: VentureConversation = {
      id: routeConversationId,
      title: `Phương án ${routeConversationId.slice(0, 10)}`,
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
    try {
      const { data } = await runAuthedHistoryCall(activeSession, (token) =>
        listVentureMessages(token, convId, {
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
      if (mountedRef.current) setMessagesLoadingMore(false);
    }
  };

  const handleCreateConversation = async (title?: string) => {
    const activeSession = sessionRef.current;
    if (!activeSession) return;
    setCreatingConversation(true);
    setConversationsError(null);
    try {
      const { data: created } = await runAuthedHistoryCall(
        activeSession,
        (token) => createVentureConversation(token, title)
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
      setMessagesExpanded(false);
      setActiveAnalysis(null);
      setActiveAnalysisId(null);
      setAnalysisError(null);
      setReport(null);
      setClarificationAnswers([]);
      setAssumptionAdjustments({});
      setMarketSearchSnapshot(null);
      setHistoryDrawerOpen(false);
      onSyncRouteCase?.(created.id, null, false);
      setSyncState({
        status: "synced",
        message: "Đã tạo phiên tư vấn mới",
        conversationId: created.id,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tạo phiên tư vấn mới lúc này.")
      );
    } finally {
      if (mountedRef.current) setCreatingConversation(false);
    }
  };

  const handleDetachConversation = () => {
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    syncAbortRef.current?.abort();
    activeConversationIdRef.current = null;
    activeAnalysisIdRef.current = null;
    pendingSyncRef.current = null;
    lastHandledRouteKeyRef.current = `${sessionUid ?? ""}::`;
    setActiveConversationId(null);
    setMessages([]);
    setMessagesNextPageToken(null);
    setMessagesExpanded(false);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });
    setIntakeExpanded(true);
    onSyncRouteCase?.(null, null, false);
  };

  const reconcileBackendPersistence = useCallback(
    async (
      activeSession: AuthSession,
      conversationId: string,
      analysisId: string,
      analyzedReport: VentureReport,
      derivedTitle: string
    ) => {
      syncAbortRef.current?.abort();
      const controller = new AbortController();
      syncAbortRef.current = controller;

      localReportsRef.current.set(conversationId, analyzedReport);
      pendingSyncRef.current = {
        report: analyzedReport,
        title: derivedTitle,
        conversationId,
        analysisId,
      };
      activeConversationIdRef.current = conversationId;
      activeAnalysisIdRef.current = analysisId;
      setActiveConversationId(conversationId);
      setActiveAnalysisId(analysisId);

      const nowIso = new Date().toISOString();
      setConversations((prev) => {
        const existing = prev.find((item) => item.id === conversationId);
        if (existing) {
          const updated: VentureConversation = {
            ...existing,
            updated_at: nowIso,
            latest_analysis_id: analysisId,
            active_analysis_id: analysisId,
          };
          return [updated, ...prev.filter((item) => item.id !== conversationId)];
        }
        const optimistic: VentureConversation = {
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

      const pollDelaysMs = [800, 1400, 2000, 2600, 3400, 4200, 5000];
      let latestSession = activeSession;
      let persistedAnalysis: VentureAnalysis | null = null;
      let lastError: unknown = null;

      for (const delay of pollDelaysMs) {
        try {
          await waitWithAbort(delay, controller.signal);
          const { data, session: nextSession } = await runAuthedHistoryCall(
            latestSession,
            (token) =>
              getVentureAnalysis(token, conversationId, analysisId, {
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
          const retryableStatus =
            err instanceof AuthApiError &&
            (err.status === 404 ||
              err.status === 429 ||
              err.status === 502 ||
              err.status === 503 ||
              err.status === 504);
          if (!retryableStatus) {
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
        lastHandledRouteKeyRef.current = `${latestSession.uid}:${conversationId}:${analysisId}`;
        onSyncRouteCase?.(conversationId, analysisId, true);

        void (async () => {
          try {
            const [convRes, msgRes] = await Promise.allSettled([
              runAuthedHistoryCall(latestSession, (token) =>
                listVentureConversations(token, {
                  limit: 20,
                  signal: controller.signal,
                })
              ),
              runAuthedHistoryCall(latestSession, (token) =>
                listVentureMessages(token, conversationId, {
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
      analyzedReport: VentureReport,
      derivedTitle: string
    ) => {
      if (activeConversationIdRef.current) {
        localReportsRef.current.set(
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
          (token) => createVentureConversation(token, derivedTitle)
        );
        if (!mountedRef.current) return;

        localReportsRef.current.set(created.id, analyzedReport);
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

  const triggerDevilAdvocateMemo = useCallback(
    async (
      targetReport: VentureReport,
      targetIds?: {
        conversationId?: string | null;
        analysisId?: string | null;
      }
    ) => {
      memoAbortRef.current?.abort();
      const controller = new AbortController();
      memoAbortRef.current = controller;

      setMemoBusy(true);
      setMemoError(null);

      const convId = targetIds?.conversationId ?? activeConversationIdRef.current;
      const aid = targetIds?.analysisId ?? activeAnalysisIdRef.current;

      try {
        const res = await generateVentureMemo(targetReport, {
          reasoningEffort: "low",
          idToken: sessionRef.current?.idToken,
          conversationId: convId,
          analysisId: aid,
          signal: controller.signal,
        });
        if (!mountedRef.current || controller.signal.aborted) return;

        const updatedReport: VentureReport = {
          ...targetReport,
          ai_memo: res.ai_memo,
        };
        setMemoCached(res.cached);
        setReport((prev) => (prev ? { ...prev, ai_memo: res.ai_memo } : prev));
        if (convId) {
          localReportsRef.current.set(convId, updatedReport);
        }
        const uid = sessionRef.current?.uid;
        if (uid && convId && aid) {
          const cacheKey = `${uid}:${convId}:${aid}`;
          const cachedAnalysis = analysisCacheRef.current.get(cacheKey);
          if (cachedAnalysis) {
            analysisCacheRef.current.set(cacheKey, {
              ...cachedAnalysis,
              memo_status: "completed",
              memo_generated_at: new Date().toISOString(),
              result: cachedAnalysis.result
                ? { ...cachedAnalysis.result, ai_memo: res.ai_memo }
                : updatedReport,
            });
          }
          setActiveAnalysis((prev) =>
            prev && prev.id === aid
              ? {
                  ...prev,
                  memo_status: "completed",
                  memo_generated_at: new Date().toISOString(),
                  result: prev.result
                    ? { ...prev.result, ai_memo: res.ai_memo }
                    : updatedReport,
                }
              : prev
          );
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        setMemoError(
          err instanceof Error
            ? err.message
            : "Không thể tạo bản phản biện lúc này."
        );
      } finally {
        if (mountedRef.current && memoAbortRef.current === controller) {
          setMemoBusy(false);
          memoAbortRef.current = null;
        }
      }
    },
    []
  );

  const parsedCapitalVnd = useMemo(() => {
    const digits = capitalInput.replace(/[^\d]/g, "");
    return digits ? Number(digits) : 0;
  }, [capitalInput]);

  const canSubmit = useMemo(() => {
    return (
      !busy &&
      ideaText.trim().length >= MIN_VENTURE_IDEA_LENGTH &&
      Number.isFinite(parsedCapitalVnd) &&
      parsedCapitalVnd >= 0
    );
  }, [busy, ideaText, parsedCapitalVnd]);

  const executeVentureAnalysis = useCallback(
    async (
      payload: VentureAnalyzePayload,
      submittedSig: string,
      options?: { keepExistingReportVisible?: boolean }
    ) => {
      const submitSession = sessionRef.current;
      const targetConversationId = activeConversationIdRef.current;
      const targetParentAnalysisId = targetConversationId
        ? activeAnalysisIdRef.current
        : null;

      analyzeAbortRef.current?.abort();
      memoAbortRef.current?.abort();
      syncAbortRef.current?.abort();
      const controller = new AbortController();
      analyzeAbortRef.current = controller;

      const keepVisible = Boolean(options?.keepExistingReportVisible);
      setError(null);
      if (!keepVisible) {
        setReport(null);
        setActiveAnalysis(null);
        setActiveAnalysisId(null);
        activeAnalysisIdRef.current = null;
        setMemoBusy(false);
        setMemoError(null);
        setMemoCached(false);
        setSyncState({ status: "idle" });
      }
      setAnalysisError(null);
      setAnalysisSteps([
        {id: "intake", label: "Hiểu ý tưởng và kiểm tra rủi ro", state: "pending"},
        {id: "research", label: "Tra cứu thị trường/ngách", state: "pending"},
        {id: "economics", label: "Tính chi phí, lời/lỗ và đối chiếu nguồn lực", state: "pending"},
        {id: "report", label: "Tổng hợp rủi ro, phép thử và báo cáo", state: "pending"},
      ]);
      setBusy(true);

      const clientRequestId = `va_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;

      try {
        const {
          report: analyzedReport,
          conversationId: persistedConversationId,
          analysisId: persistedAnalysisId,
        } = await analyzeVentureIdea(
          { ...payload, client_request_id: clientRequestId },
          {
            idToken: submitSession?.idToken,
            conversationId: targetConversationId,
            parentAnalysisId: targetParentAnalysisId,
            signal: controller.signal,
            onProgress: (event) => {
              if (!mountedRef.current || controller.signal.aborted || analyzeAbortRef.current !== controller || event.request_id !== clientRequestId) return;
              setAnalysisSteps(steps => steps.map(step => step.id === event.step ? {...step, state: event.state, cache_hit: event.cache_hit} : step));
            },
          }
        );

        if (!mountedRef.current || controller.signal.aborted) return;

        if (persistedConversationId && persistedAnalysisId) {
          activeConversationIdRef.current = persistedConversationId;
          activeAnalysisIdRef.current = persistedAnalysisId;
          setActiveAnalysisId(persistedAnalysisId);
        } else if (keepVisible) {
          setActiveAnalysis(null);
        }

        setReport(analyzedReport);
        setMemoBusy(false);
        setMemoError(null);
        setMemoCached(false);
        setLastInputSnapshot(payload);
        setLastSubmittedSignature(submittedSig);
        if (analyzedReport.clarification?.answered) {
          setClarificationAnswers(analyzedReport.clarification.answered);
        }
        const nextSnap =
          analyzedReport.market_reference ??
          analyzedReport.market_intelligence?.external_search_snapshot ??
          null;
        if (nextSnap && (nextSnap.status === "ok" || nextSnap.status === "partial")) {
          setMarketSearchSnapshot(nextSnap);
        } else if (nextSnap && nextSnap.search_mode === "skipped_needs_scope") {
          setMarketSearchSnapshot(null);
        }
        setIntakeExpanded(false);
        setBusy(false);
        if (!keepVisible) {
          setReportFocusTrigger((n) => n + 1);
        }
        if (analyzeAbortRef.current === controller) {
          analyzeAbortRef.current = null;
        }

        window.requestAnimationFrame(() => {
          const activeSession = sessionRef.current;
          if (activeSession) {
            const derivedTitle = buildVentureConversationTitle(
              payload.idea_text,
              analyzedReport
            );
            if (persistedConversationId && persistedAnalysisId) {
              void reconcileBackendPersistence(
                activeSession,
                persistedConversationId,
                persistedAnalysisId,
                analyzedReport,
                derivedTitle
              );
            } else {
              void syncConversationAfterAnalysis(
                activeSession,
                analyzedReport,
                derivedTitle
              );
            }
          }

          if (autoMemoAfterResult) {
            void triggerDevilAdvocateMemo(analyzedReport, {
              conversationId: persistedConversationId,
              analysisId: persistedAnalysisId,
            });
          }
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        if (err instanceof VentureApiError) {
          setError(err.message);
        } else if (err instanceof Error) {
          setError(err.message);
        } else {
          setError("Không thể hoàn tất phân tích phương án lúc này. Vui lòng thử lại.");
        }
      } finally {
        if (mountedRef.current && analyzeAbortRef.current === controller) {
          analyzeAbortRef.current = null;
          setBusy(false);
        }
      }
    },
    [
      autoMemoAfterResult,
      reconcileBackendPersistence,
      syncConversationAfterAnalysis,
      triggerDevilAdvocateMemo,
    ]
  );

  const buildCurrentOverrides = useCallback((): VentureUserOverrides => {
    const overrides: VentureUserOverrides = {};
    const uCost = parseOptionalNumber(ovUnitCost);
    const ePrice = parseOptionalNumber(ovExpectedPrice);
    const mUnits = parseOptionalNumber(ovMonthlyUnits);
    const dCust = parseOptionalNumber(ovDailyCustomers);
    const fRent = parseOptionalNumber(ovFixedRent);
    const capex = parseOptionalNumber(ovCapex);
    const promPct = parseOptionalNumber(ovPromisedPct);

    if (uCost !== null) overrides.unit_cost_vnd = uCost;
    if (ePrice !== null) overrides.expected_price_vnd = ePrice;
    if (mUnits !== null) overrides.expected_monthly_units = mUnits;
    if (dCust !== null) overrides.expected_daily_customers = dCust;
    if (fRent !== null) overrides.monthly_fixed_rent_vnd = fRent;
    if (capex !== null) overrides.sunk_equipment_capex_vnd = capex;
    if (promPct !== null) overrides.promised_return_pct_per_month = promPct;
    return overrides;
  }, [
    ovCapex,
    ovDailyCustomers,
    ovExpectedPrice,
    ovFixedRent,
    ovMonthlyUnits,
    ovPromisedPct,
    ovUnitCost,
  ]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSubmit) return;

    const trimmedIdea = ideaText.trim();
    if (trimmedIdea.length < MIN_VENTURE_IDEA_LENGTH) {
      setError("Vui lòng mô tả ý tưởng kinh doanh ít nhất 5 ký tự.");
      return;
    }

    const overrides = buildCurrentOverrides();
    const ideaChanged = Boolean(
      lastInputSnapshot?.idea_text &&
        lastInputSnapshot.idea_text.trim() !== trimmedIdea
    );
    const activeAnswers = ideaChanged ? [] : clarificationAnswers;
    const activeSnapshot = ideaChanged ? null : marketSearchSnapshot;
    const activeAdjustments = ideaChanged ? {} : assumptionAdjustments;

    if (ideaChanged) {
      setClarificationAnswers([]);
      setAssumptionAdjustments({});
      setMarketSearchSnapshot(null);
    }

    const cleanedAdj = Object.fromEntries(
      Object.entries(activeAdjustments).filter(([, v]) => v != null)
    ) as VentureAssumptionAdjustments;

    const payload: VentureAnalyzePayload = {
      idea_text: trimmedIdea,
      capital_vnd: parsedCapitalVnd,
      weekly_hours: weeklyHours,
      user_overrides: Object.keys(overrides).length > 0 ? overrides : null,
      assumption_adjustments:
        Object.keys(cleanedAdj).length > 0 ? cleanedAdj : null,
      clarification_answers: activeAnswers.length > 0 ? activeAnswers : null,
      previous_market_search_snapshot: activeSnapshot,
      use_saved_cashflow: useSavedCashflow,
      include_web_signals: includeWebSignals,
      enable_market_web_search: enableMarketWebSearch,
      include_ai_memo: false,
      minimum_reserve_months: minReserveMonths,
      n_simulations: 2000,
      reasoning_effort: "low",
    };

    await executeVentureAnalysis(payload, currentFormSignature, {
      keepExistingReportVisible: Boolean(report && !ideaChanged),
    });
  };

  const handleSubmitClarificationAnswers = useCallback(
    async (
      incomingAnswers: VentureClarificationAnswer[],
      signatureOverride?: string
    ) => {
      if (busy) return;
      const trimmedIdea = (lastInputSnapshot?.idea_text ?? ideaText).trim();
      if (trimmedIdea.length < MIN_VENTURE_IDEA_LENGTH) return;

      // Merge new answers with previous answers (replacing same field_path)
      const byPath = new Map<string, VentureClarificationAnswer>();
      for (const ans of clarificationAnswers) {
        byPath.set(ans.field_path, ans);
      }
      for (const ans of incomingAnswers) {
        byPath.set(ans.field_path, ans);
      }
      const mergedAnswers = Array.from(byPath.values());
      setClarificationAnswers(mergedAnswers);

      const overrides = buildCurrentOverrides();
      const cleanedAdj = Object.fromEntries(
        Object.entries(assumptionAdjustments).filter(([, v]) => v != null)
      ) as VentureAssumptionAdjustments;

      const payload: VentureAnalyzePayload = {
        idea_text: trimmedIdea,
        capital_vnd: lastInputSnapshot?.capital_vnd ?? parsedCapitalVnd,
        weekly_hours: lastInputSnapshot?.weekly_hours ?? weeklyHours,
        user_overrides: Object.keys(overrides).length > 0 ? overrides : null,
        assumption_adjustments:
          Object.keys(cleanedAdj).length > 0 ? cleanedAdj : null,
        clarification_answers: mergedAnswers,
        previous_market_search_snapshot: marketSearchSnapshot,
        use_saved_cashflow: useSavedCashflow,
        include_web_signals: includeWebSignals,
        enable_market_web_search: enableMarketWebSearch,
        include_ai_memo: false,
        minimum_reserve_months: minReserveMonths,
        n_simulations: 2000,
        reasoning_effort: "low",
      };

      await executeVentureAnalysis(payload, signatureOverride ?? currentFormSignature, {
        keepExistingReportVisible: true,
      });
    },
    [
      assumptionAdjustments,
      buildCurrentOverrides,
      busy,
      clarificationAnswers,
      currentFormSignature,
      enableMarketWebSearch,
      executeVentureAnalysis,
      ideaText,
      includeWebSignals,
      lastInputSnapshot,
      marketSearchSnapshot,
      minReserveMonths,
      parsedCapitalVnd,
      useSavedCashflow,
      weeklyHours,
    ]
  );

  const handleRecalculateWithAssumptions = useCallback(
    async (
      overridesPatch: VentureUserOverrides,
      adjustmentsPatch: VentureAssumptionAdjustments
    ) => {
      if (busy) return;
      const trimmedIdea = (lastInputSnapshot?.idea_text ?? ideaText).trim();
      if (trimmedIdea.length < MIN_VENTURE_IDEA_LENGTH) return;

      const nextOverrides: VentureUserOverrides = {
        ...buildCurrentOverrides(),
        ...overridesPatch,
      };
      // Sync form override inputs with quick adjustment changes
      const sigOverrides: {
        ovUnitCost?: string;
        ovExpectedPrice?: string;
        ovFixedRent?: string;
        ovMonthlyUnits?: string;
        ovCapex?: string;
      } = {};
      if (overridesPatch.unit_cost_vnd !== undefined) {
        const nextStr =
          overridesPatch.unit_cost_vnd != null
            ? formatNumberInput(String(overridesPatch.unit_cost_vnd))
            : "";
        setOvUnitCost(nextStr);
        sigOverrides.ovUnitCost = nextStr;
      }
      if (overridesPatch.expected_price_vnd !== undefined) {
        const nextStr =
          overridesPatch.expected_price_vnd != null
            ? formatNumberInput(String(overridesPatch.expected_price_vnd))
            : "";
        setOvExpectedPrice(nextStr);
        sigOverrides.ovExpectedPrice = nextStr;
      }
      if (overridesPatch.monthly_fixed_rent_vnd !== undefined) {
        const nextStr =
          overridesPatch.monthly_fixed_rent_vnd != null
            ? formatNumberInput(String(overridesPatch.monthly_fixed_rent_vnd))
            : "";
        setOvFixedRent(nextStr);
        sigOverrides.ovFixedRent = nextStr;
      }
      if (overridesPatch.expected_monthly_units !== undefined) {
        const nextStr =
          overridesPatch.expected_monthly_units != null
            ? String(overridesPatch.expected_monthly_units)
            : "";
        setOvMonthlyUnits(nextStr);
        sigOverrides.ovMonthlyUnits = nextStr;
      }

      if (overridesPatch.sunk_equipment_capex_vnd !== undefined) {
        const nextStr = overridesPatch.sunk_equipment_capex_vnd == null ? "" : formatNumberInput(String(overridesPatch.sunk_equipment_capex_vnd));
        setOvCapex(nextStr);
        sigOverrides.ovCapex = nextStr;
      }

      const nextAdjustments: VentureAssumptionAdjustments = {
        ...assumptionAdjustments,
        ...adjustmentsPatch,
      };
      setAssumptionAdjustments(nextAdjustments);

      // Update any clarification answers whose field_path was explicitly overridden so the new value takes precedence
      const overriddenKeys = new Set<string>([
        ...Object.keys(overridesPatch),
        ...Object.keys(adjustmentsPatch),
      ]);
      const updatedAnswers = clarificationAnswers.map((ans) => {
        if (!overriddenKeys.has(ans.field_path)) return ans;
        const fromOv = (overridesPatch as Record<string, number | null | undefined>)[ans.field_path];
        const fromAdj = (adjustmentsPatch as Record<string, number | null | undefined>)[ans.field_path];
        const nextVal = fromOv !== undefined ? fromOv : fromAdj;
        if (nextVal === undefined) return ans;
        return {
          ...ans,
          value: nextVal,
          is_unknown: nextVal === null,
        };
      });
      setClarificationAnswers(updatedAnswers);

      const cleanedOv = Object.fromEntries(
        Object.entries(nextOverrides).filter(([, v]) => v != null)
      ) as VentureUserOverrides;
      const cleanedAdj = Object.fromEntries(
        Object.entries(nextAdjustments).filter(([, v]) => v != null)
      ) as VentureAssumptionAdjustments;

      const payload: VentureAnalyzePayload = {
        idea_text: trimmedIdea,
        capital_vnd: lastInputSnapshot?.capital_vnd ?? parsedCapitalVnd,
        weekly_hours: lastInputSnapshot?.weekly_hours ?? weeklyHours,
        user_overrides: Object.keys(cleanedOv).length > 0 ? cleanedOv : null,
        assumption_adjustments:
          Object.keys(cleanedAdj).length > 0 ? cleanedAdj : null,
        clarification_answers: updatedAnswers.length > 0 ? updatedAnswers : null,
        previous_market_search_snapshot: marketSearchSnapshot,
        use_saved_cashflow: useSavedCashflow,
        include_web_signals: includeWebSignals,
        enable_market_web_search: enableMarketWebSearch,
        include_ai_memo: false,
        minimum_reserve_months: minReserveMonths,
        n_simulations: 2000,
        reasoning_effort: "low",
      };

      await executeVentureAnalysis(payload, buildFormSignature(sigOverrides), {
        keepExistingReportVisible: true,
      });
    },
    [
      assumptionAdjustments,
      buildCurrentOverrides,
      buildFormSignature,
      busy,
      clarificationAnswers,
      enableMarketWebSearch,
      executeVentureAnalysis,
      ideaText,
      includeWebSignals,
      lastInputSnapshot,
      marketSearchSnapshot,
      minReserveMonths,
      parsedCapitalVnd,
      useSavedCashflow,
      weeklyHours,
    ]
  );

  const handleSelectExploratoryOffer = useCallback(
    async (offer: VentureExploratoryOffer) => {
      if (busy) return;
      const specParts = [offer.brand, offer.product_name, offer.pack_spec]
        .map((s) => (s ?? "").trim())
        .filter(Boolean);
      const uniqueSpec: string[] = [];
      for (const part of specParts) {
        if (!uniqueSpec.some((prev) => prev.toLowerCase().includes(part.toLowerCase()))) {
          uniqueSpec.push(part);
        }
      }
      const productLabel = uniqueSpec.join(" — ") || offer.product_name;
      const incoming: VentureClarificationAnswer[] = [
        {
          question_id: "q_product_specific",
          field_path: "product_specific",
          label: "Sản phẩm & quy cách chọn tính",
          value: productLabel,
          is_unknown: false,
        },
      ];
      if (offer.pricing_unit) {
        incoming.push({
          question_id: "q_pricing_unit",
          field_path: "pricing_unit",
          label: "Đơn vị tính",
          value: offer.pricing_unit,
          is_unknown: false,
        });
      }
      const sigOverrides: { ovUnitCost?: string; ovExpectedPrice?: string } = {};
      if (typeof offer.price_vnd === "number" && offer.price_vnd > 0) {
        const formatted = formatNumberInput(String(Math.round(offer.price_vnd)));
        if (offer.price_type === "wholesale") {
          setOvUnitCost(formatted);
          sigOverrides.ovUnitCost = formatted;
          incoming.push({
            question_id: "q_unit_cost",
            field_path: "unit_cost_vnd",
            label: "Giá nhập tham khảo đã chọn",
            value: offer.price_vnd,
            is_unknown: false,
          });
        } else {
          setOvExpectedPrice(formatted);
          sigOverrides.ovExpectedPrice = formatted;
          incoming.push({
            question_id: "q_expected_price",
            field_path: "expected_price_vnd",
            label: "Giá bán tham khảo đã chọn",
            value: offer.price_vnd,
            is_unknown: false,
          });
        }
      }
      await handleSubmitClarificationAnswers(incoming, buildFormSignature(sigOverrides));
    },
    [buildFormSignature, busy, handleSubmitClarificationAnswers]
  );

  const handleStopWaiting = () => {
    analyzeAbortRef.current?.abort();
    analyzeAbortRef.current = null;
    setBusy(false);
    setError(
      report
        ? "Đã dừng chờ cập nhật trên trình duyệt. Báo cáo hiện tại vẫn được giữ nguyên."
        : "Đã dừng chờ phản hồi trên trình duyệt. Giả định bạn đã nhập vẫn được giữ nguyên."
    );
  };

  const handleResetAll = () => {
    analyzeAbortRef.current?.abort();
    memoAbortRef.current?.abort();
    setBusy(false);
    setMemoBusy(false);
    setMemoError(null);
    setError(null);
    setReport(null);
    setLastInputSnapshot(null);
    setLastSubmittedSignature(null);
    setClarificationAnswers([]);
    setAssumptionAdjustments({});
    setMarketSearchSnapshot(null);
    setIntakeExpanded(false);

    handleDetachConversation();
  };

  const handleApplySampleIdea = (sample: VentureSampleIdea) => {
    setIdeaText(sample.ideaText);
    setCapitalInput(sample.capitalVnd.toLocaleString("vi-VN"));
    setWeeklyHours(sample.weeklyHours);
    setError(null);
  };

  const handleApplyBenchmark = (
    archetype: string,
    item: VentureBenchmarkItem
  ) => {
    const suggestedCap = Math.max(
      2_000_000,
      Math.round(item.min_viable_capex_vnd || 5_000_000)
    );
    setCapitalInput(suggestedCap.toLocaleString("vi-VN"));
    setIdeaText(
      `Mình dự định triển khai mô hình "${item.sub_category_label}" (${
        ARCHETYPE_LABELS[archetype] ?? archetype
      }) với số vốn ban đầu khoảng ${formatVnd(
        suggestedCap
      )} và dành ${weeklyHours} giờ mỗi tuần để vận hành.`
    );
    setError(null);
  };

  const activeConversation = useMemo(
    () => conversations.find((item) => item.id === activeConversationId) ?? null,
    [conversations, activeConversationId]
  );

  const commandCases = useMemo<CommandCaseItem[]>(
    () =>
      conversations.map((conv) => ({
        id: conv.id,
        label: conv.title,
        hint: `Khởi nghiệp · ${formatVietnamDateTime(conv.updated_at)}`,
        onSelect: () => void openConversation(conv, { syncUrl: true }),
      })),
    [conversations, openConversation]
  );

  const waitingDescription = useMemo(() => {
    if (useSavedCashflow && session) {
      return "Đang đọc mô tả ý tưởng, kiểm tra rủi ro ban đầu và đối chiếu hồ sơ dòng tiền đã lưu...";
    }
    return "Đang đọc mô tả ý tưởng, kiểm tra dấu hiệu rủi ro và chuẩn bị bước phân tích tiếp theo...";
  }, [session, useSavedCashflow]);

  const currentChatbotReport = useMemo<ActivePageReport | null>(() => {
    if (!report) return null;
    const title =
      activeConversation?.title ||
      report.ml_classification?.sub_category_label ||
      "Báo cáo Tư vấn khởi nghiệp";
    return {
      module: "venture",
      title,
      conversationId: activeConversationId,
      analysisId: activeAnalysisId,
      report: report as unknown as Record<string, unknown>,
    };
  }, [activeAnalysisId, activeConversation?.title, activeConversationId, report]);

  const handleOpenChatbot = useCallback(() => {
    if (onOpenChatbot) {
      onOpenChatbot(currentChatbotReport);
      return;
    }
    if (currentChatbotReport) {
      savePendingChatbotReport(currentChatbotReport);
      onNavigate(
        buildChatbotReportUrl({
          module: "venture",
          conversationId: currentChatbotReport.conversationId,
          analysisId: currentChatbotReport.analysisId,
          title: currentChatbotReport.title,
        })
      );
    } else {
      onNavigate("/chatbot");
    }
  }, [currentChatbotReport, onNavigate, onOpenChatbot]);

  useEffect(() => {
    onActiveReportChange?.(currentChatbotReport);
  }, [currentChatbotReport, onActiveReportChange]);

  useEffect(() => {
    return () => {
      onActiveReportChange?.(null);
    };
  }, [onActiveReportChange]);

  const hasActiveReport = Boolean(report);
  const isUpdatingReport = busy && Boolean(report);
  const activeReportArchetypeLabel = useMemo(() => {
    if (!report) return "";
    return (
      report.ml_classification?.archetype_label ||
      (report.ml_classification?.archetype
        ? ARCHETYPE_LABELS[report.ml_classification.archetype] ??
          report.ml_classification.archetype
        : "Chưa phân loại")
    );
  }, [report]);

  return (
    <WorkspaceShell
      activeNav="venture"
      title="Tư vấn khởi nghiệp"
      subtitle="Xem ý tưởng có phù hợp với vốn và thời gian của bạn, rồi lên kế hoạch thử nhỏ trước khi bỏ tiền."
      breadcrumbCaseTitle={activeConversation?.title ?? null}
      hidePageHeader={hasActiveReport}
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
              Lịch sử phương án
              {session && conversations.length > 0
                ? ` (${conversations.length})`
                : ""}
            </span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={handleOpenChatbot}
          >
            <ChatCircleDots size={15} weight="regular" aria-hidden="true" />
            <span>Hỏi AI</span>
          </button>
        </>
      }
    >
      <div className={`va-page ${hasActiveReport ? "is-report-mode" : ""}`}>
      {!session && routeConversationId && (
        <div className="ws-callout is-accent" style={{ marginBottom: "16px" }}>
          <WarningCircle size={19} weight="fill" aria-hidden="true" />
          <div className="ws-callout-body">
            <strong>Phương án này yêu cầu đăng nhập để mở lại.</strong>
            <span>
              Đăng nhập bằng tài khoản sở hữu hồ sơ để tải đúng phiên bản kịch
              bản từ đường dẫn hiện tại.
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

      {hasActiveReport && report && (
        <VentureReportHeader
          report={report}
          inputSnapshot={lastInputSnapshot}
          archetypeLabel={activeReportArchetypeLabel}
          activeConversation={activeConversation}
          activeAnalysis={activeAnalysis}
          activeAnalysisId={activeAnalysisId}
          analysisLoading={analysisLoading}
          analysisError={analysisError}
          syncState={syncState}
          hasSession={Boolean(session)}
          conversationsCount={conversations.length}
          messagesCount={messages.length}
          messagesExpanded={messagesExpanded}
          intakeExpanded={intakeExpanded}
          isDirtyAfterReport={isDirtyAfterReport}
          updating={isUpdatingReport}
          updatingElapsedSeconds={busyElapsedSeconds}
          updateError={report ? error : null}
          onCancelUpdate={handleStopWaiting}
          onDismissUpdateError={() => setError(null)}
          onToggleIntake={() => setIntakeExpanded((prev) => !prev)}
          onOpenChatbot={handleOpenChatbot}
          onOpenHistory={() => setHistoryDrawerOpen(true)}
          onToggleMessages={() => setMessagesExpanded((prev) => !prev)}
          onPrint={() => window.print()}
          onDetachConversation={handleDetachConversation}
          onResetAll={handleResetAll}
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
      )}

      <VentureConversationPanel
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
        embeddedHeaderMode={hasActiveReport}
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

      <VentureHistoryDrawer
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

      {(!report || intakeExpanded) && (
        <div className={hasActiveReport ? "va-inline-intake-wrap" : undefined}>
          <VentureIntakeForm
            sampleIdeas={SAMPLE_IDEAS}
            archetypeLabels={ARCHETYPE_LABELS}
            ideaText={ideaText}
            onChangeIdeaText={setIdeaText}
            capitalInput={capitalInput}
            onChangeCapitalInput={(val) => setCapitalInput(formatNumberInput(val))}
            weeklyHours={weeklyHours}
            onChangeWeeklyHours={setWeeklyHours}
            minReserveMonths={minReserveMonths}
            onChangeMinReserveMonths={setMinReserveMonths}
            useSavedCashflow={useSavedCashflow}
            onChangeUseSavedCashflow={setUseSavedCashflow}
            includeWebSignals={includeWebSignals}
            onChangeIncludeWebSignals={setIncludeWebSignals}
            enableMarketWebSearch={enableMarketWebSearch}
            onChangeEnableMarketWebSearch={setEnableMarketWebSearch}
            autoMemoAfterResult={autoMemoAfterResult}
            onChangeAutoMemoAfterResult={setAutoMemoAfterResult}
            advancedOpen={advancedOpen}
            onToggleAdvanced={() => setAdvancedOpen((prev) => !prev)}
            ovUnitCost={ovUnitCost}
            onChangeOvUnitCost={(val) => setOvUnitCost(formatNumberInput(val))}
            ovExpectedPrice={ovExpectedPrice}
            onChangeOvExpectedPrice={(val) =>
              setOvExpectedPrice(formatNumberInput(val))
            }
            ovMonthlyUnits={ovMonthlyUnits}
            onChangeOvMonthlyUnits={setOvMonthlyUnits}
            ovDailyCustomers={ovDailyCustomers}
            onChangeOvDailyCustomers={setOvDailyCustomers}
            ovFixedRent={ovFixedRent}
            onChangeOvFixedRent={(val) => setOvFixedRent(formatNumberInput(val))}
            ovCapex={ovCapex}
            onChangeOvCapex={(val) => setOvCapex(formatNumberInput(val))}
            ovPromisedPct={ovPromisedPct}
            onChangeOvPromisedPct={setOvPromisedPct}
            benchmarksData={benchmarksData}
            benchmarksLoading={benchmarksLoading}
            benchmarksError={benchmarksError}
            selectedBenchArchetype={selectedBenchArchetype}
            onSelectBenchArchetype={setSelectedBenchArchetype}
            onApplySampleIdea={handleApplySampleIdea}
            onApplyBenchmark={handleApplyBenchmark}
            hasSession={Boolean(session)}
            hasReport={Boolean(report)}
            isDirtyAfterReport={isDirtyAfterReport}
            busy={busy}
            canSubmit={canSubmit}
            error={error}
            onCollapseIntake={() => setIntakeExpanded(false)}
            onSubmit={handleSubmit}
          />
        </div>
      )}

      <WorkspaceWaitingPanel
        open={busy}
        title="Đang phân tích phương án khởi nghiệp"
        description={waitingDescription}
        honestMode
        serverSteps={analysisSteps}
        onStopWaiting={handleStopWaiting}
      />

      {hasActiveReport && report && (
        <div
          ref={reportTopRef}
          className="wa-report-anchor"
          style={{ marginTop: intakeExpanded ? "28px" : "0" }}
        >
          <VentureReportView
            report={report}
            inputSnapshot={lastInputSnapshot}
            archetypeLabels={ARCHETYPE_LABELS}
            breakingPointLabels={BREAKING_POINT_LABELS}
            unitEconLabels={UNIT_ECON_LABELS}
            isDirtyAfterReport={isDirtyAfterReport}
            focusTrigger={reportFocusTrigger}
            busy={busy}
            memoBusy={memoBusy}
            memoError={memoError}
            memoCached={memoCached}
            onSubmitClarificationAnswers={(answers) =>
              void handleSubmitClarificationAnswers(answers)
            }
            onSelectExploratoryOffer={(offer) =>
              void handleSelectExploratoryOffer(offer)
            }
            onRecalculateWithAssumptions={(ovPatch, adjPatch) =>
              void handleRecalculateWithAssumptions(ovPatch, adjPatch)
            }
            onGenerateMemo={() => void triggerDevilAdvocateMemo(report)}
            onOpenCashflow={onOpenCashflow}
            onNavigate={onNavigate}
          />
        </div>
      )}
      </div>
    </WorkspaceShell>
  );
}

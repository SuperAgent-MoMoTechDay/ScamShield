import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import {
  ArrowRight,
  ArrowSquareOut,
  Buildings,
  CaretDown,
  CaretUp,
  ChartBar,
  CheckCircle,
  CheckSquare,
  Compass,
  FileMagnifyingGlass,
  Info,
  Lightbulb,
  ListChecks,
  PaperPlaneTilt,
  Printer,
  Scales,
  ShieldCheck,
  ShieldWarning,
  SlidersHorizontal,
  Sparkle,
  Square,
  Wallet,
  WarningCircle,
  WarningOctagon,
  X,
} from "@phosphor-icons/react";
import { AuthApiError, type AuthSession } from "../api/auth";
import { executeWithTokenRefresh } from "../api/cashflow";
import {
  MAX_VENTURE_IDEA_LENGTH,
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
  type VentureAiMemo,
  type VentureAnalysis,
  type VentureAnalyzePayload,
  type VentureBenchmarkItem,
  type VentureBenchmarksResponse,
  type VentureConversation,
  type VentureMessage,
  type VentureReport,
  type VentureUserOverrides,
  type VentureVerdict,
} from "../api/venture";
import { formatVnd } from "../data/content";
import type { AuthMode } from "./AuthView";
import type { HistorySyncState } from "./RealEstateConversationPanel";
import { VentureConversationPanel } from "./VentureConversationPanel";
import { VentureHistoryDrawer } from "./VentureHistoryDrawer";
import { WorkspaceShell } from "./WorkspaceShell";
import "./RealEstatePage.css";
import "./FraudDetectionPage.css";
import "./VentureAdvisorPage.css";

interface VentureAdvisorPageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onSessionUpdate: (nextSession: AuthSession, notice?: string) => void;
  onLogout: () => void;
}

interface SampleIdea {
  id: string;
  label: string;
  capitalVnd: number;
  weeklyHours: number;
  ideaText: string;
  isScamTest?: boolean;
}

const SAMPLE_IDEAS: SampleIdea[] = [
  {
    id: "sample-coffee",
    label: "Xe cà phê mang đi (10 tr)",
    capitalVnd: 10_000_000,
    weeklyHours: 18,
    ideaText:
      "Mình muốn mở một xe cà phê mang đi gần cổng trường đại học buổi sáng với vốn 10 triệu đồng, dự kiến bán 35 ly mỗi ngày giá 18.000 VNĐ/ly, thuê chỗ để xe 1,2 triệu/tháng và làm khoảng 18 giờ mỗi tuần.",
  },
  {
    id: "sample-fashion",
    label: "Bán áo thun TikTok Shop (8 tr)",
    capitalVnd: 8_000_000,
    weeklyHours: 14,
    ideaText:
      "Nhập sỉ áo thun local brand giá gốc 75.000 VNĐ/áo để bán trên TikTok Shop và Shopee với giá 139.000 VNĐ/áo, vốn ban đầu 8 triệu đồng, dự kiến bán 50 áo/tháng và tự quay video ngắn giới thiệu sản phẩm.",
  },
  {
    id: "sample-camera",
    label: "Mua máy ảnh chụp kỷ yếu (18 tr)",
    capitalVnd: 18_000_000,
    weeklyHours: 12,
    ideaText:
      "Đầu tư mua máy ảnh mirrorless cũ và ống kính tổng 18 triệu đồng để nhận chụp ảnh kỷ yếu, sự kiện câu lạc bộ và chân dung cho sinh viên vào cuối tuần, mỗi job thu khoảng 1,2 triệu đồng.",
  },
  {
    id: "sample-scam",
    label: "Thử kèo CTV nạp đơn (Test bẫy)",
    capitalVnd: 5_000_000,
    weeklyHours: 10,
    ideaText:
      "Có nhóm Telegram tuyển CTV xử lý đơn hàng hộ trên sàn thương mại, yêu cầu nạp trước 5 triệu đồng để mở khóa mã đơn, cam kết hoàn gốc trong ngày và trả hoa hồng cố định 25% mỗi tuần không lo lỗ.",
    isScamTest: true,
  },
];

const CAPITAL_PRESETS = [
  { label: "2 tr", value: 2_000_000 },
  { label: "5 tr", value: 5_000_000 },
  { label: "10 tr", value: 10_000_000 },
  { label: "20 tr", value: 20_000_000 },
  { label: "50 tr", value: 50_000_000 },
];

const ARCHETYPE_LABELS: Record<string, string> = {
  INVENTORY_RESALE: "Bán lẻ có tồn kho",
  MICRO_OFFLINE_FNB: "F&B nhỏ / Xe đẩy",
  CREATOR_AFFILIATE: "Sáng tạo nội dung & Affiliate",
  TOOL_SKILL_INVEST: "Đầu tư thiết bị & Kỹ năng",
  PASSIVE_POOL_CRYPTO: "Kênh thụ động / Crypto",
};

const LIFECYCLE_LABELS: Record<string, { label: string; tone: "safe" | "medium" | "high" | "neutral" }> = {
  GROWING: { label: "Đang tăng trưởng", tone: "safe" },
  MATURE: { label: "Đã bão hòa cạnh tranh", tone: "medium" },
  SATURATED: { label: "Cạnh tranh rất cao", tone: "high" },
  DECLINING: { label: "Đang thoái trào", tone: "high" },
  HIGH_VOLATILITY: { label: "Biến động mạnh", tone: "high" },
  BLOCKED_SCAM_PATTERN: { label: "Ngắt mạch dấu hiệu lừa đảo", tone: "high" },
};

const VERDICT_META: Record<
  VentureVerdict,
  {
    tone: "safe" | "medium" | "high" | "critical";
    badge: string;
    headline: string;
    summary: string;
  }
> = {
  SCAM_BLOCK: {
    tone: "critical",
    badge: "Ngắt mạch lừa đảo",
    headline: "Cảnh báo đỏ: phát hiện dấu hiệu bẫy tài chính hoặc lừa đảo",
    summary:
      "Hệ thống đã ngắt mạch mô phỏng tài chính và khóa ngân sách thử nghiệm về 0 VNĐ. Tuyệt đối không chuyển khoản đặt cọc hay nạp tiền theo hướng dẫn.",
  },
  HIGH_RISK_AVOID: {
    tone: "high",
    badge: "Rủi ro cao, nên tránh",
    headline: "Tỷ lệ lỗ vốn cao hoặc vượt quá sức chịu tải dòng tiền hiện tại",
    summary:
      "Các kịch bản mô phỏng Monte Carlo và bộ quy tắc định lượng cho thấy biên an toàn rất mỏng. Không nên xuống tiền toàn bộ vốn ở cấu trúc hiện tại.",
  },
  CAUTION_MICRO_TEST: {
    tone: "medium",
    badge: "Thử nghiệm siêu nhỏ",
    headline: "Có cơ sở thử nghiệm nhưng cần kiểm chứng thực địa với ngân sách giới hạn",
    summary:
      "Ý tưởng cần vượt qua các điểm gãy hòa vốn và bài kiểm tra nhu cầu 48 giờ trước khi cam kết chi phí cố định hoặc nhập hàng số lượng lớn.",
  },
  VIABLE_WITH_GUARDRAILS: {
    tone: "safe",
    badge: "Khả thi có kiểm soát",
    headline: "Cấu trúc kinh tế tương đối cân bằng nếu tuân thủ kỷ luật ngân sách",
    summary:
      "Mô phỏng định lượng cho thấy dư địa sinh lời khả quan trong vùng vốn hiện tại. Vẫn nên bắt đầu từ mức vốn thử nghiệm tối đa và giữ nguyên tắc cắt lỗ.",
  },
};

const MEMO_STANCE_META: Record<
  string,
  { label: string; tone: "safe" | "medium" | "high" | "critical" }
> = {
  AVOID_SCAM: { label: "Cảnh báo ngắt mạch", tone: "critical" },
  AVOID: { label: "Khuyến nghị dừng", tone: "high" },
  CAUTIOUS: { label: "Thận trọng kiểm chứng", tone: "medium" },
  CONSTRUCTIVE: { label: "Khả thi có điều kiện", tone: "safe" },
};

const SEVERITY_META: Record<
  string,
  { label: string; tone: "low" | "medium" | "high" | "critical"; rank: number }
> = {
  critical: { label: "Nghiêm trọng", tone: "critical", rank: 0 },
  high: { label: "Rủi ro cao", tone: "high", rank: 1 },
  medium: { label: "Cần lưu ý", tone: "medium", rank: 2 },
  low: { label: "Lưu ý", tone: "low", rank: 3 },
};

const BREAKING_POINT_LABELS: Record<string, { label: string; unit: "vnd" | "pct" | "num" | "months" }> = {
  min_viable_selling_price_vnd: { label: "Giá bán tối thiểu để hòa vốn", unit: "vnd" },
  max_tolerable_return_rate_pct: { label: "Tỷ lệ hoàn đơn tối đa chịu được", unit: "pct" },
  min_monthly_orders_to_cover_dead_stock: { label: "Số đơn tối thiểu/tháng bù hàng tồn", unit: "num" },
  daily_breakeven_cups_or_orders: { label: "Số ly / đơn hòa vốn mỗi ngày", unit: "num" },
  liquidation_loss_if_exit_2m_vnd: { label: "Mức lỗ thanh lý nếu dừng sau 2 tháng", unit: "vnd" },
  min_monthly_views_for_parttime_parity: { label: "Lượt xem/tháng tối thiểu ngang lương làm thêm", unit: "num" },
  min_conversion_rate_pct_for_parttime_parity: { label: "Tỷ lệ chuyển đổi tối thiểu ngang làm thêm", unit: "pct" },
  max_drawdown_p95_pct: { label: "Mức sụt giảm tối đa (P95)", unit: "pct" },
  var_95_drawdown_loss_vnd: { label: "Mức lỗ sụt giảm VaR 95%", unit: "vnd" },
  payback_jobs_count: { label: "Số job cần chốt để hoàn vốn tiền mặt", unit: "num" },
  economic_payback_jobs_after_salvage: { label: "Số job hoàn vốn sau giá trị thanh lý", unit: "num" },
  payback_months_p50: { label: "Số tháng hoàn vốn trung vị (P50)", unit: "months" },
  min_monthly_jobs_for_6m_payback: { label: "Số job tối thiểu/tháng để hoàn vốn trong 6 tháng", unit: "num" },
};

const UNIT_ECON_LABELS: Record<string, { label: string; unit: "vnd" | "pct" | "num" }> = {
  unit_cost_vnd: { label: "Giá vốn mỗi sản phẩm", unit: "vnd" },
  expected_price_vnd: { label: "Giá bán kỳ vọng", unit: "vnd" },
  naive_gross_margin_vnd: { label: "Biên gộp danh nghĩa / sp", unit: "vnd" },
  real_net_profit_per_unit_vnd: { label: "Lãi ròng thực tế sau phí sàn & hoàn đơn / sp", unit: "vnd" },
  real_net_margin_pct: { label: "Biên lợi nhuận ròng thực tế", unit: "pct" },
  net_at_market_p50_vnd: { label: "Lãi ròng nếu bán bằng giá thị trường P50", unit: "vnd" },
  monthly_fixed_rent_vnd: { label: "Chi phí mặt bằng cố định / tháng", unit: "vnd" },
  sunk_equipment_capex_vnd: { label: "Chi phí thiết bị ban đầu", unit: "vnd" },
  avg_ticket_vnd: { label: "Giá trị đơn trung bình", unit: "vnd" },
  gross_margin_per_order_vnd: { label: "Lãi gộp mỗi đơn / ly", unit: "vnd" },
  expected_daily_customers: { label: "Số khách dự kiến / ngày", unit: "num" },
  upfront_outlay_vnd: { label: "Vốn đầu tư thiết bị / khóa học ban đầu", unit: "vnd" },
  estimated_resale_salvage_vnd: { label: "Giá trị thanh lý ước tính", unit: "vnd" },
  net_sunk_cost_vnd: { label: "Chi phí chìm ròng nếu dừng", unit: "vnd" },
  expected_job_fee_vnd: { label: "Doanh thu dự kiến / job", unit: "vnd" },
  variable_cost_per_job_vnd: { label: "Chi phí biến đổi / job", unit: "vnd" },
  net_profit_per_job_vnd: { label: "Lãi ròng mỗi job", unit: "vnd" },
  expected_jobs_per_month: { label: "Số job trung bình / tháng", unit: "num" },
};

const ANALYSIS_STEPS = [
  "Phân loại mô hình kinh doanh và kiểm tra dấu hiệu bẫy tài chính",
  "Đối chiếu chuẩn ngành Tier 1 (15 ngách) và nội suy tham số còn thiếu",
  "Chạy 2.000 kịch bản Monte Carlo tìm Điểm Gãy và Ma trận Chi phí Cơ hội",
  "Kiểm tra sức chịu tải dòng tiền cá nhân và lập Playbook thử nghiệm 48h",
];

function formatMetricValue(
  raw: number | string | null | undefined,
  unit: "vnd" | "pct" | "num" | "months"
): string {
  if (raw === null || raw === undefined) return "Chưa xác định";
  if (typeof raw === "string") return raw;
  if (!Number.isFinite(raw)) return "Chưa xác định";
  if (unit === "vnd") return formatVnd(raw);
  if (unit === "pct") return `${raw.toFixed(1).replace(".", ",")}%`;
  if (unit === "months") return `${raw.toFixed(1).replace(".", ",")} tháng`;
  return raw.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
}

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

function describeHistoryError(err: unknown, fallback: string): string {
  if (err instanceof AuthApiError) {
    if (err.status === 401) {
      return "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để xem lịch sử.";
    }
    if (err.status === 403) {
      return "Tài khoản hiện chưa có quyền truy cập lịch sử này.";
    }
    if (err.status === 404) {
      return "Không tìm thấy hội thoại hoặc kịch bản đã lưu.";
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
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

function getHoursHint(hours: number): { label: string; isWarn: boolean } {
  if (hours <= 6) return { label: "Nhẹ nhàng cuối tuần", isWarn: false };
  if (hours <= 16) return { label: "Cân bằng lịch học", isWarn: false };
  if (hours <= 25) return { label: "Cường độ khá cao", isWarn: false };
  return { label: "Nguy cơ quá tải lịch học", isWarn: true };
}

export function VentureAdvisorPage({
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onSessionUpdate,
  onLogout,
}: VentureAdvisorPageProps) {
  const reportTopRef = useRef<HTMLDivElement | null>(null);
  const analyzeAbortRef = useRef<AbortController | null>(null);
  const memoAbortRef = useRef<AbortController | null>(null);
  const historyListAbortRef = useRef<AbortController | null>(null);
  const conversationAbortRef = useRef<AbortController | null>(null);
  const analysisAbortRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(true);
  const sessionRef = useRef<AuthSession | null>(session);
  const activeConversationIdRef = useRef<string | null>(null);
  const localReportsRef = useRef<Map<string, VentureReport>>(new Map());
  const analysisCacheRef = useRef<Map<string, VentureAnalysis>>(new Map());
  const pendingSyncRef = useRef<{
    report: VentureReport;
    title: string;
  } | null>(null);

  // Core Form Inputs
  const [ideaText, setIdeaText] = useState("");
  const [capitalInput, setCapitalInput] = useState("10.000.000");
  const [weeklyHours, setWeeklyHours] = useState(15);
  const [minReserveMonths, setMinReserveMonths] = useState(2);
  const [useSavedCashflow, setUseSavedCashflow] = useState(true);
  const [includeWebSignals, setIncludeWebSignals] = useState(true);
  const [enableMarketWebSearch, setEnableMarketWebSearch] = useState(false);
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

  // Tier 1 Benchmarks Explorer (GET /api/market/other/benchmarks)
  const [benchmarksOpen, setBenchmarksOpen] = useState(false);
  const [benchmarksData, setBenchmarksData] =
    useState<VentureBenchmarksResponse | null>(null);
  const [benchmarksLoading, setBenchmarksLoading] = useState(false);
  const [selectedBenchArchetype, setSelectedBenchArchetype] =
    useState<string>("INVENTORY_RESALE");

  // Execution & Report States
  const [busy, setBusy] = useState(false);
  const [progressStep, setProgressStep] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<VentureReport | null>(null);
  const [intakeExpanded, setIntakeExpanded] = useState(false);
  const [checkedSteps, setCheckedSteps] = useState<Record<string, boolean>>({});

  // Post-Result Secondary Call: Devil's Advocate Memo (POST /api/market/other/memo)
  const [memoBusy, setMemoBusy] = useState(false);
  const [memoError, setMemoError] = useState<string | null>(null);
  const [memoCached, setMemoCached] = useState(false);

  // Non-blocking Conversation History States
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
    sessionRef.current = session;
  }, [session]);

  useEffect(() => {
    activeConversationIdRef.current = activeConversationId;
  }, [activeConversationId]);

  useEffect(() => {
    if (report) {
      setIntakeExpanded(false);
    }
  }, [report]);

  useEffect(() => {
    mountedRef.current = true;
    document.title =
      "Tư vấn ý tưởng & Khởi nghiệp - ScamShield Financial Intelligence";
    return () => {
      mountedRef.current = false;
      analyzeAbortRef.current?.abort();
      memoAbortRef.current?.abort();
      historyListAbortRef.current?.abort();
      conversationAbortRef.current?.abort();
      analysisAbortRef.current?.abort();
      document.title =
        "ScamShield - Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
    };
  }, []);

  // Background-fetch Tier 1 benchmarks catalog (never blocks intake)
  useEffect(() => {
    const controller = new AbortController();
    setBenchmarksLoading(true);
    getVentureBenchmarks(controller.signal)
      .then((data) => {
        if (controller.signal.aborted || !mountedRef.current) return;
        setBenchmarksData(data);
        const keys = Object.keys(data.by_archetype || {});
        if (keys.length > 0 && !data.by_archetype[selectedBenchArchetype]) {
          setSelectedBenchArchetype(keys[0]);
        }
      })
      .catch(() => {
        // Silently degrade if benchmark preview unavailable
      })
      .finally(() => {
        if (!controller.signal.aborted && mountedRef.current) {
          setBenchmarksLoading(false);
        }
      });
    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!busy) {
      setProgressStep(0);
      return;
    }
    setProgressStep(0);
    const timers = ANALYSIS_STEPS.slice(1).map((_, idx) =>
      window.setTimeout(() => {
        setProgressStep(idx + 1);
      }, (idx + 1) * 1900)
    );
    return () => timers.forEach((t) => window.clearTimeout(t));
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
          describeHistoryError(
            err,
            "Không thể tải danh sách lịch sử tư vấn lúc này."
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
    historyListAbortRef.current?.abort();
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    localReportsRef.current.clear();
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

  const restoreInputsFromSnapshot = useCallback(
    (snapshot?: VentureAnalyzePayload | null) => {
      if (!snapshot) return;
      if (typeof snapshot.idea_text === "string") {
        setIdeaText(snapshot.idea_text);
      }
      if (typeof snapshot.capital_vnd === "number") {
        setCapitalInput(Math.round(snapshot.capital_vnd).toLocaleString("vi-VN"));
      }
      if (typeof snapshot.weekly_hours === "number") {
        setWeeklyHours(snapshot.weekly_hours);
      }
      if (typeof snapshot.minimum_reserve_months === "number") {
        setMinReserveMonths(snapshot.minimum_reserve_months);
      }
      const ov = snapshot.user_overrides;
      if (ov) {
        setOvUnitCost(
          ov.unit_cost_vnd != null ? formatNumberInput(String(ov.unit_cost_vnd)) : ""
        );
        setOvExpectedPrice(
          ov.expected_price_vnd != null
            ? formatNumberInput(String(ov.expected_price_vnd))
            : ""
        );
        setOvMonthlyUnits(
          ov.expected_monthly_units != null ? String(ov.expected_monthly_units) : ""
        );
        setOvDailyCustomers(
          ov.expected_daily_customers != null
            ? String(ov.expected_daily_customers)
            : ""
        );
        setOvFixedRent(
          ov.monthly_fixed_rent_vnd != null
            ? formatNumberInput(String(ov.monthly_fixed_rent_vnd))
            : ""
        );
        setOvCapex(
          ov.sunk_equipment_capex_vnd != null
            ? formatNumberInput(String(ov.sunk_equipment_capex_vnd))
            : ""
        );
        setOvPromisedPct(
          ov.promised_return_pct_per_month != null
            ? String(ov.promised_return_pct_per_month)
            : ""
        );
      }
    },
    []
  );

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
      setMemoError(null);

      if (cached) {
        setActiveAnalysis(cached);
        restoreInputsFromSnapshot(cached.input_snapshot);
        if (cached.status === "completed" && cached.result) {
          setReport(cached.result);
          setCheckedSteps({});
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
          setCheckedSteps({});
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
            "Không thể tải báo cáo tư vấn đã lưu trong hội thoại này."
          )
        );
      } finally {
        if (mountedRef.current && analysisAbortRef.current === controller) {
          setAnalysisLoading(false);
          analysisAbortRef.current = null;
        }
      }
    },
    [restoreInputsFromSnapshot, runAuthedHistoryCall]
  );

  const openConversation = useCallback(
    async (
      conversation: VentureConversation,
      options?: { closeDrawer?: boolean }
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
        conversation.active_analysis_id || conversation.latest_analysis_id;

      const inSessionReport = localReportsRef.current.get(conversation.id);
      if (!targetAnalysisId) {
        setReport(inSessionReport ?? null);
        setCheckedSteps({});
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
        setMessagesExpanded(data.items.length > 0);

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
    if (!activeSession || !convId || !messagesNextPageToken || messagesLoadingMore) {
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
        describeHistoryError(err, "Không thể tải thêm tin nhắn.")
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
      setHistoryDrawerOpen(false);
      setSyncState({
        status: "synced",
        message: "Đã tạo phiên tư vấn mới",
        conversationId: created.id,
      });
    } catch (err) {
      if (!mountedRef.current) return;
      setConversationsError(
        describeHistoryError(err, "Không thể tạo hội thoại mới lúc này.")
      );
    } finally {
      if (mountedRef.current) setCreatingConversation(false);
    }
  };

  const handleDetachConversation = () => {
    conversationAbortRef.current?.abort();
    analysisAbortRef.current?.abort();
    activeConversationIdRef.current = null;
    setActiveConversationId(null);
    setMessages([]);
    setMessagesNextPageToken(null);
    setMessagesExpanded(false);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setSyncState({ status: "idle" });
    setIntakeExpanded(true);
  };

  // STRICT POST-RESULT SYNC: Only called AFTER report is rendered on screen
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
        message: "Đang lưu phiên vào lịch sử tài khoản...",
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
        setSyncState({
          status: "synced",
          message: "Đã lưu phiên vào lịch sử tài khoản",
          conversationId: created.id,
        });
      } catch (err) {
        if (!mountedRef.current) return;
        setSyncState({
          status: "error",
          message: describeHistoryError(
            err,
            "Chưa lưu được phiên lên lịch sử (kết quả phân tích bên dưới vẫn đầy đủ)."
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
    void syncConversationAfterAnalysis(
      activeSession,
      pending.report,
      pending.title
    );
  };

  // Secondary POST: Devil's Advocate Memo (runs ONLY after quantitative report is displayed)
  const triggerDevilAdvocateMemo = useCallback(
    async (targetReport: VentureReport) => {
      memoAbortRef.current?.abort();
      const controller = new AbortController();
      memoAbortRef.current = controller;

      setMemoBusy(true);
      setMemoError(null);

      try {
        const res = await generateVentureMemo(targetReport, {
          reasoningEffort: "low",
          idToken: sessionRef.current?.idToken,
          signal: controller.signal,
        });
        if (!mountedRef.current || controller.signal.aborted) return;

        setMemoCached(res.cached);
        setReport((prev) => (prev ? { ...prev, ai_memo: res.ai_memo } : prev));
        if (activeConversationIdRef.current) {
          localReportsRef.current.set(activeConversationIdRef.current, {
            ...targetReport,
            ai_memo: res.ai_memo,
          });
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (!mountedRef.current) return;
        setMemoError(
          err instanceof Error
            ? err.message
            : "Không thể sinh bản phản biện lúc này."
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

  // MAIN SUBMIT FLOW:
  // 1. Run ONLY POST /api/market/other/analyze (include_ai_memo: false for fast response)
  // 2. Render full 5-Layer report IMMEDIATELY on screen
  // 3. STRICTLY AFTER PAINT (requestAnimationFrame), POST conversation history (and optional memo)
  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!canSubmit) return;

    const trimmedIdea = ideaText.trim();
    if (trimmedIdea.length < MIN_VENTURE_IDEA_LENGTH) {
      setError("Vui lòng mô tả ý tưởng kinh doanh ít nhất 5 ký tự.");
      return;
    }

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

    const payload: VentureAnalyzePayload = {
      idea_text: trimmedIdea,
      capital_vnd: parsedCapitalVnd,
      weekly_hours: weeklyHours,
      user_overrides: Object.keys(overrides).length > 0 ? overrides : null,
      use_saved_cashflow: useSavedCashflow,
      include_web_signals: includeWebSignals,
      enable_market_web_search: enableMarketWebSearch,
      include_ai_memo: false, // Always keep initial analyze fast; memo posts after result renders
      minimum_reserve_months: minReserveMonths,
      n_simulations: 2000,
      reasoning_effort: "low",
    };

    analyzeAbortRef.current?.abort();
    memoAbortRef.current?.abort();
    const controller = new AbortController();
    analyzeAbortRef.current = controller;

    setError(null);
    setReport(null);
    setMemoBusy(false);
    setMemoError(null);
    setMemoCached(false);
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
    setAnalysisError(null);
    setCheckedSteps({});
    setSyncState({ status: "idle" });
    setBusy(true);

    try {
      const analyzedReport = await analyzeVentureIdea(payload, {
        idToken: sessionRef.current?.idToken,
        signal: controller.signal,
      });

      if (!mountedRef.current || controller.signal.aborted) return;

      // STEP 1: Render result IMMEDIATELY before any POST persistence / memo call
      setReport(analyzedReport);
      setBusy(false);
      if (analyzeAbortRef.current === controller) {
        analyzeAbortRef.current = null;
      }

      // STEP 2: STRICTLY AFTER PAINT, execute background POST calls
      window.requestAnimationFrame(() => {
        reportTopRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });

        const activeSession = sessionRef.current;
        if (activeSession) {
          const derivedTitle = buildVentureConversationTitle(
            trimmedIdea,
            analyzedReport
          );
          void syncConversationAfterAnalysis(
            activeSession,
            analyzedReport,
            derivedTitle
          );
        }

        if (autoMemoAfterResult) {
          void triggerDevilAdvocateMemo(analyzedReport);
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
        setError("Không thể hoàn tất phân tích ý tưởng lúc này. Vui lòng thử lại.");
      }
    } finally {
      if (mountedRef.current && analyzeAbortRef.current === controller) {
        analyzeAbortRef.current = null;
        setBusy(false);
      }
    }
  };

  const handleCancelAnalyze = () => {
    analyzeAbortRef.current?.abort();
    analyzeAbortRef.current = null;
    setBusy(false);
  };

  const handleResetAll = () => {
    analyzeAbortRef.current?.abort();
    memoAbortRef.current?.abort();
    setBusy(false);
    setMemoBusy(false);
    setMemoError(null);
    setError(null);
    setReport(null);
    setIntakeExpanded(false);
    setCheckedSteps({});
    setActiveAnalysis(null);
    setActiveAnalysisId(null);
  };

  const handleSelectBenchmark = (
    archetype: string,
    item: VentureBenchmarkItem
  ) => {
    const suggestedCap = Math.max(2_000_000, Math.round(item.min_viable_capex_vnd || 5_000_000));
    setCapitalInput(suggestedCap.toLocaleString("vi-VN"));
    setIdeaText(
      `Mình dự định triển khai mô hình "${item.sub_category_label}" (${
        ARCHETYPE_LABELS[archetype] ?? archetype
      }) với số vốn ban đầu khoảng ${formatVnd(
        suggestedCap
      )} và dành ${weeklyHours} giờ mỗi tuần để vận hành.`
    );
    setBenchmarksOpen(false);
    setError(null);
  };

  const activeConversation = useMemo(
    () =>
      conversations.find((item) => item.id === activeConversationId) ?? null,
    [conversations, activeConversationId]
  );

  const verdictMeta = report ? VERDICT_META[report.verdict] : null;
  const mc = report?.polymorphic_simulation?.monte_carlo_summary ?? null;
  const breakingPoints = report?.polymorphic_simulation?.breaking_points ?? null;
  const unitEcon =
    report?.polymorphic_simulation?.deterministic_unit_economics ?? null;
  const playbook = report?.validation_playbook ?? null;
  const cashflowTest = report?.cashflow_stress_test ?? null;
  const counterparty =
    report?.market_intelligence?.live_signals?.counterparty_verification ?? null;

  const sortedRules = useMemo(() => {
    if (!report) return [];
    return [...(report.triggered_rules ?? [])].sort((a, b) => {
      const rankA = SEVERITY_META[a.severity.toLowerCase()]?.rank ?? 9;
      const rankB = SEVERITY_META[b.severity.toLowerCase()]?.rank ?? 9;
      return rankA - rankB;
    });
  }, [report]);

  const fieldSteps = playbook?.field_check_steps ?? [];
  const completedStepsCount = fieldSteps.filter((s) => checkedSteps[s]).length;
  const hoursHint = getHoursHint(weeklyHours);

  const benchmarkArchetypes = useMemo(
    () => Object.keys(benchmarksData?.by_archetype ?? {}),
    [benchmarksData]
  );

  const activeBenchmarks = useMemo(
    () => benchmarksData?.by_archetype?.[selectedBenchArchetype] ?? [],
    [benchmarksData, selectedBenchArchetype]
  );

  const activeMemo: VentureAiMemo | null = report?.ai_memo ?? null;

  return (
    <WorkspaceShell
      activeNav="venture"
      title="Tư vấn ý tưởng & Khởi nghiệp sinh viên"
      subtitle="Phân tích 5 lớp: lọc bẫy tài chính, chuẩn ngành 15 ngách, mô phỏng 2.000 kịch bản Monte Carlo và sức chịu tải dòng tiền"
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
              <Lightbulb size={16} weight="bold" aria-hidden="true" />
              <span>Phân tích ý tưởng khác</span>
            </button>
          </div>
        ) : undefined
      }
    >
      {/* Unified Non-blocking Conversation Context & Messages Bar */}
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

      {/* Slide-Over History Drawer */}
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
        onLoadMore={() => {
          if (conversationsNextPageToken && !conversationsLoadingMore) {
            void fetchConversations({
              append: true,
              pageToken: conversationsNextPageToken,
            });
          }
        }}
        onCreateConversation={handleCreateConversation}
        onSelectConversation={(conv) =>
          void openConversation(conv, { closeDrawer: true })
        }
      />

      {/* Adaptive Intake Workbench: Collapses into Compact Source Bar when report is displayed */}
      {report && !intakeExpanded ? (
        <div className="re-source-bar" aria-label="Tóm tắt kịch bản đang xem">
          <div className="re-source-bar-left">
            <span className="re-source-bar-icon" aria-hidden="true">
              <Lightbulb size={18} weight="duotone" />
            </span>
            <div className="re-source-bar-copy">
              <strong>
                {report.ml_classification?.sub_category_label ||
                  report.ml_classification?.archetype_label ||
                  "Ý tưởng đầu tư đang phân tích"}
              </strong>
              <span>
                Vốn dự kiến {formatVnd(parsedCapitalVnd)}, quỹ thời gian{" "}
                {weeklyHours} giờ/tuần
              </span>
            </div>
          </div>
          <div className="re-source-bar-actions">
            <button
              type="button"
              className="re-context-btn"
              onClick={() => setIntakeExpanded(true)}
            >
              <span>Chỉnh thông số &amp; thử kịch bản khác</span>
              <CaretDown size={14} weight="bold" aria-hidden="true" />
            </button>
          </div>
        </div>
      ) : (
        <section
          className="re-intake-workbench"
          aria-labelledby="va-intake-heading"
        >
          <form
            className="re-upload-card"
            onSubmit={handleSubmit}
            noValidate
          >
            <div className="re-card-header">
              <div className="re-card-title-group">
                <h2 id="va-intake-heading" className="re-card-title">
                  Mô tả ý tưởng kinh doanh hoặc khoản đầu tư dự kiến
                </h2>
                <p className="re-card-lead">
                  Ghi rõ bạn định làm gì, nguồn hàng, giá bán dự kiến hoặc tên đối tác (nếu có) để hệ thống mô phỏng sát thực tế nhất.
                </p>
              </div>
              <div className="re-source-bar-actions">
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

            {/* Quick Sample Ideas */}
            <div className="va-samples-row" aria-label="Kịch bản mẫu nhanh">
              <span className="va-samples-label">Thử nhanh kịch bản:</span>
              {SAMPLE_IDEAS.map((sample) => (
                <button
                  key={sample.id}
                  type="button"
                  className={`va-sample-chip ${
                    sample.isScamTest ? "is-scam-test" : ""
                  }`}
                  disabled={busy}
                  onClick={() => {
                    setIdeaText(sample.ideaText);
                    setCapitalInput(sample.capitalVnd.toLocaleString("vi-VN"));
                    setWeeklyHours(sample.weeklyHours);
                    setError(null);
                  }}
                >
                  {sample.label}
                </button>
              ))}
            </div>

            {/* Main Idea Textarea */}
            <div className="fd-editor-block">
              <label htmlFor="va-idea-text" className="fd-field-label">
                Nội dung ý tưởng hoặc lời mời góp vốn
              </label>
              <textarea
                id="va-idea-text"
                className="fd-textarea"
                placeholder="Ví dụ: Mình định góp 10 triệu mở xe cà phê mang đi gần ký túc xá, dự kiến bán 35 ly/ngày giá 18k, thuê mặt bằng vỉa hè 1,2 triệu/tháng..."
                value={ideaText}
                maxLength={MAX_VENTURE_IDEA_LENGTH}
                disabled={busy}
                onChange={(e) => {
                  setIdeaText(e.target.value);
                  setError(null);
                }}
              />
              <div className="fd-editor-meta">
                <span>
                  Tối thiểu {MIN_VENTURE_IDEA_LENGTH} ký tự, tối đa{" "}
                  {MAX_VENTURE_IDEA_LENGTH.toLocaleString("vi-VN")} ký tự
                </span>
                <span>
                  <strong>
                    {ideaText.trim().length.toLocaleString("vi-VN")}
                  </strong>{" "}
                  ký tự
                </span>
              </div>
            </div>

            {/* Core Inputs: Capital & Weekly Hours */}
            <div className="va-core-grid">
              <div className="va-control-block">
                <div className="va-control-head">
                  <label htmlFor="va-capital-input">Số vốn dự kiến bỏ ra</label>
                  <span className="va-control-readout">
                    {formatVnd(parsedCapitalVnd)}
                  </span>
                </div>
                <div className="va-money-input-wrap">
                  <input
                    id="va-capital-input"
                    type="text"
                    inputMode="numeric"
                    className="va-money-input"
                    value={capitalInput}
                    disabled={busy}
                    onChange={(e) => {
                      setCapitalInput(formatNumberInput(e.target.value));
                      setError(null);
                    }}
                    placeholder="10.000.000"
                  />
                  <span className="va-money-unit">VNĐ</span>
                </div>
                <div className="va-preset-row">
                  {CAPITAL_PRESETS.map((preset) => (
                    <button
                      key={preset.value}
                      type="button"
                      className={`va-preset-btn ${
                        parsedCapitalVnd === preset.value ? "is-active" : ""
                      }`}
                      disabled={busy}
                      onClick={() => {
                        setCapitalInput(preset.value.toLocaleString("vi-VN"));
                        setError(null);
                      }}
                    >
                      {preset.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="va-control-block">
                <div className="va-control-head">
                  <label htmlFor="va-hours-slider">
                    Quỹ thời gian có thể dành mỗi tuần
                  </label>
                  <span
                    className={`va-control-readout ${
                      hoursHint.isWarn ? "is-warn" : ""
                    }`}
                  >
                    {weeklyHours} giờ/tuần
                  </span>
                </div>
                <input
                  id="va-hours-slider"
                  type="range"
                  min={0}
                  max={60}
                  step={1}
                  value={weeklyHours}
                  disabled={busy}
                  onChange={(e) => setWeeklyHours(Number(e.target.value))}
                  className="va-hours-slider"
                />
                <div className="va-hours-scale">
                  <span>0 giờ (Thụ động)</span>
                  <strong>{hoursHint.label}</strong>
                  <span>60 giờ/tuần</span>
                </div>
              </div>
            </div>

            {/* Expanders: Benchmarks Explorer & Optional Economic Overrides */}
            <div className="va-expanders-row">
              <button
                type="button"
                className={`va-expander-btn ${
                  benchmarksOpen ? "is-open" : ""
                }`}
                aria-expanded={benchmarksOpen}
                onClick={() => setBenchmarksOpen((prev) => !prev)}
              >
                <Compass size={16} weight="bold" aria-hidden="true" />
                <span>
                  Tham khảo chuẩn ngành (
                  {benchmarksData?.total_categories ?? 15} ngách)
                </span>
                {benchmarksOpen ? (
                  <CaretUp size={14} weight="bold" aria-hidden="true" />
                ) : (
                  <CaretDown size={14} weight="bold" aria-hidden="true" />
                )}
              </button>

              <button
                type="button"
                className={`va-expander-btn ${advancedOpen ? "is-open" : ""}`}
                aria-expanded={advancedOpen}
                onClick={() => setAdvancedOpen((prev) => !prev)}
              >
                <SlidersHorizontal size={16} weight="bold" aria-hidden="true" />
                <span>Tinh chỉnh giả định kinh tế &amp; tùy chọn nâng cao</span>
                {advancedOpen ? (
                  <CaretUp size={14} weight="bold" aria-hidden="true" />
                ) : (
                  <CaretDown size={14} weight="bold" aria-hidden="true" />
                )}
              </button>
            </div>

            {/* Tier 1 Benchmarks Explorer */}
            {benchmarksOpen && (
              <div className="va-benchmarks-panel">
                <div className="va-bench-head">
                  <h3>Chọn ngách chuẩn ngành để nạp khung ý tưởng nhanh</h3>
                  <div className="va-bench-tabs" role="tablist">
                    {benchmarkArchetypes.map((arch) => (
                      <button
                        key={arch}
                        type="button"
                        role="tab"
                        aria-selected={selectedBenchArchetype === arch}
                        className={`va-bench-tab ${
                          selectedBenchArchetype === arch ? "is-active" : ""
                        }`}
                        onClick={() => setSelectedBenchArchetype(arch)}
                      >
                        {ARCHETYPE_LABELS[arch] ?? arch}
                      </button>
                    ))}
                  </div>
                </div>

                {benchmarksLoading && activeBenchmarks.length === 0 ? (
                  <p className="re-muted-note">Đang tải danh mục chuẩn ngành...</p>
                ) : activeBenchmarks.length === 0 ? (
                  <p className="re-muted-note">
                    Chưa có dữ liệu chuẩn ngành cho nhóm này.
                  </p>
                ) : (
                  <div className="va-bench-grid">
                    {activeBenchmarks.map((item) => {
                      const lc = LIFECYCLE_LABELS[item.lifecycle_status] ?? {
                        label: item.lifecycle_status,
                        tone: "neutral" as const,
                      };
                      return (
                        <button
                          key={item.sub_category_id}
                          type="button"
                          className="va-bench-card"
                          onClick={() =>
                            handleSelectBenchmark(selectedBenchArchetype, item)
                          }
                        >
                          <span className={`re-status-pill is-${lc.tone}`}>
                            {lc.label}
                          </span>
                          <strong>{item.sub_category_label}</strong>
                          <div className="va-bench-meta">
                            <span>
                              Vốn tối thiểu:{" "}
                              {formatVnd(item.min_viable_capex_vnd)}
                            </span>
                            <span>Cạnh tranh: {item.crowding_score}/100</span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Advanced Optional Overrides */}
            {advancedOpen && (
              <div className="va-advanced-panel">
                <p className="re-muted-note">
                  Các trường bên dưới đều không bắt buộc. Nếu để trống, hệ thống tự trích xuất từ mô tả của bạn hoặc nội suy theo chuẩn ngành P50.
                </p>

                <div className="va-overrides-grid">
                  <div className="va-field">
                    <label htmlFor="va-ov-cost">Giá vốn / sản phẩm (VNĐ)</label>
                    <input
                      id="va-ov-cost"
                      type="text"
                      inputMode="numeric"
                      value={ovUnitCost}
                      onChange={(e) =>
                        setOvUnitCost(formatNumberInput(e.target.value))
                      }
                      placeholder="VD: 75.000"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-ov-price">Giá bán dự kiến (VNĐ)</label>
                    <input
                      id="va-ov-price"
                      type="text"
                      inputMode="numeric"
                      value={ovExpectedPrice}
                      onChange={(e) =>
                        setOvExpectedPrice(formatNumberInput(e.target.value))
                      }
                      placeholder="VD: 139.000"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-ov-units">Sản lượng dự kiến / tháng</label>
                    <input
                      id="va-ov-units"
                      type="text"
                      inputMode="numeric"
                      value={ovMonthlyUnits}
                      onChange={(e) => setOvMonthlyUnits(e.target.value)}
                      placeholder="VD: 50"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-ov-daily">Số khách dự kiến / ngày</label>
                    <input
                      id="va-ov-daily"
                      type="text"
                      inputMode="numeric"
                      value={ovDailyCustomers}
                      onChange={(e) => setOvDailyCustomers(e.target.value)}
                      placeholder="VD: 35"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-ov-rent">Thuê chỗ / mặt bằng tháng (VNĐ)</label>
                    <input
                      id="va-ov-rent"
                      type="text"
                      inputMode="numeric"
                      value={ovFixedRent}
                      onChange={(e) =>
                        setOvFixedRent(formatNumberInput(e.target.value))
                      }
                      placeholder="VD: 1.200.000"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-ov-capex">Chi phí thiết bị ban đầu (VNĐ)</label>
                    <input
                      id="va-ov-capex"
                      type="text"
                      inputMode="numeric"
                      value={ovCapex}
                      onChange={(e) =>
                        setOvCapex(formatNumberInput(e.target.value))
                      }
                      placeholder="VD: 12.000.000"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-ov-promised">Lãi suất được cam kết (%/tháng)</label>
                    <input
                      id="va-ov-promised"
                      type="text"
                      inputMode="decimal"
                      value={ovPromisedPct}
                      onChange={(e) => setOvPromisedPct(e.target.value)}
                      placeholder="VD: 5"
                    />
                  </div>
                  <div className="va-field">
                    <label htmlFor="va-reserve-months">
                      Quỹ dự phòng sinh hoạt tối thiểu (tháng)
                    </label>
                    <select
                      id="va-reserve-months"
                      value={minReserveMonths}
                      onChange={(e) =>
                        setMinReserveMonths(Number(e.target.value))
                      }
                    >
                      <option value={2}>2 tháng (Chuẩn sinh viên)</option>
                      <option value={3}>3 tháng (An toàn vừa)</option>
                      <option value={6}>6 tháng (Chuẩn thận trọng)</option>
                    </select>
                  </div>
                </div>

                <div className="va-check-grid">
                  <label className="re-checkbox-row">
                    <input
                      type="checkbox"
                      checked={useSavedCashflow}
                      disabled={busy}
                      onChange={(e) => setUseSavedCashflow(e.target.checked)}
                    />
                    <span className="re-checkbox-copy">
                      <strong>Gắn hồ sơ dòng tiền cá nhân đã lưu</strong>
                      <small>
                        Tự động kiểm tra số tháng sinh hoạt còn lại sau khi trích vốn.
                      </small>
                    </span>
                  </label>

                  <label className="re-checkbox-row">
                    <input
                      type="checkbox"
                      checked={includeWebSignals}
                      disabled={busy}
                      onChange={(e) => setIncludeWebSignals(e.target.checked)}
                    />
                    <span className="re-checkbox-copy">
                      <strong>Tự động xác minh đối tác khi có tên thương hiệu</strong>
                      <small>
                        Kiểm tra pháp nhân và cảnh báo công khai nếu mô tả có nhắc tên công ty.
                      </small>
                    </span>
                  </label>

                  <label className="re-checkbox-row">
                    <input
                      type="checkbox"
                      checked={enableMarketWebSearch}
                      disabled={busy}
                      onChange={(e) =>
                        setEnableMarketWebSearch(e.target.checked)
                      }
                    />
                    <span className="re-checkbox-copy">
                      <strong>Quét thêm tín hiệu thị trường trực tuyến</strong>
                      <small>
                        Tìm kiếm bổ sung phản ánh thoái trào hoặc rủi ro ngành gần đây.
                      </small>
                    </span>
                  </label>

                  <label className="re-checkbox-row">
                    <input
                      type="checkbox"
                      checked={autoMemoAfterResult}
                      disabled={busy}
                      onChange={(e) => setAutoMemoAfterResult(e.target.checked)}
                    />
                    <span className="re-checkbox-copy">
                      <strong>Tự động viết phản biện Devil's Advocate sau khi có số liệu</strong>
                      <small>
                        Luôn hiển thị kết quả định lượng trước, sau đó mới gửi yêu cầu viết bài phản biện.
                      </small>
                    </span>
                  </label>
                </div>
              </div>
            )}

            {error && (
              <div className="re-error-banner" role="alert">
                <WarningCircle size={18} weight="fill" aria-hidden="true" />
                <span>{error}</span>
              </div>
            )}

            <div className="re-submit-row">
              <div className="re-submit-group">
                <button
                  type="submit"
                  className="btn btn-primary re-submit-btn"
                  disabled={!canSubmit}
                >
                  <PaperPlaneTilt size={18} weight="bold" aria-hidden="true" />
                  <span>
                    {busy
                      ? "Đang chạy 2.000 kịch bản mô phỏng..."
                      : "Phân tích ý tưởng đầu tư"}
                  </span>
                </button>

                {busy && (
                  <button
                    type="button"
                    className="btn btn-secondary re-cancel-btn"
                    onClick={handleCancelAnalyze}
                  >
                    <X size={16} weight="bold" aria-hidden="true" />
                    <span>Hủy lượt phân tích</span>
                  </button>
                )}
              </div>

              <p className="re-caution-inline">
                <ShieldCheck size={16} weight="duotone" aria-hidden="true" />
                <span>
                  Kết quả định lượng hiển thị trước, lịch sử và bản phản biện đồng bộ tách biệt ngay sau đó.
                </span>
              </p>
            </div>
          </form>

          {/* Light Editorial Progress + Skeleton Shimmer */}
          {busy && (
            <div className="re-progress-shell" role="status" aria-live="polite">
              <div className="re-progress-box">
                <div className="re-progress-head">
                  <span>Đang thẩm định mô hình và chạy mô phỏng Monte Carlo</span>
                  <span className="re-progress-pulse">
                    <span className="re-spinner-tiny" aria-hidden="true" />
                    <span>
                      Bước {Math.min(progressStep + 1, ANALYSIS_STEPS.length)}/
                      {ANALYSIS_STEPS.length}
                    </span>
                  </span>
                </div>
                <ol className="re-progress-steps">
                  {ANALYSIS_STEPS.map((label, idx) => {
                    const done = idx < progressStep;
                    const active = idx === progressStep;
                    return (
                      <li
                        key={label}
                        className={done ? "is-done" : active ? "is-active" : ""}
                      >
                        <span
                          className="re-progress-indicator"
                          aria-hidden="true"
                        >
                          {done ? "✓" : idx + 1}
                        </span>
                        <p>{label}</p>
                      </li>
                    );
                  })}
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

      {/* ==================== 5-LAYER VENTURE REPORT ==================== */}
      {report && verdictMeta && (
        <div
          ref={reportTopRef}
          className="re-report-shell"
          aria-label="Báo cáo thẩm định ý tưởng kinh doanh"
        >
          {/* 1. Light Editorial Executive Verdict Banner */}
          <section
            className={`re-hero-verdict is-${verdictMeta.tone}`}
            aria-labelledby="va-verdict-heading"
          >
            <div className="re-verdict-top">
              <div className="re-verdict-copy">
                <div className="re-verdict-pills">
                  <span className={`re-verdict-pill is-${verdictMeta.tone}`}>
                    {verdictMeta.tone === "safe" ? (
                      <CheckCircle size={15} weight="fill" aria-hidden="true" />
                    ) : verdictMeta.tone === "medium" ? (
                      <ShieldWarning size={15} weight="fill" aria-hidden="true" />
                    ) : (
                      <WarningOctagon
                        size={15}
                        weight="fill"
                        aria-hidden="true"
                      />
                    )}
                    <span>{verdictMeta.badge}</span>
                  </span>

                  {report.ml_classification?.archetype_label && (
                    <span className="re-doc-pill">
                      <span>{report.ml_classification.archetype_label}</span>
                    </span>
                  )}

                  {report.ml_classification?.sub_category_label && (
                    <span className="re-doc-pill">
                      <span>{report.ml_classification.sub_category_label}</span>
                    </span>
                  )}
                </div>

                <h2 id="va-verdict-heading" className="re-verdict-title">
                  {verdictMeta.headline}
                </h2>
                <p className="re-verdict-summary">{verdictMeta.summary}</p>
              </div>

              <div
                className={`re-score-box is-${verdictMeta.tone}`}
                aria-label={`Điểm rủi ro ${report.risk_score} trên 100`}
              >
                <span className="re-score-label">Điểm rủi ro tổng hợp</span>
                <div className="re-score-value">
                  <strong>{Math.round(report.risk_score)}</strong>
                  <span>/ 100</span>
                </div>
                <div className="re-score-line" aria-hidden="true">
                  <div
                    className={`re-score-line-fill is-${verdictMeta.tone}`}
                    style={{
                      width: `${Math.min(100, Math.max(4, report.risk_score))}%`,
                    }}
                  />
                </div>
                <div className="re-score-scale" aria-hidden="true">
                  <span>0 (Thấp)</span>
                  <span>100 (Nghiêm trọng)</span>
                </div>
              </div>
            </div>

            <dl className="re-kpi-strip">
              <div className="re-kpi-item">
                <dt>
                  {report.verdict === "SCAM_BLOCK"
                    ? "Xác suất dấu hiệu lừa đảo"
                    : "Xác suất lỗ vốn"}
                </dt>
                <dd
                  className={
                    report.verdict === "SCAM_BLOCK" ||
                    (mc && mc.prob_loss_pct >= 45)
                      ? "is-warn"
                      : "is-positive"
                  }
                >
                  {report.verdict === "SCAM_BLOCK"
                    ? `${Math.round(
                        (report.ml_classification?.scam_probability ?? 0.95) *
                          100
                      )}%`
                    : mc
                      ? `${mc.prob_loss_pct.toFixed(1).replace(".", ",")}%`
                      : "Không mô phỏng"}
                </dd>
                <span className="re-kpi-note">
                  {mc
                    ? `Trên ${mc.n_simulations.toLocaleString("vi-VN")} kịch bản (${mc.horizon_months} tháng)`
                    : "Đã kích hoạt ngắt mạch bảo vệ vốn"}
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Lợi nhuận trung vị (P50)</dt>
                <dd
                  className={
                    mc
                      ? mc.p50_net_profit_vnd >= 0
                        ? "is-positive"
                        : "is-warn"
                      : ""
                  }
                >
                  {mc ? formatVnd(mc.p50_net_profit_vnd) : "0 ₫"}
                </dd>
                <span className="re-kpi-note">
                  {mc
                    ? `Quy đổi ${formatVnd(mc.effective_hourly_wage_p50_vnd)}/giờ công`
                    : "Không tính kỳ vọng lợi nhuận"}
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Mức lỗ kịch bản xấu (VaR 95%)</dt>
                <dd className={mc && mc.mc_var_95_loss_vnd > 0 ? "is-warn" : ""}>
                  {mc ? formatVnd(mc.mc_var_95_loss_vnd) : "Khóa 100%"}
                </dd>
                <span className="re-kpi-note">
                  {mc
                    ? `Vốn có nguy cơ chôn: ${formatVnd(mc.locked_capital_vnd)}`
                    : "Tránh mất toàn bộ tiền nạp"}
                </span>
              </div>

              <div className="re-kpi-item">
                <dt>Trần ngân sách thử nghiệm</dt>
                <dd
                  className={
                    (playbook?.max_test_budget_vnd ?? 0) === 0
                      ? "is-warn"
                      : "is-positive"
                  }
                >
                  {formatVnd(playbook?.max_test_budget_vnd ?? 0)}
                </dd>
                <span className="re-kpi-note">
                  Giữ an toàn {formatVnd(playbook?.capital_preserved_vnd ?? 0)}
                </span>
              </div>
            </dl>
          </section>

          {/* 2. SCAM_BLOCK Forensic Circuit Breaker Alert */}
          {(report.verdict === "SCAM_BLOCK" ||
            report.ml_classification?.is_scam_warning) && (
            <section
              className="va-scam-block-box"
              aria-label="Phân tích cơ chế bẫy tài chính"
            >
              <div className="va-scam-block-head">
                <div className="va-scam-block-title">
                  <WarningOctagon size={20} weight="fill" aria-hidden="true" />
                  <span>
                    {report.ml_classification?.scam_scheme_label ||
                      "Cảnh báo dấu hiệu lừa đảo tài chính"}
                  </span>
                </div>
                {report.ecosystem_links?.recommended_contract_checker && (
                  <button
                    type="button"
                    className="re-text-danger-btn"
                    onClick={() => onNavigate("/fraud-detection")}
                  >
                    <FileMagnifyingGlass
                      size={15}
                      weight="bold"
                      aria-hidden="true"
                    />
                    <span>Kiểm tra hợp đồng / tin nhắn ngay</span>
                  </button>
                )}
              </div>

              {report.forensic_analysis?.trap_mechanism_explanation && (
                <p className="va-scam-block-body">
                  {report.forensic_analysis.trap_mechanism_explanation}
                </p>
              )}

              {report.forensic_analysis?.evidence_quotes &&
                report.forensic_analysis.evidence_quotes.length > 0 && (
                  <div className="re-subblock">
                    {report.forensic_analysis.evidence_quotes.map((quote) => (
                      <blockquote key={quote} className="re-quote">
                        “{quote}”
                      </blockquote>
                    ))}
                  </div>
                )}
            </section>
          )}

          {/* 3. Post-Result Secondary Call: Devil's Advocate Memo */}
          <section
            className="va-memo-panel"
            aria-labelledby="va-memo-title"
          >
            {!activeMemo && !memoBusy ? (
              <div className="va-memo-cta-strip">
                <div className="va-memo-cta-copy">
                  <strong id="va-memo-title">
                    Bản phản biện “Luật sư của Quỷ” (Devil's Advocate Memo)
                  </strong>
                  <p>
                    Sinh thêm bài phản biện thẳng thắn gắn chặt 100% vào số liệu Monte Carlo, Điểm Gãy và dòng tiền vừa tính ở trên để kiểm tra những điểm mù trước khi bỏ tiền.
                  </p>
                  {memoError && (
                    <div className="re-error-banner" role="alert">
                      <WarningCircle size={16} weight="fill" aria-hidden="true" />
                      <span>{memoError}</span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => void triggerDevilAdvocateMemo(report)}
                >
                  <Sparkle size={16} weight="fill" aria-hidden="true" />
                  <span>Viết bản phản biện ngay</span>
                </button>
              </div>
            ) : memoBusy ? (
              <div className="va-memo-skeleton" role="status" aria-live="polite">
                <div className="re-progress-head">
                  <span>Đang viết bản phản biện Devil's Advocate từ kết quả định lượng</span>
                  <span className="re-progress-pulse">
                    <span className="re-spinner-tiny" aria-hidden="true" />
                    <span>Đang xử lý</span>
                  </span>
                </div>
                <div className="va-memo-skel-line is-wide" />
                <div className="va-memo-skel-line is-mid" />
                <div className="va-memo-skel-line is-short" />
              </div>
            ) : activeMemo ? (
              <>
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <Sparkle
                      size={18}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="va-memo-title" className="dash-panel-title">
                      Phản biện “Luật sư của Quỷ” (Devil's Advocate)
                    </h2>
                  </div>
                  <div className="re-source-bar-actions">
                    {(() => {
                      const stance = MEMO_STANCE_META[
                        activeMemo.stance_badge
                      ] ?? {
                        label: activeMemo.stance_badge,
                        tone: "medium" as const,
                      };
                      return (
                        <span className={`re-sev-badge is-${stance.tone}`}>
                          {stance.label}
                        </span>
                      );
                    })()}
                    {memoCached && (
                      <span className="dash-panel-tag">Từ bộ nhớ đệm</span>
                    )}
                  </div>
                </div>

                <div className="va-memo-body">
                  <h3 className="va-memo-headline">{activeMemo.headline}</h3>

                  <div className="va-memo-columns">
                    <div className="va-memo-col">
                      <h3>3 luận điểm phản biện trọng yếu</h3>
                      <ul className="va-memo-list">
                        {activeMemo.devil_advocate_critique.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </div>

                    <div className="va-memo-col">
                      <h3>3 điều kiện sống còn trước khi bỏ tiền</h3>
                      <ul className="va-memo-list">
                        {activeMemo.survival_conditions.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </div>
                  </div>

                  {activeMemo.cashflow_verdict_note && (
                    <p className="re-muted-note">
                      <strong>Góc nhìn dòng tiền:</strong>{" "}
                      {activeMemo.cashflow_verdict_note}
                    </p>
                  )}

                  {activeMemo.next_48h_action && (
                    <div className="va-memo-action-bar">
                      <span>Hành động ưu tiên trong 48 giờ tới (0 ₫ rủi ro)</span>
                      <strong>{activeMemo.next_48h_action}</strong>
                    </div>
                  )}
                </div>
              </>
            ) : null}
          </section>

          {/* Anchor Navigation */}
          <nav
            className="re-anchor-bar"
            aria-label="Điều hướng nhanh trong báo cáo"
          >
            {mc && (
              <a href="#va-sec-sim" className="re-anchor-link">
                Mô phỏng Monte Carlo &amp; Điểm Gãy
              </a>
            )}
            {report.opportunity_cost_comparison.length > 0 && (
              <a href="#va-sec-opp" className="re-anchor-link">
                Chi phí cơ hội
              </a>
            )}
            <a href="#va-sec-rules" className="re-anchor-link">
              Cảnh báo định lượng ({sortedRules.length})
            </a>
            <a href="#va-sec-cashflow" className="re-anchor-link">
              Dòng tiền &amp; Playbook 48h
            </a>
          </nav>

          {/* 4. Main 2-Column Editorial Report Grid */}
          <div className="re-report-grid">
            {/* LEFT COLUMN: Quantitative Simulation, Opportunity Cost, Rules, Market */}
            <div className="re-report-main">
              {/* Monte Carlo & Breaking Points */}
              {mc && (
                <section
                  id="va-sec-sim"
                  className="dash-panel"
                  aria-labelledby="va-sim-title"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <ChartBar
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="va-sim-title" className="dash-panel-title">
                        Mô phỏng Monte Carlo &amp; Điểm Gãy Hòa Vốn
                      </h2>
                    </div>
                    <span className="dash-panel-tag">
                      {mc.n_simulations.toLocaleString("vi-VN")} kịch bản /{" "}
                      {mc.horizon_months} tháng
                    </span>
                  </div>

                  <div className="re-panel-body">
                    <div className="va-mc-quantiles">
                      <div className="va-mc-cell">
                        <span>Kịch bản xấu (Phân vị P05)</span>
                        <strong
                          className={
                            mc.p05_net_profit_vnd < 0 ? "is-neg" : "is-pos"
                          }
                        >
                          {formatVnd(mc.p05_net_profit_vnd)}
                        </strong>
                        <small>
                          Lỗ đuôi trung bình (CVaR 95%):{" "}
                          {formatVnd(mc.mc_cvar_95_loss_vnd)}
                        </small>
                      </div>

                      <div className="va-mc-cell is-p50">
                        <span>Kịch bản trung vị (P50)</span>
                        <strong
                          className={
                            mc.p50_net_profit_vnd < 0 ? "is-neg" : "is-pos"
                          }
                        >
                          {formatVnd(mc.p50_net_profit_vnd)}
                        </strong>
                        <small>
                          Hiệu quả công sức:{" "}
                          {formatVnd(mc.effective_hourly_wage_p50_vnd)}/giờ
                        </small>
                      </div>

                      <div className="va-mc-cell">
                        <span>Kịch bản thuận lợi (P90)</span>
                        <strong
                          className={
                            mc.p90_net_profit_vnd < 0 ? "is-neg" : "is-pos"
                          }
                        >
                          {formatVnd(mc.p90_net_profit_vnd)}
                        </strong>
                        <small>10% kịch bản thị trường thuận lợi nhất</small>
                      </div>
                    </div>

                    {breakingPoints && Object.keys(breakingPoints).length > 0 && (
                      <div className="re-subblock">
                        <h3 className="re-subblock-title">
                          <Scales size={16} weight="bold" aria-hidden="true" />
                          <span>Điểm Gãy (Breaking Points) bắt buộc phải giữ</span>
                        </h3>
                        <dl className="re-dl-grid">
                          {Object.entries(breakingPoints).map(([key, val]) => {
                            const def = BREAKING_POINT_LABELS[key] ?? {
                              label: key,
                              unit: "num" as const,
                            };
                            return (
                              <div key={key} className="re-dl-cell">
                                <dt>{def.label}</dt>
                                <dd>{formatMetricValue(val, def.unit)}</dd>
                              </div>
                            );
                          })}
                        </dl>
                      </div>
                    )}

                    {unitEcon && Object.keys(unitEcon).length > 0 && (
                      <div className="re-subblock">
                        <h3 className="re-subblock-title">
                          <ChartBar size={16} weight="bold" aria-hidden="true" />
                          <span>Kinh tế đơn vị (Unit Economics)</span>
                        </h3>
                        <dl className="re-dl-grid">
                          {Object.entries(unitEcon).map(([key, val]) => {
                            const def = UNIT_ECON_LABELS[key] ?? {
                              label: key,
                              unit: key.endsWith("_vnd")
                                ? ("vnd" as const)
                                : key.endsWith("_pct")
                                  ? ("pct" as const)
                                  : ("num" as const),
                            };
                            return (
                              <div key={key} className="re-dl-cell">
                                <dt>{def.label}</dt>
                                <dd>{formatMetricValue(val, def.unit)}</dd>
                              </div>
                            );
                          })}
                        </dl>
                      </div>
                    )}
                  </div>
                </section>
              )}

              {/* Opportunity Cost Matrix */}
              {report.opportunity_cost_comparison.length > 0 && (
                <section
                  id="va-sec-opp"
                  className="dash-panel"
                  aria-labelledby="va-opp-title"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <Scales
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="va-opp-title" className="dash-panel-title">
                        Ma trận Chi phí Cơ hội (So sánh cùng vốn &amp; thời gian)
                      </h2>
                    </div>
                    <span className="dash-panel-tag">
                      {report.opportunity_cost_comparison.length} phương án
                    </span>
                  </div>

                  <div className="re-panel-body">
                    <div className="va-opp-table-wrap">
                      <table className="va-opp-table">
                        <thead>
                          <tr>
                            <th>Phương án phân bổ</th>
                            <th className="is-num">Thu nhập / tháng</th>
                            <th className="is-num">Rủi ro lỗ (VaR 95%)</th>
                            <th className="is-num">Giờ công / tháng</th>
                          </tr>
                        </thead>
                        <tbody>
                          {report.opportunity_cost_comparison.map((row, idx) => (
                            <tr
                              key={row.option}
                              className={idx === 0 ? "is-primary-option" : ""}
                            >
                              <td>{row.option}</td>
                              <td className="is-num">
                                <span
                                  className={`va-opp-val ${
                                    row.monthly_return_vnd < 0
                                      ? "is-neg"
                                      : "is-pos"
                                  }`}
                                >
                                  {formatVnd(row.monthly_return_vnd)}
                                </span>
                              </td>
                              <td className="is-num">
                                {formatVnd(row.var_95_loss_vnd)}
                              </td>
                              <td className="is-num">
                                {row.hours_per_month} giờ
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </section>
              )}

              {/* Quantitative Triggered Rules */}
              <section
                id="va-sec-rules"
                className="dash-panel"
                aria-labelledby="va-rules-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <ShieldWarning
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="va-rules-title" className="dash-panel-title">
                      Cảnh báo định lượng &amp; Quy tắc kiểm soát rủi ro
                    </h2>
                  </div>
                  <span className="dash-panel-tag">
                    {sortedRules.length} cảnh báo
                  </span>
                </div>

                <div className="re-panel-body">
                  {sortedRules.length === 0 ? (
                    <div className="re-empty-safe">
                      <CheckCircle size={20} weight="fill" aria-hidden="true" />
                      <p>
                        Không có quy tắc cảnh báo rủi ro trọng yếu nào bị kích hoạt trên cấu trúc vốn và thời gian hiện tại.
                      </p>
                    </div>
                  ) : (
                    <ul className="re-rule-list">
                      {sortedRules.map((rule) => {
                        const sev = SEVERITY_META[
                          rule.severity.toLowerCase()
                        ] ?? {
                          label: rule.severity,
                          tone: "medium" as const,
                          rank: 2,
                        };
                        return (
                          <li
                            key={`${rule.rule_id}-${rule.title}`}
                            className={`re-rule-card is-${sev.tone}`}
                          >
                            <div className="re-rule-top">
                              <h3 className="re-rule-title">{rule.title}</h3>
                              <span className={`re-sev-badge is-${sev.tone}`}>
                                {sev.label}
                              </span>
                            </div>
                            <p className="re-rule-detail">{rule.detail}</p>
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
              </section>

              {/* Market Intelligence & Assumptions */}
              <section
                className="dash-panel"
                aria-labelledby="va-market-title"
              >
                <div className="dash-panel-head">
                  <div className="dash-panel-title-wrap">
                    <Compass
                      size={19}
                      weight="bold"
                      className="dash-panel-icon"
                      aria-hidden="true"
                    />
                    <h2 id="va-market-title" className="dash-panel-title">
                      Bối cảnh thị trường &amp; Giả định mô hình
                    </h2>
                  </div>
                  {report.market_intelligence?.lifecycle_status && (
                    <span
                      className={`re-status-pill is-${
                        (
                          LIFECYCLE_LABELS[
                            report.market_intelligence.lifecycle_status
                          ] ?? { tone: "neutral" }
                        ).tone
                      }`}
                    >
                      {(
                        LIFECYCLE_LABELS[
                          report.market_intelligence.lifecycle_status
                        ] ?? {
                          label: report.market_intelligence.lifecycle_status,
                        }
                      ).label}
                    </span>
                  )}
                </div>

                <div className="re-panel-body">
                  <dl className="re-dl-grid">
                    {report.market_intelligence?.crowding_score != null && (
                      <div className="re-dl-cell">
                        <dt>Độ bão hòa cạnh tranh ngành</dt>
                        <dd>{report.market_intelligence.crowding_score} / 100</dd>
                      </div>
                    )}
                    {report.market_intelligence?.min_viable_capex_vnd != null && (
                      <div className="re-dl-cell">
                        <dt>Mức vốn khởi điểm tối thiểu chuẩn ngành</dt>
                        <dd>
                          {formatVnd(
                            report.market_intelligence.min_viable_capex_vnd
                          )}
                        </dd>
                      </div>
                    )}
                  </dl>

                  {report.market_intelligence?.live_signals?.market_notes &&
                    report.market_intelligence.live_signals.market_notes.length >
                      0 && (
                      <div className="re-subblock">
                        <h3 className="re-subblock-title">
                          <Info size={16} weight="bold" aria-hidden="true" />
                          <span>Lưu ý đặc thù của ngách</span>
                        </h3>
                        <ul className="va-memo-list">
                          {report.market_intelligence.live_signals.market_notes.map(
                            (note) => (
                              <li key={note}>{note}</li>
                            )
                          )}
                        </ul>
                      </div>
                    )}

                  {report.market_intelligence?.assumed_parameters &&
                    report.market_intelligence.assumed_parameters.length > 0 && (
                      <div className="re-subblock">
                        <h3 className="re-subblock-title">
                          <SlidersHorizontal
                            size={16}
                            weight="bold"
                            aria-hidden="true"
                          />
                          <span>Các tham số được nội suy từ chuẩn ngành P50</span>
                        </h3>
                        <div className="re-chip-row">
                          {report.market_intelligence.assumed_parameters.map(
                            (param) => (
                              <span key={param} className="re-field-chip">
                                {param}
                              </span>
                            )
                          )}
                        </div>
                      </div>
                    )}
                </div>
              </section>
            </div>

            {/* RIGHT COLUMN: Cashflow Stress Test, 48h Playbook, Counterparty, Ecosystem */}
            <div className="re-report-side">
              {/* Student Cashflow Stress Test */}
              {cashflowTest && (
                <section
                  id="va-sec-cashflow"
                  className="dash-panel"
                  aria-labelledby="va-cf-title"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <Wallet
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="va-cf-title" className="dash-panel-title">
                        Sức chịu tải dòng tiền cá nhân
                      </h2>
                    </div>
                    <span
                      className={`re-status-pill is-${
                        cashflowTest.status === "within_reserve_limit"
                          ? "safe"
                          : cashflowTest.status === "cashflow_not_provided"
                            ? "neutral"
                            : "high"
                      }`}
                    >
                      {cashflowTest.status === "within_reserve_limit"
                        ? "Đạt chuẩn dự phòng"
                        : cashflowTest.status === "below_minimum_reserve"
                          ? "Dưới mốc dự phòng"
                          : cashflowTest.status === "insufficient_liquidity"
                            ? "Vượt thanh khoản"
                            : "Chưa khai báo"}
                    </span>
                  </div>

                  <div className="re-panel-body">
                    {cashflowTest.cashflow_provided ? (
                      <dl className="re-legal-matrix">
                        {cashflowTest.liquidity_before_invest_vnd != null && (
                          <div className="re-legal-row">
                            <dt>Thanh khoản trước đầu tư</dt>
                            <dd>
                              <strong>
                                {formatVnd(
                                  cashflowTest.liquidity_before_invest_vnd
                                )}
                              </strong>
                            </dd>
                          </div>
                        )}
                        {cashflowTest.remaining_liquidity_after_invest_vnd !=
                          null && (
                          <div className="re-legal-row">
                            <dt>Tiền mặt còn lại sau khi trích vốn</dt>
                            <dd>
                              <strong>
                                {formatVnd(
                                  cashflowTest.remaining_liquidity_after_invest_vnd
                                )}
                              </strong>
                            </dd>
                          </div>
                        )}
                        {cashflowTest.post_invest_runway_months != null && (
                          <div className="re-legal-row">
                            <dt>Quỹ dự phòng sinh hoạt còn lại</dt>
                            <dd>
                              <strong>
                                {cashflowTest.post_invest_runway_months
                                  .toFixed(1)
                                  .replace(".", ",")}{" "}
                                tháng
                              </strong>
                            </dd>
                          </div>
                        )}
                        {cashflowTest.worst_case_runway_months_at_var95 !=
                          null && (
                          <div className="re-legal-row">
                            <dt>Dự phòng khi lỗ VaR 95% (+15% chi phí)</dt>
                            <dd>
                              <strong>
                                {cashflowTest.worst_case_runway_months_at_var95
                                  .toFixed(1)
                                  .replace(".", ",")}{" "}
                                tháng
                              </strong>
                            </dd>
                          </div>
                        )}
                      </dl>
                    ) : (
                      <div className="fd-cashflow-cta">
                        <p>
                          {cashflowTest.note ||
                            "Thiết lập hồ sơ dòng tiền cá nhân để biết chính xác số tháng sinh hoạt còn lại nếu kịch bản xấu xảy ra."}
                        </p>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          onClick={() =>
                            session ? onOpenCashflow() : onOpenAuth("login")
                          }
                        >
                          {session ? "Thiết lập dòng tiền" : "Đăng nhập ngay"}
                        </button>
                      </div>
                    )}
                  </div>
                </section>
              )}

              {/* 48h Validation Playbook & Budget Guardrail */}
              {playbook && (
                <section
                  className="dash-panel"
                  aria-labelledby="va-playbook-title"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <ListChecks
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="va-playbook-title" className="dash-panel-title">
                        Kế hoạch kiểm chứng 48 giờ &amp; Rào chắn vốn
                      </h2>
                    </div>
                    <span className="dash-panel-tag">
                      {completedStepsCount}/{fieldSteps.length}
                    </span>
                  </div>

                  <div className="re-panel-body">
                    <div className="va-budget-pair">
                      <div
                        className={`va-budget-box ${
                          playbook.is_enabled === false ? "is-blocked" : "is-cap"
                        }`}
                      >
                        <span>
                          Trần tiền thử nghiệm
                          {playbook.test_budget_cap_pct
                            ? ` (${playbook.test_budget_cap_pct}%)`
                            : ""}
                        </span>
                        <strong>
                          {formatVnd(playbook.max_test_budget_vnd ?? 0)}
                        </strong>
                      </div>
                      <div className="va-budget-box">
                        <span>Vốn giữ lại bảo toàn</span>
                        <strong>
                          {formatVnd(playbook.capital_preserved_vnd ?? 0)}
                        </strong>
                      </div>
                    </div>

                    {fieldSteps.length > 0 && (
                      <>
                        <div className="re-checklist-progress" aria-hidden="true">
                          <div
                            className="re-checklist-progress-fill"
                            style={{
                              width: `${Math.round(
                                (completedStepsCount / fieldSteps.length) * 100
                              )}%`,
                            }}
                          />
                        </div>
                        <ol className="re-checklist">
                          {fieldSteps.map((step) => {
                            const done = Boolean(checkedSteps[step]);
                            return (
                              <li
                                key={step}
                                className={`re-checklist-item ${
                                  done ? "is-done" : ""
                                }`}
                              >
                                <button
                                  type="button"
                                  className="re-checklist-btn"
                                  aria-pressed={done}
                                  onClick={() =>
                                    setCheckedSteps((prev) => ({
                                      ...prev,
                                      [step]: !prev[step],
                                    }))
                                  }
                                >
                                  <span
                                    className="re-check-icon"
                                    aria-hidden="true"
                                  >
                                    {done ? (
                                      <CheckSquare size={20} weight="fill" />
                                    ) : (
                                      <Square size={20} weight="regular" />
                                    )}
                                  </span>
                                  <span>{step}</span>
                                </button>
                              </li>
                            );
                          })}
                        </ol>
                      </>
                    )}

                    {playbook.kill_criteria && (
                      <div
                        className={`va-kill-box ${
                          playbook.is_enabled === false ? "is-danger" : ""
                        }`}
                      >
                        <strong>Nguyên tắc cắt lỗ bắt buộc (Kill Criteria)</strong>
                        <p>{playbook.kill_criteria}</p>
                      </div>
                    )}

                    {playbook.hidden_cost_warnings &&
                      playbook.hidden_cost_warnings.length > 0 && (
                        <div className="re-subblock">
                          <h3 className="re-subblock-title">
                            <WarningCircle
                              size={16}
                              weight="bold"
                              aria-hidden="true"
                            />
                            <span>Chi phí ẩn dễ bị bỏ sót</span>
                          </h3>
                          <ul className="va-memo-list">
                            {playbook.hidden_cost_warnings.map((warn) => (
                              <li key={warn}>{warn}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                  </div>
                </section>
              )}

              {/* Counterparty Verification (if detected) */}
              {counterparty && (
                <section
                  className="dash-panel"
                  aria-labelledby="va-company-title"
                >
                  <div className="dash-panel-head">
                    <div className="dash-panel-title-wrap">
                      <Buildings
                        size={19}
                        weight="bold"
                        className="dash-panel-icon"
                        aria-hidden="true"
                      />
                      <h2 id="va-company-title" className="dash-panel-title">
                        Xác minh đối tác / thương hiệu
                      </h2>
                    </div>
                  </div>
                  <div className="re-panel-body fd-company-card">
                    <div className="fd-company-grid">
                      <div className="fd-company-stat">
                        <span className="fd-company-stat-label">
                          Tên đối tác
                        </span>
                        <span className="fd-company-stat-val">
                          {counterparty.company_name || "Chưa xác định"}
                        </span>
                      </div>
                      <div className="fd-company-stat">
                        <span className="fd-company-stat-label">Mã số thuế</span>
                        <span className="fd-company-stat-val">
                          {counterparty.tax_id || "Không có"}
                        </span>
                      </div>
                    </div>

                    {counterparty.summary && (
                      <p className="fd-company-summary">
                        {counterparty.summary}
                      </p>
                    )}

                    {counterparty.sources && counterparty.sources.length > 0 && (
                      <div className="fd-sources-list">
                        {counterparty.sources.map((src, idx) => (
                          <a
                            key={idx}
                            href={src}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="fd-source-link"
                          >
                            <ArrowSquareOut
                              size={14}
                              weight="bold"
                              aria-hidden="true"
                            />
                            <span>{src}</span>
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                </section>
              )}

              {/* Ecosystem Cross-Links */}
              {report.ecosystem_links?.recommended_contract_checker && (
                <div className="va-bridge-card">
                  <strong>Khuyến nghị rà soát hợp đồng đi kèm</strong>
                  <p>
                    Ý tưởng này có yếu tố hợp tác, thuê mặt bằng hoặc thỏa thuận cộng tác viên. Bạn nên kiểm tra văn bản hợp đồng trước khi đặt cọc.
                  </p>
                  <div className="va-bridge-actions">
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => onNavigate("/fraud-detection")}
                    >
                      <span>Mở phòng kiểm tra hợp đồng</span>
                      <ArrowRight size={15} weight="bold" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </WorkspaceShell>
  );
}

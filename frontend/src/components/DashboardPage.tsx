import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  ArrowRight,
  BellRinging,
  Buildings,
  ChartLineUp,
  CheckCircle,
  ClockCounterClockwise,
  Coins,
  FileMagnifyingGlass,
  Info,
  Lightbulb,
  Minus,
  ShieldWarning,
  SlidersHorizontal,
  Wallet,
  WarningOctagon,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import { listFraudConversations } from "../api/fraud";
import { listRealEstateConversations } from "../api/realEstate";
import { listVentureConversations } from "../api/venture";
import type { AuthMode } from "./AuthView";
import { formatVnd } from "../data/content";
import { computeCashflowSummary } from "../utils/cashflow";
import { useReveal } from "../hooks/useReveal";
import { WorkspaceShell } from "./WorkspaceShell";
import { formatVietnamDateTime } from "./RealEstateHistoryDrawer";
import heroLensImg from "../assets/hero-lens.jpg";
import mascotAvatarImg from "../assets/mascot-avatar.jpg";
import mascotFullImg from "../assets/mascot-full.jpg";
import "./DashboardOverhaul.css";

interface DashboardPageProps {
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
}

interface ActivityItem {
  id: string;
  category: string;
  title: string;
  detail: string;
  timeLabel: string;
  sortTime: number;
  tone: "safe" | "warn" | "neutral";
  badge: string;
  isLive?: boolean;
  targetPath?: string;
}

interface AlertItem {
  id: string;
  tone: "warn" | "safe" | "info";
  title: string;
  body: string;
}

type ActivityFilter = "all" | "warn" | "safe";

const SAMPLE_ACTIVITIES: ActivityItem[] = [
  {
    id: "sample-contract-1",
    category: "Hợp đồng",
    title: "Hợp đồng góp vốn cam kết lãi suất cố định 48%/năm",
    detail:
      "Phát hiện dấu hiệu cam kết lãi suất bất thường và tài khoản nhận tiền là cá nhân ngoài doanh nghiệp.",
    timeLabel: "Ví dụ minh họa",
    sortTime: 3,
    tone: "warn",
    badge: "Cảnh báo cao",
    targetPath: "/fraud-detection",
  },
  {
    id: "sample-estate-1",
    category: "Bất động sản",
    title: "Hồ sơ thửa đất TP. Thủ Đức: đối chiếu quy hoạch",
    detail:
      "Cần xác minh bổ sung tình trạng thế chấp tại Văn phòng Đăng ký đất đai trước khi đặt cọc.",
    timeLabel: "Ví dụ minh họa",
    sortTime: 2,
    tone: "warn",
    badge: "Cần xác minh",
    targetPath: "/real-estate",
  },
  {
    id: "sample-stock-1",
    category: "Cổ phiếu",
    title: "Báo cáo tổng quan FPT: biên lợi nhuận và nợ vay",
    detail:
      "Dòng tiền hoạt động ổn định, tỷ lệ nợ vay ròng duy trì trong vùng kiểm soát.",
    timeLabel: "Ví dụ minh họa",
    sortTime: 1,
    tone: "safe",
    badge: "Ổn định",
  },
];

function formatDecimalVi(value: number, digits = 1): string {
  return value.toFixed(digits).replace(".", ",");
}

function formatCompactVnd(value: number): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= 1_000_000_000) {
    return `${sign}${formatDecimalVi(abs / 1_000_000_000, 2)} tỷ`;
  }
  if (abs >= 1_000_000) {
    return `${sign}${Math.round(abs / 1_000_000).toLocaleString("vi-VN")} tr`;
  }
  return formatVnd(value);
}

export function DashboardPage({
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
}: DashboardPageProps) {
  const [activityFilter, setActivityFilter] = useState<ActivityFilter>("all");
  const [liveHistoryItems, setLiveHistoryItems] = useState<ActivityItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Floating status message dock (collapsed by default to preserve clean canvas)
  const [popupOpen, setPopupOpen] = useState(false);
  const [simLiquidityM, setSimLiquidityM] = useState(420);
  const [simEssentialM, setSimEssentialM] = useState(24);

  const ledgerReveal = useReveal<HTMLElement>();

  const cashflow = session?.account.PersonalCashflow ?? null;
  const summary = useMemo(
    () => (cashflow ? computeCashflowSummary(cashflow) : null),
    [cashflow]
  );

  const sandboxEstimate = useMemo(() => {
    const liquidity = simLiquidityM * 1_000_000;
    const essential = simEssentialM * 1_000_000;
    const requiredReserve = essential * 6;
    const suggestedMax = Math.max(0, liquidity - requiredReserve);
    const runwayMonths = essential > 0 ? liquidity / essential : 0;
    const reserveSharePct =
      liquidity > 0
        ? Math.min(100, Math.round((requiredReserve / liquidity) * 100))
        : 100;
    return {
      liquidity,
      essential,
      requiredReserve,
      suggestedMax,
      runwayMonths,
      reserveSharePct,
      isAboveMin: liquidity >= requiredReserve,
    };
  }, [simLiquidityM, simEssentialM]);

  useEffect(() => {
    document.title = "Tổng quan - ScamShield Financial Intelligence";
    return () => {
      document.title =
        "ScamShield - Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
    };
  }, []);

  // Load real recent conversations from both /fraud-detection and /real-estate when authenticated
  const sessionToken = session?.idToken ?? null;
  const sessionUid = session?.uid ?? null;

  useEffect(() => {
    if (!sessionToken || !sessionUid) {
      setLiveHistoryItems([]);
      setHistoryLoading(false);
      return;
    }

    const controller = new AbortController();
    setHistoryLoading(true);

    Promise.allSettled([
      listFraudConversations(sessionToken, {
        limit: 4,
        signal: controller.signal,
      }),
      listRealEstateConversations(sessionToken, {
        limit: 4,
        signal: controller.signal,
      }),
      listVentureConversations(sessionToken, {
        limit: 4,
        signal: controller.signal,
      }),
    ])
      .then(([fraudRes, estateRes, ventureRes]) => {
        if (controller.signal.aborted) return;

        const merged: ActivityItem[] = [];

        if (fraudRes.status === "fulfilled") {
          for (const conv of fraudRes.value.items) {
            const hasAnalysis = Boolean(
              conv.active_analysis_id || conv.latest_analysis_id
            );
            const ts = Date.parse(conv.updated_at || conv.created_at) || 0;
            merged.push({
              id: `live-fraud-${conv.id}`,
              category: "Kiểm tra hợp đồng",
              title: conv.title,
              detail:
                conv.last_message_preview ||
                "Mở phòng rà soát hợp đồng để xem lại toàn bộ điều khoản và cảnh báo đã lưu.",
              timeLabel: formatVietnamDateTime(conv.updated_at || conv.created_at),
              sortTime: ts,
              tone: hasAnalysis ? "safe" : "neutral",
              badge: hasAnalysis ? "Đã lưu báo cáo" : "Phiên kiểm tra",
              isLive: true,
              targetPath: "/fraud-detection",
            });
          }
        }

        if (estateRes.status === "fulfilled") {
          for (const conv of estateRes.value.items) {
            const hasAnalysis = Boolean(
              conv.active_analysis_id || conv.latest_analysis_id
            );
            const ts = Date.parse(conv.updated_at || conv.created_at) || 0;
            merged.push({
              id: `live-estate-${conv.id}`,
              category: "Thẩm định BĐS",
              title: conv.title,
              detail:
                conv.last_message_preview ||
                "Mở phòng thẩm định bất động sản để xem lại báo cáo pháp lý và quy hoạch.",
              timeLabel: formatVietnamDateTime(conv.updated_at || conv.created_at),
              sortTime: ts,
              tone: hasAnalysis ? "safe" : "neutral",
              badge: hasAnalysis ? "Đã lưu báo cáo" : "Phiên thẩm định",
              isLive: true,
              targetPath: "/real-estate",
            });
          }
        }

        if (ventureRes.status === "fulfilled") {
          for (const conv of ventureRes.value.items) {
            const hasAnalysis = Boolean(
              conv.active_analysis_id || conv.latest_analysis_id
            );
            const ts = Date.parse(conv.updated_at || conv.created_at) || 0;
            merged.push({
              id: `live-venture-${conv.id}`,
              category: "Tư vấn khởi nghiệp",
              title: conv.title,
              detail:
                conv.last_message_preview ||
                "Mở phòng tư vấn ý tưởng để xem lại mô phỏng Monte Carlo và bài phản biện.",
              timeLabel: formatVietnamDateTime(conv.updated_at || conv.created_at),
              sortTime: ts,
              tone: hasAnalysis ? "safe" : "neutral",
              badge: hasAnalysis ? "Đã lưu kịch bản" : "Phiên tư vấn",
              isLive: true,
              targetPath: "/venture-advisor",
            });
          }
        }

        merged.sort((a, b) => b.sortTime - a.sortTime);
        setLiveHistoryItems(merged.slice(0, 6));
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setHistoryLoading(false);
        }
      });

    return () => controller.abort();
  }, [sessionToken, sessionUid]);

  // Pointer spotlight tracking via DOM CSS variables (zero React re-renders)
  const handleSpotlightMove = useCallback(
    (event: ReactPointerEvent<HTMLElement>) => {
      const el = event.currentTarget;
      const rect = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${event.clientX - rect.left}px`);
      el.style.setProperty("--my", `${event.clientY - rect.top}px`);
    },
    []
  );

  const recentActivities = useMemo<ActivityItem[]>(() => {
    const liveList: ActivityItem[] = [];

    if (summary) {
      liveList.push({
        id: "act-live-cashflow",
        category: "Cố vấn dòng tiền",
        title: "Hồ sơ dòng tiền cá nhân đã đồng bộ hệ thống",
        detail:
          summary.status === "within_reserve_limit"
            ? `Quỹ dự phòng đạt ${formatDecimalVi(
                summary.emergencyRunwayMonths
              )} tháng. Hạn mức đầu tư gợi ý ${formatVnd(
                summary.suggestedMaxInvestment
              )}.`
            : `Quỹ dự phòng sau đầu tư còn ${formatDecimalVi(
                summary.emergencyRunwayMonths
              )} tháng, thấp hơn mốc tối thiểu 6 tháng.`,
        timeLabel: "Đồng bộ trực tiếp",
        sortTime: Date.now(),
        tone: summary.status === "within_reserve_limit" ? "safe" : "warn",
        badge:
          summary.status === "within_reserve_limit" ? "An toàn" : "Cần chú ý",
        isLive: true,
      });
    }

    if (liveHistoryItems.length > 0) {
      return [...liveList, ...liveHistoryItems];
    }

    return [...liveList, ...SAMPLE_ACTIVITIES];
  }, [liveHistoryItems, summary]);

  const filteredActivities = useMemo(() => {
    if (activityFilter === "all") return recentActivities;
    return recentActivities.filter((item) => item.tone === activityFilter);
  }, [recentActivities, activityFilter]);

  const activityCounts = useMemo(
    () => ({
      all: recentActivities.length,
      warn: recentActivities.filter((item) => item.tone === "warn").length,
      safe: recentActivities.filter((item) => item.tone === "safe").length,
    }),
    [recentActivities]
  );

  const alertsAndSuggestions = useMemo<AlertItem[]>(() => {
    const items: AlertItem[] = [];

    if (summary) {
      if (summary.debtToIncomePct > 35) {
        items.push({
          id: "alert-dti",
          tone: "warn",
          title: `Tỷ lệ trả nợ / thu nhập ở mức ${formatDecimalVi(
            summary.debtToIncomePct
          )}%`,
          body: "Ngưỡng DTI trên 35% làm thu hẹp biên an toàn khi thu nhập biến động. Cần thận trọng với cam kết giải ngân theo tiến độ.",
        });
      }

      if (summary.stressedMonthlySurplus < 0) {
        items.push({
          id: "alert-stress-negative",
          tone: "warn",
          title: "Dòng tiền âm khi thu nhập giảm 20%",
          body: `Trong kịch bản căng thẳng (thu nhập giảm 20%, chi tiêu tăng 10%), mức thiếu hụt là ${formatVnd(
            summary.stressedMonthlySurplus
          )}/tháng.`,
        });
      } else if (summary.status === "within_reserve_limit") {
        items.push({
          id: "alert-stress-ok",
          tone: "safe",
          title: "Kịch bản căng thẳng vẫn duy trì thặng dư",
          body: `Khi thu nhập giảm 20% và chi tiêu tăng 10%, bạn vẫn giữ được ${formatVnd(
            summary.stressedMonthlySurplus
          )}/tháng.`,
        });
      }
    }

    items.push(
      {
        id: "tip-contract",
        tone: "info",
        title: "Kiểm tra pháp nhân trước khi chuyển tiền góp vốn",
        body: "Tuyệt đối thận trọng với hợp đồng cam kết lãi suất cố định bất thường hoặc yêu cầu chuyển tiền vào tài khoản cá nhân ngoài công ty.",
      },
      {
        id: "tip-deposit",
        tone: "info",
        title: "Kiểm tra tỷ lệ đặt cọc và mốc công chứng BĐS",
        body: "Yêu cầu đặt cọc trên 30% trước công chứng hoặc thanh toán toàn bộ trước ngày sang tên là tín hiệu rủi ro cần rà soát kỹ.",
      }
    );

    return items;
  }, [summary]);

  const statusMeta = useMemo(() => {
    if (!session) {
      return {
        tone: "neutral" as const,
        badge: "Chế độ xem trước",
        headline: "Đo biên an toàn trước khi xuống tiền",
        description:
          "Đăng nhập để đồng bộ dòng tiền cá nhân và lưu toàn bộ lịch sử kiểm tra hợp đồng, thẩm định BĐS.",
        ctaLabel: "Đăng nhập",
        onCta: () => onOpenAuth("login"),
      };
    }

    if (!summary) {
      return {
        tone: "neutral" as const,
        badge: "Chưa thiết lập dòng tiền",
        headline: "Kích hoạt hồ sơ dòng tiền cá nhân",
        description:
          "Nhập nhanh 3 nhóm chỉ số để đo quỹ dự phòng 6 tháng, DTI và hạn mức đầu tư an toàn.",
        ctaLabel: "Thiết lập hồ sơ",
        onCta: onOpenCashflow,
      };
    }

    if (summary.status === "within_reserve_limit") {
      return {
        tone: "safe" as const,
        badge: "An toàn dự phòng",
        headline: "Dòng tiền vững nhịp, đủ biên xuống tiền",
        description: `Bạn giữ được ${formatDecimalVi(
          summary.emergencyRunwayMonths
        )} tháng dự phòng sau khoản đầu tư dự kiến.`,
        ctaLabel: "Cập nhật hồ sơ",
        onCta: onOpenCashflow,
      };
    }

    if (summary.status === "insufficient_liquidity") {
      return {
        tone: "warn" as const,
        badge: "Cảnh báo thanh khoản",
        headline: "Khoản đầu tư vượt thanh khoản sẵn có",
        description:
          "Giảm quy mô giải ngân về trong hạn mức gợi ý trước khi ký cam kết đặt cọc.",
        ctaLabel: "Cập nhật hồ sơ",
        onCta: onOpenCashflow,
      };
    }

    return {
      tone: "warn" as const,
      badge: "Dự phòng dưới 6 tháng",
      headline: "Quỹ dự phòng thấp hơn mốc an toàn",
      description: `Còn ${formatDecimalVi(
        summary.emergencyRunwayMonths
      )} tháng chi tiêu thiết yếu. Nên thu gọn mức giải ngân về hạn mức gợi ý.`,
      ctaLabel: "Cập nhật hồ sơ",
      onCta: onOpenCashflow,
    };
  }, [session, summary, onOpenAuth, onOpenCashflow]);

  const currentRunwayMonths = summary
    ? summary.emergencyRunwayMonths
    : sandboxEstimate.runwayMonths;
  const currentSuggestedMax = summary
    ? summary.suggestedMaxInvestment
    : sandboxEstimate.suggestedMax;
  const currentReserveSharePct = summary
    ? cashflow && cashflow.liquidity > 0
      ? Math.min(
          100,
          Math.round((summary.requiredReserve / cashflow.liquidity) * 100)
        )
      : 100
    : sandboxEstimate.reserveSharePct;

  return (
    <WorkspaceShell
      activeNav="overview"
      title="Trung tâm chỉ huy tài chính"
      subtitle={
        session
          ? `Xin chào ${session.account.Name}. Chọn phân hệ thẩm định sẵn sàng hoặc rà soát sức chịu tải dòng tiền trước khi ký kết.`
          : "Kiểm tra rủi ro hợp đồng, thẩm định bất động sản và đo sức chịu tải dòng tiền trong một không gian thống nhất."
      }
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
    >
      {/* Section 1: Gapless Asymmetric Bento Grid (6+6 / 7+5) */}
      <section
        className="sc-bento-section sc-enter sc-enter-1"
        aria-label="Danh mục phân hệ tác vụ"
      >
        <div className="sc-bento-grid">
          {/* Cell 1: Contract & Fraud Detection (col-span-6, READY) */}
          <button
            type="button"
            className="sc-tile sc-tile-contract-ready"
            onPointerMove={handleSpotlightMove}
            onClick={() => onNavigate("/fraud-detection")}
          >
            <div className="sc-tile-content">
              <div className="sc-tile-top">
                <span className="sc-tile-icon" aria-hidden="true">
                  <FileMagnifyingGlass size={22} weight="duotone" />
                </span>
                <span className="sc-flag is-safe">Sẵn sàng</span>
              </div>

              <div className="sc-tile-body">
                <h2 className="sc-tile-title">Kiểm tra hợp đồng &amp; gian lận</h2>
                <p className="sc-tile-desc">
                  Rà soát hợp đồng đầu tư, lao động và thuê nhà. Tự động phát hiện
                  điều khoản bất thường, đối chiếu mã số thuế và cảnh báo lừa đảo
                  công khai.
                </p>
                <div className="sc-tile-tags" aria-label="Loại hợp đồng hỗ trợ">
                  <span>HĐ đầu tư</span>
                  <span>HĐ lao động</span>
                  <span>HĐ thuê nhà</span>
                </div>
              </div>

              <span className="sc-tile-cta">
                <span>Mở phòng rà soát hợp đồng</span>
                <ArrowRight size={16} weight="bold" aria-hidden="true" />
              </span>
            </div>
          </button>

          {/* Cell 2: Real Estate Due Diligence (col-span-6, READY, Lens visual) */}
          <button
            type="button"
            className="sc-tile sc-tile-estate"
            onPointerMove={handleSpotlightMove}
            onClick={() => onNavigate("/real-estate")}
          >
            <img
              src={heroLensImg}
              alt=""
              aria-hidden="true"
              className="sc-tile-bg-img"
            />
            <div className="sc-tile-content">
              <div className="sc-tile-top">
                <span className="sc-tile-icon" aria-hidden="true">
                  <Buildings size={22} weight="duotone" />
                </span>
                <span className="sc-flag is-safe">Sẵn sàng</span>
              </div>

              <div className="sc-tile-body">
                <h2 className="sc-tile-title">Thẩm định hồ sơ BĐS</h2>
                <p className="sc-tile-desc">
                  Đọc sổ đỏ, hợp đồng đặt cọc và mua bán nhiều trang. Kiểm tra 5
                  hạng mục pháp lý trọng yếu và đối chiếu nguồn quy hoạch chính
                  thức.
                </p>
                <div className="sc-tile-tags" aria-label="Hồ sơ hỗ trợ">
                  <span>Sổ đỏ / GCN</span>
                  <span>HĐ đặt cọc</span>
                  <span>Quy hoạch .gov.vn</span>
                </div>
              </div>

              <span className="sc-tile-cta">
                <span>Mở phòng thẩm định BĐS</span>
                <ArrowRight size={16} weight="bold" aria-hidden="true" />
              </span>
            </div>
          </button>

          {/* Cell 3: Student VentureAdvisor (col-span-5, READY) */}
          <button
            type="button"
            className="sc-tile sc-tile-venture-ready"
            onPointerMove={handleSpotlightMove}
            onClick={() => onNavigate("/venture-advisor")}
          >
            <div className="sc-tile-content">
              <div className="sc-tile-top">
                <span className="sc-tile-icon" aria-hidden="true">
                  <Lightbulb size={22} weight="duotone" />
                </span>
                <span className="sc-flag is-safe">Sẵn sàng</span>
              </div>

              <div className="sc-tile-body">
                <h2 className="sc-tile-title">Tư vấn ý tưởng &amp; khởi nghiệp</h2>
                <p className="sc-tile-desc">
                  Lọc bẫy tài chính, chạy 2.000 kịch bản Monte Carlo tìm Điểm Gãy hòa vốn, so sánh chi phí cơ hội và lập kế hoạch thử nghiệm 48 giờ.
                </p>
                <div className="sc-tile-tags" aria-label="Tính năng nổi bật">
                  <span>15 ngách chuẩn</span>
                  <span>Monte Carlo 2.000</span>
                  <span>Devil's Advocate</span>
                </div>
              </div>

              <span className="sc-tile-cta">
                <span>Mở phòng tư vấn ý tưởng</span>
                <ArrowRight size={16} weight="bold" aria-hidden="true" />
              </span>
            </div>
          </button>

          {/* Cell 4: Personal Cashflow Advisor & Live Reserve Bar (col-span-7) */}
          <div
            className="sc-tile sc-tile-advisor"
            onPointerMove={handleSpotlightMove}
          >
            <img
              src={mascotFullImg}
              alt=""
              aria-hidden="true"
              className="sc-tile-mascot"
            />
            <div className="sc-tile-content">
              <div className="sc-tile-top">
                <span className="sc-tile-icon" aria-hidden="true">
                  <Wallet size={22} weight="duotone" />
                </span>
                <span
                  className={`sc-flag is-${
                    statusMeta.tone === "warn" ? "warn" : "safe"
                  }`}
                >
                  {summary ? statusMeta.badge : "Sẵn sàng"}
                </span>
              </div>

              <div className="sc-tile-body sc-advisor-body">
                <h2 className="sc-tile-title">Cố vấn &amp; biên an toàn dòng tiền</h2>
                <p className="sc-tile-desc">
                  {summary
                    ? `Hạn mức xuống tiền gợi ý hiện tại là ${formatVnd(
                        summary.suggestedMaxInvestment
                      )}, duy trì quỹ dự phòng ${formatDecimalVi(
                        summary.emergencyRunwayMonths
                      )} tháng.`
                    : "Ước tính nhanh hạn mức xuống tiền an toàn sau khi giữ lại tối thiểu 6 tháng chi tiêu thiết yếu."}
                </p>

                {!summary ? (
                  <div className="sc-inline-sim">
                    <div className="sc-inline-sim-grid">
                      <div className="sc-slider-row">
                        <div className="sc-slider-labels">
                          <label htmlFor="dash-sim-liquidity">
                            Tiền mặt sẵn có
                          </label>
                          <span>{simLiquidityM} tr</span>
                        </div>
                        <input
                          id="dash-sim-liquidity"
                          type="range"
                          min={100}
                          max={2000}
                          step={20}
                          value={simLiquidityM}
                          onChange={(e) =>
                            setSimLiquidityM(Number(e.target.value))
                          }
                          className="sc-range"
                        />
                      </div>

                      <div className="sc-slider-row">
                        <div className="sc-slider-labels">
                          <label htmlFor="dash-sim-essential">
                            Chi thiết yếu/tháng
                          </label>
                          <span>{simEssentialM} tr</span>
                        </div>
                        <input
                          id="dash-sim-essential"
                          type="range"
                          min={8}
                          max={80}
                          step={2}
                          value={simEssentialM}
                          onChange={(e) =>
                            setSimEssentialM(Number(e.target.value))
                          }
                          className="sc-range"
                        />
                      </div>
                    </div>
                  </div>
                ) : (
                  <div
                    className="sc-allocation-strip"
                    aria-label="Phân bổ thanh khoản và dự phòng"
                  >
                    <div className="sc-allocation-labels">
                      <span>
                        Dự phòng 6 tháng: {currentReserveSharePct}% thanh khoản
                      </span>
                      <span>
                        Biên đầu tư: {100 - currentReserveSharePct}%
                      </span>
                    </div>
                    <div className="sc-allocation-line" aria-hidden="true">
                      <span
                        className="sc-allocation-reserve"
                        style={{ width: `${currentReserveSharePct}%` }}
                      />
                    </div>
                  </div>
                )}
              </div>

              <div className="sc-advisor-actions">
                <button
                  type="button"
                  className="sc-inline-cta-btn"
                  onClick={statusMeta.onCta}
                >
                  <span>
                    {summary
                      ? "Cập nhật hồ sơ dòng tiền"
                      : session
                        ? "Thiết lập hồ sơ dòng tiền"
                        : "Đăng nhập để lưu hồ sơ"}
                  </span>
                  <ArrowRight size={15} weight="bold" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>

          <button
            type="button"
            className="sc-tile sc-tile-stocks"
            onPointerMove={handleSpotlightMove}
            onClick={() => onNavigate("/stock")}
          >
            <div className="sc-tile-content">
              <div className="sc-tile-top">
                <span className="sc-tile-icon" aria-hidden="true">
                  <ChartLineUp size={21} weight="regular" />
                </span>
              </div>

              <div className="sc-tile-body">
                <h2 className="sc-tile-title">Phân tích cổ phiếu VN50</h2>
                <p className="sc-tile-desc">
                  Đọc báo cáo tài chính doanh nghiệp, chấm điểm chất lượng cơ bản
                  và mô hình định lượng kiểm soát rủi ro danh mục.
                </p>
              </div>

              <span className="sc-tile-cta">
                <span>Tra cứu mã cổ phiếu</span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </span>
            </div>
          </button>
          <button
            type="button"
            className="sc-tile sc-tile-gold"
            onPointerMove={handleSpotlightMove}
            onClick={() => onNavigate("/gold")}
          >
            <div className="sc-tile-content">
              <div className="sc-tile-top">
                <span className="sc-tile-icon" aria-hidden="true">
                  <Coins size={21} aria-hidden="true" />
                </span>
              </div>
              <div className="sc-tile-body">
                <h2 className="sc-tile-title">Phân tích vàng</h2>
                <p className="sc-tile-desc">
                  Xem bản tin vàng theo ngày và ước tính rủi ro từ lịch sử giá mua, bán.
                </p>
              </div>
              <span className="sc-tile-cta">
                <span>Mở thị trường vàng</span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </span>
            </div>
          </button>
        </div>
      </section>

      {/* Section 2: Open Precision Telemetry Ribbon (No Card Boxes) */}
      <section
        className="sc-ribbon sc-enter sc-enter-2"
        aria-label="Chỉ số sức khỏe tài chính"
      >
        <dl className="sc-ribbon-grid">
          <div className="sc-ribbon-item">
            <dt>{summary ? "Thặng dư hàng tháng" : "Hạn mức ước tính"}</dt>
            <dd
              className={
                summary
                  ? summary.monthlySurplus >= 0
                    ? "is-positive"
                    : "is-warn"
                  : sandboxEstimate.isAboveMin
                    ? "is-positive"
                    : "is-warn"
              }
            >
              {summary
                ? formatVnd(summary.monthlySurplus)
                : formatVnd(sandboxEstimate.suggestedMax)}
            </dd>
            <span className="sc-ribbon-sub">
              {summary
                ? `Thu nhập ${formatVnd(summary.monthlyIncome)}`
                : `Từ ${simLiquidityM} tr tiền mặt sẵn có`}
            </span>
          </div>

          <div className="sc-ribbon-item">
            <dt>Quỹ dự phòng hiện tại</dt>
            <dd
              className={currentRunwayMonths >= 6 ? "is-positive" : "is-warn"}
            >
              {formatDecimalVi(currentRunwayMonths)} tháng
            </dd>
            <span className="sc-ribbon-sub">
              Chuẩn an toàn tối thiểu 6,0 tháng
            </span>
          </div>

          <div className="sc-ribbon-item">
            <dt>
              {summary
                ? "Tỷ lệ nợ / thu nhập (DTI)"
                : "Dự phòng bắt buộc (6 tháng)"}
            </dt>
            <dd
              className={
                summary
                  ? summary.debtToIncomePct <= 35
                    ? "is-positive"
                    : "is-warn"
                  : ""
              }
            >
              {summary
                ? `${formatDecimalVi(summary.debtToIncomePct)}%`
                : formatVnd(sandboxEstimate.requiredReserve)}
            </dd>
            <span className="sc-ribbon-sub">
              {summary
                ? "Ngưỡng kiểm soát dưới 35%"
                : `Tính trên ${simEssentialM} tr/tháng chi thiết yếu`}
            </span>
          </div>

          <div className="sc-ribbon-item">
            <dt>
              {summary
                ? "Biên chịu tải (-20% thu nhập)"
                : "Trạng thái biên dự phòng"}
            </dt>
            <dd
              className={
                summary
                  ? summary.stressedMonthlySurplus >= 0
                    ? "is-positive"
                    : "is-warn"
                  : sandboxEstimate.isAboveMin
                    ? "is-positive"
                    : "is-warn"
              }
            >
              {summary
                ? formatVnd(summary.stressedMonthlySurplus)
                : sandboxEstimate.isAboveMin
                  ? "Đạt chuẩn 6 tháng"
                  : "Chưa đủ 6 tháng"}
            </dd>
            <span className="sc-ribbon-sub">
              {summary
                ? "Giả định chi tiêu đồng thời tăng 10%"
                : "Điều chỉnh trực tiếp thanh trượt ở phía trên"}
            </span>
          </div>
        </dl>
      </section>

      {/* Section 3: Editorial Intelligence Ledger & Sticky Risk Advisory */}
      <section
        ref={ledgerReveal.ref}
        className={`sc-intel-section ${ledgerReveal.isVisible ? "is-visible" : ""}`}
        aria-label="Hoạt động gần đây và khuyến nghị kiểm soát"
      >
        <div className="sc-ledger">
          <div className="sc-ledger-head">
            <div>
              <div className="sc-subhead-row">
                <ClockCounterClockwise
                  size={19}
                  weight="bold"
                  className="sc-accent-icon"
                  aria-hidden="true"
                />
                <h2 className="sc-subhead-title">Hoạt động gần đây</h2>
              </div>
              <p className="sc-subhead-note">
                {liveHistoryItems.length > 0
                  ? "Đồng bộ trực tiếp từ các phiên kiểm tra hợp đồng và thẩm định BĐS đã lưu"
                  : summary
                    ? "Bao gồm hồ sơ dòng tiền trực tiếp và ví dụ minh họa phân loại rủi ro"
                    : "Ví dụ minh họa cách hệ thống đánh dấu tín hiệu rủi ro tài chính"}
              </p>
            </div>

            <div
              className="sc-filter-bar"
              role="tablist"
              aria-label="Lọc hoạt động theo mức độ"
            >
              {(
                [
                  { id: "all", label: "Tất cả", count: activityCounts.all },
                  { id: "warn", label: "Cảnh báo", count: activityCounts.warn },
                  { id: "safe", label: "Ổn định", count: activityCounts.safe },
                ] as const
              ).map((tab) => {
                const isSelected = activityFilter === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    className={`sc-filter-pill ${
                      isSelected ? "is-active" : ""
                    }`}
                    onClick={() => setActivityFilter(tab.id)}
                  >
                    <span>{tab.label}</span>
                    <span className="sc-filter-num">{tab.count}</span>
                  </button>
                );
              })}
            </div>
          </div>

          {historyLoading && liveHistoryItems.length === 0 ? (
            <div className="sc-skeleton-list" aria-busy="true" aria-label="Đang tải lịch sử hoạt động">
              <div className="sc-skeleton-row" />
              <div className="sc-skeleton-row" />
              <div className="sc-skeleton-row" />
            </div>
          ) : filteredActivities.length === 0 ? (
            <div className="sc-empty">
              <p>Không có bản ghi nào khớp bộ lọc đang chọn.</p>
              <button
                type="button"
                className="sc-text-link"
                onClick={() => setActivityFilter("all")}
              >
                <span>Hiển thị tất cả</span>
                <ArrowRight size={14} weight="bold" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <ul className="sc-ledger-list">
              {filteredActivities.map((activity) => (
                <li
                  key={activity.id}
                  className={`sc-ledger-row ${activity.isLive ? "is-live" : ""} ${
                    activity.targetPath ? "is-clickable" : ""
                  }`}
                >
                  <div className="sc-ledger-main">
                    <div className="sc-ledger-meta">
                      <span className="sc-ledger-cat">{activity.category}</span>
                      <span className="sc-ledger-time">
                        {activity.timeLabel}
                      </span>
                    </div>
                    <h3 className="sc-ledger-title">{activity.title}</h3>
                    <p className="sc-ledger-detail">{activity.detail}</p>
                  </div>
                  <div className="sc-ledger-side">
                    <span className={`sc-flag is-${activity.tone}`}>
                      {activity.badge}
                    </span>
                    {activity.targetPath && (
                      <button
                        type="button"
                        className="sc-ledger-open"
                        onClick={() => onNavigate(activity.targetPath!)}
                      >
                        <span>Mở phân hệ</span>
                        <ArrowRight size={13} weight="bold" aria-hidden="true" />
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <aside className="sc-advisory" aria-labelledby="sc-advisory-title">
          <div className="sc-advisory-head">
            <div className="sc-subhead-row">
              <BellRinging
                size={19}
                weight="bold"
                className="sc-accent-icon"
                aria-hidden="true"
              />
              <h2 id="sc-advisory-title" className="sc-subhead-title">
                Cảnh báo &amp; Gợi ý
              </h2>
            </div>
            <span className="sc-advisory-count">
              {alertsAndSuggestions.length} mục
            </span>
          </div>

          <ul className="sc-advisory-list">
            {alertsAndSuggestions.map((alert) => (
              <li
                key={alert.id}
                className={`sc-advisory-item is-${alert.tone}`}
              >
                <span className="sc-advisory-icon" aria-hidden="true">
                  {alert.tone === "warn" ? (
                    <WarningOctagon size={17} weight="fill" />
                  ) : alert.tone === "safe" ? (
                    <CheckCircle size={17} weight="fill" />
                  ) : (
                    <Info size={17} weight="fill" />
                  )}
                </span>
                <div className="sc-advisory-copy">
                  <h3>{alert.title}</h3>
                  <p>{alert.body}</p>
                </div>
              </li>
            ))}
          </ul>
        </aside>
      </section>

      {/* Bottom-Right Assistant Status Dock (Minimized by Default) */}
      <aside
        className={`sc-msg-dock ${popupOpen ? "is-open" : "is-minimized"}`}
        aria-label="Tóm tắt trạng thái dòng tiền"
      >
        {popupOpen ? (
          <div className={`sc-msg-card is-${statusMeta.tone}`}>
            <div className="sc-msg-head">
              <div className="sc-msg-sender">
                <span className="sc-msg-avatar" aria-hidden="true">
                  <img src={mascotAvatarImg} alt="" className="ws-brand-img" />
                </span>
                <div className="sc-msg-sender-meta">
                  <strong>Trợ lý dòng tiền</strong>
                  <span className={`sc-msg-status is-${statusMeta.tone}`}>
                    {statusMeta.tone === "safe" ? (
                      <CheckCircle size={12} weight="fill" aria-hidden="true" />
                    ) : statusMeta.tone === "warn" ? (
                      <WarningOctagon
                        size={12}
                        weight="fill"
                        aria-hidden="true"
                      />
                    ) : (
                      <ShieldWarning
                        size={12}
                        weight="fill"
                        aria-hidden="true"
                      />
                    )}
                    <span>{statusMeta.badge}</span>
                  </span>
                </div>
              </div>

              <button
                type="button"
                className="sc-msg-close"
                aria-label="Thu gọn hộp trợ lý"
                title="Thu gọn"
                onClick={() => setPopupOpen(false)}
              >
                <Minus size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>

            <div className="sc-msg-body">
              <p className="sc-msg-title">{statusMeta.headline}</p>
              <p className="sc-msg-desc">{statusMeta.description}</p>

              <div className="sc-msg-metric-row">
                <div className="sc-msg-metric">
                  <span>
                    {summary ? "Hạn mức gợi ý" : "Hạn mức ước tính"}
                  </span>
                  <strong>{formatCompactVnd(currentSuggestedMax)}</strong>
                </div>
                <div className="sc-msg-metric">
                  <span>Dự phòng</span>
                  <strong
                    className={
                      currentRunwayMonths >= 6 ? "is-positive" : "is-warn"
                    }
                  >
                    {formatDecimalVi(currentRunwayMonths)} tháng
                  </strong>
                </div>
              </div>
            </div>

            <div className="sc-msg-foot">
              <button
                type="button"
                className="sc-msg-cta"
                onClick={statusMeta.onCta}
              >
                <Wallet size={15} weight="bold" aria-hidden="true" />
                <span>{statusMeta.ctaLabel}</span>
              </button>
            </div>
          </div>
        ) : (
          <button
            type="button"
            className={`sc-msg-launcher is-${statusMeta.tone}`}
            onClick={() => setPopupOpen(true)}
            aria-label="Mở tóm tắt trạng thái dòng tiền"
          >
            <span className="sc-msg-avatar" aria-hidden="true">
              <img src={mascotAvatarImg} alt="" className="ws-brand-img" />
            </span>
            <span className="sc-msg-launcher-copy">
              <strong>{statusMeta.badge}</strong>
              <span>Hạn mức: {formatCompactVnd(currentSuggestedMax)}</span>
            </span>
            <SlidersHorizontal
              size={14}
              weight="bold"
              className="sc-launcher-icon"
              aria-hidden="true"
            />
          </button>
        )}
      </aside>
    </WorkspaceShell>
  );
}

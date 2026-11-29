import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  BellRinging,
  Buildings,
  ChartLineUp,
  ChatCircleText,
  CheckCircle,
  ClockCounterClockwise,
  FileMagnifyingGlass,
  GearSix,
  House,
  Info,
  List,
  Plus,
  ShieldCheck,
  ShieldWarning,
  SignIn,
  SignOut,
  SquaresFour,
  Wallet,
  WarningOctagon,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { AuthMode } from "./AuthView";
import { formatVnd } from "../data/content";
import { computeCashflowSummary, getUserInitials } from "../utils/cashflow";
import "./DashboardPage.css";

interface DashboardPageProps {
  session: AuthSession | null;
  onNavigateHome: () => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
}

type SidebarItemId =
  | "overview"
  | "contracts"
  | "real-estate"
  | "advisor"
  | "stocks"
  | "ai-chat";

interface SidebarNavItem {
  id: SidebarItemId;
  label: string;
  icon: typeof SquaresFour;
}

interface QuickActionItem {
  id: Exclude<SidebarItemId, "overview" | "ai-chat">;
  title: string;
  eyebrow: string;
  description: string;
  ctaLabel: string;
  icon: typeof FileMagnifyingGlass;
}

interface ActivityItem {
  id: string;
  category: string;
  title: string;
  detail: string;
  timeLabel: string;
  tone: "safe" | "warn" | "neutral";
  badge: string;
}

interface AlertItem {
  id: string;
  tone: "warn" | "safe" | "info";
  title: string;
  body: string;
  actionLabel?: string;
  onAction?: () => void;
}

const SIDEBAR_NAV_ITEMS: SidebarNavItem[] = [
  { id: "overview", label: "Tổng quan", icon: SquaresFour },
  { id: "contracts", label: "Kiểm tra hợp đồng", icon: FileMagnifyingGlass },
  { id: "real-estate", label: "Kiểm tra BĐS", icon: Buildings },
  { id: "advisor", label: "Cố vấn tài chính", icon: Wallet },
  { id: "stocks", label: "Phân tích cổ phiếu", icon: ChartLineUp },
  { id: "ai-chat", label: "Trò chuyện AI", icon: ChatCircleText },
];

const QUICK_ACTIONS: QuickActionItem[] = [
  {
    id: "contracts",
    title: "Hợp đồng",
    eyebrow: "Contract & Scam Scan",
    description:
      "Rà soát điều khoản bất thường, dấu hiệu lừa đảo và mâu thuẫn pháp lý trước khi ký.",
    ctaLabel: "Kiểm tra hợp đồng",
    icon: FileMagnifyingGlass,
  },
  {
    id: "real-estate",
    title: "BĐS",
    eyebrow: "Real Estate Due Diligence",
    description:
      "Thẩm định sổ đỏ, hợp đồng đặt cọc, tiến độ thanh toán và đối chiếu thông tin quy hoạch.",
    ctaLabel: "Thẩm định hồ sơ BĐS",
    icon: Buildings,
  },
  {
    id: "advisor",
    title: "Cố vấn",
    eyebrow: "Personal Cashflow",
    description:
      "Đo sức chịu tải dòng tiền cá nhân, quỹ dự phòng 6 tháng và hạn mức xuống tiền an toàn.",
    ctaLabel: "Đánh giá dòng tiền",
    icon: Wallet,
  },
  {
    id: "stocks",
    title: "Cổ phiếu",
    eyebrow: "Equity Intelligence",
    description:
      "Đọc dữ liệu doanh nghiệp, định giá cơ bản và nhận diện rủi ro trọng yếu trên thị trường.",
    ctaLabel: "Phân tích cổ phiếu",
    icon: ChartLineUp,
  },
];

const SAMPLE_ACTIVITIES: ActivityItem[] = [
  {
    id: "act-contract-1",
    category: "Hợp đồng",
    title: "Hợp đồng đặt cọc căn hộ — Điều khoản thanh toán 40%",
    detail: "Phát hiện 3 dấu hiệu rủi ro về mốc công chứng và điều kiện hoàn cọc.",
    timeLabel: "Hôm nay · 14:20",
    tone: "warn",
    badge: "Cảnh báo cao",
  },
  {
    id: "act-estate-1",
    category: "BĐS",
    title: "Hồ sơ thửa đất TP. Thủ Đức — Đối chiếu quy hoạch",
    detail: "Cần xác minh bổ sung tình trạng thế chấp tại Văn phòng Đăng ký đất đai.",
    timeLabel: "Hôm qua · 19:05",
    tone: "warn",
    badge: "Cần xác minh",
  },
  {
    id: "act-stock-1",
    category: "Cổ phiếu",
    title: "Báo cáo tổng quan FPT — Biên lợi nhuận & nợ vay",
    detail: "Dòng tiền hoạt động ổn định, tỷ lệ nợ vay ròng trong vùng kiểm soát.",
    timeLabel: "2 ngày trước",
    tone: "safe",
    badge: "Ổn định",
  },
];

export function DashboardPage({
  session,
  onNavigateHome,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
}: DashboardPageProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [quickMenuOpen, setQuickMenuOpen] = useState(false);
  const [moduleNotice, setModuleNotice] = useState<string | null>(null);
  const quickMenuRef = useRef<HTMLDivElement | null>(null);

  const cashflow = session?.account.PersonalCashflow ?? null;
  const summary = useMemo(
    () => (cashflow ? computeCashflowSummary(cashflow) : null),
    [cashflow]
  );

  useEffect(() => {
    document.title = "Dashboard — ScamShield Financial Intelligence";
    return () => {
      document.title =
        "ScamShield — Nền tảng Financial Intelligence, Chống Lừa Đảo & Hỗ Trợ Quyết Định Tài Chính Cá Nhân";
    };
  }, []);

  useEffect(() => {
    if (!quickMenuOpen) return;
    const handleOutside = (event: MouseEvent) => {
      if (
        quickMenuRef.current &&
        !quickMenuRef.current.contains(event.target as Node)
      ) {
        setQuickMenuOpen(false);
      }
    };
    const handleEsc = (event: KeyboardEvent) => {
      if (event.key === "Escape") setQuickMenuOpen(false);
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [quickMenuOpen]);

  useEffect(() => {
    if (!sidebarOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handleEsc = (event: KeyboardEvent) => {
      if (event.key === "Escape") setSidebarOpen(false);
    };
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", handleEsc);
    };
  }, [sidebarOpen]);

  const handleModuleSelect = (id: SidebarItemId, label: string) => {
    setSidebarOpen(false);
    setQuickMenuOpen(false);

    if (id === "overview") {
      setModuleNotice(null);
      return;
    }

    if (id === "advisor") {
      setModuleNotice(null);
      onOpenCashflow();
      return;
    }

    setModuleNotice(
      `Trang "${label}" sẽ được xây dựng ở bước tiếp theo. Hiện tại bạn đang ở màn hình Tổng quan (/dashboard).`
    );
  };

  const handleOpenSettings = () => {
    setSidebarOpen(false);
    if (session) {
      onOpenCashflow();
    } else {
      onOpenAuth("login");
    }
  };

  const recentActivities = useMemo<ActivityItem[]>(() => {
    if (!summary) return SAMPLE_ACTIVITIES;

    const liveCashflowActivity: ActivityItem = {
      id: "act-live-cashflow",
      category: "Cố vấn tài chính",
      title: "Hồ sơ dòng tiền cá nhân đã đồng bộ hệ thống",
      detail:
        summary.status === "within_reserve_limit"
          ? `Quỹ dự phòng đạt ${summary.emergencyRunwayMonths
              .toFixed(1)
              .replace(".", ",")} tháng · Hạn mức đầu tư gợi ý ${formatVnd(
              summary.suggestedMaxInvestment
            )}.`
          : `Quỹ dự phòng sau đầu tư còn ${summary.emergencyRunwayMonths
              .toFixed(1)
              .replace(".", ",")} tháng (dưới mốc tối thiểu 6 tháng).`,
      timeLabel: "Dữ liệu trực tiếp",
      tone: summary.status === "within_reserve_limit" ? "safe" : "warn",
      badge:
        summary.status === "within_reserve_limit" ? "An toàn" : "Cần chú ý",
    };

    return [liveCashflowActivity, ...SAMPLE_ACTIVITIES];
  }, [summary]);

  const alertsAndSuggestions = useMemo<AlertItem[]>(() => {
    const items: AlertItem[] = [];

    if (!session) {
      items.push({
        id: "alert-guest",
        tone: "info",
        title: "Đăng nhập để cá nhân hóa đánh giá rủi ro",
        body: "Đồng bộ hồ sơ dòng tiền cá nhân giúp hệ thống tự động đối chiếu mức đặt cọc và khả năng chịu tải khi kiểm tra hợp đồng.",
        actionLabel: "Đăng nhập ngay",
        onAction: () => onOpenAuth("login"),
      });
    } else if (!summary) {
      items.push({
        id: "alert-no-cashflow",
        tone: "warn",
        title: "Chưa có hồ sơ dòng tiền cá nhân",
        body: "Hoàn thành thiết lập nhanh trong 3 bước để tính quỹ dự phòng 6 tháng, tỷ lệ nợ (DTI) và hạn mức đầu tư an toàn.",
        actionLabel: "Thiết lập hồ sơ",
        onAction: onOpenCashflow,
      });
    } else {
      if (summary.status === "insufficient_liquidity") {
        items.push({
          id: "alert-liquidity-over",
          tone: "warn",
          title: "Khoản dự định đầu tư vượt thanh khoản sẵn có",
          body: `Mức đầu tư hiện tại vượt tiền mặt sẵn có. Gợi ý điều chỉnh xuống tối đa ${formatVnd(
            summary.suggestedMaxInvestment
          )} để giữ an toàn.`,
          actionLabel: "Điều chỉnh hồ sơ",
          onAction: onOpenCashflow,
        });
      } else if (summary.status === "below_minimum_reserve") {
        items.push({
          id: "alert-reserve-low",
          tone: "warn",
          title: "Quỹ dự phòng dưới mốc tối thiểu 6 tháng",
          body: `Sau khoản đầu tư dự kiến, quỹ dự phòng chỉ còn ${summary.emergencyRunwayMonths
            .toFixed(1)
            .replace(".", ",")} tháng. Hạn mức đầu tư an toàn gợi ý là ${formatVnd(
            summary.suggestedMaxInvestment
          )}.`,
          actionLabel: "Cập nhật dòng tiền",
          onAction: onOpenCashflow,
        });
      } else {
        items.push({
          id: "alert-reserve-ok",
          tone: "safe",
          title: "Sức chịu tải dòng tiền trong ngưỡng an toàn",
          body: `Bạn duy trì ${summary.emergencyRunwayMonths
            .toFixed(1)
            .replace(".", ",")} tháng dự phòng sau đầu tư và thặng dư ${formatVnd(
            summary.monthlySurplus
          )}/tháng.`,
        });
      }

      if (summary.debtToIncomePct > 35) {
        items.push({
          id: "alert-dti",
          tone: "warn",
          title: `Tỷ lệ trả nợ / thu nhập (DTI) ở mức ${summary.debtToIncomePct
            .toFixed(1)
            .replace(".", ",")}%`,
          body: "Ngưỡng DTI trên 35% làm giảm biên an toàn khi thu nhập biến động. Nên thận trọng với các khoản cam kết giải ngân theo tiến độ.",
        });
      }
    }

    items.push(
      {
        id: "tip-deposit",
        tone: "info",
        title: "Kiểm tra tỷ lệ đặt cọc & mốc công chứng",
        body: "Hợp đồng yêu cầu đặt cọc trên 20% trước khi công chứng hoặc nhận tiền qua tài khoản cá nhân không đứng tên sổ là tín hiệu rủi ro cần rà soát kỹ.",
      },
      {
        id: "tip-legal-check",
        tone: "info",
        title: "Đối chiếu quy hoạch trước khi xuống tiền BĐS",
        body: "Luôn xác minh số tờ, số thửa và tình trạng thế chấp của tài sản tại văn phòng công chứng hoặc cơ quan đăng ký đất đai địa phương.",
      }
    );

    return items;
  }, [session, summary, onOpenAuth, onOpenCashflow]);

  const statusMeta = useMemo(() => {
    if (!session) {
      return {
        tone: "neutral" as const,
        badge: "Chế độ xem trước",
        headline: "Kết nối tài khoản để theo dõi sức khỏe tài chính & rủi ro",
        description:
          "Đăng nhập để lưu hồ sơ dòng tiền cá nhân và nhận cảnh báo mức xuống tiền an toàn cho từng hợp đồng hoặc thương vụ BĐS.",
        ctaLabel: "Đăng nhập tài khoản",
        onCta: () => onOpenAuth("login"),
      };
    }

    if (!summary) {
      return {
        tone: "neutral" as const,
        badge: "Chưa thiết lập dòng tiền",
        headline: "Hoàn tất hồ sơ dòng tiền để kích hoạt đánh giá rủi ro cá nhân",
        description:
          "Chỉ mất 3 bước nhập liệu để hệ thống tính toán quỹ dự phòng 6 tháng, tỷ lệ nợ (DTI) và hạn mức đầu tư phù hợp với bạn.",
        ctaLabel: "Thiết lập hồ sơ (3 bước)",
        onCta: onOpenCashflow,
      };
    }

    if (summary.status === "within_reserve_limit") {
      return {
        tone: "safe" as const,
        badge: "An toàn dự phòng",
        headline: "Trạng thái dòng tiền ổn định, đủ biên an toàn dự phòng",
        description:
          "Khoản dự định đầu tư nằm trong giới hạn cho phép mà vẫn giữ tối thiểu 6 tháng chi tiêu thiết yếu và nghĩa vụ nợ.",
        ctaLabel: "Cập nhật hồ sơ",
        onCta: onOpenCashflow,
      };
    }

    if (summary.status === "insufficient_liquidity") {
      return {
        tone: "warn" as const,
        badge: "Cảnh báo thanh khoản",
        headline: "Khoản dự định đầu tư đang vượt quá thanh khoản sẵn có",
        description:
          "Cần giảm quy mô giải ngân hoặc bổ sung nguồn tiền mặt trước khi cam kết đặt cọc để tránh áp lực dòng tiền ngắn hạn.",
        ctaLabel: "Điều chỉnh ngay",
        onCta: onOpenCashflow,
      };
    }

    return {
      tone: "warn" as const,
      badge: "Cần bổ sung dự phòng",
      headline: "Quỹ dự phòng sau đầu tư thấp hơn mốc an toàn 6 tháng",
      description:
        "Bạn nên cân nhắc giảm mức giải ngân về trong hạn mức gợi ý để đảm bảo khả năng chống chịu khi thu nhập biến động.",
      ctaLabel: "Cập nhật hồ sơ",
      onCta: onOpenCashflow,
    };
  }, [session, summary, onOpenAuth, onOpenCashflow]);

  const userInitials = session ? getUserInitials(session.account.Name) : "KH";

  return (
    <div className="dash-shell">
      {sidebarOpen && (
        <div
          className="dash-sidebar-backdrop"
          role="presentation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`dash-sidebar ${sidebarOpen ? "is-open" : ""}`}
        aria-label="Điều hướng không gian làm việc"
      >
        <div className="dash-sidebar-head">
          <button
            type="button"
            className="dash-brand-btn"
            onClick={onNavigateHome}
            title="Quay về trang chủ ScamShield"
          >
            <span className="dash-brand-mark" aria-hidden="true">
              <ShieldCheck size={18} weight="fill" />
            </span>
            <span className="dash-brand-copy">
              <span className="dash-brand-name">
                Scam<span className="dash-brand-accent">Shield</span>
              </span>
              <span className="dash-brand-sub">Financial Intelligence</span>
            </span>
          </button>

          <button
            type="button"
            className="dash-sidebar-close"
            aria-label="Đóng thanh điều hướng"
            onClick={() => setSidebarOpen(false)}
          >
            <X size={20} weight="bold" aria-hidden="true" />
          </button>
        </div>

        <nav className="dash-nav" aria-label="Danh mục chức năng">
          <ul className="dash-nav-list">
            {SIDEBAR_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = item.id === "overview";
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    className={`dash-nav-item ${isActive ? "is-active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => handleModuleSelect(item.id, item.label)}
                  >
                    <Icon
                      size={19}
                      weight={isActive ? "fill" : "regular"}
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="dash-sidebar-footer">
          <button
            type="button"
            className="dash-nav-item dash-settings-btn"
            onClick={handleOpenSettings}
          >
            <GearSix size={19} weight="regular" aria-hidden="true" />
            <span>Cài đặt</span>
          </button>

          <div className="dash-user-card">
            <span className="dash-user-avatar" aria-hidden="true">
              {userInitials}
            </span>
            <div className="dash-user-meta">
              <strong>{session ? session.account.Name : "Khách trải nghiệm"}</strong>
              <span>
                {session ? session.account.Email : "Chưa đăng nhập tài khoản"}
              </span>
            </div>
            {session ? (
              <button
                type="button"
                className="dash-user-action"
                aria-label="Đăng xuất"
                title="Đăng xuất"
                onClick={onLogout}
              >
                <SignOut size={17} weight="bold" aria-hidden="true" />
              </button>
            ) : (
              <button
                type="button"
                className="dash-user-action"
                aria-label="Đăng nhập"
                title="Đăng nhập"
                onClick={() => onOpenAuth("login")}
              >
                <SignIn size={17} weight="bold" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      </aside>

      <div className="dash-main-wrap">
        <header className="dash-topbar">
          <div className="dash-topbar-left">
            <button
              type="button"
              className="dash-menu-trigger"
              aria-label="Mở menu điều hướng"
              aria-expanded={sidebarOpen}
              onClick={() => setSidebarOpen(true)}
            >
              <List size={21} weight="bold" aria-hidden="true" />
            </button>
            <div className="dash-topbar-heading">
              <h1 className="dash-page-title">Dashboard</h1>
              <span className="dash-page-sub">
                {session
                  ? `Xin chào, ${session.account.Name}`
                  : "Trung tâm kiểm soát tài chính & rủi ro"}
              </span>
            </div>
          </div>

          <div className="dash-topbar-actions">
            <button
              type="button"
              className="dash-home-link"
              onClick={onNavigateHome}
            >
              <House size={16} weight="bold" aria-hidden="true" />
              <span>Trang chủ</span>
            </button>

            <div className="dash-quick-menu-wrap" ref={quickMenuRef}>
              <button
                type="button"
                className="btn btn-primary btn-sm dash-new-check-btn"
                aria-expanded={quickMenuOpen}
                aria-haspopup="menu"
                onClick={() => setQuickMenuOpen((prev) => !prev)}
              >
                <Plus size={16} weight="bold" aria-hidden="true" />
                <span>Kiểm tra mới</span>
              </button>

              {quickMenuOpen && (
                <div className="dash-quick-menu" role="menu">
                  <span className="dash-quick-menu-label">
                    Chọn tác vụ kiểm tra
                  </span>
                  {QUICK_ACTIONS.map((action) => {
                    const Icon = action.icon;
                    return (
                      <button
                        key={action.id}
                        type="button"
                        role="menuitem"
                        className="dash-quick-menu-item"
                        onClick={() =>
                          handleModuleSelect(action.id, action.ctaLabel)
                        }
                      >
                        <Icon size={17} weight="duotone" aria-hidden="true" />
                        <span>{action.ctaLabel}</span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </header>

        <main id="main-content" className="dash-content">
          {moduleNotice && (
            <div className="dash-module-notice" role="status">
              <div className="dash-module-notice-copy">
                <Info size={18} weight="fill" aria-hidden="true" />
                <span>{moduleNotice}</span>
              </div>
              <button
                type="button"
                className="dash-notice-close"
                aria-label="Đóng thông báo"
                onClick={() => setModuleNotice(null)}
              >
                <X size={16} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}

          {/* Block 1: Trạng thái tài chính & rủi ro của bạn */}
          <section
            className={`dash-status-card is-${statusMeta.tone}`}
            aria-labelledby="dash-status-heading"
          >
            <div className="dash-status-top">
              <div className="dash-status-copy">
                <div className="dash-status-eyebrow-row">
                  <span className="dash-status-eyebrow">
                    Trạng thái tài chính &amp; rủi ro của bạn
                  </span>
                  <span className={`dash-status-pill is-${statusMeta.tone}`}>
                    {statusMeta.tone === "safe" ? (
                      <CheckCircle size={14} weight="fill" aria-hidden="true" />
                    ) : statusMeta.tone === "warn" ? (
                      <WarningOctagon
                        size={14}
                        weight="fill"
                        aria-hidden="true"
                      />
                    ) : (
                      <ShieldWarning
                        size={14}
                        weight="fill"
                        aria-hidden="true"
                      />
                    )}
                    <span>{statusMeta.badge}</span>
                  </span>
                </div>

                <h2 id="dash-status-heading" className="dash-status-title">
                  {statusMeta.headline}
                </h2>
                <p className="dash-status-desc">{statusMeta.description}</p>
              </div>

              <div className="dash-status-cta">
                <button
                  type="button"
                  className="btn btn-primary dash-status-btn"
                  onClick={statusMeta.onCta}
                >
                  <Wallet size={17} weight="bold" aria-hidden="true" />
                  <span>{statusMeta.ctaLabel}</span>
                </button>
              </div>
            </div>

            <dl className="dash-kpi-strip">
              <div className="dash-kpi-item">
                <dt>Thặng dư hàng tháng</dt>
                <dd
                  className={
                    summary
                      ? summary.monthlySurplus >= 0
                        ? "is-positive"
                        : "is-warn"
                      : ""
                  }
                >
                  {summary ? formatVnd(summary.monthlySurplus) : "—"}
                </dd>
                <span className="dash-kpi-note">
                  {summary
                    ? `Thu nhập ${formatVnd(summary.monthlyIncome)}`
                    : "Chưa có dữ liệu dòng tiền"}
                </span>
              </div>

              <div className="dash-kpi-item">
                <dt>Quỹ dự phòng sau đầu tư</dt>
                <dd
                  className={
                    summary
                      ? summary.emergencyRunwayMonths >= 6
                        ? "is-positive"
                        : "is-warn"
                      : ""
                  }
                >
                  {summary
                    ? `${summary.emergencyRunwayMonths
                        .toFixed(1)
                        .replace(".", ",")} tháng`
                    : "—"}
                </dd>
                <span className="dash-kpi-note">Chuẩn an toàn tối thiểu 6 tháng</span>
              </div>

              <div className="dash-kpi-item">
                <dt>Tỷ lệ trả nợ / thu nhập (DTI)</dt>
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
                    ? `${summary.debtToIncomePct
                        .toFixed(1)
                        .replace(".", ",")}%`
                    : "—"}
                </dd>
                <span className="dash-kpi-note">Ngưỡng khuyến nghị dưới 35%</span>
              </div>

              <div className="dash-kpi-item">
                <dt>Hạn mức đầu tư gợi ý</dt>
                <dd>{summary ? formatVnd(summary.suggestedMaxInvestment) : "—"}</dd>
                <span className="dash-kpi-note">
                  {summary
                    ? `Thanh khoản còn ${Math.round(summary.remainingLiquidityPct)}%`
                    : "Giữ nguyên quỹ dự phòng 6 tháng"}
                </span>
              </div>
            </dl>
          </section>

          {/* Block 2: Bạn muốn làm gì hôm nay? (4 Quick Action Cards) */}
          <section
            className="dash-section"
            aria-labelledby="dash-quick-actions-heading"
          >
            <div className="dash-section-head">
              <h2 id="dash-quick-actions-heading" className="dash-section-title">
                Bạn muốn làm gì hôm nay?
              </h2>
              <span className="dash-section-meta">
                4 tác vụ trọng tâm trong hệ sinh thái ScamShield
              </span>
            </div>

            <div className="dash-action-grid">
              {QUICK_ACTIONS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className="dash-action-card"
                    onClick={() => handleModuleSelect(item.id, item.ctaLabel)}
                  >
                    <div className="dash-action-card-top">
                      <span className="dash-action-icon" aria-hidden="true">
                        <Icon size={22} weight="duotone" />
                      </span>
                      <span className="dash-action-eyebrow">{item.eyebrow}</span>
                    </div>
                    <h3 className="dash-action-title">{item.title}</h3>
                    <p className="dash-action-desc">{item.description}</p>
                    <span className="dash-action-link">
                      <span>{item.ctaLabel}</span>
                      <ArrowRight size={15} weight="bold" aria-hidden="true" />
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Block 3: Hoạt động gần đây | Cảnh báo & Gợi ý */}
          <section
            className="dash-bottom-grid"
            aria-label="Hoạt động gần đây và cảnh báo gợi ý"
          >
            <div className="dash-panel">
              <div className="dash-panel-head">
                <div className="dash-panel-title-wrap">
                  <ClockCounterClockwise
                    size={19}
                    weight="bold"
                    className="dash-panel-icon"
                    aria-hidden="true"
                  />
                  <h2 className="dash-panel-title">Hoạt động gần đây</h2>
                </div>
                <span className="dash-panel-tag">
                  {summary ? "Đồng bộ mới nhất" : "Dữ liệu mẫu"}
                </span>
              </div>

              <ul className="dash-activity-list">
                {recentActivities.map((activity) => (
                  <li key={activity.id} className="dash-activity-item">
                    <div className="dash-activity-top">
                      <span className="dash-activity-cat">
                        {activity.category}
                      </span>
                      <span className={`dash-badge is-${activity.tone}`}>
                        {activity.badge}
                      </span>
                    </div>
                    <h3 className="dash-activity-title">{activity.title}</h3>
                    <p className="dash-activity-detail">{activity.detail}</p>
                    <span className="dash-activity-time">
                      {activity.timeLabel}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="dash-panel">
              <div className="dash-panel-head">
                <div className="dash-panel-title-wrap">
                  <BellRinging
                    size={19}
                    weight="bold"
                    className="dash-panel-icon"
                    aria-hidden="true"
                  />
                  <h2 className="dash-panel-title">Cảnh báo &amp; Gợi ý</h2>
                </div>
                <span className="dash-panel-tag">
                  {alertsAndSuggestions.length} mục
                </span>
              </div>

              <ul className="dash-alert-list">
                {alertsAndSuggestions.map((alert) => (
                  <li
                    key={alert.id}
                    className={`dash-alert-item is-${alert.tone}`}
                  >
                    <div className="dash-alert-head">
                      <span className="dash-alert-icon" aria-hidden="true">
                        {alert.tone === "warn" ? (
                          <WarningOctagon size={17} weight="fill" />
                        ) : alert.tone === "safe" ? (
                          <CheckCircle size={17} weight="fill" />
                        ) : (
                          <Info size={17} weight="fill" />
                        )}
                      </span>
                      <h3 className="dash-alert-title">{alert.title}</h3>
                    </div>
                    <p className="dash-alert-body">{alert.body}</p>
                    {alert.actionLabel && alert.onAction && (
                      <button
                        type="button"
                        className="dash-alert-action"
                        onClick={alert.onAction}
                      >
                        <span>{alert.actionLabel}</span>
                        <ArrowRight
                          size={14}
                          weight="bold"
                          aria-hidden="true"
                        />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </section>
        </main>
      </div>
    </div>
  );
}

import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Buildings,
  ChartLineUp,
  ChatCircleText,
  FileMagnifyingGlass,
  GearSix,
  House,
  Info,
  List,
  Plus,
  SignIn,
  SignOut,
  SquaresFour,
  Wallet,
  X,
} from "@phosphor-icons/react";
import type { AuthSession } from "../api/auth";
import type { AuthMode } from "./AuthView";
import { getUserInitials } from "../utils/cashflow";
import mascotAvatar from "../assets/mascot-avatar.jpg";
import "./DashboardPage.css";

export type WorkspaceNavId =
  | "overview"
  | "contracts"
  | "real-estate"
  | "advisor"
  | "stocks"
  | "ai-chat";

interface SidebarNavItem {
  id: WorkspaceNavId;
  label: string;
  icon: typeof SquaresFour;
}

export interface WorkspaceQuickAction {
  id: Exclude<WorkspaceNavId, "overview" | "ai-chat">;
  title: string;
  eyebrow: string;
  description: string;
  ctaLabel: string;
  icon: typeof FileMagnifyingGlass;
}

export const SIDEBAR_NAV_ITEMS: SidebarNavItem[] = [
  { id: "overview", label: "Tổng quan", icon: SquaresFour },
  { id: "contracts", label: "Kiểm tra hợp đồng", icon: FileMagnifyingGlass },
  { id: "real-estate", label: "Kiểm tra BĐS", icon: Buildings },
  { id: "advisor", label: "Cố vấn tài chính", icon: Wallet },
  { id: "stocks", label: "Phân tích cổ phiếu", icon: ChartLineUp },
  { id: "ai-chat", label: "Trò chuyện AI", icon: ChatCircleText },
];

export const WORKSPACE_QUICK_ACTIONS: WorkspaceQuickAction[] = [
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

interface WorkspaceShellProps {
  activeNav: WorkspaceNavId;
  title: string;
  subtitle: string;
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
  showQuickCheckMenu?: boolean;
  topbarActions?: ReactNode;
  externalNotice?: string | null;
  onClearExternalNotice?: () => void;
  children: ReactNode;
}

export function WorkspaceShell({
  activeNav,
  title,
  subtitle,
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
  showQuickCheckMenu = false,
  topbarActions,
  externalNotice,
  onClearExternalNotice,
  children,
}: WorkspaceShellProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [quickMenuOpen, setQuickMenuOpen] = useState(false);
  const [moduleNotice, setModuleNotice] = useState<string | null>(null);
  const quickMenuRef = useRef<HTMLDivElement | null>(null);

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

  const handleModuleSelect = (id: WorkspaceNavId, label: string) => {
    setSidebarOpen(false);
    setQuickMenuOpen(false);
    setModuleNotice(null);
    onClearExternalNotice?.();

    if (id === "overview") {
      onNavigate("/dashboard");
      return;
    }

    if (id === "real-estate") {
      onNavigate("/real-estate");
      return;
    }

    if (id === "advisor") {
      onOpenCashflow();
      return;
    }

    setModuleNotice(
      `Trang "${label}" sẽ được xây dựng ở bước tiếp theo. Hiện tại bạn có thể sử dụng Tổng quan (/dashboard), Thẩm định BĐS (/real-estate) và Cố vấn tài chính.`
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

  const userInitials = session ? getUserInitials(session.account.Name) : "KH";
  const activeNotice = externalNotice ?? moduleNotice;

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
            onClick={() => onNavigate("/")}
            title="Quay về trang chủ ScamShield"
          >
            <span className="dash-brand-mark" aria-hidden="true">
              <img
                src={mascotAvatar}
                alt=""
                className="dash-brand-mascot"
              />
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
              const isActive = item.id === activeNav;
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
              <strong>
                {session ? session.account.Name : "Khách trải nghiệm"}
              </strong>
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
              <h1 className="dash-page-title">{title}</h1>
              <span className="dash-page-sub">{subtitle}</span>
            </div>
          </div>

          <div className="dash-topbar-actions">
            <button
              type="button"
              className="dash-home-link"
              onClick={() => onNavigate("/")}
            >
              <House size={16} weight="bold" aria-hidden="true" />
              <span>Trang chủ</span>
            </button>

            {topbarActions}

            {showQuickCheckMenu && (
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
                    {WORKSPACE_QUICK_ACTIONS.map((action) => {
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
            )}
          </div>
        </header>

        <main id="main-content" className="dash-content">
          {activeNotice && (
            <div className="dash-module-notice" role="status">
              <div className="dash-module-notice-copy">
                <Info size={18} weight="fill" aria-hidden="true" />
                <span>{activeNotice}</span>
              </div>
              <button
                type="button"
                className="dash-notice-close"
                aria-label="Đóng thông báo"
                onClick={() => {
                  setModuleNotice(null);
                  onClearExternalNotice?.();
                }}
              >
                <X size={16} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}

          {children}
        </main>
      </div>
    </div>
  );
}

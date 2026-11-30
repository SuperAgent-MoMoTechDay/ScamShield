import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  Buildings,
  ChartLineUp,
  ChatCircleText,
  Coins,
  Command,
  FileMagnifyingGlass,
  House,
  Info,
  Lightbulb,
  List,
  MagnifyingGlass,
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
  | "venture"
  | "advisor"
  | "stocks"
  | "gold"
  | "ai-chat";

interface SidebarNavItem {
  id: WorkspaceNavId;
  label: string;
  shortLabel: string;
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

interface CommandItem {
  id: string;
  label: string;
  hint: string;
  group: "Không gian" | "Tài khoản";
  icon: typeof SquaresFour;
  onSelect: () => void;
}

export const SIDEBAR_NAV_ITEMS: SidebarNavItem[] = [
  { id: "overview", label: "Tổng quan", shortLabel: "Tổng quan", icon: SquaresFour },
  {
    id: "contracts",
    label: "Kiểm tra hợp đồng",
    shortLabel: "Hợp đồng",
    icon: FileMagnifyingGlass,
  },
  {
    id: "real-estate",
    label: "Thẩm định BĐS",
    shortLabel: "Bất động sản",
    icon: Buildings,
  },
  {
    id: "venture",
    label: "Tư vấn khởi nghiệp",
    shortLabel: "Khởi nghiệp",
    icon: Lightbulb,
  },
  {
    id: "advisor",
    label: "Cố vấn dòng tiền",
    shortLabel: "Dòng tiền",
    icon: Wallet,
  },
  {
    id: "stocks",
    label: "Phân tích cổ phiếu",
    shortLabel: "Cổ phiếu",
    icon: ChartLineUp,
  },
  { id: "gold", label: "Phân tích vàng", shortLabel: "Vàng", icon: Coins },
  {
    id: "ai-chat",
    label: "Trò chuyện AI",
    shortLabel: "Trò chuyện AI",
    icon: ChatCircleText,
  },
];

const TOP_NAV_IDS: WorkspaceNavId[] = [
  "overview",
  "contracts",
  "real-estate",
  "venture",
  "advisor",
  "stocks",
  "gold",
];

export const WORKSPACE_QUICK_ACTIONS: WorkspaceQuickAction[] = [
  {
    id: "contracts",
    title: "Kiểm tra hợp đồng & gian lận",
    eyebrow: "Contract Risk Intelligence",
    description:
      "Rà soát điều khoản đầu tư, lao động, thuê nhà và đối chiếu mã số thuế, cảnh báo lừa đảo công khai trước khi ký.",
    ctaLabel: "Mở phòng rà soát hợp đồng",
    icon: FileMagnifyingGlass,
  },
  {
    id: "real-estate",
    title: "Thẩm định hồ sơ BĐS",
    eyebrow: "Real Estate Due Diligence",
    description:
      "Đọc sổ đỏ, hợp đồng đặt cọc, kiểm tra 5 hạng mục pháp lý và đối chiếu nguồn quy hoạch chính thức.",
    ctaLabel: "Mở phòng thẩm định BĐS",
    icon: Buildings,
  },
  {
    id: "advisor",
    title: "Cố vấn dòng tiền cá nhân",
    eyebrow: "Personal Cashflow",
    description:
      "Đo sức chịu tải tài chính, quỹ dự phòng 6 tháng, tỷ lệ DTI và hạn mức xuống tiền an toàn.",
    ctaLabel: "Đánh giá dòng tiền",
    icon: Wallet,
  },
  {
    id: "stocks",
    title: "Phân tích cổ phiếu VN50",
    eyebrow: "Equity Intelligence",
    description:
      "Đọc dữ liệu cơ bản doanh nghiệp, định giá và mô hình định lượng rủi ro thị trường.",
    ctaLabel: "Xem phạm vi phân tích",
    icon: ChartLineUp,
  },
];

interface WorkspaceShellProps {
  activeNav: WorkspaceNavId;
  title?: string;
  subtitle?: string;
  hidePageHeader?: boolean;
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
  topbarActions?: ReactNode;
  externalNotice?: string | null;
  onClearExternalNotice?: () => void;
  children: ReactNode;
}

export function WorkspaceShell({
  activeNav,
  title,
  subtitle,
  hidePageHeader = false,
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
  topbarActions,
  externalNotice,
  onClearExternalNotice,
  children,
}: WorkspaceShellProps) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState("");
  const [moduleNotice, setModuleNotice] = useState<string | null>(null);
  const commandInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((prev) => !prev);
        setMobileNavOpen(false);
        return;
      }
      if (event.key === "Escape") {
        setCommandOpen(false);
        setMobileNavOpen(false);
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, []);

  useEffect(() => {
    if (!commandOpen) {
      setCommandQuery("");
      return;
    }
    const timer = window.setTimeout(() => {
      commandInputRef.current?.focus();
    }, 30);
    return () => window.clearTimeout(timer);
  }, [commandOpen]);

  useEffect(() => {
    if (!commandOpen && !mobileNavOpen) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = prevOverflow;
    };
  }, [commandOpen, mobileNavOpen]);

  const handleModuleSelect = useCallback(
    (id: WorkspaceNavId, label: string) => {
      setMobileNavOpen(false);
      setCommandOpen(false);
      setModuleNotice(null);
      onClearExternalNotice?.();

      if (id === "overview") {
        onNavigate("/dashboard");
        return;
      }

      if (id === "contracts") {
        onNavigate("/fraud-detection");
        return;
      }

      if (id === "real-estate") {
        onNavigate("/real-estate");
        return;
      }

      if (id === "venture") {
        onNavigate("/venture-advisor");
        return;
      }

      if (id === "stocks" || id === "gold") {
        onNavigate(id === "stocks" ? "/stock" : "/gold");
        return;
      }

      if (id === "advisor") {
        onOpenCashflow();
        return;
      }

      setModuleNotice(
        `Phân hệ "${label}" đang được hoàn thiện cho đợt phát hành tiếp theo. Hiện tại bạn có thể sử dụng Tổng quan, Kiểm tra hợp đồng, Thẩm định BĐS, Tư vấn khởi nghiệp và Cố vấn dòng tiền.`
      );
    },
    [onClearExternalNotice, onNavigate, onOpenCashflow]
  );

  const topNavItems = useMemo(
    () =>
      TOP_NAV_IDS.map((id) =>
        SIDEBAR_NAV_ITEMS.find((item) => item.id === id)
      ).filter((item): item is SidebarNavItem => Boolean(item)),
    []
  );

  const commandItems = useMemo<CommandItem[]>(() => {
    const items: CommandItem[] = [
      {
        id: "cmd-overview",
        label: "Tổng quan không gian làm việc",
        hint: "Chỉ số dòng tiền, phân hệ sẵn sàng và lịch sử gần đây",
        group: "Không gian",
        icon: SquaresFour,
        onSelect: () => handleModuleSelect("overview", "Tổng quan"),
      },
      {
        id: "cmd-contracts",
        label: "Kiểm tra hợp đồng & phát hiện gian lận",
        hint: "Đầu tư, lao động, thuê nhà và xác minh doanh nghiệp",
        group: "Không gian",
        icon: FileMagnifyingGlass,
        onSelect: () => handleModuleSelect("contracts", "Kiểm tra hợp đồng"),
      },
      {
        id: "cmd-real-estate",
        label: "Thẩm định hồ sơ bất động sản",
        hint: "Sổ đỏ, hợp đồng đặt cọc và đối chiếu nguồn quy hoạch",
        group: "Không gian",
        icon: Buildings,
        onSelect: () => handleModuleSelect("real-estate", "Thẩm định BĐS"),
      },
      {
        id: "cmd-venture",
        label: "Tư vấn ý tưởng & khởi nghiệp sinh viên",
        hint: "Mô phỏng 2.000 kịch bản Monte Carlo, Điểm Gãy và phản biện Devil's Advocate",
        group: "Không gian",
        icon: Lightbulb,
        onSelect: () => handleModuleSelect("venture", "Tư vấn khởi nghiệp"),
      },
      {
        id: "cmd-advisor",
        label: "Hồ sơ dòng tiền & hạn mức đầu tư",
        hint: "Tính quỹ dự phòng 6 tháng, DTI và kịch bản căng thẳng",
        group: "Không gian",
        icon: Wallet,
        onSelect: () => handleModuleSelect("advisor", "Cố vấn dòng tiền"),
      },
      {
        id: "cmd-stocks",
        label: "Phân tích cổ phiếu VN50",
        hint: "Lịch sử giá, sức khỏe doanh nghiệp và bản tin theo mã",
        group: "Không gian",
        icon: ChartLineUp,
        onSelect: () => handleModuleSelect("stocks", "Phân tích cổ phiếu"),
      },
      {
        id: "cmd-gold",
        label: "Phân tích vàng",
        hint: "Bản tin thị trường và định lượng từ lịch sử giá",
        group: "Không gian",
        icon: Coins,
        onSelect: () => handleModuleSelect("gold", "Phân tích vàng"),
      },
      {
        id: "cmd-home",
        label: "Về trang chủ ScamShield",
        hint: "Mở trang giới thiệu hệ sinh thái sản phẩm",
        group: "Tài khoản",
        icon: House,
        onSelect: () => {
          setCommandOpen(false);
          onNavigate("/");
        },
      },
    ];

    if (session) {
      items.push({
        id: "cmd-logout",
        label: "Đăng xuất tài khoản",
        hint: session.account.Email,
        group: "Tài khoản",
        icon: SignOut,
        onSelect: () => {
          setCommandOpen(false);
          onLogout();
        },
      });
    } else {
      items.push({
        id: "cmd-login",
        label: "Đăng nhập tài khoản",
        hint: "Đồng bộ hồ sơ dòng tiền và lịch sử thẩm định",
        group: "Tài khoản",
        icon: SignIn,
        onSelect: () => {
          setCommandOpen(false);
          onOpenAuth("login");
        },
      });
    }

    return items;
  }, [handleModuleSelect, onLogout, onNavigate, onOpenAuth, session]);

  const filteredCommands = useMemo(() => {
    const q = commandQuery.trim().toLowerCase();
    if (!q) return commandItems;
    return commandItems.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.hint.toLowerCase().includes(q)
    );
  }, [commandItems, commandQuery]);

  const userInitials = session ? getUserInitials(session.account.Name) : "KH";
  const activeNotice = externalNotice ?? moduleNotice;

  return (
    <div className="ws-shell">
      <div className="ws-atmosphere" aria-hidden="true" />
      <div className="ws-grain" aria-hidden="true" />

      {/* Architectural Single-Line Top Navigation (<= 62px) */}
      <header className="ws-nav-wrap">
        <div className="ws-nav-bar">
          <div className="ws-nav-left">
            <button
              type="button"
              className="ws-brand-btn"
              onClick={() => onNavigate("/")}
              title="Quay về trang chủ ScamShield"
            >
              <span className="ws-brand-mark" aria-hidden="true">
                <img src={mascotAvatar} alt="" className="ws-brand-img" />
              </span>
              <span className="ws-brand-wordmark">
                Scam<span>Shield</span>
              </span>
            </button>

            <nav className="ws-nav-links" aria-label="Điều hướng không gian làm việc">
              {topNavItems.map((item) => {
                const isActive = item.id === activeNav;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`ws-nav-link ${isActive ? "is-active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
                    onClick={() => handleModuleSelect(item.id, item.label)}
                  >
                    {item.shortLabel}
                  </button>
                );
              })}
            </nav>
          </div>

          <div className="ws-nav-right">
            <button
              type="button"
              className="ws-cmd-trigger"
              onClick={() => setCommandOpen(true)}
              aria-label="Mở bảng lệnh nhanh"
            >
              <MagnifyingGlass size={15} weight="bold" aria-hidden="true" />
              <span className="ws-cmd-text">Lệnh nhanh</span>
              <kbd className="ws-cmd-kbd">
                <Command size={11} weight="bold" aria-hidden="true" />K
              </kbd>
            </button>

            <div className="ws-user-chip">
              <span className="ws-user-avatar" aria-hidden="true">
                {userInitials}
              </span>
              <span className="ws-user-name">
                {session ? session.account.Name : "Khách"}
              </span>
              {session ? (
                <button
                  type="button"
                  className="ws-user-icon-btn"
                  aria-label="Đăng xuất"
                  title="Đăng xuất"
                  onClick={onLogout}
                >
                  <SignOut size={16} weight="bold" aria-hidden="true" />
                </button>
              ) : (
                <button
                  type="button"
                  className="ws-user-icon-btn"
                  aria-label="Đăng nhập"
                  title="Đăng nhập"
                  onClick={() => onOpenAuth("login")}
                >
                  <SignIn size={16} weight="bold" aria-hidden="true" />
                </button>
              )}
            </div>

            <button
              type="button"
              className="ws-mobile-menu-btn"
              aria-label="Mở danh mục điều hướng"
              aria-expanded={mobileNavOpen}
              onClick={() => setMobileNavOpen(true)}
            >
              <List size={20} weight="bold" aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      <main id="main-content" className="ws-main">
        {!hidePageHeader && (title || topbarActions) && (
          <div className="ws-page-header">
            <div className="ws-page-heading">
              {title && <h1 className="ws-page-title">{title}</h1>}
              {subtitle && <p className="ws-page-subtitle">{subtitle}</p>}
            </div>
            {topbarActions && (
              <div className="ws-page-actions">{topbarActions}</div>
            )}
          </div>
        )}

        {activeNotice && (
          <div className="ws-notice" role="status">
            <div className="ws-notice-copy">
              <Info size={18} weight="fill" aria-hidden="true" />
              <span>{activeNotice}</span>
            </div>
            <button
              type="button"
              className="ws-notice-close"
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

      {/* Mobile Navigation Drawer */}
      {mobileNavOpen && (
        <div
          className="ws-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Menu điều hướng"
        >
          <div
            className="ws-overlay-backdrop"
            onClick={() => setMobileNavOpen(false)}
          />
          <div className="ws-mobile-drawer">
            <div className="ws-mobile-drawer-head">
              <span className="ws-brand-wordmark">
                Scam<span>Shield</span>
              </span>
              <button
                type="button"
                className="ws-icon-close"
                aria-label="Đóng menu"
                onClick={() => setMobileNavOpen(false)}
              >
                <X size={18} weight="bold" aria-hidden="true" />
              </button>
            </div>

            <nav className="ws-mobile-drawer-nav" aria-label="Danh mục di động">
              {SIDEBAR_NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const isActive = item.id === activeNav;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`ws-mobile-link ${isActive ? "is-active" : ""}`}
                    onClick={() => handleModuleSelect(item.id, item.label)}
                  >
                    <Icon
                      size={18}
                      weight={isActive ? "fill" : "regular"}
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>

            <div className="ws-mobile-drawer-foot">
              <button
                type="button"
                className="ws-mobile-link"
                onClick={() => {
                  setMobileNavOpen(false);
                  onNavigate("/");
                }}
              >
                <House size={18} weight="regular" aria-hidden="true" />
                <span>Trang chủ</span>
              </button>

              {session ? (
                <button
                  type="button"
                  className="ws-mobile-link"
                  onClick={() => {
                    setMobileNavOpen(false);
                    onLogout();
                  }}
                >
                  <SignOut size={18} weight="regular" aria-hidden="true" />
                  <span>Đăng xuất ({session.account.Name})</span>
                </button>
              ) : (
                <button
                  type="button"
                  className="ws-mobile-link"
                  onClick={() => {
                    setMobileNavOpen(false);
                    onOpenAuth("login");
                  }}
                >
                  <SignIn size={18} weight="regular" aria-hidden="true" />
                  <span>Đăng nhập</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Global Command Palette (Cmd+K / Ctrl+K) */}
      {commandOpen && (
        <div
          className="ws-overlay"
          role="dialog"
          aria-modal="true"
          aria-label="Bảng lệnh nhanh"
        >
          <div
            className="ws-overlay-backdrop"
            onClick={() => setCommandOpen(false)}
          />
          <div className="ws-palette">
            <div className="ws-palette-input-wrap">
              <MagnifyingGlass size={18} weight="bold" aria-hidden="true" />
              <label htmlFor="ws-command-search" className="ws-sr-only">
                Tìm kiếm tác vụ hoặc điều hướng
              </label>
              <input
                ref={commandInputRef}
                id="ws-command-search"
                type="text"
                value={commandQuery}
                onChange={(e) => setCommandQuery(e.target.value)}
                placeholder="Tìm tác vụ: hợp đồng, bất động sản, dòng tiền..."
                className="ws-palette-input"
              />
              <button
                type="button"
                className="ws-icon-close"
                aria-label="Đóng bảng lệnh"
                onClick={() => setCommandOpen(false)}
              >
                <X size={16} weight="bold" aria-hidden="true" />
              </button>
            </div>

            <div className="ws-palette-list">
              {filteredCommands.length === 0 ? (
                <p className="ws-palette-empty">
                  Không tìm thấy lệnh phù hợp với "{commandQuery}".
                </p>
              ) : (
                filteredCommands.map((cmd) => {
                  const Icon = cmd.icon;
                  return (
                    <button
                      key={cmd.id}
                      type="button"
                      className="ws-palette-item"
                      onClick={cmd.onSelect}
                    >
                      <span className="ws-palette-icon" aria-hidden="true">
                        <Icon size={18} weight="duotone" />
                      </span>
                      <span className="ws-palette-copy">
                        <strong>{cmd.label}</strong>
                        <span>{cmd.hint}</span>
                      </span>
                      <span className="ws-palette-group">{cmd.group}</span>
                    </button>
                  );
                })
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

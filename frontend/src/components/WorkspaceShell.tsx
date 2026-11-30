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
  ChatCircleDots,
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
import mascotLogo from "../assets/mascot.png";
import type { AuthMode } from "./AuthView";
import { getUserInitials } from "../utils/cashflow";
import { WorkspaceDialog } from "./workspace/WorkspaceDialog";
import { WorkspacePageHeader } from "./workspace/WorkspacePageHeader";
import "../styles/workspace-tokens.css";
import "../styles/workspace-shell.css";
import "../styles/workspace-components.css";
import "../styles/workspace-analysis.css";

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
  icon: typeof SquaresFour;
}

export interface CommandCaseItem {
  id: string;
  label: string;
  hint: string;
  onSelect: () => void;
}

interface CommandEntry {
  id: string;
  label: string;
  hint: string;
  group: "Điều hướng" | "Hồ sơ gần đây" | "Tài khoản";
  icon: typeof SquaresFour;
  onSelect: () => void;
}

export const SIDEBAR_NAV_ITEMS: SidebarNavItem[] = [
  { id: "overview", label: "Tổng quan", icon: SquaresFour },
  { id: "ai-chat", label: "Trò chuyện AI", icon: ChatCircleDots },
  { id: "contracts", label: "Kiểm tra hợp đồng", icon: FileMagnifyingGlass },
  { id: "real-estate", label: "Thẩm định BĐS", icon: Buildings },
  { id: "venture", label: "Tư vấn khởi nghiệp", icon: Lightbulb },
  { id: "advisor", label: "Dòng tiền", icon: Wallet },
  { id: "stocks", label: "Phân tích cổ phiếu", icon: ChartLineUp },
  { id: "gold", label: "Thị trường vàng", icon: Coins },
];

const AREA_LABELS: Record<WorkspaceNavId, string> = {
  overview: "Tổng quan",
  contracts: "Kiểm tra hợp đồng",
  "real-estate": "Thẩm định BĐS",
  venture: "Tư vấn khởi nghiệp",
  advisor: "Dòng tiền",
  stocks: "Cổ phiếu",
  gold: "Vàng",
  "ai-chat": "Trò chuyện AI",
};

interface WorkspaceShellProps {
  activeNav: WorkspaceNavId;
  title?: string;
  subtitle?: string;
  breadcrumbCaseTitle?: string | null;
  hidePageHeader?: boolean;
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
  topbarActions?: ReactNode;
  loadedCasesForSearch?: CommandCaseItem[];
  externalNotice?: string | null;
  onClearExternalNotice?: () => void;
  children: ReactNode;
}

export function WorkspaceShell({
  activeNav,
  title,
  subtitle,
  breadcrumbCaseTitle,
  hidePageHeader = false,
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
  topbarActions,
  loadedCasesForSearch = [],
  externalNotice,
  onClearExternalNotice,
  children,
}: WorkspaceShellProps) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [commandOpen, setCommandOpen] = useState(false);
  const [commandQuery, setCommandQuery] = useState("");
  const commandInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setMobileNavOpen(false);
        setCommandOpen((prev) => !prev);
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
    }, 20);
    return () => window.clearTimeout(timer);
  }, [commandOpen]);

  const handleModuleSelect = useCallback(
    (id: SidebarNavItem["id"]) => {
      setMobileNavOpen(false);
      setCommandOpen(false);
      onClearExternalNotice?.();

      if (id === "overview") {
        onNavigate("/dashboard");
      } else if (id === "ai-chat") {
        onNavigate("/chatbot");
      } else if (id === "contracts") {
        onNavigate("/fraud-detection");
      } else if (id === "real-estate") {
        onNavigate("/real-estate");
      } else if (id === "venture") {
        onNavigate("/venture-advisor");
      } else if (id === "advisor") {
        onOpenCashflow();
      } else if (id === "stocks" || id === "gold") {
        onNavigate(id === "stocks" ? "/stock" : "/gold");
      }
    },
    [onClearExternalNotice, onNavigate, onOpenCashflow]
  );

  const commandItems = useMemo<CommandEntry[]>(() => {
    const items: CommandEntry[] = [
      {
        id: "cmd-overview",
        label: "Tổng quan hồ sơ",
        hint: "Danh sách hồ sơ gần đây và dòng tiền cá nhân",
        group: "Điều hướng",
        icon: SquaresFour,
        onSelect: () => handleModuleSelect("overview"),
      },
      {
        id: "cmd-ai-chat",
        label: "Trò chuyện AI",
        hint: "Gợi ý đúng phân hệ kiểm tra hoặc hỏi đáp chi tiết về báo cáo",
        group: "Điều hướng",
        icon: ChatCircleDots,
        onSelect: () => handleModuleSelect("ai-chat"),
      },
      {
        id: "cmd-contracts",
        label: "Kiểm tra hợp đồng",
        hint: "Rà soát hợp đồng đầu tư, lao động, thuê nhà",
        group: "Điều hướng",
        icon: FileMagnifyingGlass,
        onSelect: () => handleModuleSelect("contracts"),
      },
      {
        id: "cmd-real-estate",
        label: "Thẩm định BĐS",
        hint: "Đọc hồ sơ đất đai, 5 nhóm pháp lý và nguồn quy hoạch",
        group: "Điều hướng",
        icon: Buildings,
        onSelect: () => handleModuleSelect("real-estate"),
      },
      {
        id: "cmd-venture",
        label: "Tư vấn khởi nghiệp",
        hint: "Kiểm tra giả định vốn, thời gian và kế hoạch kiểm chứng",
        group: "Điều hướng",
        icon: Lightbulb,
        onSelect: () => handleModuleSelect("venture"),
      },
      {
        id: "cmd-stocks",
        label: "Phân tích cổ phiếu",
        hint: "Danh sách 50 mã, biểu đồ giá và bản tin doanh nghiệp",
        group: "Điều hướng",
        icon: ChartLineUp,
        onSelect: () => handleModuleSelect("stocks"),
      },
      {
        id: "cmd-gold",
        label: "Thị trường vàng",
        hint: "Giá mua, bán và xu hướng theo tháng hoặc năm",
        group: "Điều hướng",
        icon: Coins,
        onSelect: () => handleModuleSelect("gold"),
      },
      {
        id: "cmd-advisor",
        label: "Hồ sơ dòng tiền",
        hint: "Cập nhật 6 chỉ số dòng tiền và quỹ dự phòng 6 tháng",
        group: "Điều hướng",
        icon: Wallet,
        onSelect: () => handleModuleSelect("advisor"),
      },
    ];

    for (const item of loadedCasesForSearch) {
      items.push({
        id: `cmd-case-${item.id}`,
        label: item.label,
        hint: item.hint,
        group: "Hồ sơ gần đây",
        icon: FileMagnifyingGlass,
        onSelect: () => {
          setCommandOpen(false);
          item.onSelect();
        },
      });
    }

    items.push({
      id: "cmd-home",
      label: "Về trang giới thiệu ScamShield",
      hint: "Quay lại trang chủ sản phẩm",
      group: "Tài khoản",
      icon: House,
      onSelect: () => {
        setCommandOpen(false);
        onNavigate("/");
      },
    });

    if (session) {
      items.push({
        id: "cmd-logout",
        label: "Đăng xuất",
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
        hint: "Lưu và mở lại hồ sơ đã phân tích",
        group: "Tài khoản",
        icon: SignIn,
        onSelect: () => {
          setCommandOpen(false);
          onOpenAuth("login");
        },
      });
    }

    return items;
  }, [
    handleModuleSelect,
    loadedCasesForSearch,
    onLogout,
    onNavigate,
    onOpenAuth,
    session,
  ]);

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
  const areaLabel = AREA_LABELS[activeNav] ?? "Tổng quan";

  return (
    <div className="ws-app">
      {/* Desktop Pure-White Sidebar (220px) & Laptop Icon Rail (64px) */}
      <aside className="ws-sidebar" aria-label="Điều hướng workspace">
        <div className="ws-sidebar-top">
          <div className="ws-sidebar-brand">
            <button
              type="button"
              className="ws-brand-btn"
              onClick={() => onNavigate("/dashboard")}
              aria-label="ScamShield — Tổng quan"
              title="ScamShield — Tổng quan"
            >
              <img
                src={mascotLogo}
                alt=""
                aria-hidden="true"
                className="ws-brand-logo"
              />
              <span className="ws-brand-wordmark">
                Scam<span>Shield</span>
              </span>
            </button>
          </div>

          <nav className="ws-sidebar-nav" aria-label="Phân hệ làm việc">
            {SIDEBAR_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = item.id === activeNav;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`ws-nav-item ${isActive ? "is-active" : ""}`}
                  aria-current={isActive ? "page" : undefined}
                  aria-label={item.label}
                  title={item.label}
                  onClick={() => handleModuleSelect(item.id)}
                >
                  <Icon size={19} weight="regular" aria-hidden="true" />
                  <span className="ws-nav-label">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Single Desktop Account Entry Point */}
        <div className="ws-sidebar-foot">
          {session ? (
            <>
              <button
                type="button"
                className="ws-sidebar-account"
                onClick={onOpenCashflow}
                title={`${session.account.Name} — Mở hồ sơ dòng tiền`}
              >
                <span className="ws-avatar" aria-hidden="true">
                  {userInitials}
                </span>
                <span className="ws-account-meta">
                  <span className="ws-account-name">{session.account.Name}</span>
                  <span className="ws-account-email">
                    {session.account.Email}
                  </span>
                </span>
              </button>

              <button
                type="button"
                className="ws-foot-link"
                onClick={onLogout}
                aria-label="Đăng xuất"
                title="Đăng xuất"
              >
                <SignOut size={18} weight="regular" aria-hidden="true" />
                <span>Đăng xuất</span>
              </button>
            </>
          ) : (
            <button
              type="button"
              className="ws-foot-link is-primary-foot"
              onClick={() => onOpenAuth("login")}
              aria-label="Đăng nhập"
              title="Đăng nhập để lưu hồ sơ và dòng tiền"
            >
              <SignIn size={18} weight="regular" aria-hidden="true" />
              <span>Đăng nhập</span>
            </button>
          )}

          <button
            type="button"
            className="ws-foot-link"
            onClick={() => onNavigate("/")}
            aria-label="Về trang giới thiệu"
            title="Về trang giới thiệu"
          >
            <House size={18} weight="regular" aria-hidden="true" />
            <span>Trang giới thiệu</span>
          </button>
        </div>
      </aside>

      {/* Main Content Column */}
      <div className="ws-body-col">
        <header className="ws-topbar">
          <div className="ws-topbar-inner">
            <div className="ws-topbar-left">
              <div className="ws-topbar-mobile-brand">
                <button
                  type="button"
                  className="ws-brand-btn"
                  onClick={() => onNavigate("/dashboard")}
                  aria-label="ScamShield — Tổng quan"
                >
                  <img
                    src={mascotLogo}
                    alt=""
                    aria-hidden="true"
                    className="ws-brand-logo"
                  />
                  <span className="ws-brand-wordmark">
                    Scam<span>Shield</span>
                  </span>
                </button>
              </div>

              {/* Show topbar breadcrumb ONLY when a specific case is open (avoid duplicating H1) */}
              {breadcrumbCaseTitle && (
                <div className="ws-breadcrumb" aria-label="Hồ sơ đang mở">
                  <span className="ws-breadcrumb-area">{areaLabel}</span>
                  <span className="ws-breadcrumb-sep" aria-hidden="true">
                    /
                  </span>
                  <span
                    className="ws-breadcrumb-case"
                    title={breadcrumbCaseTitle}
                  >
                    {breadcrumbCaseTitle}
                  </span>
                </div>
              )}
            </div>

            <div className="ws-topbar-right">
              <button
                type="button"
                className="ws-cmd-trigger"
                onClick={() => {
                  setMobileNavOpen(false);
                  setCommandOpen(true);
                }}
                aria-label="Mở tìm nhanh"
              >
                <MagnifyingGlass size={16} weight="regular" aria-hidden="true" />
                <span>Tìm nhanh</span>
                <kbd className="ws-cmd-kbd">
                  <Command size={11} weight="regular" aria-hidden="true" />K
                </kbd>
              </button>

              <button
                type="button"
                className="ws-mobile-menu-btn"
                aria-label="Mở menu điều hướng"
                aria-expanded={mobileNavOpen}
                onClick={() => {
                  setCommandOpen(false);
                  setMobileNavOpen(true);
                }}
              >
                <List size={21} weight="regular" aria-hidden="true" />
              </button>
            </div>
          </div>
        </header>

        <main id="main-content" className="ws-main">
          {!hidePageHeader && title && (
            <WorkspacePageHeader
              title={title}
              subtitle={subtitle}
              actions={topbarActions}
            />
          )}

          {externalNotice && (
            <div className="ws-notice" role="status">
              <div className="ws-notice-copy">
                <Info size={18} weight="fill" aria-hidden="true" />
                <span>{externalNotice}</span>
              </div>
              <button
                type="button"
                className="ws-btn-icon"
                aria-label="Đóng thông báo"
                onClick={() => onClearExternalNotice?.()}
              >
                <X size={16} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}

          {children}
        </main>
      </div>

      {/* Mobile & Tablet Navigation Sheet */}
      <WorkspaceDialog
        open={mobileNavOpen}
        onClose={() => setMobileNavOpen(false)}
        ariaLabel="Menu điều hướng"
        placement="drawer-left"
        panelClassName="ws-nav-sheet"
      >
        <div className="ws-nav-sheet-head">
          <span className="ws-brand-inline">
            <img
              src={mascotLogo}
              alt=""
              aria-hidden="true"
              className="ws-brand-logo"
            />
            <span className="ws-brand-wordmark">
              Scam<span>Shield</span>
            </span>
          </span>
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng menu"
            onClick={() => setMobileNavOpen(false)}
          >
            <X size={18} weight="regular" aria-hidden="true" />
          </button>
        </div>

        <div className="ws-nav-sheet-body">
          <button
            type="button"
            className="ws-foot-link"
            style={{
              backgroundColor: "var(--ws-surface-muted)",
              color: "var(--ws-ink-secondary)",
              marginBottom: "8px",
            }}
            onClick={() => {
              setMobileNavOpen(false);
              setCommandOpen(true);
            }}
          >
            <MagnifyingGlass size={16} weight="regular" aria-hidden="true" />
            <span>Tìm nhanh...</span>
          </button>

          <nav aria-label="Danh mục di động">
            {SIDEBAR_NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = item.id === activeNav;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`ws-nav-item ${isActive ? "is-active" : ""}`}
                  aria-current={isActive ? "page" : undefined}
                  onClick={() => handleModuleSelect(item.id)}
                >
                  <Icon size={19} weight="regular" aria-hidden="true" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div className="ws-nav-sheet-foot">
          {session ? (
            <>
              <button
                type="button"
                className="ws-sidebar-account"
                onClick={() => {
                  setMobileNavOpen(false);
                  onOpenCashflow();
                }}
              >
                <span className="ws-avatar" aria-hidden="true">
                  {userInitials}
                </span>
                <span className="ws-account-meta">
                  <span className="ws-account-name">{session.account.Name}</span>
                  <span className="ws-account-email">
                    {session.account.Email}
                  </span>
                </span>
              </button>

              <button
                type="button"
                className="ws-foot-link"
                onClick={() => {
                  setMobileNavOpen(false);
                  onLogout();
                }}
              >
                <SignOut size={18} weight="regular" aria-hidden="true" />
                <span>Đăng xuất</span>
              </button>
            </>
          ) : (
            <button
              type="button"
              className="ws-foot-link is-primary-foot"
              onClick={() => {
                setMobileNavOpen(false);
                onOpenAuth("login");
              }}
            >
              <SignIn size={18} weight="regular" aria-hidden="true" />
              <span>Đăng nhập</span>
            </button>
          )}

          <button
            type="button"
            className="ws-foot-link"
            onClick={() => {
              setMobileNavOpen(false);
              onNavigate("/");
            }}
          >
            <House size={18} weight="regular" aria-hidden="true" />
            <span>Trang giới thiệu</span>
          </button>
        </div>
      </WorkspaceDialog>

      {/* Quick Command Dialog (Ctrl/Cmd+K) */}
      <WorkspaceDialog
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
        ariaLabel="Tìm nhanh lệnh và hồ sơ gần đây"
        placement="top"
        panelClassName="ws-cmd-dialog"
      >
        <div className="ws-cmd-input-row">
          <MagnifyingGlass size={18} weight="regular" aria-hidden="true" />
          <label htmlFor="ws-command-search" className="ws-sr-only">
            Tìm phân hệ hoặc hồ sơ gần đây
          </label>
          <input
            ref={commandInputRef}
            id="ws-command-search"
            type="text"
            value={commandQuery}
            onChange={(e) => setCommandQuery(e.target.value)}
            placeholder={
              loadedCasesForSearch.length > 0
                ? "Tìm phân hệ hoặc hồ sơ gần đây..."
                : "Tìm phân hệ: hợp đồng, BĐS, khởi nghiệp, dòng tiền..."
            }
            className="ws-cmd-input"
          />
          <button
            type="button"
            className="ws-btn-icon"
            aria-label="Đóng bảng tìm nhanh"
            onClick={() => setCommandOpen(false)}
          >
            <X size={16} weight="regular" aria-hidden="true" />
          </button>
        </div>

        <div className="ws-cmd-scope-note">
          {loadedCasesForSearch.length > 0
            ? `Tìm trong các phân hệ và ${loadedCasesForSearch.length} hồ sơ gần đây.`
            : "Tìm nhanh các phân hệ và mục tài khoản."}
        </div>

        <div className="ws-cmd-list">
          {filteredCommands.length === 0 ? (
            <p className="ws-cmd-empty">
              Không có mục phù hợp với “{commandQuery}”.
            </p>
          ) : (
            filteredCommands.map((cmd) => {
              const Icon = cmd.icon;
              return (
                <button
                  key={cmd.id}
                  type="button"
                  className="ws-cmd-item"
                  onClick={cmd.onSelect}
                >
                  <span className="ws-cmd-item-icon" aria-hidden="true">
                    <Icon size={18} weight="regular" />
                  </span>
                  <span className="ws-cmd-item-copy">
                    <strong>{cmd.label}</strong>
                    <span>{cmd.hint}</span>
                  </span>
                  <span className="ws-cmd-group">{cmd.group}</span>
                </button>
              );
            })
          )}
        </div>
      </WorkspaceDialog>
    </div>
  );
}

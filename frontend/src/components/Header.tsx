import { useEffect, useRef, useState, type MouseEvent } from "react";
import {
  ArrowRight,
  Buildings,
  CaretDown,
  ChartLineUp,
  ChatCircleDots,
  Coins,
  GraduationCap,
  List,
  ShieldWarning,
  SignOut,
  SquaresFour,
  Wallet,
  X,
} from "@phosphor-icons/react";
import { NAV_LINKS } from "../data/content";
import mascotLogo from "../assets/mascot.png";
import type { AuthSession } from "../api/auth";
import { getUserInitials } from "../utils/cashflow";

interface HeaderProps {
  currentPath: string;
  session: AuthSession | null;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: "login" | "register") => void;
  onOpenCashflow: () => void;
  onLogout: () => void;
}

const PRODUCT_MENU_ITEMS = [
  {
    href: "/fraud-detection",
    label: "Kiểm tra hợp đồng",
    desc: "Phát hiện điều khoản rủi ro & dấu hiệu lừa đảo",
    icon: ShieldWarning,
  },
  {
    href: "/real-estate",
    label: "Thẩm định BĐS",
    desc: "OCR hồ sơ sổ đỏ, đặt cọc và đối chiếu quy hoạch",
    icon: Buildings,
  },
  {
    href: "/stock",
    label: "Phân tích cổ phiếu",
    desc: "Định lượng VN50, scorecard và đối chiếu dòng tiền",
    icon: ChartLineUp,
  },
  {
    href: "/gold",
    label: "Thị trường vàng",
    desc: "Đo rủi ro sau spread mua–bán, GARCH & stress test",
    icon: Coins,
  },
  {
    href: "/venture-advisor",
    label: "Tư vấn khởi nghiệp",
    desc: "Mô phỏng vốn nhỏ, điểm hòa vốn & cảnh báo lừa đảo",
    icon: GraduationCap,
  },
  {
    href: "/chatbot",
    label: "Trợ lý AI",
    desc: "Hỏi đáp tài chính theo ngữ cảnh báo cáo phân tích",
    icon: ChatCircleDots,
  },
] as const;

export function Header({
  currentPath,
  session,
  onNavigate,
  onOpenAuth,
  onOpenCashflow,
  onLogout,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [productsOpen, setProductsOpen] = useState(false);
  const [mobileProductsOpen, setMobileProductsOpen] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const productsRef = useRef<HTMLLIElement | null>(null);
  const closeTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const updateScroll = () => {
      setIsScrolled(window.scrollY > 24);
    };
    updateScroll();
    window.addEventListener("scroll", updateScroll, { passive: true });
    return () => window.removeEventListener("scroll", updateScroll);
  }, []);

  useEffect(() => {
    if (!productsOpen) return;

    const handlePointerDown = (event: globalThis.MouseEvent) => {
      if (
        productsRef.current &&
        !productsRef.current.contains(event.target as Node)
      ) {
        setProductsOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setProductsOpen(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [productsOpen]);

  useEffect(() => {
    return () => {
      if (closeTimerRef.current !== null) {
        window.clearTimeout(closeTimerRef.current);
      }
    };
  }, []);

  const openProductsDropdown = () => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    setProductsOpen(true);
  };

  const scheduleCloseProductsDropdown = () => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current);
    }
    closeTimerRef.current = window.setTimeout(() => {
      setProductsOpen(false);
      closeTimerRef.current = null;
    }, 140);
  };

  useEffect(() => {
    if (!menuOpen) return;

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMenuOpen(false);
        return;
      }

      if (event.key === "Tab" && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];

        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", handleKeyDown);
      triggerRef.current?.focus();
    };
  }, [menuOpen]);

  const handleMobileAuthClick = () => {
    setMenuOpen(false);
    requestAnimationFrame(() => {
      onOpenAuth("login");
    });
  };

  const handleMobileCashflowClick = () => {
    setMenuOpen(false);
    requestAnimationFrame(() => {
      onOpenCashflow();
    });
  };

  const handleMobileLogoutClick = () => {
    setMenuOpen(false);
    onLogout();
  };

  const handleMobileNavigate = (path: string) => {
    setMenuOpen(false);
    onNavigate(path);
  };

  const handleLinkClick = (
    event: MouseEvent<HTMLAnchorElement>,
    targetPath: string
  ) => {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    setProductsOpen(false);
    if (targetPath === "/" && currentPath === "/") {
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    onNavigate(targetPath);
  };

  const initials = session ? getUserInitials(session.account.Name) : "";
  const hasCashflow = Boolean(session?.account.PersonalCashflow);
  const isProductActive = PRODUCT_MENU_ITEMS.some(
    (item) => item.href === currentPath
  );

  return (
    <header
      className={`site-header ${isScrolled ? "is-scrolled" : ""} ${
        menuOpen ? "is-menu-open" : ""
      }`}
    >
      <div className="container header-inner">
        <a
          href="/"
          className="wordmark"
          aria-label="ScamShield trang chủ"
          onClick={(e) => handleLinkClick(e, "/")}
        >
          <img
            src={mascotLogo}
            alt=""
            aria-hidden="true"
            className="wordmark-logo"
          />
          <span className="wordmark-text">
            Scam<span className="wordmark-accent">Shield</span>
          </span>
        </a>

        <nav className="desktop-nav" aria-label="Điều hướng chính">
          <ul className="nav-list">
            <li>
              <a
                href="/"
                className={`nav-link ${currentPath === "/" ? "is-active" : ""}`}
                aria-current={currentPath === "/" ? "page" : undefined}
                onClick={(e) => handleLinkClick(e, "/")}
              >
                Trang chủ
              </a>
            </li>

            <li
              ref={productsRef}
              className={`nav-dropdown ${productsOpen ? "is-open" : ""}`}
              onMouseEnter={openProductsDropdown}
              onMouseLeave={scheduleCloseProductsDropdown}
            >
              <button
                type="button"
                className={`nav-link nav-dropdown-trigger ${
                  isProductActive || productsOpen ? "is-active" : ""
                }`}
                aria-expanded={productsOpen}
                aria-haspopup="true"
                aria-controls="header-products-menu"
                onClick={() => setProductsOpen((prev) => !prev)}
              >
                <span>Sản phẩm</span>
                <CaretDown
                  size={14}
                  weight="bold"
                  className="nav-dropdown-caret"
                  aria-hidden="true"
                />
              </button>

              {productsOpen && (
                <div
                  id="header-products-menu"
                  className="nav-dropdown-panel"
                  role="region"
                  aria-label="Danh sách phân hệ ScamShield"
                >
                  <div className="nav-dropdown-grid">
                    {PRODUCT_MENU_ITEMS.map((item) => {
                      const Icon = item.icon;
                      return (
                        <a
                          key={item.href}
                          href={item.href}
                          className="nav-dropdown-item"
                          onClick={(e) => handleLinkClick(e, item.href)}
                        >
                          <span className="nav-dropdown-icon" aria-hidden="true">
                            <Icon size={19} weight="duotone" />
                          </span>
                          <span className="nav-dropdown-copy">
                            <strong>{item.label}</strong>
                            <span>{item.desc}</span>
                          </span>
                        </a>
                      );
                    })}
                  </div>
                </div>
              )}
            </li>

            {NAV_LINKS.map((item) => {
              const isActive = currentPath === item.href;
              return (
                <li key={item.href}>
                  <a
                    href={item.href}
                    className={`nav-link ${isActive ? "is-active" : ""}`}
                    aria-current={isActive ? "page" : undefined}
                    onClick={(e) => handleLinkClick(e, item.href)}
                  >
                    {item.label}
                  </a>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="header-actions">
          {session ? (
            <>
              <a
                href="/dashboard"
                className="btn btn-primary btn-sm header-dashboard-btn"
                onClick={(e) => handleLinkClick(e, "/dashboard")}
              >
                <span>Dashboard</span>
                <ArrowRight
                  size={15}
                  weight="bold"
                  className="btn-icon-shift"
                  aria-hidden="true"
                />
              </a>
              <button
                type="button"
                className="header-avatar-btn"
                onClick={onOpenCashflow}
                aria-label={`Ảnh đại diện ${session.account.Name} — Mở hồ sơ của tôi`}
                title="Mở hồ sơ của tôi"
              >
                <span className="user-avatar" aria-hidden="true">
                  {initials}
                  <span
                    className={`user-avatar-dot ${
                      hasCashflow ? "is-saved" : "is-pending"
                    }`}
                  />
                </span>
                <span className="header-avatar-text">
                  <span className="header-user-name">{session.account.Name}</span>
                  <span className="header-user-sub">
                    Hồ sơ của tôi
                  </span>
                </span>
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-primary btn-sm header-cta"
              onClick={() => onOpenAuth("login")}
            >
              Đăng nhập
            </button>
          )}

          <button
            ref={triggerRef}
            type="button"
            className="mobile-menu-btn"
            aria-label="Mở menu điều hướng"
            aria-expanded={menuOpen}
            aria-controls="mobile-nav-drawer"
            onClick={() => setMenuOpen(true)}
          >
            <List size={22} weight="regular" aria-hidden="true" />
          </button>
        </div>
      </div>

      {menuOpen && (
        <div
          className="mobile-backdrop"
          role="presentation"
          onClick={(e) => {
            if (e.target === e.currentTarget) setMenuOpen(false);
          }}
        >
          <div
            id="mobile-nav-drawer"
            ref={drawerRef}
            className="mobile-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Menu điều hướng"
          >
            <div className="mobile-drawer-top">
              <span className="wordmark-inline">
                <img
                  src={mascotLogo}
                  alt=""
                  aria-hidden="true"
                  className="wordmark-logo"
                />
                <span className="wordmark-text">
                  Scam<span className="wordmark-accent">Shield</span>
                </span>
              </span>
              <button
                ref={closeRef}
                type="button"
                className="mobile-close-btn"
                aria-label="Đóng menu"
                onClick={() => setMenuOpen(false)}
              >
                <X size={22} weight="regular" aria-hidden="true" />
              </button>
            </div>

            <nav aria-label="Điều hướng di động" className="mobile-drawer-nav">
              <ul className="mobile-nav-list">
                <li>
                  <a
                    href="/"
                    className={`mobile-nav-link ${currentPath === "/" ? "is-active" : ""}`}
                    aria-current={currentPath === "/" ? "page" : undefined}
                    onClick={(e) => {
                      handleLinkClick(e, "/");
                      setMenuOpen(false);
                    }}
                  >
                    Trang chủ
                  </a>
                </li>
                <li>
                  <button
                    type="button"
                    className={`mobile-nav-link mobile-nav-accordion ${
                      mobileProductsOpen ? "is-open" : ""
                    }`}
                    aria-expanded={mobileProductsOpen}
                    onClick={() => setMobileProductsOpen((prev) => !prev)}
                  >
                    <span>Sản phẩm</span>
                    <CaretDown
                      size={16}
                      weight="bold"
                      className="nav-dropdown-caret"
                      aria-hidden="true"
                    />
                  </button>
                  {mobileProductsOpen && (
                    <ul className="mobile-subnav-list">
                      {PRODUCT_MENU_ITEMS.map((item) => {
                        const Icon = item.icon;
                        return (
                          <li key={item.href}>
                            <a
                              href={item.href}
                              className="mobile-subnav-link"
                              onClick={(e) => {
                                handleLinkClick(e, item.href);
                                setMenuOpen(false);
                              }}
                            >
                              <Icon size={17} weight="duotone" aria-hidden="true" />
                              <span>{item.label}</span>
                            </a>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </li>
                {NAV_LINKS.map((item) => {
                  const isActive = currentPath === item.href;
                  return (
                    <li key={item.href}>
                      <a
                        href={item.href}
                        className={`mobile-nav-link ${isActive ? "is-active" : ""}`}
                        aria-current={isActive ? "page" : undefined}
                        onClick={(e) => {
                          handleLinkClick(e, item.href);
                          setMenuOpen(false);
                        }}
                      >
                        {item.label}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </nav>

            <div className="mobile-drawer-footer">
              {session ? (
                <div className="mobile-account-box">
                  <div className="mobile-account-row">
                    <span className="user-avatar" aria-hidden="true">
                      {initials}
                    </span>
                    <div className="mobile-account-info">
                      <strong>{session.account.Name}</strong>
                      <span>{session.account.Email}</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-primary btn-full"
                    onClick={() => handleMobileNavigate("/dashboard")}
                  >
                    <SquaresFour size={17} weight="fill" aria-hidden="true" />
                    <span>Vào Dashboard</span>
                    <ArrowRight size={15} weight="bold" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-full"
                    onClick={handleMobileCashflowClick}
                  >
                    <Wallet size={17} weight="fill" aria-hidden="true" />
                    <span>Hồ sơ của tôi</span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-full"
                    onClick={handleMobileLogoutClick}
                  >
                    <SignOut size={17} weight="bold" aria-hidden="true" />
                    <span>Đăng xuất</span>
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary btn-full"
                  onClick={handleMobileAuthClick}
                >
                  Đăng nhập
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}

import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  List,
  SignOut,
  SlidersHorizontal,
  UserCircle,
  X,
} from "@phosphor-icons/react";
import { NAV_LINKS } from "../data/content";
import type { AuthSession } from "../api/auth";

interface HeaderProps {
  session: AuthSession | null;
  onOpenAuth: (mode?: "login" | "register") => void;
  onOpenWorkspace: () => void;
  onOpenCashflowModal: () => void;
  onLogout: () => void;
}

export function Header({
  session,
  onOpenAuth,
  onOpenWorkspace,
  onOpenCashflowModal,
  onLogout,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const accountMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const updateScroll = () => {
      setIsScrolled(window.scrollY > 24);
    };
    updateScroll();
    window.addEventListener("scroll", updateScroll, { passive: true });
    return () => window.removeEventListener("scroll", updateScroll);
  }, []);

  useEffect(() => {
    if (!accountMenuOpen) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (
        accountMenuRef.current &&
        !accountMenuRef.current.contains(event.target as Node)
      ) {
        setAccountMenuOpen(false);
      }
    };

    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setAccountMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [accountMenuOpen]);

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

  const handleMobileWorkspaceClick = () => {
    setMenuOpen(false);
    requestAnimationFrame(() => {
      onOpenWorkspace();
    });
  };

  const handleMobileAuthClick = () => {
    setMenuOpen(false);
    requestAnimationFrame(() => {
      onOpenAuth("login");
    });
  };

  const handleMobileCashflowClick = () => {
    setMenuOpen(false);
    requestAnimationFrame(() => {
      onOpenCashflowModal();
    });
  };

  const handleMobileLogoutClick = () => {
    setMenuOpen(false);
    onLogout();
  };

  return (
    <header
      className={`site-header ${isScrolled ? "is-scrolled" : ""} ${
        menuOpen ? "is-menu-open" : ""
      }`}
    >
      <div className="container header-inner">
        <a href="#top" className="wordmark" aria-label="ScamSheild trang chủ">
          <span className="wordmark-text">
            Scam<span className="wordmark-accent">Sheild</span>
          </span>
        </a>

        <nav className="desktop-nav" aria-label="Điều hướng chính">
          <ul className="nav-list">
            {NAV_LINKS.map((item) => (
              <li key={item.href}>
                <a href={item.href} className="nav-link">
                  {item.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="header-actions">
          <button
            type="button"
            className="btn btn-primary btn-sm header-cta"
            onClick={onOpenWorkspace}
          >
            <span>Sử dụng ngay</span>
            <ArrowRight
              size={15}
              weight="bold"
              className="btn-icon-shift"
              aria-hidden="true"
            />
          </button>

          {session ? (
            <div ref={accountMenuRef} className="header-account-wrap">
              <button
                type="button"
                className="header-account-btn is-authenticated"
                aria-label={`Tài khoản ${session.account.Name}`}
                title={`${session.account.Name} (${session.account.Email})`}
                aria-expanded={accountMenuOpen}
                aria-haspopup="menu"
                onClick={() => setAccountMenuOpen((prev) => !prev)}
              >
                <UserCircle size={20} weight="fill" aria-hidden="true" />
                <span
                  className={`header-account-dot ${
                    session.account.PersonalCashflow ? "is-saved" : "is-pending"
                  }`}
                  aria-hidden="true"
                />
              </button>

              {accountMenuOpen && (
                <div
                  className="header-account-popover"
                  role="menu"
                  aria-label="Thông tin tài khoản"
                >
                  <div className="account-popover-meta">
                    <strong className="account-popover-name">
                      {session.account.Name}
                    </strong>
                    <span className="account-popover-email">
                      {session.account.Email}
                    </span>
                    <span className="account-popover-status">
                      {session.account.PersonalCashflow
                        ? "Đã lưu hồ sơ dòng tiền cá nhân"
                        : "Chưa thiết lập hồ sơ dòng tiền"}
                    </span>
                  </div>

                  <div className="account-popover-actions">
                    <button
                      type="button"
                      role="menuitem"
                      className="account-menu-item account-menu-item-primary"
                      onClick={() => {
                        setAccountMenuOpen(false);
                        onOpenCashflowModal();
                      }}
                    >
                      <SlidersHorizontal
                        size={17}
                        weight="bold"
                        aria-hidden="true"
                      />
                      <span>
                        {session.account.PersonalCashflow
                          ? "Thay đổi hồ sơ dòng tiền"
                          : "Thiết lập hồ sơ dòng tiền"}
                      </span>
                    </button>

                    <button
                      type="button"
                      role="menuitem"
                      className="account-logout-btn"
                      onClick={() => {
                        setAccountMenuOpen(false);
                        onLogout();
                      }}
                    >
                      <SignOut size={17} weight="bold" aria-hidden="true" />
                      <span>Đăng xuất</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <button
              type="button"
              className="header-account-btn"
              aria-label="Đăng nhập tài khoản"
              title="Tài khoản / Đăng nhập"
              onClick={() => onOpenAuth("login")}
            >
              <UserCircle size={20} weight="regular" aria-hidden="true" />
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
              <span className="wordmark-text">
                Scam<span className="wordmark-accent">Sheild</span>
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

            <nav aria-label="Điều hướng di động">
              <ul className="mobile-nav-list">
                {NAV_LINKS.map((item) => (
                  <li key={item.href}>
                    <a
                      href={item.href}
                      className="mobile-nav-link"
                      onClick={() => setMenuOpen(false)}
                    >
                      {item.label}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>

            <div className="mobile-drawer-footer">
              <button
                type="button"
                className="btn btn-primary btn-full"
                onClick={handleMobileWorkspaceClick}
              >
                <span>Sử dụng ngay</span>
                <ArrowRight size={17} weight="bold" aria-hidden="true" />
              </button>

              {session ? (
                <div className="mobile-account-box">
                  <div className="mobile-account-info">
                    <strong>{session.account.Name}</strong>
                    <span>{session.account.Email}</span>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-full"
                    onClick={handleMobileCashflowClick}
                  >
                    <SlidersHorizontal
                      size={17}
                      weight="bold"
                      aria-hidden="true"
                    />
                    <span>
                      {session.account.PersonalCashflow
                        ? "Thay đổi hồ sơ dòng tiền"
                        : "Thiết lập hồ sơ dòng tiền"}
                    </span>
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
                  className="btn btn-secondary btn-full"
                  onClick={handleMobileAuthClick}
                >
                  <UserCircle size={18} weight="regular" aria-hidden="true" />
                  <span>Đăng nhập</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}

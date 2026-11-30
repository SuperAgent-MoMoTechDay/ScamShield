import { useEffect, useRef, useState } from "react";
import { List, SignOut, Wallet, X } from "@phosphor-icons/react";
import { NAV_LINKS } from "../data/content";
import mascotLogo from "../assets/mascot.png";
import type { AuthSession } from "../api/auth";
import { getUserInitials } from "../utils/cashflow";

interface HeaderProps {
  session: AuthSession | null;
  onOpenAuth: (mode?: "login" | "register") => void;
  onOpenCashflow: () => void;
  onNavigateDashboard: () => void;
  onLogout: () => void;
}

export function Header({
  session,
  onOpenAuth,
  onOpenCashflow,
  onNavigateDashboard,
  onLogout,
}: HeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const updateScroll = () => {
      setIsScrolled(window.scrollY > 24);
    };
    updateScroll();
    window.addEventListener("scroll", updateScroll, { passive: true });
    return () => window.removeEventListener("scroll", updateScroll);
  }, []);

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

  const initials = session ? getUserInitials(session.account.Name) : "";
  const hasCashflow = Boolean(session?.account.PersonalCashflow);

  return (
    <header
      className={`site-header ${isScrolled ? "is-scrolled" : ""} ${
        menuOpen ? "is-menu-open" : ""
      }`}
    >
      <div className="container header-inner">
        <a href="#top" className="wordmark" aria-label="ScamShield trang chủ">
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
            {NAV_LINKS.map((item) => (
              <li key={item.href}>
                <a href={item.href} className="nav-link">
                  {item.label}
                </a>
              </li>
            ))}
            <li>
              <a
                href="/dashboard"
                className="nav-link"
                onClick={(event) => {
                  if (
                    event.metaKey ||
                    event.ctrlKey ||
                    event.shiftKey ||
                    event.altKey ||
                    event.button !== 0
                  ) {
                    return;
                  }
                  event.preventDefault();
                  onNavigateDashboard();
                }}
              >
                Dashboard
              </a>
            </li>
          </ul>
        </nav>

        <div className="header-actions">
          {session ? (
            <button
              type="button"
              className="header-avatar-btn"
              onClick={onOpenCashflow}
              aria-label={`Ảnh đại diện ${session.account.Name} — Nhập thông tin tài chính cá nhân`}
              title="Nhấn để nhập / cập nhật thông tin tài chính cá nhân"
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
                  {hasCashflow ? "Tài chính cá nhân" : "Nhập dòng tiền"}
                </span>
              </span>
            </button>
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
                <li>
                  <a
                    href="/dashboard"
                    className="mobile-nav-link"
                    onClick={(event) => {
                      if (
                        event.metaKey ||
                        event.ctrlKey ||
                        event.shiftKey ||
                        event.altKey ||
                        event.button !== 0
                      ) {
                        return;
                      }
                      event.preventDefault();
                      setMenuOpen(false);
                      onNavigateDashboard();
                    }}
                  >
                    Dashboard
                  </a>
                </li>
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
                    onClick={handleMobileCashflowClick}
                  >
                    <Wallet size={17} weight="fill" aria-hidden="true" />
                    <span>Thông tin tài chính cá nhân</span>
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

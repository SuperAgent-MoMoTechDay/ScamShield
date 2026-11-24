import { useEffect, useRef, useState } from "react";
import { List, X } from "@phosphor-icons/react";
import { NAV_LINKS } from "../data/content";

interface HeaderProps {
  onJumpToDemo: () => void;
}

export function Header({ onJumpToDemo }: HeaderProps) {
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

  const handleMobileDemoClick = () => {
    setMenuOpen(false);
    requestAnimationFrame(() => {
      onJumpToDemo();
    });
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
            onClick={onJumpToDemo}
          >
            Thử rà soát mẫu
          </button>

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
                onClick={handleMobileDemoClick}
              >
                Thử rà soát mẫu
              </button>
            </div>
          </div>
        </div>
      )}
    </header>
  );
}

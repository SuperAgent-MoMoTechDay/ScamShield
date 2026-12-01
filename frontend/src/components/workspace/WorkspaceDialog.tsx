import { useEffect, useRef, type ReactNode } from "react";

interface WorkspaceDialogProps {
  open: boolean;
  onClose: () => void;
  labelledBy?: string;
  ariaLabel?: string;
  placement?: "center" | "top" | "drawer-right" | "drawer-left";
  closeDisabled?: boolean;
  withThemeRoot?: boolean;
  panelClassName?: string;
  children: ReactNode;
}

let activeDialogLockCount = 0;
let savedBodyOverflow = "";
let savedRootOverflow = "";

const FOCUSABLE_SELECTOR = [
  'a[href]:not([tabindex="-1"])',
  'button:not([disabled]):not([tabindex="-1"])',
  'textarea:not([disabled]):not([tabindex="-1"])',
  'input:not([disabled]):not([type="hidden"]):not([tabindex="-1"])',
  'select:not([disabled]):not([tabindex="-1"])',
  '[tabindex]:not([tabindex="-1"])',
].join(",");

function getFocusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (el) => el.offsetParent !== null || el === document.activeElement
  );
}

export function WorkspaceDialog({
  open,
  onClose,
  labelledBy,
  ariaLabel,
  placement = "center",
  closeDisabled = false,
  withThemeRoot = false,
  panelClassName = "",
  children,
}: WorkspaceDialogProps) {
  const panelRef = useRef<HTMLDivElement | null>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const onCloseRef = useRef(onClose);
  const closeDisabledRef = useRef(closeDisabled);

  onCloseRef.current = onClose;
  closeDisabledRef.current = closeDisabled;

  useEffect(() => {
    if (!open) return;

    openerRef.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;

    if (activeDialogLockCount === 0) {
      savedBodyOverflow = document.body.style.overflow;
      savedRootOverflow = document.documentElement.style.overflow;
      document.documentElement.style.overflow = "hidden";
      document.body.style.overflow = "hidden";
    }
    activeDialogLockCount += 1;

    // Move focus into the dialog if nothing inside it has autofocused yet
    const focusTimer = window.setTimeout(() => {
      const panel = panelRef.current;
      if (!panel) return;
      if (panel.contains(document.activeElement)) return;
      const focusables = getFocusableElements(panel);
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        panel.focus();
      }
    }, 10);

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        if (!closeDisabledRef.current) {
          event.stopPropagation();
          onCloseRef.current();
        }
        return;
      }

      if (event.key === "Tab") {
        const panel = panelRef.current;
        if (!panel) return;
        const focusables = getFocusableElements(panel);
        if (focusables.length === 0) {
          event.preventDefault();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const current = document.activeElement;

        if (event.shiftKey) {
          if (current === first || !panel.contains(current)) {
            event.preventDefault();
            last.focus();
          }
        } else if (current === last || !panel.contains(current)) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", handleKeyDown);

    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener("keydown", handleKeyDown);
      activeDialogLockCount = Math.max(0, activeDialogLockCount - 1);
      if (activeDialogLockCount === 0) {
        document.body.style.overflow = savedBodyOverflow;
        document.documentElement.style.overflow = savedRootOverflow;
      }
      const prev = openerRef.current;
      if (prev && prev.isConnected) {
        prev.focus();
      }
    };
  }, [open]);

  if (!open) return null;

  const placementClass =
    placement === "top"
      ? "is-top"
      : placement === "drawer-right"
        ? "is-drawer-right"
        : placement === "drawer-left"
          ? "is-drawer-left"
          : "";

  const backdrop = (
    <div
      className={`ws-dialog-backdrop ${placementClass}`}
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !closeDisabled) {
          onClose();
        }
      }}
    >
      <div
        ref={panelRef}
        className={panelClassName}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        aria-label={labelledBy ? undefined : ariaLabel}
        tabIndex={-1}
      >
        {children}
      </div>
    </div>
  );

  if (withThemeRoot) {
    return <div className="workspace-theme">{backdrop}</div>;
  }

  return backdrop;
}

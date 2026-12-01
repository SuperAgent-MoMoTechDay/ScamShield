import { useEffect, useId, useRef, useState } from "react";
import { Question } from "@phosphor-icons/react";
import "./HelpTip.css";

interface HelpTipProps {
  /** Short plain-Vietnamese explanation shown on hover, focus, or click/tap. */
  content: string;
  /** Accessible button name, e.g. "Giải thích về chỉ số P/E". */
  label: string;
  /** Optional alignment when trigger sits near right edge. */
  align?: "center" | "start" | "end";
}

/**
 * Accessible toggletip following the Astryx InfoTip interaction contract:
 * - Hover and keyboard focus preview the explanation.
 * - Click / tap / Enter / Space pins it open so touch and slow readers can read comfortably.
 * - Escape, second click, outside pointer press, or focus leaving dismisses it.
 */
export function HelpTip({ content, label, align = "center" }: HelpTipProps) {
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [pinned, setPinned] = useState(false);
  const wrapRef = useRef<HTMLSpanElement | null>(null);
  const tooltipId = useId();

  const open = pinned || hovered || focused;

  useEffect(() => {
    if (!pinned) return;

    const handlePointerDown = (event: MouseEvent | TouchEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setPinned(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setPinned(false);
        setHovered(false);
        setFocused(false);
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("touchstart", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("touchstart", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [pinned]);

  return (
    <span
      ref={wrapRef}
      className={`ws-helptip is-align-${align}`}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <button
        type="button"
        className={`ws-helptip-trigger ${pinned ? "is-pinned" : ""}`}
        aria-label={label}
        aria-expanded={pinned}
        aria-describedby={open ? tooltipId : undefined}
        onFocus={() => setFocused(true)}
        onBlur={(event) => {
          setFocused(false);
          if (wrapRef.current && !wrapRef.current.contains(event.relatedTarget as Node | null)) {
            setPinned(false);
          }
        }}
        onClick={(event) => {
          event.stopPropagation();
          setPinned((prev) => !prev);
        }}
      >
        <Question size={14} weight="bold" aria-hidden="true" />
      </button>

      {open && (
        <span id={tooltipId} role="tooltip" className="ws-helptip-bubble">
          {content}
        </span>
      )}
    </span>
  );
}

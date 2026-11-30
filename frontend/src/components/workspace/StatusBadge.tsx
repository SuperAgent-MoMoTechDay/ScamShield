import type { ReactNode } from "react";

export type BadgeTone = "neutral" | "accent" | "positive" | "warning" | "danger";

interface StatusBadgeProps {
  tone?: BadgeTone;
  icon?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function StatusBadge({
  tone = "neutral",
  icon,
  children,
  className = "",
}: StatusBadgeProps) {
  return (
    <span className={`ws-badge is-${tone} ${className}`.trim()}>
      {icon}
      <span>{children}</span>
    </span>
  );
}

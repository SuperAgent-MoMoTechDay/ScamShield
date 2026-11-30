import type { ReactNode } from "react";

interface WorkspacePageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}

export function WorkspacePageHeader({
  title,
  subtitle,
  actions,
}: WorkspacePageHeaderProps) {
  return (
    <div className="ws-page-header">
      <div className="ws-page-header-top">
        <h1 className="ws-page-title">{title}</h1>
        {actions && <div className="ws-page-actions">{actions}</div>}
      </div>
      {subtitle && <p className="ws-page-subtitle">{subtitle}</p>}
    </div>
  );
}

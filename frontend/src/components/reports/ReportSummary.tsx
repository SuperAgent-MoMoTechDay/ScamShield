import type { ReactNode } from "react";
import {
  CheckCircle,
  Info,
  ShieldWarning,
  WarningOctagon,
} from "@phosphor-icons/react";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";

interface ReportSummaryStat {
  label: string;
  value: string;
}

interface ReportSummaryProps {
  verdictLabel: string;
  verdictTone: BadgeTone;
  headline: string;
  summary: string;
  /** Secondary score (e.g. risk_score out of 100); never displays a misleading '%' */
  score?: number | null;
  scoreLabel?: string;
  scoreScaleHint?: string;
  /** Separate processing/saved status badges (never conflated with risk verdict) */
  metaBadges?: Array<{ label: string; tone?: BadgeTone }>;
  stats?: ReportSummaryStat[];
  actions?: ReactNode;
}

function getVerdictIcon(tone: BadgeTone) {
  if (tone === "positive") {
    return <CheckCircle size={13} weight="fill" aria-hidden="true" />;
  }
  if (tone === "danger") {
    return <WarningOctagon size={13} weight="fill" aria-hidden="true" />;
  }
  if (tone === "warning") {
    return <ShieldWarning size={13} weight="fill" aria-hidden="true" />;
  }
  return <Info size={13} weight="fill" aria-hidden="true" />;
}

export function ReportSummary({
  verdictLabel,
  verdictTone,
  headline,
  summary,
  score,
  scoreLabel = "Điểm rủi ro",
  scoreScaleHint = "Thang điểm quy tắc",
  metaBadges = [],
  stats = [],
  actions,
}: ReportSummaryProps) {
  return (
    <section className="wa-report-summary" aria-label="Kết luận đánh giá hồ sơ">
      <div className="wa-report-summary-top">
        <div className="wa-report-summary-copy">
          <div className="wa-summary-badges">
            <StatusBadge tone={verdictTone} icon={getVerdictIcon(verdictTone)}>
              {verdictLabel}
            </StatusBadge>
            {metaBadges.map((badge, idx) => (
              <StatusBadge key={`${badge.label}-${idx}`} tone={badge.tone ?? "neutral"}>
                {badge.label}
              </StatusBadge>
            ))}
          </div>

          <h2 className="wa-report-headline">{headline}</h2>
          <p className="wa-report-desc">{summary}</p>
        </div>

        {typeof score === "number" && Number.isFinite(score) && (
          <div className="wa-score-block">
            <span className="wa-score-label">{scoreLabel}</span>
            <strong className="wa-score-value">{Math.round(score)} / 100</strong>
            <span className="wa-score-sub">{scoreScaleHint}</span>
          </div>
        )}
      </div>

      {(stats.length > 0 || actions) && (
        <div className="wa-summary-meta-bar">
          {stats.length > 0 ? (
            <div className="wa-summary-stats">
              {stats.map((stat) => (
                <span key={stat.label}>
                  {stat.label}: <strong>{stat.value}</strong>
                </span>
              ))}
            </div>
          ) : (
            <span />
          )}

          {actions && <div className="ws-page-actions">{actions}</div>}
        </div>
      )}
    </section>
  );
}

import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  ArrowSquareOut,
  CheckCircle,
  Info,
  ShieldWarning,
  Sparkle,
  Wallet,
  WarningCircle,
  WarningOctagon,
} from "@phosphor-icons/react";
import type {
  VentureAnalyzePayload,
  VentureReport,
  VentureVerdict,
} from "../../api/venture";
import { formatVnd } from "../../data/content";
import { formatDecimalVi, safeUrl } from "../../utils/formatters";
import {
  formatVentureOptionLabel,
  isCurrentVentureOption,
  readableVentureText,
} from "../../utils/ventureLanguage";
import {
  buildVentureReportSections,
  formatDataTierLabel,
  formatEvidenceFieldLabel,
  formatExactVnd,
  formatLifecycleStatusLabel,
  formatProfitDirection,
  formatSignedVnd,
  getAssumedParameterNote,
  isAssumedParameter,
  sortTriggeredRules,
} from "../../utils/ventureReportHelpers";
import { StatusBadge, type BadgeTone } from "../workspace/StatusBadge";

interface VentureReportViewProps {
  report: VentureReport;
  inputSnapshot: VentureAnalyzePayload | null;
  archetypeLabels: Record<string, string>;
  breakingPointLabels: Record<
    string,
    { label: string; unit: "vnd" | "pct" | "num" | "months" }
  >;
  unitEconLabels: Record<string, { label: string; unit: "vnd" | "pct" | "num" }>;
  isDirtyAfterReport: boolean;
  focusTrigger: number;
  memoBusy: boolean;
  memoError: string | null;
  memoCached: boolean;
  onGenerateMemo: () => void;
  onOpenCashflow: () => void;
  onNavigate: (path: string) => void;
}

const VERDICT_META: Record<
  VentureVerdict,
  { tone: BadgeTone; badge: string; headline: string; summary: string }
> = {
  SCAM_BLOCK: {
    tone: "danger",
    badge: "Có dấu hiệu lừa đảo",
    headline: "Dừng chuyển tiền và kiểm tra lại đối tác ngay",
    summary:
      "Hệ thống khóa ngân sách thử nghiệm về 0 ₫ và không dựng ước tính lợi nhuận. Tuyệt đối không đặt cọc, đóng phí kích hoạt hay nạp tiền theo yêu cầu đối tác.",
  },
  HIGH_RISK_AVOID: {
    tone: "danger",
    badge: "Rủi ro cao, nên tránh",
    headline: "Xác suất lỗ cao hoặc vượt biên an toàn dòng tiền hiện tại",
    summary:
      "Với giả định đang dùng, biên an toàn rất mỏng. Nên hạ mạnh quy mô, điều chỉnh giá/chi phí hoặc cân nhắc phương án khác trước khi bỏ tiền.",
  },
  CAUTION_MICRO_TEST: {
    tone: "warning",
    badge: "Chỉ nên thử nghiệm nhỏ",
    headline: "Kiểm chứng nhu cầu với ngân sách giới hạn trước khi bỏ toàn bộ vốn",
    summary:
      "Phương án có thể thử ở quy mô nhỏ, nhưng cần kiểm chứng sức mua và ngưỡng hòa vốn trước khi cam kết chi phí cố định hay nhập hàng lớn.",
  },
  VIABLE_WITH_GUARDRAILS: {
    tone: "positive",
    badge: "Khả thi có điều kiện",
    headline: "Có thể triển khai nếu giữ đúng mức vốn thử và ngưỡng dừng",
    summary:
      "Kết quả ước tính khả quan theo thông tin đã nhập. Vẫn nên thử nghiệm từng bước theo ngân sách giới hạn và kiểm soát chi phí phát sinh.",
  },
};

const MEMO_STANCE_MAP: Record<string, { label: string; tone: BadgeTone }> = {
  AVOID_SCAM: { label: "Cảnh báo ngắt mạch", tone: "danger" },
  AVOID: { label: "Khuyến nghị tránh", tone: "danger" },
  CAUTIOUS: { label: "Thận trọng kiểm chứng", tone: "warning" },
  CONSTRUCTIVE: { label: "Khả thi có điều kiện", tone: "positive" },
};

const SEVERITY_MAP: Record<
  string,
  { label: string; tone: BadgeTone; isAlert: boolean }
> = {
  critical: { label: "Nghiêm trọng", tone: "danger", isAlert: true },
  high: { label: "Rủi ro cao", tone: "danger", isAlert: true },
  medium: { label: "Cần lưu ý", tone: "warning", isAlert: true },
  low: { label: "Ghi chú", tone: "neutral", isAlert: false },
};

const CASHFLOW_STATUS_META: Record<
  string,
  { label: string; tone: BadgeTone }
> = {
  within_reserve_limit: {
    label: "Vẫn giữ được quỹ dự phòng tối thiểu",
    tone: "positive",
  },
  below_minimum_reserve: {
    label: "Quỹ dự phòng sau bỏ vốn thấp hơn ngưỡng an toàn",
    tone: "warning",
  },
  insufficient_liquidity: {
    label: "Vốn dự định vượt quá tiền mặt sẵn có hiện tại",
    tone: "danger",
  },
};

function getVerdictIcon(tone: BadgeTone) {
  if (tone === "positive") {
    return <CheckCircle size={14} weight="fill" aria-hidden="true" />;
  }
  if (tone === "danger") {
    return <WarningOctagon size={14} weight="fill" aria-hidden="true" />;
  }
  if (tone === "warning") {
    return <ShieldWarning size={14} weight="fill" aria-hidden="true" />;
  }
  return <Info size={14} weight="fill" aria-hidden="true" />;
}

function formatMetricValue(
  raw: number | string | null | undefined,
  unit: "vnd" | "pct" | "num" | "months"
): string {
  if (raw === null || raw === undefined) return "Chưa xác định";
  if (typeof raw === "string") return raw;
  if (!Number.isFinite(raw)) return "Chưa xác định";
  if (unit === "vnd") return formatExactVnd(raw);
  if (unit === "pct") return `${formatDecimalVi(raw)}%`;
  if (unit === "months") return `${formatDecimalVi(raw)} tháng`;
  return raw.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export function VentureReportView({
  report,
  inputSnapshot,
  archetypeLabels,
  breakingPointLabels,
  unitEconLabels,
  isDirtyAfterReport,
  focusTrigger,
  memoBusy,
  memoError,
  memoCached,
  onGenerateMemo,
  onOpenCashflow,
  onNavigate,
}: VentureReportViewProps) {
  const reportRootRef = useRef<HTMLDivElement | null>(null);
  const summaryHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const lastHandledFocusRef = useRef<number>(0);

  const isScamBlock =
    report.verdict === "SCAM_BLOCK" ||
    Boolean(report.ml_classification?.is_scam_blocked);

  const sections = useMemo(() => buildVentureReportSections(report), [report]);
  const [activeSectionId, setActiveSectionId] = useState<string>(
    sections[0]?.id ?? "va-summary-heading"
  );

  useEffect(() => {
    setActiveSectionId(sections[0]?.id ?? "va-summary-heading");
  }, [sections]);

  // Focus & scroll to conclusion ONLY when a new report or newly selected saved analysis arrives.
  useEffect(() => {
    if (focusTrigger <= 0 || focusTrigger === lastHandledFocusRef.current) {
      return;
    }
    lastHandledFocusRef.current = focusTrigger;

    window.requestAnimationFrame(() => {
      const target = summaryHeadingRef.current;
      const summarySection = target?.closest(".va-decision-summary");
      if (!target || !summarySection) return;

      const rect = summarySection.getBoundingClientRect();
      const alreadyComfortablyVisible =
        rect.top >= 72 && rect.top <= window.innerHeight * 0.48;

      if (!alreadyComfortablyVisible) {
        const headerEl = document.querySelector(".va-report-header");
        if (headerEl) {
          headerEl.scrollIntoView({
            behavior: prefersReducedMotion() ? "auto" : "smooth",
            block: "start",
          });
        } else {
          summarySection.scrollIntoView({
            behavior: prefersReducedMotion() ? "auto" : "smooth",
            block: "start",
          });
        }
      }
      target.focus({ preventScroll: true });
    });
  }, [focusTrigger]);

  // Track active reading section in TOC without hijacking scroll.
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const elements = sections
      .map((item) => document.getElementById(item.id))
      .filter((el): el is HTMLElement => Boolean(el));
    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort(
            (a, b) => a.boundingClientRect.top - b.boundingClientRect.top
          );
        if (visible.length > 0 && visible[0].target.id) {
          setActiveSectionId(visible[0].target.id);
        }
      },
      {
        rootMargin: "-96px 0px -60% 0px",
        threshold: 0,
      }
    );

    for (const el of elements) {
      observer.observe(el);
    }
    return () => observer.disconnect();
  }, [sections]);

  // Open collapsed disclosures automatically when printing, then restore state afterwards.
  useEffect(() => {
    const previouslyClosed: HTMLDetailsElement[] = [];

    const handleBeforePrint = () => {
      previouslyClosed.length = 0;
      const root = reportRootRef.current;
      if (!root) return;
      root.querySelectorAll("details").forEach((detail) => {
        if (!detail.open) {
          previouslyClosed.push(detail);
          detail.open = true;
        }
      });
    };

    const handleAfterPrint = () => {
      for (const detail of previouslyClosed) {
        detail.open = false;
      }
      previouslyClosed.length = 0;
    };

    window.addEventListener("beforeprint", handleBeforePrint);
    window.addEventListener("afterprint", handleAfterPrint);
    return () => {
      window.removeEventListener("beforeprint", handleBeforePrint);
      window.removeEventListener("afterprint", handleAfterPrint);
    };
  }, []);

  const jumpToSection = (sectionId: string) => {
    if (sectionId === "va-summary-heading") {
      const headerEl = document.querySelector(".va-report-header");
      if (headerEl) {
        setActiveSectionId(sectionId);
        headerEl.scrollIntoView({
          behavior: prefersReducedMotion() ? "auto" : "smooth",
          block: "start",
        });
        summaryHeadingRef.current?.focus({ preventScroll: true });
        return;
      }
    }
    const target = document.getElementById(sectionId);
    if (!target) return;
    setActiveSectionId(sectionId);
    target.scrollIntoView({
      behavior: prefersReducedMotion() ? "auto" : "smooth",
      block: "start",
    });
    if (target.tabIndex < 0) {
      target.focus({ preventScroll: true });
    }
  };

  const verdictMeta = VERDICT_META[report.verdict] ?? {
    tone: "warning" as BadgeTone,
    badge: report.verdict,
    headline: "Đã hoàn tất đánh giá phương án",
    summary: "Xem các chỉ số ước tính, cảnh báo và bước kiểm chứng bên dưới.",
  };

  const mc = report.polymorphic_simulation?.monte_carlo_summary ?? null;
  const horizonMonths =
    mc?.horizon_months ?? report.polymorphic_simulation?.horizon_months ?? null;

  const unitEconEntries = Object.entries(
    report.polymorphic_simulation?.deterministic_unit_economics ?? {}
  ).filter(([key]) => Boolean(unitEconLabels[key]));

  const breakingEntries = Object.entries(
    report.polymorphic_simulation?.breaking_points ?? {}
  ).filter(([key]) => Boolean(breakingPointLabels[key]));

  const resolvedParams = Object.entries(
    report.market_intelligence?.resolved_parameters ?? {}
  ).filter(([key]) => Boolean(unitEconLabels[key]));

  const assumedParams = report.market_intelligence?.assumed_parameters ?? [];

  const archetypeLabel =
    report.ml_classification?.archetype_label ||
    (report.ml_classification?.archetype
      ? archetypeLabels[report.ml_classification.archetype] ??
        report.ml_classification.archetype
      : "Chưa phân loại");

  const playbook = report.validation_playbook;
  const fieldCheckSteps = playbook?.field_check_steps ?? [];
  const hiddenCostWarnings =
    playbook?.hidden_cost_warnings && playbook.hidden_cost_warnings.length > 0
      ? playbook.hidden_cost_warnings
      : report.forensic_analysis?.hidden_cost_warnings ?? [];

  const evidenceQuotes =
    report.forensic_analysis?.evidence_quotes &&
    report.forensic_analysis.evidence_quotes.length > 0
      ? report.forensic_analysis.evidence_quotes
      : playbook?.evidence_quotes ?? [];

  const sortedRules = useMemo(
    () => sortTriggeredRules(report.triggered_rules ?? []),
    [report.triggered_rules]
  );

  const cfStress = report.cashflow_stress_test;
  const counterpartyVer =
    report.market_intelligence?.live_signals?.counterparty_verification ?? null;
  const liveMarketSummary =
    report.market_intelligence?.live_signals?.live_market_summary?.trim() ||
    null;
  const marketNotes =
    report.market_intelligence?.live_signals?.market_notes ?? [];

  const hasHighCounterpartyAlert = Boolean(
    counterpartyVer &&
      (counterpartyVer.scam_alert_level === "high" ||
        counterpartyVer.scam_alert_level === "warning")
  );

  const lifecycleLabel = formatLifecycleStatusLabel(
    report.market_intelligence?.lifecycle_status
  );

  const hasMarketSignalsDetail = Boolean(
    counterpartyVer || liveMarketSummary || marketNotes.length > 0
  );

  const lossToneClass =
    mc && mc.prob_loss_pct >= 45
      ? "is-danger"
      : mc && mc.prob_loss_pct >= 30
        ? "is-warning"
        : "";

  const medianToneClass =
    mc && mc.p50_net_profit_vnd < 0
      ? "is-danger"
      : mc && mc.p50_net_profit_vnd > 0
        ? "is-positive"
        : "";

  const medianLabel = !mc
    ? "Lãi / lỗ trung vị"
    : mc.p50_net_profit_vnd < 0
      ? "Lỗ trung vị ước tính"
      : mc.p50_net_profit_vnd > 0
        ? "Lãi trung vị ước tính"
        : "Kết quả trung vị ước tính";

  const summaryTestBudgetText =
    typeof playbook?.max_test_budget_vnd === "number"
      ? formatExactVnd(playbook.max_test_budget_vnd)
      : "Chưa xác định";

  const summaryTestBudgetSub = (() => {
    if (typeof playbook?.max_test_budget_vnd !== "number") {
      return "Chưa có mức giới hạn tự động";
    }
    if (
      typeof playbook.test_budget_cap_pct === "number" &&
      inputSnapshot &&
      Number.isFinite(inputSnapshot.capital_vnd)
    ) {
      return `Tối đa ${playbook.test_budget_cap_pct}% vốn dự định (${formatVnd(inputSnapshot.capital_vnd)})`;
    }
    if (typeof playbook.capital_preserved_vnd === "number") {
      return `Giữ lại ${formatExactVnd(playbook.capital_preserved_vnd)} chưa bỏ vào ngay`;
    }
    return "Mức chi thử ban đầu được khuyến nghị";
  })();

  const renderCashflowBody = () => {
    if (!cfStress || !cfStress.cashflow_provided) {
      return (
        <div className="va-cashflow-empty">
          {typeof cfStress?.capital_equivalent_living_months === "number" && (
            <p className="va-cashflow-equiv">
              Vốn dự định tương đương khoảng{" "}
              <strong className="ws-num">
                {formatDecimalVi(cfStress.capital_equivalent_living_months)} tháng
              </strong>{" "}
              sinh hoạt cơ bản tham khảo (
              {formatExactVnd(
                cfStress.monthly_essential_outflow_vnd ?? 3_500_000
              )}
              /tháng).
            </p>
          )}
          <p className="va-section-sub">
            {readableVentureText(cfStress?.note) ||
              "Chưa có thông tin dòng tiền cá nhân trong lần phân tích này. Nhập hồ sơ dòng tiền để kiểm tra quỹ dự phòng còn lại nếu phát sinh thua lỗ."}
          </p>
        </div>
      );
    }

    const cfStatusMeta = cfStress.status
      ? CASHFLOW_STATUS_META[cfStress.status]
      : undefined;
    const minReserve = cfStress.minimum_reserve_months ?? 2;
    const isRunwayLow =
      typeof cfStress.post_invest_runway_months === "number" &&
      cfStress.post_invest_runway_months < minReserve;
    const isWorstRunwayLow =
      typeof cfStress.worst_case_runway_months_at_var95 === "number" &&
      cfStress.worst_case_runway_months_at_var95 < minReserve;
    const isRemainingNegative =
      typeof cfStress.remaining_liquidity_after_invest_vnd === "number" &&
      cfStress.remaining_liquidity_after_invest_vnd < 0;

    const formatRunwayMonths = (val: number) => {
      const oneDec = formatDecimalVi(val, 1);
      const minOneDec = formatDecimalVi(minReserve, 1);
      const digits = val < minReserve && oneDec === minOneDec ? 2 : 1;
      return `${formatDecimalVi(val, digits)} tháng`;
    };

    return (
      <div className="va-cashflow-content">
        {cfStatusMeta && (
          <div className="va-cashflow-status-row">
            <StatusBadge tone={cfStatusMeta.tone}>
              {cfStatusMeta.label}
            </StatusBadge>
            <span className="va-inline-meta">
              Ngưỡng dự phòng mục tiêu: {minReserve} tháng chi phí thiết yếu
            </span>
          </div>
        )}

        <dl className="va-kv-list">
          <div className="va-kv-row">
            <dt>Tiền sẵn có trước khi bỏ vốn</dt>
            <dd className="ws-num">
              {typeof cfStress.liquidity_before_invest_vnd === "number"
                ? formatExactVnd(cfStress.liquidity_before_invest_vnd)
                : "Chưa có dữ liệu"}
            </dd>
          </div>
          <div className="va-kv-row">
            <dt>Tiền sẵn có còn lại sau khi bỏ toàn bộ vốn dự định</dt>
            <dd className={`ws-num ${isRemainingNegative ? "is-danger" : ""}`}>
              {typeof cfStress.remaining_liquidity_after_invest_vnd === "number"
                ? formatExactVnd(cfStress.remaining_liquidity_after_invest_vnd)
                : "Chưa có dữ liệu"}
            </dd>
          </div>
          <div className="va-kv-row">
            <dt>Quỹ dự phòng sinh hoạt sau bỏ vốn</dt>
            <dd className={`ws-num ${isRunwayLow ? "is-warning" : ""}`}>
              {typeof cfStress.post_invest_runway_months === "number"
                ? formatRunwayMonths(cfStress.post_invest_runway_months)
                : "Chưa có dữ liệu"}
            </dd>
          </div>
          <div className="va-kv-row">
            <dt>Quỹ dự phòng nếu gặp mức lỗ ngưỡng 95% (chi phí +15%)</dt>
            <dd className={`ws-num ${isWorstRunwayLow ? "is-danger" : ""}`}>
              {typeof cfStress.worst_case_runway_months_at_var95 === "number"
                ? formatRunwayMonths(cfStress.worst_case_runway_months_at_var95)
                : "Chưa có dữ liệu"}
            </dd>
          </div>
          {typeof cfStress.monthly_essential_outflow_vnd === "number" && (
            <div className="va-kv-row">
              <dt>Chi phí sinh hoạt thiết yếu + trả nợ / tháng</dt>
              <dd className="ws-num">
                {formatExactVnd(cfStress.monthly_essential_outflow_vnd)}
              </dd>
            </div>
          )}
          {typeof cfStress.recoverable_capital_after_var95_vnd === "number" && (
            <div className="va-kv-row">
              <dt>Phần vốn ước tính còn thu hồi được ở ngưỡng lỗ 95%</dt>
              <dd className="ws-num">
                {formatExactVnd(cfStress.recoverable_capital_after_var95_vnd)}
              </dd>
            </div>
          )}
        </dl>

        {cfStress.note && (
          <p className="va-section-note">
            {readableVentureText(cfStress.note)}
          </p>
        )}
      </div>
    );
  };

  return (
    <div
      ref={reportRootRef}
      className={`va-report ${isDirtyAfterReport ? "is-stale" : ""}`}
    >
      {/* Synchronized Section Navigation (matches exact rendered order) */}
      <div className="va-toc-wrap">
        <nav className="va-toc" aria-label="Mục lục báo cáo">
          {sections.map((sec) => {
            const isActive = activeSectionId === sec.id;
            return (
              <a
                key={sec.id}
                href={`#${sec.id}`}
                className={`va-toc-link ${isActive ? "is-active" : ""}`}
                aria-current={isActive ? "location" : undefined}
                onClick={(event) => {
                  event.preventDefault();
                  jumpToSection(sec.id);
                }}
              >
                {sec.label}
              </a>
            );
          })}
        </nav>
      </div>

      {/* 1. DECISION SUMMARY */}
      <section
        className={`va-decision-summary is-tone-${verdictMeta.tone}`}
        aria-labelledby="va-summary-heading"
      >
        <div className="va-summary-top">
          <div className="va-summary-copy">
            <div className="va-summary-status-line">
              <StatusBadge
                tone={verdictMeta.tone}
                icon={getVerdictIcon(verdictMeta.tone)}
              >
                {verdictMeta.badge}
              </StatusBadge>
              {isDirtyAfterReport && (
                <span className="va-stale-tag">
                  Dữ liệu từ lần chạy trước
                </span>
              )}
            </div>

            <h2
              id="va-summary-heading"
              ref={summaryHeadingRef}
              tabIndex={-1}
              className="va-summary-headline"
            >
              {verdictMeta.headline}
            </h2>
            <p className="va-summary-desc">{verdictMeta.summary}</p>
          </div>

          {typeof report.risk_score === "number" &&
            Number.isFinite(report.risk_score) && (
              <aside
                className="va-risk-score-note"
                aria-label="Điểm rủi ro tổng hợp"
              >
                <span className="va-risk-score-label">
                  Điểm rủi ro tổng hợp
                </span>
                <strong className="va-risk-score-val ws-num">
                  {Math.round(report.risk_score)} / 100
                </strong>
                <span className="va-risk-score-hint">
                  Điểm đánh giá tổng hợp, không phải xác suất lỗ.
                </span>
              </aside>
            )}
        </div>

        {/* Core Decision Metrics */}
        {isScamBlock ? (
          <div className="va-kpi-strip is-scam">
            <div className="va-kpi-cell">
              <span className="va-kpi-label">Ngân sách thử nghiệm</span>
              <strong className="va-kpi-value is-danger ws-num">0 ₫</strong>
              <span className="va-kpi-sub">
                Khóa tuyệt đối — không thử dù với số tiền nhỏ
              </span>
            </div>
            <div className="va-kpi-cell">
              <span className="va-kpi-label">Số vốn cần bảo toàn</span>
              <strong className="va-kpi-value ws-num">
                {typeof playbook?.capital_preserved_vnd === "number"
                  ? formatExactVnd(playbook.capital_preserved_vnd)
                  : inputSnapshot
                    ? formatExactVnd(inputSnapshot.capital_vnd)
                    : "100% vốn dự định"}
              </strong>
              <span className="va-kpi-sub">
                Không chuyển khoản cọc hoặc phí kích hoạt
              </span>
            </div>
            <div className="va-kpi-cell">
              <span className="va-kpi-label">Dấu hiệu phát hiện</span>
              <strong className="va-kpi-value va-kpi-text-val">
                {report.ml_classification?.scam_scheme_label ??
                  "Cấu trúc bẫy tài chính"}
              </strong>
              <span className="va-kpi-sub">
                {evidenceQuotes.length > 0
                  ? `${evidenceQuotes.length} trích đoạn cần đối chiếu bên dưới`
                  : `${sortedRules.length} cảnh báo được kích hoạt`}
              </span>
            </div>
          </div>
        ) : (
          <>
            <div className="va-kpi-strip">
              <div className="va-kpi-cell is-primary-kpi">
                <span className="va-kpi-label">Ngân sách thử tối đa</span>
                <strong className="va-kpi-value ws-num">
                  {summaryTestBudgetText}
                </strong>
                <span className="va-kpi-sub">{summaryTestBudgetSub}</span>
              </div>

              <div className="va-kpi-cell">
                <span className="va-kpi-label">Xác suất lỗ</span>
                {mc ? (
                  <>
                    <strong className={`va-kpi-value ws-num ${lossToneClass}`}>
                      {formatDecimalVi(mc.prob_loss_pct)}%
                    </strong>
                    <span className="va-kpi-sub">
                      Trong mô phỏng {mc.horizon_months} tháng (
                      {mc.n_simulations.toLocaleString("vi-VN")} lần tính thử)
                    </span>
                  </>
                ) : (
                  <>
                    <strong className="va-kpi-value va-kpi-muted">
                      Chưa có mô phỏng
                    </strong>
                    <span className="va-kpi-sub">
                      Báo cáo không có dữ liệu mô phỏng định lượng
                    </span>
                  </>
                )}
              </div>

              <div className="va-kpi-cell">
                <span className="va-kpi-label">{medianLabel}</span>
                {mc ? (
                  <>
                    <strong
                      className={`va-kpi-value ws-num ${medianToneClass}`}
                    >
                      {formatSignedVnd(mc.p50_net_profit_vnd)}
                    </strong>
                    <span className="va-kpi-sub">
                      Trong {mc.horizon_months} tháng · mức ở giữa các lần tính thử
                    </span>
                  </>
                ) : (
                  <>
                    <strong className="va-kpi-value va-kpi-muted">
                      Chưa có mô phỏng
                    </strong>
                    <span className="va-kpi-sub">
                      Xem cảnh báo và bước kiểm chứng bên dưới
                    </span>
                  </>
                )}
              </div>
            </div>

            {mc && (
              <p className="va-basis-note">
                <strong>Cơ sở tính:</strong> Xác suất lỗ và kết quả trung vị được
                ước tính theo{" "}
                {inputSnapshot
                  ? `toàn bộ vốn dự định ${formatVnd(inputSnapshot.capital_vnd)}`
                  : "toàn bộ vốn đầu vào của phiên này"}{" "}
                trong {mc.horizon_months} tháng
                {typeof playbook?.max_test_budget_vnd === "number"
                  ? ` — không phải kết quả của mức thử nghiệm ${formatExactVnd(playbook.max_test_budget_vnd)}.`
                  : "."}
              </p>
            )}
          </>
        )}

        <div className="va-action-jump-row">
          <button
            type="button"
            className={`ws-btn ${isScamBlock ? "ws-btn-danger" : "ws-btn-primary"}`}
            onClick={() => jumpToSection("va-actions-heading")}
          >
            <span>
              {isScamBlock
                ? "Xem bằng chứng & cách bảo vệ"
                : "Xem kế hoạch kiểm chứng"}
            </span>
            <ArrowDown size={15} weight="bold" aria-hidden="true" />
          </button>

          <span className="va-summary-glance">
            {sortedRules.length > 0
              ? `${sortedRules.length} cảnh báo quan trọng`
              : "Chưa phát hiện cảnh báo tự động"}
            {fieldCheckSteps.length > 0
              ? ` · ${fieldCheckSteps.length} bước ${isScamBlock ? "xử lý" : "kiểm chứng"}`
              : ""}
          </span>
        </div>
      </section>

      {/* 2. KEY RISKS & VALIDATION / PROTECTION ACTIONS */}
      <section className="va-section" aria-labelledby="va-actions-heading">
        <div className="va-section-head">
          <h2
            id="va-actions-heading"
            tabIndex={-1}
            className="va-section-heading"
          >
            {isScamBlock
              ? "Bằng chứng cảnh báo và hướng dẫn xử lý"
              : "Rủi ro quan trọng và kế hoạch kiểm chứng"}
          </h2>
          <p className="va-section-sub">
            {isScamBlock
              ? "Các dấu hiệu khiến hệ thống ngắt mạch mô phỏng và những việc cần làm ngay để bảo toàn vốn."
              : "Những cảnh báo cần xem trước, giới hạn vốn thử, điều kiện dừng và thứ tự bước kiểm chứng."}
          </p>
        </div>

        {/* SCAM_BLOCK primary evidence block */}
        {isScamBlock && (
          <div className="va-scam-evidence-block">
            <div className="ws-callout is-danger">
              <WarningOctagon size={20} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>
                  {report.ml_classification?.scam_scheme_label ??
                    "Mô hình có dấu hiệu bẫy tài chính / lừa đảo"}
                </strong>
                <span>
                  {readableVentureText(
                    playbook?.scam_block_reason ||
                      report.forensic_analysis?.trap_mechanism_explanation ||
                      "Xuất hiện cam kết lợi nhuận bất thường hoặc yêu cầu nạp tiền trước để mở khóa."
                  )}
                </span>
              </div>
            </div>

            {evidenceQuotes.length > 0 && (
              <div className="va-evidence-quotes">
                <h3 className="va-sub-heading">Trích đoạn kích hoạt cảnh báo</h3>
                <div className="va-quote-list">
                  {evidenceQuotes.map((quote, idx) => (
                    <blockquote key={idx} className="wa-evidence-quote">
                      “{quote}”
                    </blockquote>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Prominent Counterparty Alert if warning/high (never buried in collapsed section) */}
        {hasHighCounterpartyAlert && counterpartyVer && (
          <div
            className={`ws-callout ${
              counterpartyVer.scam_alert_level === "high"
                ? "is-danger"
                : "is-warning"
            }`}
            role="alert"
          >
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>
                Cảnh báo xác minh đối tác
                {counterpartyVer.company_name
                  ? `: ${counterpartyVer.company_name}`
                  : ""}
              </strong>
              <span>
                {readableVentureText(
                  counterpartyVer.summary ||
                    "Có tín hiệu rủi ro hoặc chưa xác minh rõ thông tin doanh nghiệp đối tác."
                )}
              </span>
            </div>
          </div>
        )}

        {/* Triggered Rules (always visible, scannable, expandable evidence) */}
        {sortedRules.length > 0 && (
          <div className="va-block">
            <h3 className="va-sub-heading">
              Cảnh báo cần lưu ý ({sortedRules.length})
            </h3>
            <ul className="va-alert-list">
              {sortedRules.map((rule, idx) => {
                const sev = SEVERITY_MAP[rule.severity] ?? {
                  label: rule.severity,
                  tone: "neutral" as BadgeTone,
                  isAlert: false,
                };
                const cleanTitle = readableVentureText(rule.title);
                const cleanDetail = readableVentureText(rule.detail);
                const cleanVerification = rule.verification_item
                  ? readableVentureText(rule.verification_item)
                  : null;
                const evidenceFields = rule.evidence_fields ?? [];

                return (
                  <li
                    key={`${rule.rule_id}-${idx}`}
                    className={`va-alert-item is-sev-${sev.tone}`}
                  >
                    <div className="va-alert-head">
                      <span
                        className={`va-sev-label is-${sev.tone}`}
                      >
                        {sev.label}
                      </span>
                      <strong className="va-alert-title">{cleanTitle}</strong>
                    </div>

                    {cleanDetail && (
                      <p className="va-alert-detail">{cleanDetail}</p>
                    )}

                    {cleanVerification && (
                      <p className="va-alert-verify">
                        <strong>Cần xác minh:</strong> {cleanVerification}
                      </p>
                    )}

                    {evidenceFields.length > 0 && (
                      <details className="va-inline-details">
                        <summary>Cơ sở kích hoạt cảnh báo</summary>
                        <p className="va-evidence-tags">
                          Dựa trên:{" "}
                          {evidenceFields
                            .map((f) => formatEvidenceFieldLabel(f))
                            .join(" · ")}
                        </p>
                      </details>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {/* Guardrails, Kill Criteria & Ordered Steps */}
        <div className="va-block va-playbook-zone">
          {!isScamBlock && (
            <dl className="va-guardrail-pair">
              <div className="va-guardrail-cell">
                <dt>Ngân sách thử tối đa</dt>
                <dd className="ws-num">{summaryTestBudgetText}</dd>
                {typeof playbook?.test_budget_cap_pct === "number" && (
                  <span className="va-guardrail-hint">
                    Giới hạn {playbook.test_budget_cap_pct}% vốn dự định
                  </span>
                )}
              </div>
              <div className="va-guardrail-cell">
                <dt>Vốn giữ lại khi thử nhỏ</dt>
                <dd className="ws-num">
                  {typeof playbook?.capital_preserved_vnd === "number"
                    ? formatExactVnd(playbook.capital_preserved_vnd)
                    : "Chưa xác định"}
                </dd>
                <span className="va-guardrail-hint">
                  Chưa cam kết cho tới khi có kết quả thử nghiệm
                </span>
              </div>
            </dl>
          )}

          {playbook?.kill_criteria && (
            <div
              className={`va-kill-callout ${isScamBlock ? "is-danger" : "is-warning"}`}
            >
              <strong className="va-kill-label">
                {isScamBlock ? "Nguyên tắc ngắt mạch" : "Điều kiện dừng thử nghiệm"}
              </strong>
              <p>{readableVentureText(playbook.kill_criteria)}</p>
            </div>
          )}

          {fieldCheckSteps.length > 0 && (
            <div className="va-steps-wrap">
              <h3 className="va-sub-heading">
                {isScamBlock
                  ? "Các bước bảo vệ cần làm ngay"
                  : "Thứ tự bước kiểm chứng trước khi mở rộng"}
              </h3>
              <ol className="va-step-list">
                {fieldCheckSteps.map((step, index) => (
                  <li key={index} className="va-step-item">
                    <span className="va-step-index ws-num" aria-hidden="true">
                      {index + 1}
                    </span>
                    <span className="va-step-copy">
                      {readableVentureText(step)}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {hiddenCostWarnings.length > 0 && (
            <div className="va-hidden-costs">
              <h3 className="va-sub-heading">
                {isScamBlock
                  ? "Chi phí ẩn / rủi ro kéo theo"
                  : "Chi phí dễ bỏ sót cần tính trước"}
              </h3>
              <ul className="va-bullet-list">
                {hiddenCostWarnings.map((warning, idx) => (
                  <li key={idx}>{readableVentureText(warning)}</li>
                ))}
              </ul>
            </div>
          )}

          {report.ecosystem_links?.recommended_contract_checker && (
            <div className="va-ecosystem-row">
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm"
                onClick={() => onNavigate("/fraud-detection")}
              >
                <span>
                  {isScamBlock
                    ? "Kiểm tra văn bản / hợp đồng cam kết nếu có"
                    : "Kiểm tra hợp đồng thuê hoặc góp vốn trước khi ký"}
                </span>
                <ArrowRight size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}
        </div>
      </section>

      {/* 3. FINANCIAL OUTCOME & PERSONAL CASHFLOW */}
      {!isScamBlock ? (
        <section className="va-section" aria-labelledby="va-finance-heading">
          <div className="va-section-head">
            <h2
              id="va-finance-heading"
              tabIndex={-1}
              className="va-section-heading"
            >
              Kết quả tài chính và dòng tiền sinh hoạt
            </h2>
            <p className="va-section-sub">
              Ước tính lãi/lỗ theo vốn dự định, ngưỡng hòa vốn cần đạt và sức chịu
              đựng của quỹ sinh hoạt cá nhân.
            </p>
          </div>

          {/* 3A. Profit / Loss Scenarios */}
          <div className="va-block">
            <div className="va-block-head">
              <h3 className="va-sub-heading">
                Ước tính lãi / lỗ ròng
                {horizonMonths ? ` trong ${horizonMonths} tháng` : ""}
              </h3>
              {mc && (
                <span className="va-inline-meta ws-num">
                  {mc.n_simulations.toLocaleString("vi-VN")} lần tính thử · kỳ hạn{" "}
                  {mc.horizon_months} tháng
                </span>
              )}
            </div>

            {!report.polymorphic_simulation || !mc ? (
              <div className="ws-callout">
                <Info size={18} weight="fill" aria-hidden="true" />
                <span>
                  Báo cáo này chưa có dữ liệu mô phỏng định lượng. Bạn vẫn có thể
                  xem các cảnh báo, bước kiểm chứng và dòng tiền bên dưới.
                </span>
              </div>
            ) : (
              <>
                <div
                  className="va-scenarios-grid"
                  aria-label="Ba mốc ước tính lãi hoặc lỗ ròng"
                >
                  {[
                    {
                      label: "Bất lợi",
                      percentile: "P05",
                      value: mc.p05_net_profit_vnd,
                      note: "5% lần tính thử thấp hơn mức này.",
                      featured: false,
                    },
                    {
                      label: "Trung vị",
                      percentile: "P50",
                      value: mc.p50_net_profit_vnd,
                      note: "Một nửa lần tính thử thấp hơn, một nửa cao hơn.",
                      featured: true,
                    },
                    {
                      label: "Thuận lợi",
                      percentile: "P90",
                      value: mc.p90_net_profit_vnd,
                      note: "10% lần tính thử cao hơn mức này.",
                      featured: false,
                    },
                  ].map((scenario) => (
                    <article
                      key={scenario.percentile}
                      className={`va-scenario-card ${scenario.featured ? "is-featured" : ""}`}
                    >
                      <div className="va-scenario-head">
                        <h4>{scenario.label}</h4>
                        <span className="va-percentile-tag">
                          {scenario.percentile}
                        </span>
                      </div>
                      <span className="va-scenario-dir">
                        {formatProfitDirection(scenario.value)} · {mc.horizon_months} tháng
                      </span>
                      <strong
                        className={`va-scenario-val ws-num ${
                          scenario.value < 0
                            ? "is-danger"
                            : scenario.value > 0
                              ? "is-positive"
                              : ""
                        }`}
                      >
                        {formatSignedVnd(scenario.value)}
                      </strong>
                      <p className="va-scenario-note">{scenario.note}</p>
                    </article>
                  ))}
                </div>

                <p className="va-section-note">
                  Các mốc P05, P50 và P90 là ước tính trên{" "}
                  {inputSnapshot
                    ? `vốn dự định ${formatVnd(inputSnapshot.capital_vnd)}`
                    : "vốn đầu vào của phiên này"}{" "}
                  trong {mc.horizon_months} tháng — không phải mức tối thiểu hay
                  tối đa; kết quả thực tế có thể nằm ngoài khoảng này.
                </p>

                <details className="va-disclosure">
                  <summary>
                    Giải thích P05 / P50 / P90 và các chỉ số rủi ro đuôi
                  </summary>
                  <div className="va-disclosure-body">
                    <p className="va-glossary-text">
                      <strong>P05, P50, P90 là gì?</strong> Khi chạy{" "}
                      {mc.n_simulations.toLocaleString("vi-VN")} lần tính thử với
                      sức mua và chi phí biến động, hệ thống sắp xếp kết quả từ
                      thấp đến cao: P05 là mốc có 5% kết quả thấp hơn (bất lợi),
                      P50 là mức ở giữa (trung vị), P90 là mốc có 10% kết quả cao
                      hơn (thuận lợi). Ba mốc này không phải mức lỗ tối đa hay
                      lãi tối đa.
                    </p>
                    <dl className="va-kv-list">
                      <div className="va-kv-row">
                        <dt>
                          Mức lỗ tại ngưỡng 95% tình huống (trong {mc.horizon_months} tháng)
                        </dt>
                        <dd className="ws-num">
                          {formatExactVnd(mc.mc_var_95_loss_vnd)}
                        </dd>
                      </div>
                      <div className="va-kv-row">
                        <dt>
                          Mức lỗ trung bình nhóm 5% tình huống xấu nhất (trong{" "}
                          {mc.horizon_months} tháng)
                        </dt>
                        <dd className="ws-num">
                          {formatExactVnd(mc.mc_cvar_95_loss_vnd)}
                        </dd>
                      </div>
                      <div className="va-kv-row">
                        <dt>Thu nhập ước tính mỗi giờ (mức trung vị P50)</dt>
                        <dd className="ws-num">
                          {formatSignedVnd(mc.effective_hourly_wage_p50_vnd)} / giờ
                        </dd>
                      </div>
                      <div className="va-kv-row">
                        <dt>Phần vốn ước tính bị giữ trong quá trình vận hành</dt>
                        <dd className="ws-num">
                          {formatExactVnd(mc.locked_capital_vnd)}
                        </dd>
                      </div>
                    </dl>
                  </div>
                </details>
              </>
            )}
          </div>

          {/* 3B. Breakeven / Breaking Points */}
          {breakingEntries.length > 0 && (
            <div className="va-block">
              <h3 className="va-sub-heading">Ngưỡng hòa vốn và điểm gãy cần giữ</h3>
              <dl className="va-kv-list">
                {breakingEntries.map(([key, val]) => {
                  const meta = breakingPointLabels[key];
                  return (
                    <div key={key} className="va-kv-row">
                      <dt>{meta?.label ?? key}</dt>
                      <dd className="ws-num">
                        {meta
                          ? formatMetricValue(val, meta.unit)
                          : String(val ?? "Chưa xác định")}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </div>
          )}

          {/* 3C. Personal Cashflow Impact */}
          <div className="va-block" id="va-cashflow-heading">
            <div className="va-block-head">
              <div>
                <h3 className="va-sub-heading">Tác động lên tiền sinh hoạt cá nhân</h3>
              </div>
              <button
                type="button"
                className="ws-btn ws-btn-secondary ws-btn-sm va-cashflow-edit-btn"
                onClick={onOpenCashflow}
              >
                <Wallet size={15} weight="regular" aria-hidden="true" />
                <span>
                  {cfStress?.cashflow_provided
                    ? "Cập nhật dòng tiền"
                    : "Nhập hồ sơ dòng tiền"}
                </span>
              </button>
            </div>

            {renderCashflowBody()}
          </div>
        </section>
      ) : (
        /* SCAM_BLOCK: Cashflow check only, without profit/loss projections */
        <section className="va-section" aria-labelledby="va-cashflow-heading">
          <div className="va-section-head va-section-head-row">
            <div>
              <h2
                id="va-cashflow-heading"
                tabIndex={-1}
                className="va-section-heading"
              >
                Dòng tiền sinh hoạt cá nhân
              </h2>
              <p className="va-section-sub">
                Giữ nguyên quỹ sinh hoạt; không sử dụng tiền dự phòng hay vay mượn
                cho phương án đang bị cảnh báo.
              </p>
            </div>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm va-cashflow-edit-btn"
              onClick={onOpenCashflow}
            >
              <Wallet size={15} weight="regular" aria-hidden="true" />
              <span>
                {cfStress?.cashflow_provided
                  ? "Cập nhật dòng tiền"
                  : "Nhập hồ sơ dòng tiền"}
              </span>
            </button>
          </div>

          {renderCashflowBody()}
        </section>
      )}

      {/* 4. OPPORTUNITY COST COMPARISON */}
      {!isScamBlock && report.opportunity_cost_comparison.length > 0 && (
        <section className="va-section" aria-labelledby="va-compare-heading">
          <div className="va-section-head">
            <h2
              id="va-compare-heading"
              tabIndex={-1}
              className="va-section-heading"
            >
              So sánh với các cách dùng vốn và thời gian khác
            </h2>
            <p className="va-section-sub">
              Đặt mức lãi ước tính mỗi tháng, rủi ro giảm vốn và quỹ giờ của phương
              án cạnh các lựa chọn phổ biến.
            </p>
          </div>

          {/* Desktop / Tablet clean table */}
          <div className="va-compare-table-wrap">
            <table className="va-compare-table">
              <thead>
                <tr>
                  <th scope="col">Phương án</th>
                  <th scope="col" className="is-num">
                    Lãi / thu nhập ước tính (đ/tháng)
                  </th>
                  <th scope="col" className="is-num">
                    Mức lỗ ngưỡng 95%
                  </th>
                  <th scope="col" className="is-num">
                    Thời gian (giờ/tháng)
                  </th>
                </tr>
              </thead>
              <tbody>
                {report.opportunity_cost_comparison.map((row, idx) => {
                  const isPrimary = isCurrentVentureOption(row.option);
                  const lossScopeLabel = isPrimary
                    ? horizonMonths
                      ? `kỳ mô phỏng ${horizonMonths} tháng`
                      : "kỳ hạn theo mô phỏng"
                    : "mức tham khảo hệ thống";
                  return (
                    <tr
                      key={`${row.option}-${idx}`}
                      className={isPrimary ? "is-primary-row" : undefined}
                    >
                      <td>
                        <strong className="va-compare-name">
                          {formatVentureOptionLabel(row.option)}
                        </strong>
                      </td>
                      <td
                        className={`is-num ${
                          row.monthly_return_vnd < 0
                            ? "is-danger"
                            : row.monthly_return_vnd > 0
                              ? "is-positive"
                              : ""
                        }`}
                      >
                        {formatSignedVnd(row.monthly_return_vnd)}
                      </td>
                      <td className="is-num">
                        <span>{formatExactVnd(row.var_95_loss_vnd)}</span>
                        <small className="va-cell-sub">{lossScopeLabel}</small>
                      </td>
                      <td className="is-num">
                        {row.hours_per_month.toLocaleString("vi-VN")} giờ
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Mobile stacked comparison cards (zero horizontal scroll) */}
          <ul className="va-compare-cards" aria-label="Bảng so sánh các phương án">
            {report.opportunity_cost_comparison.map((row, idx) => {
              const isPrimary = isCurrentVentureOption(row.option);
              const lossScopeLabel = isPrimary
                ? horizonMonths
                  ? `kỳ mô phỏng ${horizonMonths} tháng`
                  : "kỳ hạn theo mô phỏng"
                : "mức tham khảo hệ thống";
              return (
                <li
                  key={`${row.option}-mobile-${idx}`}
                  className={`va-compare-card ${isPrimary ? "is-primary-row" : ""}`}
                >
                  <strong className="va-compare-name">
                    {formatVentureOptionLabel(row.option)}
                  </strong>
                  <dl className="va-compare-card-dl">
                    <div>
                      <dt>Lãi / thu nhập ước tính (đ/tháng)</dt>
                      <dd
                        className={`ws-num ${
                          row.monthly_return_vnd < 0
                            ? "is-danger"
                            : row.monthly_return_vnd > 0
                              ? "is-positive"
                              : ""
                        }`}
                      >
                        {formatSignedVnd(row.monthly_return_vnd)}
                      </dd>
                    </div>
                    <div>
                      <dt>Mức lỗ ngưỡng 95% ({lossScopeLabel})</dt>
                      <dd className="ws-num">
                        {formatExactVnd(row.var_95_loss_vnd)}
                      </dd>
                    </div>
                    <div>
                      <dt>Thời gian (giờ/tháng)</dt>
                      <dd className="ws-num">
                        {row.hours_per_month.toLocaleString("vi-VN")} giờ
                      </dd>
                    </div>
                  </dl>
                </li>
              );
            })}
          </ul>

          <p className="va-section-note">
            <strong>Lưu ý đơn vị và kỳ hạn:</strong> Cột “Lãi / thu nhập ước
            tính” và “Thời gian” được quy về bình quân mỗi tháng. Dữ liệu trả về
            không chứa trường kỳ hạn riêng cho từng dòng ở cột “Mức lỗ ngưỡng
            95%”
            {horizonMonths
              ? `: với phương án đang xét, số liệu tham chiếu theo kỳ mô phỏng ${horizonMonths} tháng — không phải mức lỗ mỗi tháng; các lựa chọn đối chiếu dùng mức tham khảo riêng của hệ thống.`
              : "; vì vậy cột mức lỗ chỉ nên dùng để tham khảo tương đối, không đọc như mức lỗ cùng kỳ hạn mỗi tháng."}
          </p>
        </section>
      )}

      {/* 5. AI CRITIQUE MEMO */}
      <section className="va-section" aria-labelledby="va-memo-heading">
        {!report.ai_memo && !memoBusy && !memoError ? (
          <div className="va-memo-compact">
            <div className="va-memo-compact-copy">
              <h2
                id="va-memo-heading"
                tabIndex={-1}
                className="va-memo-compact-title"
              >
                Phản biện AI
              </h2>
              <p>
                Tạo nhận xét phản biện chỉ ra điểm yếu dễ bỏ sót, điều kiện sống
                còn và việc ưu tiên trong 48 giờ từ chính số liệu báo cáo này.
              </p>
            </div>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={onGenerateMemo}
            >
              <Sparkle size={15} weight="regular" aria-hidden="true" />
              <span>Tạo bản phản biện</span>
            </button>
          </div>
        ) : (
          <>
            <div className="va-section-head va-section-head-row">
              <div>
                <h2
                  id="va-memo-heading"
                  tabIndex={-1}
                  className="va-section-heading"
                >
                  Phản biện AI
                </h2>
                <p className="va-section-sub">
                  Góc nhìn phản biện tập trung vào điểm yếu và điều kiện trước khi
                  bỏ tiền.
                </p>
              </div>
              {report.ai_memo && (
                <div className="va-memo-badges">
                  {(() => {
                    const meta = MEMO_STANCE_MAP[report.ai_memo.stance_badge] ?? {
                      label: report.ai_memo.stance_badge,
                      tone: "neutral" as BadgeTone,
                    };
                    return <StatusBadge tone={meta.tone}>{meta.label}</StatusBadge>;
                  })()}
                  {memoCached && (
                    <span className="va-inline-meta">Bản đã lưu</span>
                  )}
                </div>
              )}
            </div>

            {memoBusy ? (
              <div className="va-memo-loading" role="status">
                <span className="ws-spinner" aria-hidden="true" />
                <span>Đang tạo bản phản biện từ số liệu báo cáo...</span>
              </div>
            ) : memoError ? (
              <div className="ws-callout is-danger" role="alert">
                <WarningCircle size={18} weight="fill" aria-hidden="true" />
                <div className="ws-callout-body">
                  <strong>Chưa tạo được bản phản biện.</strong>
                  <span>{memoError}</span>
                  <div className="ws-callout-actions">
                    <button
                      type="button"
                      className="ws-btn ws-btn-secondary ws-btn-sm"
                      onClick={onGenerateMemo}
                    >
                      Thử tạo lại
                    </button>
                  </div>
                </div>
              </div>
            ) : report.ai_memo ? (
              <div className="va-memo-ready">
                {report.ai_memo.headline && (
                  <h3 className="va-memo-headline-copy">
                    {readableVentureText(report.ai_memo.headline)}
                  </h3>
                )}

                {report.ai_memo.devil_advocate_critique.length > 0 && (
                  <div className="va-block">
                    <h4 className="va-sub-heading">Điểm phản biện cần cân nhắc</h4>
                    <ul className="va-bullet-list">
                      {report.ai_memo.devil_advocate_critique.map((item, idx) => (
                        <li key={idx}>{readableVentureText(item)}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {report.ai_memo.survival_conditions.length > 0 && (
                  <div className="va-block">
                    <h4 className="va-sub-heading">
                      Điều kiện cần đạt trước khi bỏ tiền
                    </h4>
                    <ul className="va-bullet-list">
                      {report.ai_memo.survival_conditions.map((item, idx) => (
                        <li key={idx}>{readableVentureText(item)}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {report.ai_memo.next_48h_action && (
                  <div className="ws-callout is-accent">
                    <Info size={17} weight="fill" aria-hidden="true" />
                    <div className="ws-callout-body">
                      <strong>Việc ưu tiên trong 48 giờ tới</strong>
                      <span>
                        {readableVentureText(report.ai_memo.next_48h_action)}
                      </span>
                    </div>
                  </div>
                )}

                {report.ai_memo.cashflow_verdict_note && (
                  <p className="va-memo-cashflow-note">
                    <strong>Ghi chú tiền sinh hoạt:</strong>{" "}
                    {readableVentureText(report.ai_memo.cashflow_verdict_note)}
                  </p>
                )}

                <p className="va-section-note">
                  {readableVentureText(report.ai_memo.disclaimer) ||
                    "Nội dung phản biện dựa trên số liệu ước tính của báo cáo và không thay thế quyết định tài chính cá nhân."}
                </p>
              </div>
            ) : null}
          </>
        )}
      </section>

      {/* 6. ASSUMPTIONS, DATA SOURCES & CALCULATION DETAILS */}
      <section className="va-section" aria-labelledby="va-assumptions-heading">
        <div className="va-section-head">
          <h2
            id="va-assumptions-heading"
            tabIndex={-1}
            className="va-section-heading"
          >
            {isScamBlock
              ? "Thông tin đầu vào và nguồn dữ liệu"
              : "Giả định, nguồn dữ liệu và chi tiết tính toán"}
          </h2>
          <p className="va-section-sub">
            Kiểm tra lại thông tin bạn đã cung cấp, tham số chuẩn ngành được bổ
            sung và bảng chi tiết kinh tế đơn vị.
          </p>
        </div>

        <dl className="va-kv-list">
          <div className="va-kv-row">
            <dt>Vốn dự định đầu tư</dt>
            <dd className="ws-num">
              {inputSnapshot
                ? formatVnd(inputSnapshot.capital_vnd)
                : "Chưa có bản ghi thông tin đầu vào"}
            </dd>
          </div>
          <div className="va-kv-row">
            <dt>Thời gian vận hành dự kiến</dt>
            <dd className="ws-num">
              {inputSnapshot
                ? `${inputSnapshot.weekly_hours} giờ / tuần`
                : "Chưa có bản ghi"}
            </dd>
          </div>
          <div className="va-kv-row">
            <dt>Loại hình kinh doanh</dt>
            <dd>{archetypeLabel}</dd>
          </div>
          <div className="va-kv-row">
            <dt>Nhóm kinh doanh tham khảo</dt>
            <dd>
              {report.ml_classification?.sub_category_label ?? "Chưa xác định"}
            </dd>
          </div>
          <div className="va-kv-row">
            <dt>Nguồn dữ liệu sử dụng</dt>
            <dd>
              {formatDataTierLabel(report.market_intelligence?.data_tier_used)}
            </dd>
          </div>
          {(lifecycleLabel ||
            typeof report.market_intelligence?.crowding_score === "number") && (
            <div className="va-kv-row">
              <dt>Bối cảnh cạnh tranh ngành</dt>
              <dd className="ws-num">
                {[
                  lifecycleLabel,
                  typeof report.market_intelligence?.crowding_score === "number"
                    ? `Mức cạnh tranh ${Math.round(report.market_intelligence.crowding_score)}/100`
                    : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </dd>
            </div>
          )}
          {typeof report.market_intelligence?.min_viable_capex_vnd ===
            "number" && (
            <div className="va-kv-row">
              <dt>Ngưỡng vốn tối thiểu tham khảo của nhóm ngành</dt>
              <dd className="ws-num">
                {formatExactVnd(report.market_intelligence.min_viable_capex_vnd)}
              </dd>
            </div>
          )}
        </dl>

        <div className="va-disclosures-stack">
          {inputSnapshot?.idea_text && (
            <details className="va-disclosure">
              <summary>Mô tả phương án đã nhập</summary>
              <div className="va-disclosure-body">
                <p className="va-idea-quote">{inputSnapshot.idea_text}</p>
              </div>
            </details>
          )}

          {resolvedParams.length > 0 && (
            <details className="va-disclosure">
              <summary>
                Tham số dùng để tính ({resolvedParams.length} mục)
              </summary>
              <div className="va-disclosure-body">
                <dl className="va-kv-list">
                  {resolvedParams.map(([key, val]) => {
                    const isAssumed = isAssumedParameter(key, assumedParams);
                    const assumedNote = isAssumed
                      ? getAssumedParameterNote(key, assumedParams)
                      : null;
                    const labelMeta = unitEconLabels[key];
                    return (
                      <div key={key} className="va-kv-row">
                        <dt>
                          <span>{labelMeta?.label ?? key}</span>
                          <span
                            className={`va-source-tag ${
                              isAssumed ? "is-assumed" : "is-user"
                            }`}
                          >
                            {isAssumed
                              ? "Ước tính chuẩn ngành"
                              : "Từ thông tin của bạn"}
                          </span>
                          {assumedNote && (
                            <span className="va-param-note">
                              {readableVentureText(assumedNote)}
                            </span>
                          )}
                        </dt>
                        <dd className="ws-num">
                          {labelMeta
                            ? formatMetricValue(val, labelMeta.unit)
                            : val.toLocaleString("vi-VN")}
                        </dd>
                      </div>
                    );
                  })}
                </dl>
              </div>
            </details>
          )}

          {!isScamBlock && unitEconEntries.length > 0 && (
            <details className="va-disclosure">
              <summary>
                Chi tiết chi phí &amp; lợi nhuận từng đơn vị (
                {unitEconEntries.length} mục)
              </summary>
              <div className="va-disclosure-body">
                <dl className="va-kv-list">
                  {unitEconEntries.map(([key, val]) => {
                    const meta = unitEconLabels[key];
                    return (
                      <div key={key} className="va-kv-row">
                        <dt>{meta?.label ?? key}</dt>
                        <dd className="ws-num">
                          {meta
                            ? formatMetricValue(val, meta.unit)
                            : String(val ?? "Chưa xác định")}
                        </dd>
                      </div>
                    );
                  })}
                </dl>
              </div>
            </details>
          )}

          {hasMarketSignalsDetail && (
            <details className="va-disclosure">
              <summary>Tín hiệu thị trường và xác minh đối tác</summary>
              <div className="va-disclosure-body">
                {counterpartyVer && (
                  <div className="va-counterparty-detail">
                    <h4 className="va-sub-heading">
                      Xác minh đối tác
                      {counterpartyVer.company_name
                        ? ` — ${counterpartyVer.company_name}`
                        : ""}
                    </h4>
                    <dl className="va-kv-list">
                      {counterpartyVer.tax_id && (
                        <div className="va-kv-row">
                          <dt>Mã số thuế</dt>
                          <dd className="ws-num">{counterpartyVer.tax_id}</dd>
                        </div>
                      )}
                      {counterpartyVer.company_status && (
                        <div className="va-kv-row">
                          <dt>Tình trạng doanh nghiệp</dt>
                          <dd>{counterpartyVer.company_status}</dd>
                        </div>
                      )}
                      {counterpartyVer.summary && (
                        <div className="va-kv-row">
                          <dt>Tóm tắt xác minh</dt>
                          <dd>{readableVentureText(counterpartyVer.summary)}</dd>
                        </div>
                      )}
                    </dl>
                    {counterpartyVer.sources &&
                      counterpartyVer.sources.length > 0 && (
                        <ul className="va-source-links">
                          {counterpartyVer.sources.map((src, idx) => {
                            const href = safeUrl(src);
                            if (!href) return null;
                            return (
                              <li key={idx}>
                                <a
                                  href={href}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="wa-source-link"
                                >
                                  <span>{href}</span>
                                  <ArrowSquareOut
                                    size={14}
                                    weight="regular"
                                    aria-hidden="true"
                                  />
                                </a>
                              </li>
                            );
                          })}
                        </ul>
                      )}
                  </div>
                )}

                {liveMarketSummary && (
                  <div className="va-market-summary">
                    <h4 className="va-sub-heading">Ghi chú thị trường trực tuyến</h4>
                    <p>{readableVentureText(liveMarketSummary)}</p>
                  </div>
                )}

                {marketNotes.length > 0 && (
                  <div className="va-market-notes">
                    <h4 className="va-sub-heading">Ghi chú chuẩn ngành</h4>
                    <ul className="va-bullet-list">
                      {marketNotes.map((note, idx) => (
                        <li key={idx}>{readableVentureText(note)}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </details>
          )}
        </div>
      </section>
    </div>
  );
}

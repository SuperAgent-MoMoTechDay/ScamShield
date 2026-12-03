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
  VentureAssumptionAdjustments,
  VentureClarificationAnswer,
  VentureExploratoryOffer,
  VentureReport,
  VentureUserOverrides,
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
  busy?: boolean;
  memoBusy: boolean;
  memoError: string | null;
  memoCached: boolean;
  onSubmitClarificationAnswers?: (answers: VentureClarificationAnswer[]) => void;
  onSelectExploratoryOffer?: (offer: VentureExploratoryOffer) => void;
  onRecalculateWithAssumptions?: (
    overridesPatch: VentureUserOverrides,
    adjustmentsPatch: VentureAssumptionAdjustments
  ) => void;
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
    headline: "Có thể triển khai nếu giữ đúng ngưỡng hòa vốn và điều kiện dừng",
    summary:
      "Kết quả ước tính khả quan theo thông tin đã nhập. Vẫn nên chạy phép thử nhỏ, ghi nhận chỉ số thực tế và kiểm soát chi phí phát sinh.",
  },
  INSUFFICIENT_DATA: {
    tone: "warning",
    badge: "Phân tích khám phá",
    headline: "Các hướng đáng thử và điều kiện để có lãi",
    summary:
      "So sánh hướng kinh doanh và chạy phép thử nhỏ; bạn có thể bổ sung số để tinh chỉnh sau báo cáo.",
  },
};

const PROVENANCE_LABELS: Record<string, { label: string; cls: string }> = {
  user_stated: { label: "Người dùng nêu", cls: "is-user" },
  user_confirmed: { label: "Người dùng xác nhận", cls: "is-user" },
  inferred: { label: "Suy luận", cls: "is-assumed" },
  reference: { label: "Nguồn tham khảo", cls: "is-user" },
  unknown: { label: "Chưa biết", cls: "is-unknown" },
};

const SEARCH_STATUS_LABELS: Record<string, { label: string; tone: BadgeTone }> = {
  ok: { label: "Đã có nguồn tham khảo", tone: "positive" },
  partial: { label: "Có một phần nguồn tham khảo", tone: "warning" },
  unavailable: { label: "Chưa tìm thấy nguồn phù hợp", tone: "warning" },
  skipped: { label: "Chưa cần tra cứu ngoài", tone: "neutral" },
};

const VERIFICATION_LEVEL_META: Record<string, { label: string; tone: BadgeTone }> = {
  corroborated: { label: "Có bằng chứng tra cứu & đối khớp liên kết", tone: "positive" },
  provider_evidenced_unmatched_url: {
    label: "Có tín hiệu tra cứu, chưa đối khớp nội dung liên kết",
    tone: "warning",
  },
  unverified_json_only: {
    label: "Nguồn tham khảo chưa xác thực",
    tone: "warning",
  },
  internal_curated: { label: "Biểu phí tham khảo nội bộ", tone: "neutral" },
};

const FRESHNESS_LABELS: Record<string, string> = {
  fresh: "Còn trong hạn tham khảo",
  missing_date: "Thiếu ngày nguồn — chỉ để khám phá, chưa coi là báo giá hiện hành",
  stale_for_pricing: "Nguồn cũ hơn hạn báo giá — cần kiểm tra lại giá hiện hành",
};

function stripTechnicalPolicySuffix(text: string | null | undefined): string {
  const raw = (text ?? "").trim();
  if (!raw) return "";
  return raw
    .replace(/\s*[—–-]\s*không dùng tỷ lệ % vốn cố định[^.]*\.?/gi, "")
    .replace(/\s*[—–-]\s*hệ thống không mặc định một tỷ lệ % vốn cố định[^.]*\.?/gi, "")
    .replace(/\s*không dùng tỷ lệ % vốn cố định[^.]*\.?/gi, "")
    .trim();
}

function parseQuickNumeric(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const cleaned = Number(trimmed.replace(/\./g, "").replace(/,/g, "."));
  return Number.isFinite(cleaned) && cleaned >= 0 ? cleaned : null;
}

function formatQuickCurrency(raw: string): string {
  const digits = raw.replace(/[^\d]/g, "");
  if (!digits) return "";
  return Number(digits).toLocaleString("vi-VN");
}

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
  busy = false,
  memoBusy,
  memoError,
  memoCached,
  onSubmitClarificationAnswers,
  onSelectExploratoryOffer,
  onRecalculateWithAssumptions,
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

  const getStickyHeaderOffset = () => {
    const tocWrap = document.querySelector(".va-toc-wrap");
    if (tocWrap) {
      const rect = tocWrap.getBoundingClientRect();
      return Math.max(108, Math.ceil(rect.bottom) + 14);
    }
    const topbar = document.querySelector(".ws-topbar");
    if (topbar) {
      return Math.max(72, Math.ceil(topbar.getBoundingClientRect().bottom) + 16);
    }
    return 118;
  };

  const scrollElementBelowSticky = (el: HTMLElement) => {
    const offset = getStickyHeaderOffset();
    const top = window.scrollY + el.getBoundingClientRect().top - offset;
    window.scrollTo({
      top: Math.max(0, top),
      behavior: prefersReducedMotion() ? "auto" : "smooth",
    });
  };

  const jumpToSection = (sectionId: string) => {
    if (sectionId === "va-summary-heading") {
      const headerEl = document.querySelector<HTMLElement>(".va-report-header");
      if (headerEl) {
        setActiveSectionId(sectionId);
        const topbar = document.querySelector(".ws-topbar");
        const topOffset = topbar ? Math.ceil(topbar.getBoundingClientRect().bottom) + 12 : 68;
        const targetY = Math.max(0, window.scrollY + headerEl.getBoundingClientRect().top - topOffset);
        window.scrollTo({
          top: targetY,
          behavior: prefersReducedMotion() ? "auto" : "smooth",
        });
        summaryHeadingRef.current?.focus({ preventScroll: true });
        return;
      }
    }
    const target = document.getElementById(sectionId);
    if (!target) return;
    setActiveSectionId(sectionId);
    scrollElementBelowSticky(target);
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
      ? `${report.validation_experiment?.trial_budget_is_lower_bound ? "Ít nhất " : ""}${formatExactVnd(playbook.max_test_budget_vnd)}`
      : "Chưa cần chi nhập hàng";

  const summaryTestBudgetSub = (() => {
    const cleanBasis = stripTechnicalPolicySuffix(playbook?.budget_basis);
    if (cleanBasis) {
      return cleanBasis;
    }
    if (typeof playbook?.max_test_budget_vnd !== "number") {
      return "Ưu tiên khảo sát giá nhập và nhu cầu với chi phí 0 ₫ trước khi nhập lô";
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
    return "Tính theo quy mô phép thử nhỏ nhất và ràng buộc hiện có";
  })();

  // 7-Step structured blocks
  const ideaUnderstanding = report.idea_understanding ?? null;
  const clarification = report.clarification ?? null;
  const marketRef =
    report.market_reference ??
    report.market_intelligence?.external_search_snapshot ??
    null;
  const econ = report.economic_analysis ?? null;
  const hasMarketOverview = Boolean(marketRef?.market_overview?.length || marketRef?.options?.length);
  const resourceFit = report.resource_fit ?? null;
  const decisionSummary = report.decision_summary ?? null;
  const experiment = report.validation_experiment ?? null;
  const exploratoryOffers = marketRef?.exploratory_offers ?? [];
  const diagnostics = report.diagnostics ?? null;
  const hasVar95Simulation = Boolean(
    mc && cfStress?.has_var95_simulation !== false
  );
  const pricingUnitLabel = econ?.unit_economics.pricing_unit || "sản phẩm";

  // Clarification draft answers state (reset whenever active questions change)
  const questionKey = useMemo(
    () => (clarification?.questions ?? []).map((q) => q.question_id).join("|"),
    [clarification?.questions]
  );
  const [clarValues, setClarValues] = useState<Record<string, string>>({});
  const [clarUnknowns, setClarUnknowns] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setClarValues({});
    setClarUnknowns({});
  }, [questionKey]);

  // Quick assumption recalculation state (Step 5: change 1 assumption and see impact)
  const editableAssumptions = econ?.editable_assumptions;
  const [adjUnitCost, setAdjUnitCost] = useState("");
  const [adjPrice, setAdjPrice] = useState("");
  const [adjFixed, setAdjFixed] = useState("");
  const [adjFeePct, setAdjFeePct] = useState("");
  const [adjMonthlyUnits, setAdjMonthlyUnits] = useState("");
  const [adjMinutesPerOrder, setAdjMinutesPerOrder] = useState("");
  const [extraAdjustments, setExtraAdjustments] = useState<Record<string, string>>({});
  const extraFields = [
    ["material_cost_per_unit_vnd", "Nguyên liệu mỗi sản phẩm (₫)"],
    ["waste_rate_pct", "Hao hụt nguyên liệu (%)"],
    ["production_minutes_per_unit", "Sản xuất mỗi sản phẩm (phút)"],
    ["owner_hourly_rate_vnd", "Tiền công mục tiêu mỗi giờ (₫)"],
    ["packaging_cost_per_unit_vnd", "Bao bì mỗi sản phẩm (₫)"],
    ["outbound_shipping_per_unit_vnd", "Ship người bán chịu mỗi đơn (₫)"],
    ["inbound_shipping_per_unit_vnd", "Ship đầu vào mỗi sản phẩm (₫)"],
    ["marketing_cost_per_unit_vnd", "Tìm khách mỗi đơn (₫)"],
    ["return_rate_pct", "Đổi trả (%)"],
    ["return_handling_cost_vnd", "Thiệt hại mỗi lần đổi trả (₫)"],
    ["initial_batch_units", "Số sản phẩm lô đầu / lô mẫu"],
    ["sunk_equipment_capex_vnd", "Dụng cụ/thiết bị ban đầu (₫)"],
    ["deposit_vnd", "Tiền cọc (₫)"],
    ["payout_delay_days", "Chờ nhận tiền (ngày)"],
  ];

  useEffect(() => {
    if (!editableAssumptions) return;
    setExtraAdjustments(Object.fromEntries(Object.entries(editableAssumptions).map(([key, value]) => [key, value == null ? "" : String(value)])));
    setAdjUnitCost(
      editableAssumptions.unit_cost_vnd != null
        ? formatQuickCurrency(String(Math.round(editableAssumptions.unit_cost_vnd)))
        : ""
    );
    setAdjPrice(
      editableAssumptions.expected_price_vnd != null
        ? formatQuickCurrency(String(Math.round(editableAssumptions.expected_price_vnd)))
        : ""
    );
    setAdjFixed(
      editableAssumptions.monthly_fixed_rent_vnd != null
        ? formatQuickCurrency(String(Math.round(editableAssumptions.monthly_fixed_rent_vnd)))
        : ""
    );
    setAdjFeePct(
      editableAssumptions.selling_fee_pct != null
        ? String(editableAssumptions.selling_fee_pct)
        : ""
    );
    setAdjMonthlyUnits(
      editableAssumptions.expected_monthly_units != null
        ? String(editableAssumptions.expected_monthly_units)
        : ""
    );
    setAdjMinutesPerOrder(
      editableAssumptions.minutes_per_order != null
        ? String(editableAssumptions.minutes_per_order)
        : ""
    );
  }, [editableAssumptions]);

  const handleSubmitClarification = () => {
    if (!clarification || !onSubmitClarificationAnswers || busy) return;
    const outgoing: VentureClarificationAnswer[] = clarification.questions.map((q) => {
      const markedUnknown = Boolean(clarUnknowns[q.field_path]);
      const raw = (clarValues[q.field_path] ?? "").trim();
      if (markedUnknown || !raw) {
        return {
          question_id: q.question_id,
          field_path: q.field_path,
          label: q.label,
          value: null,
          is_unknown: true,
        };
      }
      if (q.input_type === "currency_vnd" || q.input_type === "number" || q.input_type === "percentage") {
        const num = parseQuickNumeric(raw);
        return {
          question_id: q.question_id,
          field_path: q.field_path,
          label: q.label,
          value: num,
          is_unknown: num === null,
        };
      }
      return {
        question_id: q.question_id,
        field_path: q.field_path,
        label: q.label,
        value: raw,
        is_unknown: false,
      };
    });
    onSubmitClarificationAnswers(outgoing);
  };

  const handleRecalculateAssumptions = () => {
    if (!onRecalculateWithAssumptions || busy) return;
    const ovPatch: VentureUserOverrides = {
      unit_cost_vnd: parseQuickNumeric(adjUnitCost),
      expected_price_vnd: parseQuickNumeric(adjPrice),
      monthly_fixed_rent_vnd: parseQuickNumeric(adjFixed),
      expected_monthly_units: parseQuickNumeric(adjMonthlyUnits),
    };
    const adjPatch: VentureAssumptionAdjustments = {
      selling_fee_pct: parseQuickNumeric(adjFeePct),
      minutes_per_order: parseQuickNumeric(adjMinutesPerOrder),
    };
    for (const [key] of extraFields) {
      const value = parseQuickNumeric(extraAdjustments[key] || "");
      if (value == null) continue;
      if (key === "sunk_equipment_capex_vnd") ovPatch.sunk_equipment_capex_vnd = value;
      else (adjPatch as Record<string, number | null>)[key] = value;
    }
    for (const patch of [ovPatch, adjPatch]) {
      for (const key of Object.keys(patch)) {
        if ((patch as Record<string, number | null>)[key] === (editableAssumptions?.[key] ?? null)) {
          delete (patch as Record<string, number | null>)[key];
        }
      }
    }
    onRecalculateWithAssumptions(ovPatch, adjPatch);
  };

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
      hasVar95Simulation &&
      typeof cfStress.worst_case_runway_months_at_var95 === "number" &&
      cfStress.worst_case_runway_months_at_var95 < minReserve;
    const isShockRunwayLow =
      !hasVar95Simulation &&
      typeof cfStress.expense_shock_15pct_runway_months === "number" &&
      cfStress.expense_shock_15pct_runway_months < minReserve;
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
          {typeof cfStress.liquidity_before_invest_vnd === "number" && (
            <div className="va-kv-row">
              <dt>Tiền sẵn có trước khi bỏ vốn</dt>
              <dd className="ws-num">
                {formatExactVnd(cfStress.liquidity_before_invest_vnd)}
              </dd>
            </div>
          )}
          {typeof cfStress.remaining_liquidity_after_invest_vnd === "number" && (
            <div className="va-kv-row">
              <dt>Tiền sẵn có còn lại sau khi bỏ toàn bộ vốn dự định</dt>
              <dd className={`ws-num ${isRemainingNegative ? "is-danger" : ""}`}>
                {formatExactVnd(cfStress.remaining_liquidity_after_invest_vnd)}
              </dd>
            </div>
          )}
          {typeof cfStress.post_invest_runway_months === "number" && (
            <div className="va-kv-row">
              <dt>Quỹ dự phòng sinh hoạt sau bỏ vốn</dt>
              <dd className={`ws-num ${isRunwayLow ? "is-warning" : ""}`}>
                {formatRunwayMonths(cfStress.post_invest_runway_months)}
              </dd>
            </div>
          )}
          {hasVar95Simulation &&
            typeof cfStress.worst_case_runway_months_at_var95 === "number" && (
              <div className="va-kv-row">
                <dt>Quỹ dự phòng nếu gặp mức lỗ ngưỡng 95% (chi phí +15%)</dt>
                <dd className={`ws-num ${isWorstRunwayLow ? "is-danger" : ""}`}>
                  {formatRunwayMonths(cfStress.worst_case_runway_months_at_var95)}
                </dd>
              </div>
            )}
          {!hasVar95Simulation &&
            typeof cfStress.expense_shock_15pct_runway_months === "number" && (
              <div className="va-kv-row">
                <dt>
                  <span>Quỹ dự phòng nếu chi phí sinh hoạt tăng 15%</span>
                  <span className="va-param-note">
                    Kịch bản giả định chi tiêu tăng, không phải mô phỏng xác suất
                  </span>
                </dt>
                <dd className={`ws-num ${isShockRunwayLow ? "is-warning" : ""}`}>
                  {formatRunwayMonths(cfStress.expense_shock_15pct_runway_months)}
                </dd>
              </div>
            )}
          {typeof cfStress.monthly_essential_outflow_vnd === "number" && (
            <div className="va-kv-row">
              <dt>Chi phí sinh hoạt thiết yếu + trả nợ / tháng</dt>
              <dd className="ws-num">
                {formatExactVnd(cfStress.monthly_essential_outflow_vnd)}
              </dd>
            </div>
          )}
          {hasVar95Simulation &&
            typeof cfStress.recoverable_capital_after_var95_vnd === "number" && (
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
      className={`va-report ${isDirtyAfterReport ? "is-stale" : ""} ${busy ? "is-updating" : ""}`}
      aria-busy={busy || undefined}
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
              {!isScamBlock && decisionSummary?.headline ? decisionSummary.headline : verdictMeta.headline}
            </h2>
            <p className="va-summary-desc">{!isScamBlock && decisionSummary?.headline ? decisionSummary.current_actionable_decision : verdictMeta.summary}</p>
          </div>

          {typeof report.risk_score === "number" &&
            Number.isFinite(report.risk_score) && (
              <aside
                className="va-risk-score-note"
                aria-label="Điểm rủi ro tổng hợp"
              >
                <span className="va-risk-score-label">Điểm rủi ro tổng hợp</span>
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
        ) : mc ? (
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
                <strong className={`va-kpi-value ws-num ${lossToneClass}`}>
                  {formatDecimalVi(mc.prob_loss_pct)}%
                </strong>
                <span className="va-kpi-sub">
                  Trong mô phỏng {mc.horizon_months} tháng (
                  {mc.n_simulations.toLocaleString("vi-VN")} lần tính thử)
                </span>
              </div>

              <div className="va-kpi-cell">
                <span className="va-kpi-label">{medianLabel}</span>
                <strong className={`va-kpi-value ws-num ${medianToneClass}`}>
                  {formatSignedVnd(mc.p50_net_profit_vnd)}
                </strong>
                <span className="va-kpi-sub">
                  Trong {mc.horizon_months} tháng · mức ở giữa các lần tính thử
                </span>
              </div>
            </div>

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
          </>
        ) : (
          (() => {
            const groundedKpis: Array<{
              key: string;
              label: string;
              value: string;
              sub: string;
              tone?: string;
              primary?: boolean;
            }> = [];

            if (econ?.unit_economics.contribution_margin_per_unit_vnd != null) {
              const cm = econ.unit_economics.contribution_margin_per_unit_vnd;
              groundedKpis.push({
                key: "cm",
                primary: true,
                label:
                  econ.unit_economics.margin_label ||
                  (econ.unit_economics.is_upper_bound_due_to_unknown_costs
                    ? `Biên tạm tính mỗi ${pricingUnitLabel} (chưa trừ hết chi phí)`
                    : `Lãi đóng góp mỗi ${pricingUnitLabel}`),
                value: formatSignedVnd(cm),
                tone: cm <= 0 ? "is-danger" : "is-positive",
                sub:
                  econ.unit_economics.contribution_margin_pct != null
                    ? `${formatDecimalVi(econ.unit_economics.contribution_margin_pct)}% giá bán${
                        econ.unit_economics.is_upper_bound_due_to_unknown_costs
                          ? " · còn chi phí chưa khai báo"
                          : ""
                      }`
                    : `Tính trên mỗi ${pricingUnitLabel}`,
              });
            }

            if (econ?.thresholds.breakeven_units_per_month != null) {
              groundedKpis.push({
                key: "be",
                label:
                  econ.thresholds.breakeven_label ||
                  (econ.thresholds.is_conditional_due_to_unknown_costs
                    ? "Số đơn hòa vốn tối thiểu (theo chi phí đã biết)"
                    : "Ngưỡng hòa vốn mỗi tháng"),
                value: `${econ.thresholds.breakeven_units_per_month.toLocaleString("vi-VN")} đơn/tháng`,
                sub:
                  econ.thresholds.breakeven_revenue_per_month_vnd != null
                    ? `Doanh thu ~${formatExactVnd(econ.thresholds.breakeven_revenue_per_month_vnd)}/tháng`
                    : econ.thresholds.breakeven_note,
              });
            } else if (econ?.thresholds.max_viable_unit_cost_vnd != null) {
              groundedKpis.push({
                key: "max-cost",
                label:
                  econ.thresholds.max_viable_unit_cost_label ||
                  `Trần giá nhập mỗi ${pricingUnitLabel}`,
                value: `≤ ${formatExactVnd(econ.thresholds.max_viable_unit_cost_vnd)}`,
                sub: econ.thresholds.is_conditional_due_to_unknown_costs
                  ? "Mức trần trước các chi phí chưa khai báo"
                  : "Theo giá bán và chi phí đã nhập",
              });
            } else if (econ?.thresholds.min_viable_selling_price_vnd != null) {
              groundedKpis.push({
                key: "min-price",
                label:
                  econ.thresholds.min_viable_selling_price_label ||
                  `Sàn giá bán mỗi ${pricingUnitLabel}`,
                value: `≥ ${formatExactVnd(econ.thresholds.min_viable_selling_price_vnd)}`,
                sub: econ.thresholds.is_conditional_due_to_unknown_costs
                  ? "Mức sàn theo chi phí đã biết"
                  : "Theo giá nhập và chi phí đã nhập",
              });
            }

            if (typeof playbook?.max_test_budget_vnd === "number") {
              groundedKpis.push({
                key: "trial-budget",
                label: report.validation_experiment?.trial_budget_is_lower_bound ? "Phần chi phép thử đã biết" : "Chi phí phép thử đề xuất",
                value: summaryTestBudgetText,
                sub: summaryTestBudgetSub,
              });
            }

            if (groundedKpis.length === 0) {
              return (
                <div className="va-progress-facts">
                  {decisionSummary?.known_useful_facts &&
                    decisionSummary.known_useful_facts.length > 0 && (
                      <div className="va-facts-block">
                        <strong>Đã nắm được:</strong>
                        <ul className="va-bullet-list va-compact-list">
                          {decisionSummary.known_useful_facts.map((fact, idx) => (
                            <li key={idx}>{fact}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  {decisionSummary?.current_actionable_decision && !decisionSummary.headline && (
                    <p className="va-progress-decision">
                      <strong>Quyết định hiện tại:</strong>{" "}
                      {decisionSummary.current_actionable_decision}
                    </p>
                  )}
                </div>
              );
            }

            return (
              <div
                className="va-kpi-strip"
                style={{
                  gridTemplateColumns:
                    groundedKpis.length === 1
                      ? "minmax(0, 1fr)"
                      : groundedKpis.length === 2
                        ? "repeat(2, minmax(0, 1fr))"
                        : undefined,
                }}
              >
                {groundedKpis.map((kpi) => (
                  <div
                    key={kpi.key}
                    className={`va-kpi-cell ${kpi.primary ? "is-primary-kpi" : ""}`}
                  >
                    <span className="va-kpi-label">{kpi.label}</span>
                    <strong className={`va-kpi-value ws-num ${kpi.tone ?? ""}`}>
                      {kpi.value}
                    </strong>
                    <span className="va-kpi-sub">{kpi.sub}</span>
                  </div>
                ))}
              </div>
            );
          })()
        )}

        {/* Step 7: 3 Core Decision Questions — dedicated narrative layout (never 0px dt!) */}
        {!isScamBlock && decisionSummary && (
          <dl className="va-narrative-list va-decision-answers">
            <div className="va-narrative-item">
              <dt>Cần đạt điều kiện gì để phương án khả thi?</dt>
              <dd>
                <ul className="va-bullet-list va-compact-list">
                  {decisionSummary.viability_conditions.map((cond, idx) => (
                    <li key={idx}>{cond}</li>
                  ))}
                </ul>
              </dd>
            </div>
            <div className="va-narrative-item">
              <dt>Giả định nào ảnh hưởng lớn nhất?</dt>
              <dd>
                <strong>{decisionSummary.highest_impact_assumption.label}:</strong>{" "}
                {decisionSummary.highest_impact_assumption.reason}
              </dd>
            </div>
            <div className="va-narrative-item">
              <dt>Nên đo hoặc thử gì trước khi bỏ thêm vốn?</dt>
              <dd>{decisionSummary.pre_capital_measurement}</dd>
            </div>
          </dl>
        )}

        <div className="va-action-jump-row">
          <button
            type="button"
            className={`ws-btn ${isScamBlock ? "ws-btn-danger" : "ws-btn-primary"}`}
            onClick={() => jumpToSection(isScamBlock ? "va-actions-heading" : hasMarketOverview ? "va-market-heading" : "va-finance-heading")}
          >
            <span>{isScamBlock ? "Xem bằng chứng & cách bảo vệ" : hasMarketOverview ? "Xem thị trường và hướng đáng thử" : "Xem chi phí và lời/lỗ"}</span>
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

      {!isScamBlock && marketRef && hasMarketOverview && (
        <section className="va-section" aria-labelledby="va-market-heading">
          <div className="va-section-head">
            <h2 id="va-market-heading" tabIndex={-1} className="va-section-heading">Thị trường, ngách và hướng đáng thử</h2>
            <p className="va-section-sub">Nhận định có nguồn và giả thuyết khám phá được ghi riêng. Listing không chứng minh nhu cầu hay doanh số.</p>
          </div>
          <dl className="va-narrative-list">
            {(marketRef.market_overview ?? []).map((claim, i) => (
              <div key={i} className="va-narrative-item">
                <dt>{claim.topic || "Nhận định thị trường"}</dt>
                <dd>{claim.text} <small className="va-param-note">{claim.is_inference ? "Suy luận cần kiểm chứng" : "Tham khảo có nguồn"}</small>
                  {claim.source_ids.map(id => {
                    const source = marketRef.sources?.find(src => src.source_id === id);
                    const href = source && safeUrl(source.url);
                    return href ? <a key={id} className="va-source-link" href={href} target="_blank" rel="noreferrer"> [{id}]</a> : null;
                  })}
                </dd>
              </div>
            ))}
          </dl>
          <div className="va-market-options">
            {(marketRef.options ?? []).map((option, i) => (
              <article key={i} className="va-sub-block">
                <h3 className="va-sub-heading">{option.title}</h3>
                <p>{option.description}</p>
                <p className="va-section-note"><strong>Kinh tế cần kiểm chứng:</strong> {option.economics}</p>
                <span className="va-param-note">Hướng đề xuất có điều kiện; chưa phải lựa chọn của bạn.</span>
                {onSubmitClarificationAnswers && option.production_mode !== "unknown" && (
                  <button type="button" className="ws-btn ws-btn-secondary ws-btn-sm" disabled={busy}
                    onClick={() => onSubmitClarificationAnswers([
                      {field_path: "production_mode", value: option.production_mode, label: "Cách thực hiện"},
                      ...(option.fulfillment_mode ? [{field_path: "fulfillment_mode", value: option.fulfillment_mode, label: "Cách nhận đơn"}] : []),
                    ])}>
                    Chọn hướng để tinh chỉnh
                  </button>
                )}
              </article>
            ))}
          </div>
          {marketRef.limitations?.length ? <p className="va-section-note">{marketRef.limitations.join(" ")}</p> : null}
        </section>
      )}

      {/* 3. FINANCIAL OUTCOME & PERSONAL CASHFLOW */}
      {!isScamBlock && (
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

          {/* 3.0 Traceable Unit Economics, Thresholds, Profit/Cashflow/Inventory & Quick Recalc (Step 5) */}
          {econ && (
            <div className="va-block va-econ-v2-block">
              <div className="va-block-head">
                <h3 className="va-sub-heading">
                  Kinh tế từng {pricingUnitLabel} &amp; Ngưỡng khả thi
                </h3>
                <span className="va-inline-meta">{econ.selling_fee_note}</span>
              </div>

              {econ.cost_lines && (
                <dl className="va-kv-list va-cost-lines">
                  {econ.cost_lines.map(line => (
                    <div className="va-kv-row" key={line.key}>
                      <dt>{line.label}<small className="va-param-note">{line.source}</small></dt>
                      <dd className="ws-num">{line.value == null ? "Chưa biết" : line.unit === "%" ? `${formatDecimalVi(line.value)}%` : formatExactVnd(line.value)}<small className="va-param-note">{line.status === "unknown" ? "Chưa đưa vào phép tính" : PROVENANCE_LABELS[line.status]?.label || "Tính từ dữ liệu đã khai báo"}</small></dd>
                    </div>
                  ))}
                </dl>
              )}
              {econ.production_mode === "self_produced" && econ.production && (
                <div className="va-sub-block">
                  <h3 className="va-sub-heading">Công làm và công suất</h3>
                  <dl className="va-kv-list">
                    <div className="va-kv-row"><dt>Sản xuất / xử lý đơn riêng</dt><dd>{econ.production.production_minutes_per_unit ?? "Chưa biết"} / {econ.production.handling_minutes_per_order ?? "Chưa biết"} phút</dd></div>
                    <div className="va-kv-row"><dt>Trần công suất theo quỹ giờ</dt><dd>{econ.production.monthly_capacity_units != null ? `${econ.production.monthly_capacity_units} ${pricingUnitLabel}/tháng` : econ.production.monthly_capacity_upper_bound_units != null ? `Tối đa ${econ.production.monthly_capacity_upper_bound_units} ${pricingUnitLabel}/tháng chỉ tính sản xuất; chưa trừ xử lý đơn` : "Cần đo phút làm và xử lý"}</dd></div>
                    <div className="va-kv-row"><dt>Lãi đóng góp tiền mặt mỗi {pricingUnitLabel}</dt><dd>{econ.production.cash_contribution_per_unit_vnd != null ? formatSignedVnd(econ.production.cash_contribution_per_unit_vnd) : "Chưa tính"}</dd></div>
                    <div className="va-kv-row"><dt>Sau tính công người làm</dt><dd>{econ.production.contribution_after_owner_labor_vnd != null ? formatSignedVnd(econ.production.contribution_after_owner_labor_vnd) : "Cần phút làm và tiền công/giờ"}</dd></div>
                    <div className="va-kv-row is-stacked"><dt>Cách tính công</dt><dd>{econ.production.labor_formula || "(Phút sản xuất + xử lý) × tiền công/giờ / 60"}</dd></div>
                    {econ.production.minimum_price_after_owner_labor_vnd != null && <div className="va-kv-row"><dt>Giá tối thiểu sau tính công, trước cố định</dt><dd>{formatExactVnd(econ.production.minimum_price_after_owner_labor_vnd)}</dd></div>}
                    {econ.production.breakeven_after_owner_labor_units != null && <div className="va-kv-row"><dt>Hòa vốn mỗi tháng sau tính công</dt><dd>{econ.production.breakeven_after_owner_labor_units} {pricingUnitLabel}/tháng</dd></div>}
                  </dl>
                  <p className="va-section-note">{econ.production.note} {econ.unit_economics.is_upper_bound_due_to_unknown_costs ? "Các biên còn là mức trần tạm tính vì chưa trừ đủ chi phí." : ""}</p>
                </div>
              )}
              <p className="va-section-note"><strong>Công thức:</strong> Doanh thu = giá bán × số bán. Lãi đóng góp = giá bán − biến phí mỗi đơn. Lợi nhuận hoạt động = số bán × lãi đóng góp − chi phí cố định. Hòa vốn = chi phí cố định / lãi đóng góp dương. Số chưa biết không được coi là 0; biên trước khoản chưa khai báo là mức trần tạm tính.</p>

              {(() => {
                const ue = econ.unit_economics;
                const th = econ.thresholds;
                const missingEconFields: string[] = [];
                if (ue.unit_cost_vnd == null) missingEconFields.push(`giá nhập mỗi ${pricingUnitLabel}`);
                if (ue.selling_price_vnd == null) missingEconFields.push(`giá bán dự kiến mỗi ${pricingUnitLabel}`);
                if (econ.selling_fee_pct_applied == null && econ.sales_channel !== "offline_direct") {
                  missingEconFields.push("phí bán hàng theo kênh (%)");
                }
                if (econ.financial_separation.monthly_fixed_cost_vnd == null) {
                  missingEconFields.push("chi phí cố định hàng tháng");
                }

                const hasAnyGroundedEconRow =
                  ue.unit_cost_vnd != null ||
                  ue.selling_price_vnd != null ||
                  econ.selling_fee_pct_applied != null ||
                  ue.contribution_margin_per_unit_vnd != null ||
                  th.max_viable_unit_cost_vnd != null ||
                  th.min_viable_selling_price_vnd != null ||
                  th.breakeven_units_per_month != null ||
                  th.breakeven_status === "non_positive_margin" ||
                  ue.market_price_reference_range != null ||
                  ue.wholesale_cost_reference_range != null;

                return (
                  <>
                    {hasAnyGroundedEconRow && (
                      <dl className="va-kv-list">
                        {ue.unit_cost_vnd != null && (
                          <div className="va-kv-row">
                            <dt>{econ.production_mode === "self_produced" ? "Nguyên liệu/giá vốn mỗi" : "Giá nhập mỗi"} {pricingUnitLabel}</dt>
                            <dd className="ws-num">
                              {formatExactVnd(ue.unit_cost_vnd)}
                            </dd>
                          </div>
                        )}
                        {ue.selling_price_vnd != null && (
                          <div className="va-kv-row">
                            <dt>Giá bán dự kiến mỗi {pricingUnitLabel}</dt>
                            <dd className="ws-num">
                              {formatExactVnd(ue.selling_price_vnd)}
                            </dd>
                          </div>
                        )}
                        {ue.market_price_reference_range && (
                          <div className="va-kv-row">
                            <dt>
                              <span>Khoảng giá bán lẻ tham khảo thị trường</span>
                              <span className="va-param-note">
                                Chỉ để đối chiếu theo {ue.market_price_reference_unit || pricingUnitLabel}, chưa tự đưa vào công thức
                              </span>
                            </dt>
                            <dd className="ws-num">
                              {formatExactVnd(ue.market_price_reference_range[0])} –{" "}
                              {formatExactVnd(ue.market_price_reference_range[1])}
                            </dd>
                          </div>
                        )}
                        {ue.wholesale_cost_reference_range && (
                          <div className="va-kv-row">
                            <dt>
                              <span>Khoảng giá nhập sỉ tham khảo</span>
                              <span className="va-param-note">
                                Chỉ để đối chiếu theo {ue.wholesale_cost_reference_unit || pricingUnitLabel}, chưa tự đưa vào công thức
                              </span>
                            </dt>
                            <dd className="ws-num">
                              {formatExactVnd(ue.wholesale_cost_reference_range[0])} –{" "}
                              {formatExactVnd(ue.wholesale_cost_reference_range[1])}
                            </dd>
                          </div>
                        )}
                        {econ.selling_fee_pct_applied != null && (
                          <div className="va-kv-row">
                            <dt>Phí bán hàng theo kênh áp dụng</dt>
                            <dd className="ws-num">
                              {formatDecimalVi(econ.selling_fee_pct_applied)}%
                            </dd>
                          </div>
                        )}
                        {ue.contribution_margin_per_unit_vnd != null && (
                          <div className="va-kv-row">
                            <dt>
                              {ue.margin_label ||
                                (ue.is_upper_bound_due_to_unknown_costs
                                  ? `Biên tạm tính trước các chi phí chưa khai báo (/${pricingUnitLabel})`
                                  : `Lãi đóng góp mỗi ${pricingUnitLabel}`)}
                            </dt>
                            <dd
                              className={`ws-num ${
                                ue.contribution_margin_per_unit_vnd <= 0
                                  ? "is-danger"
                                  : "is-positive"
                              }`}
                            >
                              {`${formatSignedVnd(ue.contribution_margin_per_unit_vnd)} (${formatDecimalVi(
                                ue.contribution_margin_pct ?? 0
                              )}%)`}
                            </dd>
                          </div>
                        )}
                        {th.max_viable_unit_cost_vnd != null && (
                          <div className="va-kv-row">
                            <dt>
                              {th.max_viable_unit_cost_label ||
                                (th.is_conditional_due_to_unknown_costs
                                  ? `Trần giá nhập tạm tính trước chi phí chưa khai báo (/${pricingUnitLabel})`
                                  : `Giá nhập tối đa để không lỗ mỗi ${pricingUnitLabel}`)}
                            </dt>
                            <dd className="ws-num">
                              {formatExactVnd(th.max_viable_unit_cost_vnd)}
                            </dd>
                          </div>
                        )}
                        {th.min_viable_selling_price_vnd != null && (
                          <div className="va-kv-row">
                            <dt>
                              {th.min_viable_selling_price_label ||
                                (th.is_conditional_due_to_unknown_costs
                                  ? `Sàn giá bán theo chi phí đã biết (/${pricingUnitLabel})`
                                  : `Giá bán tối thiểu để hòa vốn mỗi ${pricingUnitLabel}`)}
                            </dt>
                            <dd className="ws-num">
                              {formatExactVnd(th.min_viable_selling_price_vnd)}
                            </dd>
                          </div>
                        )}
                        {th.max_cac_per_order_vnd != null && (
                          <div className="va-kv-row">
                            <dt>
                              {th.is_conditional_due_to_unknown_costs
                                ? "Trần chi phí tìm khách tạm tính (trước chi phí chưa biết)"
                                : "Chi phí tìm khách (CAC) tối đa mỗi đơn"}
                            </dt>
                            <dd className="ws-num">
                              {formatExactVnd(th.max_cac_per_order_vnd)}
                            </dd>
                          </div>
                        )}
                        {(th.breakeven_units_per_month != null ||
                          th.breakeven_status === "non_positive_margin") && (
                          <div className="va-kv-row">
                            <dt>
                              {th.breakeven_label ||
                                (th.is_conditional_due_to_unknown_costs
                                  ? "Số đơn hòa vốn tối thiểu (theo chi phí đã biết)"
                                  : "Số đơn hòa vốn mỗi tháng")}
                            </dt>
                            <dd className="ws-num">
                              {th.breakeven_units_per_month != null
                                ? `${th.breakeven_units_per_month.toLocaleString("vi-VN")} đơn/tháng`
                                : "Không thể hòa vốn (biên lợi nhuận ≤ 0)"}
                            </dd>
                          </div>
                        )}
                        {th.max_affordable_initial_units != null && (
                          <div className="va-kv-row">
                            <dt>Số {pricingUnitLabel} tối đa nhập được theo vốn dự định</dt>
                            <dd className="ws-num">
                              {th.max_affordable_initial_units.toLocaleString("vi-VN")}{" "}
                              {pricingUnitLabel}
                            </dd>
                          </div>
                        )}
                      </dl>
                    )}

                    {missingEconFields.length > 0 && (
                      <div className="va-missing-summary">
                        <p className="va-missing-summary-text">
                          <strong>Thông tin chưa có để hoàn thiện phép tính:</strong>{" "}
                          {missingEconFields.join(", ")}.{" "}
                          {clarification && clarification.questions.length > 0
                            ? "Bạn có thể bổ sung ở mục tinh chỉnh tùy chọn cuối báo cáo hoặc sửa giả định bên dưới."
                            : "Bạn có thể mở mục điều chỉnh giả định bên dưới để nhập số dự kiến và tính lại ngay."}
                        </p>
                        {clarification && clarification.questions.length > 0 && (
                          <button
                            type="button"
                            className="ws-btn ws-btn-secondary ws-btn-sm"
                            onClick={() => jumpToSection("va-clarify-heading")}
                          >
                            Tinh chỉnh tùy chọn
                          </button>
                        )}
                      </div>
                    )}

                    {th.breakeven_units_per_month != null && (
                      <p className="va-section-note">{th.breakeven_note}</p>
                    )}
                  </>
                );
              })()}

              {econ.unit_economics.unknown_cost_items.length > 0 && (
                <div className="ws-callout is-warning" style={{ marginTop: "10px" }}>
                  <Info size={17} weight="fill" aria-hidden="true" />
                  <div className="ws-callout-body">
                    <strong>Các khoản chi phí chưa có số liệu (chưa trừ vào biên lợi nhuận):</strong>
                    <span>
                      {econ.unit_economics.unknown_cost_items.join(" · ")}
                    </span>
                  </div>
                </div>
              )}

              {/* Separation of Profit vs Cashflow vs Inventory Capital (expanded when scenarios exist, compact otherwise) */}
              {econ.financial_separation.scenarios.length > 0 ? (
                <div className="va-sub-block">
                  <h4 className="va-sub-heading">
                    Tách bạch lợi nhuận, dòng tiền &amp; vốn nằm trong hàng tồn
                  </h4>
                  <p className="va-section-note">
                    {econ.financial_separation.monthly_profit_note}
                  </p>
                  <div className="va-scenarios-grid">
                    {econ.financial_separation.scenarios.map((sc) => (
                      <article
                        key={sc.scenario_id}
                        className={`va-scenario-card ${
                          sc.scenario_id === "base" ? "is-featured" : ""
                        }`}
                      >
                        <div className="va-scenario-head">
                          <h4>{sc.label}</h4>
                          <span className="va-percentile-tag ws-num">
                            {sc.monthly_demand_units} đơn/th{sc.capacity_limited ? " · giới hạn bởi công suất" : ""}
                          </span>
                        </div>
                        <dl className="va-scenario-mini-dl">
                          <div>
                            <dt>Lợi nhuận hoạt động ({sc.horizon_months}th)</dt>
                            <dd
                              className={`ws-num ${
                                sc.total_operating_profit_vnd < 0
                                  ? "is-danger"
                                  : sc.total_operating_profit_vnd > 0
                                    ? "is-positive"
                                    : ""
                              }`}
                            >
                              {formatSignedVnd(sc.total_operating_profit_vnd)}
                            </dd>
                          </div>
                          <div>
                            <dt>Tiền mặt cuối kỳ</dt>
                            <dd
                              className={`ws-num ${
                                sc.ending_cash_vnd < 0 ? "is-danger" : ""
                              }`}
                            >
                              {formatExactVnd(sc.ending_cash_vnd)}
                            </dd>
                          </div>
                          <div>
                            <dt>Vốn nằm trong hàng tồn</dt>
                            <dd className="ws-num">
                              {formatExactVnd(sc.ending_inventory_value_vnd)}
                            </dd>
                          </div>
                        </dl>
                        {sc.profitable_but_cash_constrained && (
                          <p className="va-scenario-warn">
                            Lãi trên sổ nhưng thiếu tiền mặt xoay vòng nhập lại hàng.
                          </p>
                        )}
                      </article>
                    ))}
                  </div>
                </div>
              ) : (
                <details className="va-disclosure" style={{ marginTop: "10px" }}>
                  <summary>
                    Ước tính lợi nhuận theo tháng (chưa áp dụng do chưa có sản lượng dự kiến)
                  </summary>
                  <div className="va-disclosure-body">
                    <p className="va-section-note">
                      {econ.financial_separation.monthly_profit_note}
                    </p>
                  </div>
                </details>
              )}

              {/* Sensitivity table */}
              {econ.sensitivity.length > 0 && (
                <div className="va-sub-block">
                  <h4 className="va-sub-heading">
                    Tác động khi thay đổi từng giả định
                  </h4>
                  <dl className="va-kv-list">
                    {econ.sensitivity.map((item, idx) => (
                      <div key={`${item.driver_key}-${idx}`} className="va-kv-row">
                        <dt>
                          {item.driver_label} ({item.shock_label})
                          <span className="va-param-note">{item.metric_label}</span>
                        </dt>
                        <dd
                          className={`ws-num ${
                            item.delta_vnd < 0 ? "is-danger" : "is-positive"
                          }`}
                        >
                          {formatSignedVnd(item.delta_vnd)} (còn{" "}
                          {formatSignedVnd(item.shocked_value_vnd)})
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}

              {/* Traceable Formulas Disclosure */}
              {econ.calculations.length > 0 && (
                <details className="va-disclosure" style={{ marginTop: "12px" }}>
                  <summary>
                    Công thức, tham số &amp; nguồn truy ngược ({econ.calculations.length} phép tính)
                  </summary>
                  <div className="va-disclosure-body">
                    <div className="va-calc-trace-list">
                      {econ.calculations.map((calc) => (
                        <div key={calc.metric_id} className="va-calc-trace-item">
                          <div className="va-calc-trace-head">
                            <strong>{calc.label}</strong>
                            <span className="ws-num">{calc.formatted_value}</span>
                          </div>
                          <p className="va-calc-formula">
                            <strong>Công thức:</strong> {calc.formula}
                          </p>
                          {calc.parameters_used.length > 0 && (
                            <ul className="va-bullet-list va-compact-list">
                              {calc.parameters_used.map((p, idx) => (
                                <li key={idx}>
                                  <strong>{p.name}:</strong> {p.formatted_value} —{" "}
                                  <span>{p.source}</span>
                                </li>
                              ))}
                            </ul>
                          )}
                          {calc.limitations.length > 0 && (
                            <p className="va-param-note">
                              Giới hạn: {calc.limitations.join("; ")}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </details>
              )}

              {econ.production_mode === "self_produced" && econ.financial_separation.scenarios.length > 0 && <dl className="va-kv-list">
                {econ.financial_separation.scenarios.map(sc => <div className="va-kv-row" key={sc.scenario_id}><dt>{sc.label}: sau tính công trong {sc.horizon_months} tháng</dt><dd>{sc.profit_after_owner_labor_vnd != null ? formatSignedVnd(sc.profit_after_owner_labor_vnd) : "Chưa có giá công"}</dd></div>)}
              </dl>}
              {/* Quick What-If Assumption Editor */}
              {onRecalculateWithAssumptions && (
                <details className="va-disclosure" style={{ marginTop: "12px" }}>
                  <summary>
                    Điều chỉnh nhanh 1 giả định &amp; tính lại tác động
                  </summary>
                  <div className="va-disclosure-body">
                    <p className="va-section-note" style={{ marginTop: 0 }}>
                      Thử thay đổi một tham số tài chính (VD: giá nhập, giá bán,
                      phí cố định hoặc số phút/đơn) để xem tác động ngay. Kết quả
                      tra cứu thị trường còn phù hợp sẽ được tái sử dụng.
                    </p>
                    <div className="va-whatif-grid">
                      <div className="ws-field">
                        <label htmlFor="va-adj-cost" className="ws-label">
                          {econ.production_mode === "self_produced" ? "Giá vốn gộp nếu chưa tách nguyên liệu (₫)" : "Giá nhập / sp (₫)"}
                        </label>
                        <input
                          id="va-adj-cost"
                          type="text"
                          inputMode="numeric"
                          className="ws-input ws-num"
                          placeholder="VD: 45.000"
                          value={adjUnitCost}
                          disabled={busy}
                          onChange={(e) =>
                            setAdjUnitCost(formatQuickCurrency(e.target.value))
                          }
                        />
                      </div>
                      <div className="ws-field">
                        <label htmlFor="va-adj-price" className="ws-label">
                          Giá bán / sp (₫)
                        </label>
                        <input
                          id="va-adj-price"
                          type="text"
                          inputMode="numeric"
                          className="ws-input ws-num"
                          placeholder="VD: 85.000"
                          value={adjPrice}
                          disabled={busy}
                          onChange={(e) =>
                            setAdjPrice(formatQuickCurrency(e.target.value))
                          }
                        />
                      </div>
                      <div className="ws-field">
                        <label htmlFor="va-adj-fixed" className="ws-label">
                          Chi phí cố định / tháng (₫)
                        </label>
                        <input
                          id="va-adj-fixed"
                          type="text"
                          inputMode="numeric"
                          className="ws-input ws-num"
                          placeholder="VD: 0 hoặc 1.500.000"
                          value={adjFixed}
                          disabled={busy}
                          onChange={(e) =>
                            setAdjFixed(formatQuickCurrency(e.target.value))
                          }
                        />
                      </div>
                      <div className="ws-field">
                        <label htmlFor="va-adj-fee" className="ws-label">
                          Phí bán hàng (%)
                        </label>
                        <input
                          id="va-adj-fee"
                          type="text"
                          inputMode="decimal"
                          className="ws-input ws-num"
                          placeholder="VD: 0"
                          value={adjFeePct}
                          disabled={busy}
                          onChange={(e) => setAdjFeePct(e.target.value)}
                        />
                      </div>
                      <div className="ws-field">
                        <label htmlFor="va-adj-units" className="ws-label">
                          Sản lượng dự kiến / tháng
                        </label>
                        <input
                          id="va-adj-units"
                          type="text"
                          inputMode="numeric"
                          className="ws-input ws-num"
                          placeholder="Để trống nếu chưa biết"
                          value={adjMonthlyUnits}
                          disabled={busy}
                          onChange={(e) => setAdjMonthlyUnits(e.target.value)}
                        />
                      </div>
                      <div className="ws-field">
                        <label htmlFor="va-adj-minutes" className="ws-label">
                          Thời gian xử lý (phút/đơn)
                        </label>
                        <input
                          id="va-adj-minutes"
                          type="text"
                          inputMode="numeric"
                          className="ws-input ws-num"
                          placeholder="VD: 15"
                          value={adjMinutesPerOrder}
                          disabled={busy}
                          onChange={(e) => setAdjMinutesPerOrder(e.target.value)}
                        />
                      </div>
                      {extraFields.filter(([key]) => ideaUnderstanding?.is_handmade || econ.production_mode === "self_produced" || !["material_cost_per_unit_vnd", "waste_rate_pct", "production_minutes_per_unit", "owner_hourly_rate_vnd"].includes(key)).map(([key, label]) => (
                        <div className="ws-field" key={key}>
                          <label htmlFor={`va-adj-${key}`} className="ws-label">{label}</label>
                          <input id={`va-adj-${key}`} type="text" inputMode="decimal" className="ws-input ws-num" placeholder="Chưa biết: để trống" value={extraAdjustments[key] || ""} disabled={busy} onChange={event => setExtraAdjustments(prev => ({...prev, [key]: event.target.value}))}/>
                        </div>
                      ))}
                    </div>
                    <div className="va-whatif-actions">
                      <button
                        type="button"
                        className="ws-btn ws-btn-primary ws-btn-sm"
                        disabled={busy}
                        onClick={handleRecalculateAssumptions}
                      >
                        {busy ? "Đang tính lại..." : "Tính lại tác động"}
                      </button>
                    </div>
                  </div>
                </details>
              )}
            </div>
          )}

          {/* 3A. Profit / Loss Monte Carlo Scenarios (only when grounded simulation ran or legacy report) */}
          {(mc || !econ) && (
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
                    Báo cáo này chưa chạy mô phỏng xác suất vì chưa đủ cơ sở đầu
                    vào. Hãy xem phần kinh tế từng đơn và kế hoạch phép thử ở
                    trên.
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
          )}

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

            {cfStress?.comparison_basis === "capital_ceiling_scenario" && <p className="va-section-note">Phần kiểm tra sinh hoạt dưới đây giả định dùng toàn bộ trần vốn dự định. Tiền thực cần ứng trước và ngân sách phép thử được đối chiếu riêng bên dưới.</p>}
            {renderCashflowBody()}

            {/* Step 6: Upfront Cash, Payout Schedule & Time Fit */}
            {resourceFit && (
              <div className="va-sub-block va-resource-fit-block">
                <h4 className="va-sub-heading">
                  Đối chiếu tiền ứng trước, lịch thu tiền &amp; quỹ thời gian
                </h4>
                <dl className="va-kv-list">
                  <div className="va-kv-row">
                    <dt>{resourceFit.cash_fit.upfront_is_lower_bound ? "Phần tiền ứng trước đã biết (ít nhất)" : "Tiền cần ứng trước ước tính"}</dt>
                    <dd className="ws-num">
                      {resourceFit.cash_fit.upfront_cash_required_vnd != null ? formatExactVnd(resourceFit.cash_fit.upfront_cash_required_vnd) : "Chưa chốt quy mô chi"}
                    </dd>
                  </div>
                  <div className="va-kv-row is-stacked">
                    <dt>Lịch thu tiền dự kiến</dt>
                    <dd>{resourceFit.cash_fit.payout_schedule_note}</dd>
                  </div>
                  {resourceFit.cash_fit.required_living_reserve_vnd != null && (
                    <div className="va-kv-row">
                      <dt>
                        Quỹ sinh hoạt cần giữ (
                        {resourceFit.cash_fit.minimum_reserve_months} tháng)
                      </dt>
                      <dd className="ws-num">
                        {formatExactVnd(
                          resourceFit.cash_fit.required_living_reserve_vnd
                        )}
                      </dd>
                    </div>
                  )}
                  <div className="va-kv-row">
                    <dt>Quỹ thời gian bạn có</dt>
                    <dd className="ws-num">
                      {resourceFit.time_fit.weekly_hours_available} giờ/tuần (~
                      {formatDecimalVi(
                        resourceFit.time_fit.monthly_hours_available
                      )}{" "}
                      giờ/tháng)
                    </dd>
                  </div>
                  {resourceFit.time_fit.hours_needed_for_breakeven_per_month != null && (
                    <div className="va-kv-row">
                      <dt>Số giờ cần để đạt ngưỡng hòa vốn</dt>
                      <dd
                        className={`ws-num ${
                          resourceFit.time_fit.status === "exceeds_time_budget"
                            ? "is-danger"
                            : resourceFit.time_fit.status === "within_time_budget"
                              ? "is-positive"
                              : ""
                        }`}
                      >
                        {`${formatDecimalVi(
                          resourceFit.time_fit
                            .hours_needed_for_breakeven_per_month
                        )} giờ/tháng (~${formatDecimalVi(
                          resourceFit.time_fit.hours_needed_per_week ?? 0
                        )} giờ/tuần)`}
                      </dd>
                    </div>
                  )}
                </dl>
                <p className="va-section-note">{resourceFit.time_fit.note}</p>
              </div>
            )}
          </div>
        </section>
      )}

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

        {!isScamBlock && (marketRef?.risks?.length || marketRef?.experiment_suggestions?.length) ? (
          <dl className="va-narrative-list">
            {[...(marketRef.risks ?? []), ...(marketRef.experiment_suggestions ?? [])].map((claim, i) => <div className="va-narrative-item" key={i}><dt>{claim.topic}</dt><dd>{claim.text}<small className="va-param-note">{claim.is_inference ? "Suy luận cần kiểm chứng" : `Nguồn: ${claim.source_ids.join(", ")}`}</small></dd></div>)}
          </dl>
        ) : null}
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
                <dt>
                  {typeof playbook?.max_test_budget_vnd === "number"
                    ? "Chi phí phép thử đề xuất"
                    : "Giai đoạn thử hiện tại"}
                </dt>
                <dd className={typeof playbook?.max_test_budget_vnd === "number" ? "ws-num" : ""}>
                  {summaryTestBudgetText}
                </dd>
                <span className="va-guardrail-hint">
                  {summaryTestBudgetSub}
                </span>
              </div>
              <div className="va-guardrail-cell">
                <dt>Trần vốn có thể cân nhắc</dt>
                <dd className="ws-num">
                  {typeof (experiment?.user_capital_ceiling_vnd ?? playbook?.user_capital_ceiling_vnd ?? inputSnapshot?.capital_vnd) === "number"
                    ? formatExactVnd(
                        (experiment?.user_capital_ceiling_vnd ??
                          playbook?.user_capital_ceiling_vnd ??
                          inputSnapshot?.capital_vnd) as number
                      )
                    : "Chưa khai báo"}
                </dd>
                <span className="va-guardrail-hint">
                  {typeof (experiment?.acceptable_loss_limit_vnd ?? playbook?.acceptable_loss_limit_vnd) === "number"
                    ? `Mức lỗ tối đa bạn chấp nhận: ${formatExactVnd(
                        (experiment?.acceptable_loss_limit_vnd ?? playbook?.acceptable_loss_limit_vnd) as number
                      )}`
                    : "Đây là trần vốn tối đa bạn dự định, không phải số tiền cần chi ngay cho lần thử đầu."}
                </span>
              </div>
            </dl>
          )}

          {!isScamBlock && experiment && experiment.is_enabled && (
            <div className="va-experiment-box">
              <h3 className="va-sub-heading">{experiment.experiment_name}</h3>
              <p className="va-section-sub">{experiment.objective}</p>
              {experiment.hypothesis && <p><strong>Giả thuyết:</strong> {experiment.hypothesis}</p>}
              {experiment.duration_days && <p><strong>Thời hạn:</strong> {experiment.duration_days} ngày</p>}
              <p className="va-section-note"><strong>Cách tính ngân sách:</strong> {experiment.budget_basis}</p>

              {experiment.metrics_to_record.length > 0 && (
                <div className="va-experiment-metrics">
                  <strong>Chỉ số cần ghi nhận trong đợt thử:</strong>
                  <ul className="va-bullet-list">
                    {experiment.metrics_to_record.map((metric, idx) => (
                      <li key={idx}>{metric}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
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

      {isScamBlock && (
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

      {/* STEP 3 INLINE CLARIFICATION QUESTIONS + EXPLORATORY OPTIONS (immediately below summary!) */}
      {!isScamBlock &&
        ((clarification &&
          (clarification.questions.length > 0 ||
            clarification.answered.length > 0)) ||
          exploratoryOffers.length > 0) && (
          <section
            className="va-section va-clarify-section"
            aria-labelledby="va-clarify-heading"
          >
            <div className="va-section-head">
              <h2
                id="va-clarify-heading"
                tabIndex={-1}
                className="va-section-heading"
              >
                {clarification && clarification.questions.length > 0
                  ? "Tinh chỉnh tùy chọn"
                  : "Các phương án & thông tin đã xác nhận"}
              </h2>
              <p className="va-section-sub">
                {clarification && clarification.questions.length > 0
                  ? "Báo cáo đã có ở trên. Bạn có thể chọn hướng, bổ sung số hoặc giữ “Chưa biết” để tinh chỉnh sau."
                  : "Bạn có thể chọn một phương án tham khảo bên dưới hoặc điều chỉnh giả định ở phần kinh tế."}
              </p>
            </div>

            {exploratoryOffers.length > 0 && (
              <div className="va-offers-wrap">
                <h3 className="va-sub-heading">
                  Sản phẩm tham khảo theo từng quy cách
                </h3>
                <p className="va-section-note">
                  Các mức giá bên dưới chỉ để tham khảo và so sánh theo đúng quy cách từng hộp/đơn vị — chưa tự đưa vào công thức tính cho tới khi bạn chọn.
                </p>
                <div className="va-offers-grid">
                  {exploratoryOffers.map((offer) => {
                    const href = offer.source_url ? safeUrl(offer.source_url) : null;
                    const vMeta = offer.verification_level
                      ? VERIFICATION_LEVEL_META[offer.verification_level]
                      : undefined;
                    const priceText =
                      typeof offer.price_vnd === "number"
                        ? formatExactVnd(offer.price_vnd)
                        : offer.price_range_vnd
                          ? `${formatExactVnd(offer.price_range_vnd[0])} – ${formatExactVnd(offer.price_range_vnd[1])}`
                          : "Cần hỏi báo giá";
                    return (
                      <article key={offer.offer_id} className="va-offer-card">
                        <div className="va-offer-head">
                          <strong>{offer.product_name}</strong>
                          <span className="va-offer-type-tag">
                            {offer.price_type === "wholesale" ? "Giá sỉ" : "Giá bán lẻ"}
                          </span>
                        </div>
                        <div className="va-offer-price-row">
                          <span className="va-offer-price ws-num">{priceText}</span>
                          {(offer.pricing_unit || offer.pack_spec) && (
                            <span className="va-inline-meta">
                              / {offer.pricing_unit || offer.pack_spec}
                            </span>
                          )}
                        </div>
                        {offer.conditions && offer.conditions.length > 0 && (
                          <p className="va-offer-note">{offer.conditions.join(" · ")}</p>
                        )}
                        <div className="va-offer-meta">
                          {offer.source_date ? (
                            <span>Ngày nguồn: {offer.source_date}</span>
                          ) : (
                            <span>Thiếu ngày nguồn (chỉ để khám phá)</span>
                          )}
                          {vMeta && <StatusBadge tone={vMeta.tone}>{vMeta.label}</StatusBadge>}
                        </div>
                        {href && (
                          <a
                            href={href}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="wa-source-link va-offer-link"
                          >
                            <span>{href}</span>
                            <ArrowSquareOut size={13} weight="regular" aria-hidden="true" />
                          </a>
                        )}
                        {onSelectExploratoryOffer && (
                          <button
                            type="button"
                            className="ws-btn ws-btn-secondary ws-btn-sm"
                            disabled={busy}
                            onClick={() => onSelectExploratoryOffer(offer)}
                          >
                            Chọn phương án này để tính tiếp
                          </button>
                        )}
                      </article>
                    );
                  })}
                </div>
              </div>
            )}

            {clarification && clarification.answered.length > 0 && (
              <div className="va-answered-strip">
                <span className="va-answered-title">
                  Thông tin bạn đã xác nhận ({clarification.answered.length}):
                </span>
                <div className="va-answered-chips">
                  {clarification.answered.map((ans, idx) => (
                    <span key={`${ans.field_path}-${idx}`} className="va-answered-chip">
                      <strong>{ans.label || ans.field_path}:</strong>{" "}
                      {ans.is_unknown || ans.value == null
                        ? "Chưa biết"
                        : typeof ans.value === "number" &&
                            ans.field_path.endsWith("_vnd")
                          ? formatExactVnd(ans.value)
                          : String(ans.value)}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {clarification && clarification.questions.length > 0 && (
              <div className="va-clarify-grid">
                {clarification.questions.map((q) => {
                  const isUnk = Boolean(clarUnknowns[q.field_path]);
                  const val = clarValues[q.field_path] ?? "";
                  return (
                    <div key={q.question_id} className="va-clarify-card">
                      <label
                        htmlFor={`va-clar-${q.question_id}`}
                        className="va-clarify-label"
                      >
                        {q.prompt}
                      </label>
                      <p className="va-clarify-impact">{q.impact_reason}</p>

                      <div className="va-clarify-input-row">
                        {q.input_type === "select" &&
                        q.options &&
                        q.options.length > 0 ? (
                          <select
                            id={`va-clar-${q.question_id}`}
                            className="ws-input"
                            value={isUnk ? "" : val}
                            disabled={busy || isUnk}
                            onChange={(e) =>
                              setClarValues((prev) => ({
                                ...prev,
                                [q.field_path]: e.target.value,
                              }))
                            }
                          >
                            <option value="">-- Chọn một phương án --</option>
                            {q.options.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input
                            id={`va-clar-${q.question_id}`}
                            type="text"
                            inputMode={
                              q.input_type === "currency_vnd" ||
                              q.input_type === "number"
                                ? "numeric"
                                : q.input_type === "percentage"
                                  ? "decimal"
                                  : "text"
                            }
                            className={`ws-input ${
                              q.input_type !== "text" ? "ws-num" : ""
                            }`}
                            placeholder={q.placeholder ?? ""}
                            value={isUnk ? "" : val}
                            disabled={busy || isUnk}
                            onChange={(e) => {
                              const next =
                                q.input_type === "currency_vnd"
                                  ? formatQuickCurrency(e.target.value)
                                  : e.target.value;
                              setClarValues((prev) => ({
                                ...prev,
                                [q.field_path]: next,
                              }));
                            }}
                          />
                        )}

                        {q.allow_unknown && (
                          <button
                            type="button"
                            className={`ws-btn ws-btn-sm ${
                              isUnk ? "ws-btn-primary" : "ws-btn-secondary"
                            }`}
                            aria-pressed={isUnk}
                            disabled={busy}
                            onClick={() =>
                              setClarUnknowns((prev) => ({
                                ...prev,
                                [q.field_path]: !prev[q.field_path],
                              }))
                            }
                          >
                            {isUnk ? "Đã chọn: Chưa biết" : "Chưa biết"}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}

                <div className="va-clarify-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-primary"
                    disabled={busy || !onSubmitClarificationAnswers}
                    onClick={handleSubmitClarification}
                  >
                    <span>
                      {busy ? "Đang cập nhật..." : "Cập nhật báo cáo"}
                    </span>
                    <ArrowRight size={15} weight="bold" aria-hidden="true" />
                  </button>
                  <span className="ws-field-hint">
                    Câu trả lời sẽ được lưu cùng hội thoại để không hỏi lại.
                  </span>
                </div>
              </div>
            )}
          </section>
        )}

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

        {marketRef?.sources?.length ? (
          <div className="va-sub-block">
            <h3 className="va-sub-heading">Nguồn nghiên cứu thị trường</h3>
            <ul className="va-bullet-list">{marketRef.sources.map(source => <li key={source.source_id}>
              {safeUrl(source.url) ? <a href={safeUrl(source.url)!} target="_blank" rel="noreferrer">[{source.source_id}] {source.title}</a> : source.title}
              <small className="va-param-note">Ngày nguồn: {source.source_date || "không ghi"} · Lấy dữ liệu: {source.retrieved_date} · {source.verification_level === "corroborated" ? "URL có trong metadata tìm kiếm của provider" : "Chưa đối khớp nguồn"}</small>
            </li>)}</ul>
            {marketRef.cost_items?.map((item, i) => <p className="va-section-note" key={i}>
              <strong>{item.label}:</strong> {item.value != null ? item.value.toLocaleString("vi-VN") : item.range?.map(v => v.toLocaleString("vi-VN")).join(" – ")} {item.unit} [{item.source_id}] · {item.mandatory === true ? "Bắt buộc trong phạm vi nguồn" : item.mandatory === false ? "Tùy chọn" : "Chưa rõ điều kiện"}. {Object.values(item.scope).join(" · ")}. {item.conditions} · Chỉ đối chiếu, chưa tự cộng vào phép tính.
            </p>)}
          </div>
        ) : null}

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
          {/* Step 2: Idea Understanding & Provenance */}
          {ideaUnderstanding && (
            <details className="va-disclosure" open>
              <summary>
                Hiểu ý tưởng &amp; nguồn thông tin (Người dùng nêu / Suy luận / Chưa biết)
              </summary>
              <div className="va-disclosure-body">
                <dl className="va-kv-list">
                  {[
                    { label: "Sản phẩm", field: ideaUnderstanding.product },
                    {
                      label: "Loại sản phẩm cụ thể",
                      field: ideaUnderstanding.product_specific,
                    },
                    {
                      label: "Mô hình kiếm tiền",
                      field: ideaUnderstanding.monetization_model,
                    },
                    {
                      label: "Khách hàng mục tiêu",
                      field: ideaUnderstanding.target_customer,
                    },
                    {
                      label: "Nguồn nhập hàng",
                      field: ideaUnderstanding.sourcing_channel,
                    },
                    {
                      label: "Kênh bán ra",
                      field: ideaUnderstanding.sales_channel
                        ? {
                            ...ideaUnderstanding.sales_channel,
                            value:
                              ideaUnderstanding.sales_channel.value != null
                                ? ideaUnderstanding.sales_channel_label ||
                                  ideaUnderstanding.sales_channel.value
                                : null,
                          }
                        : undefined,
                    },
                    {
                      label: "Địa bàn / điểm bán",
                      field: ideaUnderstanding.geography,
                    },
                  ].map((row) => {
                    const st = row.field?.status || "unknown";
                    const badge = PROVENANCE_LABELS[st] ?? PROVENANCE_LABELS.unknown;
                    return (
                      <div key={row.label} className="va-kv-row">
                        <dt>
                          <span>{row.label}</span>
                          <span className={`va-source-tag ${badge.cls}`}>
                            {badge.label}
                          </span>
                        </dt>
                        <dd>{row.field?.value ?? "Chưa biết"}</dd>
                      </div>
                    );
                  })}
                </dl>
              </div>
            </details>
          )}

          {/* Step 4: Data Sources & Search Details */}
          {marketRef && (
            <details className="va-disclosure" open={Boolean(marketRef.external_items?.length || marketRef.error)}>
              <summary>Nguồn dữ liệu tham khảo</summary>
              <div className="va-disclosure-body">
                <div className="va-ref-meta-row">
                  {(() => {
                    const stMeta = SEARCH_STATUS_LABELS[marketRef.status] ?? {
                      label: marketRef.status,
                      tone: "neutral" as BadgeTone,
                    };
                    return (
                      <StatusBadge tone={stMeta.tone}>{stMeta.label}</StatusBadge>
                    );
                  })()}
                  {marketRef.retrieved_date && (
                    <span className="va-inline-meta ws-num">
                      Truy xuất ngày {marketRef.retrieved_date}
                    </span>
                  )}
                </div>

                {marketRef.note && (
                  <p className="va-section-note">{marketRef.note}</p>
                )}

                {[
                  ...(marketRef.internal_items ?? []),
                  ...(marketRef.external_items ?? []),
                ].length > 0 && (
                  <ul className="va-ref-list">
                    {[
                      ...(marketRef.internal_items ?? []),
                      ...(marketRef.external_items ?? []),
                    ].map((item, idx) => {
                      const href = item.source_url ? safeUrl(item.source_url) : null;
                      const vMeta = item.verification_level
                        ? VERIFICATION_LEVEL_META[item.verification_level]
                        : undefined;
                      const freshNote = item.freshness_status
                        ? FRESHNESS_LABELS[item.freshness_status]
                        : null;
                      const valDisplay =
                        item.value != null
                          ? item.unit === "%"
                            ? `${formatDecimalVi(item.value)}%`
                            : item.unit === "days"
                              ? `${item.value} ngày`
                              : formatExactVnd(item.value)
                          : item.range
                            ? `${formatExactVnd(item.range[0])} – ${formatExactVnd(item.range[1])}`
                            : "Chưa rõ";
                      return (
                        <li key={`${item.parameter}-${idx}`} className="va-ref-item">
                          <div className="va-ref-item-head">
                            <strong>{item.label || item.parameter}</strong>
                            <span className="ws-num">
                              {valDisplay}
                              {item.pricing_unit ? ` / ${item.pricing_unit}` : ""}
                            </span>
                          </div>
                          <div className="va-ref-item-meta">
                            {item.source_date ? (
                              <span>Ngày nguồn: {item.source_date}</span>
                            ) : (
                              <span>Thiếu ngày nguồn</span>
                            )}
                            {vMeta && <StatusBadge tone={vMeta.tone}>{vMeta.label}</StatusBadge>}
                            {href && (
                              <a
                                href={href}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="wa-source-link"
                              >
                                <span>{href}</span>
                                <ArrowSquareOut
                                  size={13}
                                  weight="regular"
                                  aria-hidden="true"
                                />
                              </a>
                            )}
                          </div>
                          {freshNote && item.freshness_status !== "fresh" && (
                            <p className="va-param-note">{freshNote}</p>
                          )}
                          {item.limitations && item.limitations.length > 0 && (
                            <p className="va-param-note">
                              Giới hạn: {item.limitations.join("; ")}
                            </p>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                )}

                {marketRef.rejected_items && marketRef.rejected_items.length > 0 && (
                  <div className="va-sub-block">
                    <strong>Mục không đưa vào tính toán do thiếu điều kiện nguồn hoặc sai phạm vi:</strong>
                    <ul className="va-bullet-list va-compact-list">
                      {marketRef.rejected_items.map((rej, idx) => (
                        <li key={idx}>
                          {rej.parameter || "Tham số"}: {rej.reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {marketRef.missing && marketRef.missing.length > 0 && (
                  <p className="va-param-note">
                    <strong>Tham số chưa có nguồn phù hợp:</strong>{" "}
                    {marketRef.missing.join(", ")}
                  </p>
                )}
              </div>
            </details>
          )}

          {/* Technical Diagnostics & Verification Details (kept strictly out of main prose) */}
          {(diagnostics || marketRef?.verification_summary || experiment?.methodology_note) && (
            <details className="va-disclosure">
              <summary>Chi tiết kỹ thuật, kiểm chứng tìm kiếm &amp; phương pháp</summary>
              <div className="va-disclosure-body">
                {experiment?.methodology_note && (
                  <p className="va-section-note">{experiment.methodology_note}</p>
                )}
                {marketRef && (
                  <dl className="va-kv-list">
                    <div className="va-kv-row">
                      <dt>Chế độ tra cứu</dt>
                      <dd>{marketRef.search_mode || marketRef.status}</dd>
                    </div>
                    {typeof marketRef.request_count === "number" && (
                      <div className="va-kv-row">
                        <dt>Số yêu cầu tra cứu lượt này</dt>
                        <dd className="ws-num">{marketRef.request_count}</dd>
                      </div>
                    )}
                    {marketRef.reused_from_snapshot && (
                      <div className="va-kv-row">
                        <dt>Tái sử dụng dữ liệu đã lưu phía máy chủ</dt>
                        <dd>Có</dd>
                      </div>
                    )}
                    {marketRef.verification_summary && (
                      <>
                        <div className="va-kv-row">
                          <dt>Bằng chứng nhà cung cấp đã tìm kiếm</dt>
                          <dd>
                            {marketRef.verification_summary.provider_search_evidenced
                              ? "Có metadata tìm kiếm"
                              : "Không có metadata xác nhận"}
                          </dd>
                        </div>
                        <div className="va-kv-row">
                          <dt>Số nguồn đối khớp liên kết / đủ điều kiện tính</dt>
                          <dd className="ws-num">
                            {marketRef.verification_summary.corroborated_count} đối khớp ·{" "}
                            {marketRef.verification_summary.calculation_eligible_count} đủ điều kiện
                          </dd>
                        </div>
                      </>
                    )}
                  </dl>
                )}
                {diagnostics?.timings_ms && (
                  <dl className="va-kv-list">
                    {diagnostics.request_id && (
                      <div className="va-kv-row">
                        <dt>Mã yêu cầu</dt>
                        <dd className="ws-num">{diagnostics.request_id}</dd>
                      </div>
                    )}
                    {typeof diagnostics.timings_ms.total_ms === "number" && (
                      <div className="va-kv-row">
                        <dt>Tổng thời gian xử lý máy chủ</dt>
                        <dd className="ws-num">
                          {Math.round(diagnostics.timings_ms.total_ms)} ms
                        </dd>
                      </div>
                    )}
                  </dl>
                )}
              </div>
            </details>
          )}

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
                        <div className="va-kv-row is-stacked">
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

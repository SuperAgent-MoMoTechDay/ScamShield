import type {
  VentureAnalyzePayload,
  VentureReport,
  VentureTriggeredRule,
} from "../api/venture";

export interface VentureReportSectionItem {
  id: string;
  label: string;
}

const ASSUMED_PARAM_ALIASES: Record<string, string[]> = {
  videos_per_month: ["expected_monthly_units"],
  avg_order_value_vnd: ["expected_price_vnd"],
  monthly_prop_sample_cost_vnd: ["unit_cost_vnd"],
  expected_monthly_return_pct: ["promised_return_pct_per_month"],
  jobs_per_month: ["expected_monthly_units"],
  job_fee_vnd: ["expected_price_vnd"],
};

const SEVERITY_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
};

const DATA_TIER_LABELS: Record<string, string> = {
  TIER1_CURATED_BENCHMARK: "Bộ dữ liệu chuẩn ngành ScamShield",
  "TIER1_CURATED_BENCHMARK + TIER2_LIVE_SIGNAL":
    "Bộ dữ liệu chuẩn ngành + tín hiệu trực tuyến",
  TIER2_LIVE_SIGNAL: "Tín hiệu trực tuyến",
  USER_INPUT_ONLY: "Dữ liệu người dùng cung cấp",
  "USER_INPUT + INTERNAL_CHANNEL_REFERENCE":
    "Dữ liệu người dùng + biểu phí tham khảo theo kênh",
  "USER_INPUT + CORROBORATED_WEB_REFERENCE":
    "Dữ liệu người dùng + nguồn web có đối khớp liên kết",
  "USER_INPUT + UNVERIFIED_WEB_REFERENCE":
    "Dữ liệu người dùng + nguồn web tham khảo (chưa đối khớp)",
  "USER_INPUT + EXPLORATORY_WEB_REFERENCE":
    "Dữ liệu người dùng + gợi ý khám phá trên web",
  "USER_INPUT + VERIFIED_WEB_REFERENCE":
    "Dữ liệu người dùng + nguồn tham khảo web",
};

const LIFECYCLE_LABELS: Record<string, string> = {
  EMERGING: "Đang hình thành",
  GROWING: "Đang tăng trưởng",
  MATURE: "Ổn định, cạnh tranh rõ",
  SATURATED: "Bão hòa, cạnh tranh cao",
  DECLINING: "Có dấu hiệu chững lại",
  BLOCKED_SCAM_PATTERN: "Bị chặn do dấu hiệu lừa đảo",
};

const EVIDENCE_FIELD_LABELS: Record<string, string> = {
  predicted_label: "Phân loại mô hình",
  scam_probability: "Xác suất dấu hiệu lừa đảo",
  evidence_quotes: "Trích đoạn từ mô tả",
  counterparty_name: "Tên đối tác",
  counterparty_verification: "Kết quả xác minh đối tác",
  crowding_score: "Mức độ cạnh tranh ngành",
  lifecycle_status: "Giai đoạn thị trường",
  capital_vnd: "Vốn dự định",
  min_viable_capex_vnd: "Vốn tối thiểu tham khảo",
  expected_price_vnd: "Giá bán dự kiến",
  unit_cost_vnd: "Giá vốn đơn vị",
  min_viable_selling_price_vnd: "Giá bán hòa vốn tối thiểu",
  prob_loss_pct: "Xác suất lỗ",
  p50_net_profit_vnd: "Lãi/lỗ trung vị (P50)",
  mc_var_95_loss_vnd: "Mức lỗ ngưỡng 95%",
  weekly_hours: "Số giờ vận hành / tuần",
  effective_hourly_wage_p50_vnd: "Thu nhập ước tính / giờ (trung vị)",
  liquidity: "Tiền mặt sẵn có",
  invest: "Khoản đầu tư",
  post_invest_runway_months: "Tháng dự phòng sau bỏ vốn",
  capital_equivalent_living_months: "Số tháng sinh hoạt quy đổi",
  is_partnership_or_rental: "Hợp tác góp vốn / thuê mặt bằng",
};

export function formatSignedVnd(amount: number): string {
  if (!Number.isFinite(amount)) return "Chưa xác định";
  const rounded = Math.round(amount);
  if (rounded === 0) return "0 ₫";
  const sign = rounded > 0 ? "+" : "-";
  return `${sign}${Math.abs(rounded).toLocaleString("vi-VN")} ₫`;
}

export function formatExactVnd(amount: number): string {
  if (!Number.isFinite(amount)) return "Chưa xác định";
  const rounded = Math.round(amount);
  const sign = rounded < 0 ? "-" : "";
  return `${sign}${Math.abs(rounded).toLocaleString("vi-VN")} ₫`;
}

export function formatProfitDirection(amount: number): string {
  if (!Number.isFinite(amount)) return "Chưa xác định";
  const rounded = Math.round(amount);
  if (rounded < 0) return "Lỗ ròng ước tính";
  if (rounded > 0) return "Lãi ròng ước tính";
  return "Hòa vốn ước tính";
}

/**
 * Matches backend assumed_parameters entries which can be either bare keys ("unit_cost_vnd")
 * or annotated strings ("unit_cost_vnd (nội suy P50 = 7.500 ₫/ly-suất)"), including archetype aliases.
 */
export function isAssumedParameter(
  paramKey: string,
  assumedParameters?: string[] | null
): boolean {
  if (!assumedParameters || assumedParameters.length === 0) return false;
  const candidateKeys = new Set([paramKey, ...(ASSUMED_PARAM_ALIASES[paramKey] ?? [])]);

  for (const entry of assumedParameters) {
    const trimmed = entry.trim();
    if (!trimmed) continue;
    const baseKey = trimmed.split(/[\s(]/, 1)[0];
    if (candidateKeys.has(trimmed) || candidateKeys.has(baseKey)) {
      return true;
    }
  }
  return false;
}

export function getAssumedParameterNote(
  paramKey: string,
  assumedParameters?: string[] | null
): string | null {
  if (!assumedParameters || assumedParameters.length === 0) return null;
  const candidateKeys = new Set([paramKey, ...(ASSUMED_PARAM_ALIASES[paramKey] ?? [])]);

  for (const entry of assumedParameters) {
    const trimmed = entry.trim();
    if (!trimmed) continue;
    const baseKey = trimmed.split(/[\s(]/, 1)[0];
    if (candidateKeys.has(trimmed) || candidateKeys.has(baseKey)) {
      const parenMatch = trimmed.match(/\((.+)\)$/);
      return parenMatch ? parenMatch[1].trim() : null;
    }
  }
  return null;
}

export function sortTriggeredRules(
  rules: VentureTriggeredRule[]
): VentureTriggeredRule[] {
  return rules
    .map((rule, index) => ({ rule, index }))
    .sort((a, b) => {
      const rankA = SEVERITY_RANK[a.rule.severity] ?? 9;
      const rankB = SEVERITY_RANK[b.rule.severity] ?? 9;
      if (rankA !== rankB) return rankA - rankB;
      return a.index - b.index;
    })
    .map((entry) => entry.rule);
}

export function formatDataTierLabel(tier: string | null | undefined): string {
  if (!tier) return "Dữ liệu chuẩn ngành";
  return DATA_TIER_LABELS[tier] ?? tier;
}

export function formatLifecycleStatusLabel(
  status: string | null | undefined
): string | null {
  if (!status) return null;
  return LIFECYCLE_LABELS[status] ?? status;
}

export function formatEvidenceFieldLabel(field: string): string {
  return EVIDENCE_FIELD_LABELS[field] ?? field;
}

export function deriveReportDisplayTitle(params: {
  conversationTitle?: string | null;
  report: VentureReport;
  inputSnapshot?: VentureAnalyzePayload | null;
}): string {
  const convTitle = params.conversationTitle?.trim();
  if (convTitle) return convTitle;

  const isUnknownSub =
    (params.report.ml_classification?.sub_category_id ?? "").toLowerCase() ===
    "unknown";
  const subLabel = isUnknownSub
    ? undefined
    : params.report.ml_classification?.sub_category_label?.trim();
  const productLabel = params.report.idea_understanding?.product?.value?.trim();
  const compactIdea = params.inputSnapshot?.idea_text
    ?.replace(/\s+/g, " ")
    .trim();

  if (subLabel && compactIdea) {
    const snippet =
      compactIdea.length > 52 ? `${compactIdea.slice(0, 52)}...` : compactIdea;
    return `${subLabel} — ${snippet}`;
  }
  if (productLabel && compactIdea) {
    const snippet =
      compactIdea.length > 56 ? `${compactIdea.slice(0, 56)}...` : compactIdea;
    return `${productLabel.charAt(0).toUpperCase() + productLabel.slice(1)} — ${snippet}`;
  }
  if (subLabel) return subLabel;
  if (compactIdea) {
    return compactIdea.length > 76
      ? `${compactIdea.slice(0, 76)}...`
      : compactIdea;
  }
  if (params.report.verdict === "SCAM_BLOCK") {
    return (
      params.report.ml_classification?.scam_scheme_label?.trim() ||
      "Cảnh báo phương án có dấu hiệu lừa đảo"
    );
  }
  return "Báo cáo đánh giá phương án kinh doanh";
}

export function buildVentureReportSections(
  report: VentureReport
): VentureReportSectionItem[] {
  const isScamBlock =
    report.verdict === "SCAM_BLOCK" ||
    Boolean(report.ml_classification?.is_scam_blocked);

  if (isScamBlock) {
    return [
      { id: "va-summary-heading", label: "Kết luận" },
      { id: "va-actions-heading", label: "Bằng chứng & xử lý" },
      { id: "va-cashflow-heading", label: "Dòng tiền sinh hoạt" },
      { id: "va-memo-heading", label: "Phản biện AI" },
      { id: "va-assumptions-heading", label: "Thông tin đầu vào" },
    ];
  }

  const sections: VentureReportSectionItem[] = [
    { id: "va-summary-heading", label: "Kết luận" },
  ];

  if (report.market_reference?.market_overview?.length || report.market_reference?.options?.length) {
    sections.push({id: "va-market-heading", label: "Thị trường & hướng đi"});
  }
  sections.push(
    { id: "va-finance-heading", label: "Kinh tế & nguồn lực" },
    { id: "va-actions-heading", label: "Rủi ro & phép thử" }
  );

  if (report.opportunity_cost_comparison.length > 0) {
    sections.push({ id: "va-compare-heading", label: "So sánh phương án" });
  }

  sections.push({ id: "va-memo-heading", label: "Phản biện AI" });
  if (report.clarification?.questions.length || report.clarification?.answered.length || report.market_reference?.exploratory_offers?.length) {
    sections.push({id: "va-clarify-heading", label: "Tinh chỉnh tùy chọn"});
  }
  sections.push({ id: "va-assumptions-heading", label: "Giả định & chi tiết" });

  return sections;
}

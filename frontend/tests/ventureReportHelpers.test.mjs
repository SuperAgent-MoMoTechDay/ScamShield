import test from "node:test";
import assert from "node:assert/strict";

import {
  formatVentureOptionLabel,
  isCurrentVentureOption,
  readableVentureText,
} from "../src/utils/ventureLanguage.ts";
import {
  buildVentureReportSections,
  deriveReportDisplayTitle,
  formatSignedVnd,
  isAssumedParameter,
  sortTriggeredRules,
} from "../src/utils/ventureReportHelpers.ts";

test("readableVentureText avoids bloated duplicated explanations", () => {
  const input =
    "Kịch bản trung vị (P50) trong 3 tháng chỉ đạt 636.140 ₫, trong khi mức lỗ kịch bản xấu 5% (VaR 95%) lên tới 2.400.000 ₫ qua 2.000 kịch bản Monte Carlo.";
  const output = readableVentureText(input);

  assert.doesNotMatch(output, /kết quả tính thử trung vị mức lãi/i);
  assert.doesNotMatch(output, /Monte Carlo/i);
  assert.match(output, /^Mức trung vị \(P50\)/);
  assert.match(output, /mức lỗ ở ngưỡng 95% tình huống/i);
  assert.match(output, /qua 2\.000 lần mô phỏng/i);
});

test("readableVentureText does not corrupt 'kịch bản lừa đảo'", () => {
  const output = readableVentureText(
    "Các kịch bản lừa đảo thường cho rút lãi nhỏ ban đầu."
  );
  assert.equal(output, "Các kịch bản lừa đảo thường cho rút lãi nhỏ ban đầu.");
});

test("formatVentureOptionLabel produces concise, accurate comparison labels", () => {
  assert.equal(
    formatVentureOptionLabel("Phương án đang xét (Kịch bản trung vị P50)"),
    "Phương án đang xét (mức trung vị)"
  );
  assert.equal(
    formatVentureOptionLabel("Làm thêm / Gia sư sinh viên (72h/tháng @ 30k/h)"),
    "Làm thêm / Gia sư sinh viên (72 giờ/tháng, mức 30k/h)"
  );
  assert.equal(
    formatVentureOptionLabel(
      "Phân bổ vào Cổ phiếu cơ bản VN50 (StockAdvisor ~10%/năm)"
    ),
    "Cổ phiếu cơ bản VN50 (~10%/năm tham khảo)"
  );
  assert.equal(
    formatVentureOptionLabel("Giữ Vàng / Tiết kiệm kỳ hạn (GoldInfo ~6,5%/năm)"),
    "Vàng / Tiết kiệm kỳ hạn (~6,5%/năm tham khảo)"
  );
  assert.equal(
    isCurrentVentureOption("Phương án đang xét (Kịch bản trung vị P50)"),
    true
  );
  assert.equal(
    isCurrentVentureOption("Giữ Vàng / Tiết kiệm kỳ hạn (GoldInfo ~6,5%/năm)"),
    false
  );
});

test("isAssumedParameter matches bare keys, annotated entries, and archetype aliases", () => {
  const assumed = [
    "unit_cost_vnd (nội suy P50 = 7.500 ₫/ly-suất)",
    "expected_monthly_units (nội suy theo quỹ giờ = 24 video/tháng)",
    "promised_return_pct_per_month (nội suy P50 thị trường = 1.50%/tháng)",
  ];

  assert.equal(isAssumedParameter("unit_cost_vnd", assumed), true);
  assert.equal(isAssumedParameter("videos_per_month", assumed), true);
  assert.equal(isAssumedParameter("jobs_per_month", assumed), true);
  assert.equal(isAssumedParameter("expected_monthly_return_pct", assumed), true);
  assert.equal(isAssumedParameter("monthly_fixed_rent_vnd", assumed), false);
});

test("sortTriggeredRules prioritizes severity stably", () => {
  const sorted = sortTriggeredRules([
    { rule_id: "M1", severity: "medium", title: "Medium 1", detail: "" },
    { rule_id: "L1", severity: "low", title: "Low 1", detail: "" },
    { rule_id: "H1", severity: "high", title: "High 1", detail: "" },
    { rule_id: "C1", severity: "critical", title: "Critical 1", detail: "" },
    { rule_id: "H2", severity: "high", title: "High 2", detail: "" },
  ]);

  assert.deepEqual(
    sorted.map((r) => r.rule_id),
    ["C1", "H1", "H2", "M1", "L1"]
  );
});

test("buildVentureReportSections keeps TOC synchronized with verdict and available data", () => {
  const normalWithCompare = buildVentureReportSections({
    verdict: "CAUTION_MICRO_TEST",
    ml_classification: {},
    opportunity_cost_comparison: [{ option: "A", monthly_return_vnd: 1, var_95_loss_vnd: 0, hours_per_month: 1 }],
  });
  assert.deepEqual(
    normalWithCompare.map((s) => s.id),
    [
      "va-summary-heading",
      "va-finance-heading",
      "va-actions-heading",
      "va-compare-heading",
      "va-memo-heading",
      "va-assumptions-heading",
    ]
  );

  const normalNoCompare = buildVentureReportSections({
    verdict: "HIGH_RISK_AVOID",
    ml_classification: {},
    opportunity_cost_comparison: [],
  });
  assert.deepEqual(
    normalNoCompare.map((s) => s.id),
    [
      "va-summary-heading",
      "va-finance-heading",
      "va-actions-heading",
      "va-memo-heading",
      "va-assumptions-heading",
    ]
  );

  const scam = buildVentureReportSections({
    verdict: "SCAM_BLOCK",
    ml_classification: { is_scam_blocked: true },
    opportunity_cost_comparison: [],
  });
  assert.deepEqual(
    scam.map((s) => s.id),
    [
      "va-summary-heading",
      "va-actions-heading",
      "va-cashflow-heading",
      "va-memo-heading",
      "va-assumptions-heading",
    ]
  );
});

test("formatSignedVnd and deriveReportDisplayTitle handle edge values", () => {
  assert.equal(formatSignedVnd(636140), "+636.140 ₫");
  assert.equal(formatSignedVnd(-2450000), "-2.450.000 ₫");
  assert.equal(formatSignedVnd(0), "0 ₫");
  assert.equal(formatSignedVnd(Number.NaN), "Chưa xác định");

  assert.equal(
    deriveReportDisplayTitle({
      conversationTitle: "Xe cà phê cổng trường 10tr",
      report: { verdict: "CAUTION_MICRO_TEST", ml_classification: {} },
      inputSnapshot: null,
    }),
    "Xe cà phê cổng trường 10tr"
  );

  assert.equal(
    deriveReportDisplayTitle({
      conversationTitle: null,
      report: {
        verdict: "CAUTION_MICRO_TEST",
        ml_classification: { sub_category_label: "Xe cà phê mang đi" },
      },
      inputSnapshot: null,
    }),
    "Xe cà phê mang đi"
  );
});

test("new market and optional refinement sections appear in report order", () => {
  const sections = buildVentureReportSections({
    verdict: "CAUTION_MICRO_TEST", ml_classification: {}, opportunity_cost_comparison: [],
    market_reference: { market_overview: [{ text: "Fixture" }] },
    clarification: { questions: [{ field_path: "expected_price_vnd" }], answered: [] },
  });
  assert.deepEqual(sections.map(s => s.id), [
    "va-summary-heading", "va-market-heading", "va-finance-heading", "va-actions-heading",
    "va-memo-heading", "va-clarify-heading", "va-assumptions-heading",
  ]);
});

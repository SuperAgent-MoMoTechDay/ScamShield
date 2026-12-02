function preserveLeadCase(match: string, replacement: string): string {
  const first = match.charAt(0);
  if (first && first === first.toUpperCase() && first !== first.toLowerCase()) {
    return replacement.charAt(0).toUpperCase() + replacement.slice(1);
  }
  return replacement;
}

/** Keep Venture Advisor text concise and natural without bloated term substitutions. */
export function readableVentureText(value: string | null | undefined): string {
  const text = (value ?? "").trim();
  if (!text) return "";

  return text
    // Compound statistical phrases first so we never nest or duplicate parentheticals.
    .replace(
      /(?:qua\s+)?([\d.,]+)\s+kịch bản\s+Monte Carlo/gi,
      (_m, count: string) => `qua ${count} lần mô phỏng`
    )
    .replace(/qua mô phỏng Monte Carlo/gi, (m) =>
      preserveLeadCase(m, "qua mô phỏng")
    )
    .replace(/mô phỏng\s+Monte Carlo/gi, (m) =>
      preserveLeadCase(m, "mô phỏng nhiều tình huống")
    )
    .replace(/\bMonte Carlo\b/gi, "mô phỏng nhiều tình huống")
    .replace(/kịch bản trung vị\s*\(\s*P50\s*\)/gi, (m) =>
      preserveLeadCase(m, "mức trung vị (P50)")
    )
    .replace(/kịch bản trung vị\s+P50/gi, (m) =>
      preserveLeadCase(m, "mức trung vị (P50)")
    )
    .replace(/trung vị\s+P50/gi, (m) =>
      preserveLeadCase(m, "mức trung vị (P50)")
    )
    .replace(
      /mức lỗ kịch bản xấu 5%\s*\(\s*VaR\s*95\s*%\s*\)/gi,
      (m) => preserveLeadCase(m, "mức lỗ ở ngưỡng 95% tình huống")
    )
    .replace(
      /kịch bản xấu 5%\s*\(\s*VaR\s*95\s*%\s*\)/gi,
      (m) => preserveLeadCase(m, "ngưỡng 95% tình huống")
    )
    .replace(/\bCVaR(?:\s*95\s*%)?/gi, "mức lỗ trung bình nhóm 5% xấu nhất")
    .replace(/\bVaR(?:\s*95\s*%)?/gi, "mức lỗ ngưỡng 95%")
    .replace(/PersonalCashflow|personal_cashflow/gi, "hồ sơ dòng tiền cá nhân")
    .replace(/cashflow cá nhân/gi, (m) =>
      preserveLeadCase(m, "dòng tiền cá nhân")
    )
    .replace(/\bcashflow\b/gi, (m) => preserveLeadCase(m, "dòng tiền"))
    .replace(/\bSCAM_BLOCK\b/g, "cảnh báo có dấu hiệu lừa đảo")
    .replace(/\bHIGH_RISK_AVOID\b/g, "rủi ro cao, nên tránh")
    .replace(/\bCAUTION_MICRO_TEST\b/g, "chỉ nên thử nghiệm nhỏ")
    .replace(/\bVIABLE_WITH_GUARDRAILS\b/g, "khả thi có điều kiện")
    .replace(/\bStockAdvisor\b/g, "Phân tích cổ phiếu")
    .replace(/\bGoldInfo\b/g, "Thị trường vàng")
    .replace(/điểm chen chúc/gi, (m) =>
      preserveLeadCase(m, "mức độ cạnh tranh")
    )
    .replace(/chen chúc/gi, (m) => preserveLeadCase(m, "cạnh tranh cao"))
    .replace(/vốn bị khóa|vốn khóa/gi, (m) =>
      preserveLeadCase(m, "vốn bị giữ")
    )
    .replace(/\btest\b/gi, (m) => preserveLeadCase(m, "thử nghiệm"))
    .replace(/\bjob\b/gi, (m) => preserveLeadCase(m, "đơn việc"))
    .replace(/\s{2,}/g, " ")
    .trim();
}

/**
 * Purposeful display mapping for opportunity_cost_comparison option labels.
 * Avoids global regex expansion such as duplicating "trung vị" + P50 explanation.
 */
export function formatVentureOptionLabel(option: string | null | undefined): string {
  const raw = (option ?? "").trim();
  if (!raw) return "Phương án so sánh";

  if (/^Phương án đang xét\b/i.test(raw)) {
    return "Phương án đang xét (mức trung vị)";
  }

  const partTimeMatch = raw.match(
    /^Làm thêm\s*\/\s*Gia sư sinh viên\s*\((\d+)\s*h\/tháng(?:\s*@\s*([^)]+))?\)/i
  );
  if (partTimeMatch) {
    const hours = partTimeMatch[1];
    const rate = partTimeMatch[2]?.trim();
    return rate
      ? `Làm thêm / Gia sư sinh viên (${hours} giờ/tháng, mức ${rate})`
      : `Làm thêm / Gia sư sinh viên (${hours} giờ/tháng)`;
  }

  if (/Cổ phiếu cơ bản VN50/i.test(raw)) {
    const rateMatch = raw.match(/(~?[\d.,]+%\/năm)/i);
    return rateMatch
      ? `Cổ phiếu cơ bản VN50 (${rateMatch[1]} tham khảo)`
      : "Cổ phiếu cơ bản VN50 (tham khảo)";
  }

  if (/Vàng\s*\/\s*Tiết kiệm/i.test(raw)) {
    const rateMatch = raw.match(/(~?[\d.,]+%\/năm)/i);
    return rateMatch
      ? `Vàng / Tiết kiệm kỳ hạn (${rateMatch[1]} tham khảo)`
      : "Vàng / Tiết kiệm kỳ hạn (tham khảo)";
  }

  return readableVentureText(raw);
}

/** Detect whether an opportunity_cost_comparison row represents the analyzed venture itself. */
export function isCurrentVentureOption(option: string | null | undefined): boolean {
  return /^Phương án đang xét\b/i.test((option ?? "").trim());
}

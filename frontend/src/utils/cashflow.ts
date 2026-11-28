import type { PersonalCashflowPayload } from "../api/auth";

export interface ComputedCashflowSummary {
  monthlyIncome: number;
  monthlyExpenses: number;
  monthlyOutflow: number;
  essentialOutflow: number;
  monthlySurplus: number;
  debtToIncomePct: number;
  remainingLiquidity: number;
  liquidityAllocationPct: number;
  remainingLiquidityPct: number;
  emergencyRunwayMonths: number;
  minReserveMonths: number;
  requiredReserve: number;
  suggestedMaxInvestment: number;
  stressedMonthlySurplus: number;
  deficitRunwayMonths: number;
  status:
    | "within_reserve_limit"
    | "below_minimum_reserve"
    | "insufficient_liquidity";
}

export function getUserInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  const first = parts[0][0] ?? "";
  const last = parts[parts.length - 1][0] ?? "";
  return `${first}${last}`.toUpperCase();
}

export function formatNumericInput(value: number): string {
  if (!Number.isFinite(value)) return "";
  return Math.round(value).toLocaleString("vi-VN");
}

export function formatRawDigits(raw: string): string {
  const digits = raw.replace(/[^\d]/g, "");
  if (!digits) return "";
  const num = Number(digits);
  if (!Number.isFinite(num)) return digits;
  return num.toLocaleString("vi-VN");
}

export function parseVndInput(raw: string): number | null {
  const cleaned = raw.trim().replace(/[.,\s₫]/g, "");
  if (!cleaned) return null;
  if (!/^\d+$/.test(cleaned)) return NaN;
  const num = Number(cleaned);
  return Number.isFinite(num) && num >= 0 ? num : NaN;
}

export function computeCashflowSummary(
  cf: PersonalCashflowPayload,
  minReserveMonths = 6,
  incomeDropPct = 20,
  expenseIncreasePct = 10
): ComputedCashflowSummary | null {
  const essentialOutflow = cf.essential_spending + cf.repay;
  if (cf.income <= 0 || cf.liquidity <= 0 || essentialOutflow <= 0) {
    return null;
  }

  const monthlyExpenses = cf.essential_spending + cf.non_essential;
  const monthlyOutflow = monthlyExpenses + cf.repay;
  const monthlySurplus = cf.income - monthlyOutflow;
  const debtToIncomePct = (cf.repay / cf.income) * 100;
  const remainingLiquidity = cf.liquidity - cf.invest;
  const liquidityAllocationPct = (cf.invest / cf.liquidity) * 100;
  const remainingLiquidityPct = Math.max(
    0,
    Math.min(100, (remainingLiquidity / cf.liquidity) * 100)
  );
  const emergencyRunwayMonths =
    Math.max(0, remainingLiquidity) / essentialOutflow;
  const requiredReserve = minReserveMonths * essentialOutflow;
  const suggestedMaxInvestment = Math.max(0, cf.liquidity - requiredReserve);

  const stressedIncome = cf.income * (1 - incomeDropPct / 100);
  const stressedExpenses = monthlyExpenses * (1 + expenseIncreasePct / 100);
  const stressedMonthlySurplus = stressedIncome - stressedExpenses - cf.repay;
  const deficitRunwayMonths =
    stressedMonthlySurplus < 0
      ? Math.max(0, remainingLiquidity) / Math.abs(stressedMonthlySurplus)
      : 0;

  let status: ComputedCashflowSummary["status"];
  if (cf.invest > cf.liquidity) {
    status = "insufficient_liquidity";
  } else if (remainingLiquidity < requiredReserve) {
    status = "below_minimum_reserve";
  } else {
    status = "within_reserve_limit";
  }

  return {
    monthlyIncome: cf.income,
    monthlyExpenses,
    monthlyOutflow,
    essentialOutflow,
    monthlySurplus,
    debtToIncomePct,
    remainingLiquidity,
    liquidityAllocationPct,
    remainingLiquidityPct,
    emergencyRunwayMonths,
    minReserveMonths,
    requiredReserve,
    suggestedMaxInvestment,
    stressedMonthlySurplus,
    deficitRunwayMonths,
    status,
  };
}

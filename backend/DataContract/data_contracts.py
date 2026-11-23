from dataclasses import dataclass
from datetime import date
@dataclass
class PersonalCashflow:
    """
    Lần lượt là: Thu nhập, khoảng chi thiết yếu, khoảng chi không thiết yếu, trả nợ, thanh khoản, đầu tư
    """
    income: float
    essential_spending: float
    non_essential: float
    repay: float
    liquidity: float
    invest: float


@dataclass
class FinancialHealth:
    monthly_income: float
    monthly_expenses: float
    monthly_debt_payment: float
    monthly_surplus: float
    debt_to_income_ratio: float


@dataclass
class InvestmentImpact:
    investment_amount: float
    remaining_liquidity: float
    liquidity_allocation_ratio: float
    emergency_runway_months: float


@dataclass
class StressTest:
    income_drop_pct: float
    expense_increase_pct: float
    stressed_monthly_surplus: float
    deficit_runway_months: float


@dataclass
class Recommendation:
    status: str
    minimum_reserve_months: int
    suggested_max_investment: float


@dataclass
class CashflowAnalysis:
    financial_health: FinancialHealth
    investment_impact: InvestmentImpact
    stress_test: StressTest
    recommendation: Recommendation

@dataclass
class StockInfo:
    stock_name: str
    stock_info: str
    date: date

@dataclass
class GoldInfo:
    gold_info: str
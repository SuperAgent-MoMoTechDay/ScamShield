from dataclasses import dataclass, field
from datetime import date
from typing import Literal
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


"""Phần này là Document Extractor của Minh"""
DocType = Literal[
    "land_certificate",
    "deposit_contract",
    "sale_contract",
    "project_document",
    "other"
]

CheckStatus = Literal[
    "not_checked", "verified", "warning", "unknown"
]


@dataclass
class PropertyInfo:
    property_type: str | None = None
    address: str | None = None
    parcel_number: str | None = None
    map_sheet_number: str | None = None
    area_m2: float | None = None
    residential_area_m2: float | None = None
    land_use_type: str | None = None
    land_use_expiry: str | None = None
    coordinates_vn2000: list[tuple[float, float]] = field(
        default_factory=list
    )


@dataclass
class LegalInfo:
    owner_name: str | None = None
    ownership_type: str | None = None
    ownership_verified: CheckStatus = "not_checked"
    mortgage_status: CheckStatus = "not_checked"
    dispute_status: CheckStatus = "not_checked"
    planning_status: CheckStatus = "not_checked"
    transfer_eligibility: CheckStatus = "not_checked"


@dataclass
class InvestmentInfo:
    asking_price_vnd: int | None = None
    deposit_vnd: int | None = None
    payment_deadline: str | None = None
    notarization_deadline: str | None = None
    penalty_terms: str | None = None


@dataclass
class RiskFinding:
    category: str
    severity: Literal["low", "medium", "high"]
    description: str
    evidence_text: str | None = None
    source_page: int | None = None
    requires_verification: bool = True


@dataclass
class RealEstateDocumentAnalysis:
    document_type: DocType
    property_info: PropertyInfo = field(
        default_factory=PropertyInfo
    )
    legal_info: LegalInfo = field(
        default_factory=LegalInfo
    )
    investment_info: InvestmentInfo = field(
        default_factory=InvestmentInfo
    )
    risk_findings: list[RiskFinding] = field(
        default_factory=list
    )
    missing_information: list[str] = field(
        default_factory=list
    )

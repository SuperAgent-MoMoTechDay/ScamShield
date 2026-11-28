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
    debt_to_income_ratio: float | None


@dataclass
class InvestmentImpact:
    investment_amount: float
    remaining_liquidity: float
    liquidity_allocation_ratio: float | None
    emergency_runway_months: float | None


@dataclass
class StressTest:
    income_drop_pct: float
    expense_increase_pct: float
    stressed_monthly_surplus: float
    deficit_runway_months: float | None


@dataclass
class Recommendation:
    status: str
    minimum_reserve_months: int
    suggested_max_investment: float
    reasons: list[str] = field(default_factory=list)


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


@dataclass
class ContractInfo:
    contract_type: str | None = None
    signed_date: str | None = None
    maturity_date: str | None = None


@dataclass
class PartiesInfo:
    investor_name: str | None = None
    counterparty_name: str | None = None
    counterparty_tax_id: str | None = None
    payment_recipient_name: str | None = None


@dataclass
class ContractInvestmentInfo:
    amount_vnd: int | None = None
    purpose: str | None = None
    investment_asset: str | None = None
    duration: str | None = None


@dataclass
class ReturnInfo:
    return_type: Literal[
        "fixed",
        "profit_sharing",
        "variable",
        "unknown",
    ] = "unknown"

    annual_return_rate: float | None = None
    guaranteed_return: bool | None = None
    payout_schedule: str | None = None


@dataclass
class RiskTerms:
    principal_guaranteed: bool | None = None
    capital_return_conditions: str | None = None
    early_withdrawal_conditions: str | None = None
    collateral: str | None = None
    loss_sharing_terms: str | None = None
    penalties: str | None = None


@dataclass
class ContractRiskFinding:
    severity: Literal[
        "low", "medium", "high"
    ]
    description: str
    evidence: str | None = None
    requires_verification: bool = False


@dataclass
class InvestmentContractAnalysis:
    contract: ContractInfo = field(
        default_factory=ContractInfo
    )
    parties: PartiesInfo = field(
        default_factory=PartiesInfo
    )
    investment: ContractInvestmentInfo = field(
        default_factory=ContractInvestmentInfo
    )
    returns: ReturnInfo = field(
        default_factory=ReturnInfo
    )
    risk_terms: RiskTerms = field(
        default_factory=RiskTerms
    )
    risk_findings: list[ContractRiskFinding] = field(
        default_factory=list
    )
    missing_information: list[str] = field(
        default_factory=list
    )


@dataclass
class EmploymentContractInfo:
    contract_type: str | None = None
    signed_date: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    probation_days: int | None = None


@dataclass
class EmploymentPartiesInfo:
    employer_name: str | None = None
    employer_tax_id: str | None = None
    employee_name: str | None = None
    job_title: str | None = None
    work_location: str | None = None


@dataclass
class CompensationAndFeeInfo:
    base_salary_vnd: int | None = None
    probation_salary_pct: float | None = None
    payment_schedule: str | None = None
    kpi_or_commission_terms: str | None = None
    upfront_fee_vnd: int | None = None
    upfront_fee_purpose: str | None = None


@dataclass
class EmploymentRiskTerms:
    retains_original_documents: bool | None = None
    training_repayment_clause: str | None = None
    early_termination_penalty: str | None = None
    notice_period_days: int | None = None
    non_compete_terms: str | None = None


@dataclass
class EmploymentContractAnalysis:
    contract: EmploymentContractInfo = field(default_factory=EmploymentContractInfo)
    parties: EmploymentPartiesInfo = field(default_factory=EmploymentPartiesInfo)
    compensation: CompensationAndFeeInfo = field(default_factory=CompensationAndFeeInfo)
    risk_terms: EmploymentRiskTerms = field(default_factory=EmploymentRiskTerms)
    risk_findings: list[ContractRiskFinding] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)


@dataclass
class RentalContractInfo:
    contract_type: str | None = None
    signed_date: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    duration_months: int | None = None


@dataclass
class RentalPartiesAndPropertyInfo:
    landlord_name: str | None = None
    tenant_name: str | None = None
    payment_recipient_name: str | None = None
    property_address: str | None = None
    room_or_unit_code: str | None = None
    area_m2: float | None = None
    landlord_ownership_proof: str | None = None


@dataclass
class RentalFinancialInfo:
    monthly_rent_vnd: int | None = None
    deposit_vnd: int | None = None
    payment_cycle_months: int | None = None
    electricity_rate_vnd_per_kwh: int | None = None
    water_rate_vnd: int | None = None
    water_pricing_unit: Literal["per_m3", "per_person", "fixed_monthly", "unknown"] = "unknown"
    other_service_fees: str | None = None
    rent_increase_terms: str | None = None


@dataclass
class RentalRiskTerms:
    deposit_return_conditions: str | None = None
    early_termination_penalty: str | None = None
    notice_period_days: int | None = None
    unilateral_eviction_terms: str | None = None
    repair_responsibility: str | None = None
    sublease_allowed: bool | None = None


@dataclass
class RentalContractAnalysis:
    contract: RentalContractInfo = field(default_factory=RentalContractInfo)
    parties_and_property: RentalPartiesAndPropertyInfo = field(
        default_factory=RentalPartiesAndPropertyInfo
    )
    financials: RentalFinancialInfo = field(default_factory=RentalFinancialInfo)
    risk_terms: RentalRiskTerms = field(default_factory=RentalRiskTerms)
    risk_findings: list[ContractRiskFinding] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)

"""Typed Pydantic schemas for Venture Advisor V2.

Separates:
- Provenance per field (`user_stated`, `system_inferred`, `user_confirmed`, `unknown`).
- Request processing status, data readiness status, and scam alert status.
- Sourcing channel vs sales channel, unit economics, cashflow, scenarios, and explainability traces.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FieldStatus = Literal["user_stated", "system_inferred", "user_confirmed", "unknown"]

RequestStatus = Literal[
    "ok",
    "degraded_llm_unavailable",
    "degraded_invalid_llm_output",
    "error",
]

ReadinessStatus = Literal[
    "needs_clarification",
    "unit_economics_only",
    "scenario_ready",
    "out_of_scope",
]

ScamAlertStatus = Literal["none", "warning", "blocked"]

BusinessModelScope = Literal[
    "retail_inventory",
    "retail_preorder",
    "retail_hybrid",
    "unsupported_legacy_model",
    "out_of_scope",
    "unknown",
]

SalesChannelType = Literal[
    "offline_direct",
    "online_marketplace",
    "social_online",
    "hybrid",
    "unknown",
]

FulfillmentMode = Literal[
    "inventory_stock",
    "preorder",
    "hybrid_stock_preorder",
    "unknown",
]

DemandEvidenceType = Literal[
    "preorders_paid",
    "pilot_sales",
    "customer_interviews",
    "foot_traffic_count",
    "estimate_only",
    "none",
    "unknown",
]

FreshnessStatus = Literal["fresh", "aging", "expired", "unknown"]
ScopeFitStatus = Literal["exact", "broad_compatible", "out_of_scope"]
SourceQuality = Literal["primary_official", "secondary_verified", "unverified_assumption"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TrackedStr(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | None = None
    status: FieldStatus = "unknown"
    evidence_quote: str | None = None
    turn_id: str | None = None
    updated_at: str | None = None
    user_marked_unknown: bool = False
    note: str | None = None

    @model_validator(mode="after")
    def normalize_unknown_state(self) -> "TrackedStr":
        if isinstance(self.value, str):
            stripped = " ".join(self.value.strip().split())
            self.value = stripped or None
        if self.value is None:
            self.status = "unknown"
        elif self.status == "unknown":
            self.status = "system_inferred"
        return self


class TrackedFloat(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    value: float | None = Field(default=None, ge=0)
    status: FieldStatus = "unknown"
    evidence_quote: str | None = None
    turn_id: str | None = None
    updated_at: str | None = None
    user_marked_unknown: bool = False
    note: str | None = None

    @model_validator(mode="after")
    def normalize_unknown_state(self) -> "TrackedFloat":
        if self.value is None:
            self.status = "unknown"
        elif self.status == "unknown":
            self.status = "system_inferred"
        return self


class TrackedBool(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: bool | None = None
    status: FieldStatus = "unknown"
    evidence_quote: str | None = None
    turn_id: str | None = None
    updated_at: str | None = None
    user_marked_unknown: bool = False
    note: str | None = None

    @model_validator(mode="after")
    def normalize_unknown_state(self) -> "TrackedBool":
        if self.value is None:
            self.status = "unknown"
        elif self.status == "unknown":
            self.status = "system_inferred"
        return self


class ChannelMixItem(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    channel_id: Literal["offline_direct", "online_marketplace", "social_online"]
    label: str
    platform: str | None = None
    revenue_share_pct: float = Field(ge=0, le=100)
    variable_fee_pct: float | None = Field(default=None, ge=0, le=95)
    variable_fee_fixed_per_unit_vnd: float | None = Field(default=None, ge=0)
    marketing_cost_per_unit_vnd: float | None = Field(default=None, ge=0)
    return_rate_pct: float | None = Field(default=None, ge=0, le=95)
    return_handling_cost_per_unit_vnd: float | None = Field(default=None, ge=0)
    status: FieldStatus = "user_stated"
    evidence_quote: str | None = None


class ProductProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: TrackedStr = Field(default_factory=TrackedStr)
    specific_item: TrackedStr = Field(default_factory=TrackedStr)
    sku_complexity: TrackedStr = Field(default_factory=TrackedStr)
    is_perishable_or_seasonal: TrackedBool = Field(default_factory=TrackedBool)


class TargetCustomerProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    segment: TrackedStr = Field(default_factory=TrackedStr)


class MarketGeographyProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location: TrackedStr = Field(default_factory=TrackedStr)
    market_scope: TrackedStr = Field(default_factory=TrackedStr)


class SourcingProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_channel: TrackedStr = Field(default_factory=TrackedStr)
    source_type: TrackedStr = Field(default_factory=TrackedStr)
    supplier_name: TrackedStr = Field(default_factory=TrackedStr)
    lead_time_days: TrackedFloat = Field(default_factory=TrackedFloat)
    min_order_quantity: TrackedFloat = Field(default_factory=TrackedFloat)


class SalesChannelProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary_channel: TrackedStr = Field(default_factory=TrackedStr)
    channel_details: TrackedStr = Field(default_factory=TrackedStr)
    marketplace_platform: TrackedStr = Field(default_factory=TrackedStr)
    channel_mix: list[ChannelMixItem] = Field(default_factory=list)


class OperationsProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fulfillment_mode: TrackedStr = Field(default_factory=TrackedStr)
    payment_terms: TrackedStr = Field(default_factory=TrackedStr)
    payout_delay_days: TrackedFloat = Field(default_factory=TrackedFloat)
    restock_cycle_days: TrackedFloat = Field(default_factory=TrackedFloat)
    initial_batch_units: TrackedFloat = Field(default_factory=TrackedFloat)


class ResourcesAndFixedCostsV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capital_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    weekly_hours: TrackedFloat = Field(default_factory=TrackedFloat)
    monthly_fixed_cost_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    upfront_setup_capex_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    max_acceptable_test_loss_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    trial_batch_units: TrackedFloat = Field(default_factory=TrackedFloat)


class UnitEconomicsInputsV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_cost_per_unit_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    inbound_shipping_per_unit_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    packaging_and_prep_per_unit_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    selling_price_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    selling_fee_pct: TrackedFloat = Field(default_factory=TrackedFloat)
    selling_fee_fixed_per_unit_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    marketing_cost_per_unit_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    return_or_defect_rate_pct: TrackedFloat = Field(default_factory=TrackedFloat)
    return_handling_cost_per_unit_vnd: TrackedFloat = Field(default_factory=TrackedFloat)
    unsold_liquidation_recovery_pct: TrackedFloat = Field(default_factory=TrackedFloat)


class DemandEvidenceV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_monthly_units: TrackedFloat = Field(default_factory=TrackedFloat)
    slow_monthly_units: TrackedFloat = Field(default_factory=TrackedFloat)
    good_monthly_units: TrackedFloat = Field(default_factory=TrackedFloat)
    evidence_type: TrackedStr = Field(default_factory=TrackedStr)
    evidence_summary: TrackedStr = Field(default_factory=TrackedStr)


class ProfileContradiction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    severity: Literal["warning", "blocking"]
    fields: list[str]
    message: str
    resolution_hint: str


class ClarificationTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turn_id: str
    timestamp: str
    source: Literal["initial_intake", "clarification_answer", "profile_edit"]
    changed_fields: list[str] = Field(default_factory=list)
    summary: str = ""


class VentureProfileV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_text: str = Field(min_length=1, max_length=4000)
    business_model_scope: BusinessModelScope = "unknown"
    legacy_archetype_hint: str | None = None
    product: ProductProfileV2 = Field(default_factory=ProductProfileV2)
    target_customer: TargetCustomerProfileV2 = Field(default_factory=TargetCustomerProfileV2)
    market_geography: MarketGeographyProfileV2 = Field(default_factory=MarketGeographyProfileV2)
    sourcing: SourcingProfileV2 = Field(default_factory=SourcingProfileV2)
    sales_channel: SalesChannelProfileV2 = Field(default_factory=SalesChannelProfileV2)
    operations: OperationsProfileV2 = Field(default_factory=OperationsProfileV2)
    resources: ResourcesAndFixedCostsV2 = Field(default_factory=ResourcesAndFixedCostsV2)
    unit_economics: UnitEconomicsInputsV2 = Field(default_factory=UnitEconomicsInputsV2)
    demand_evidence: DemandEvidenceV2 = Field(default_factory=DemandEvidenceV2)
    is_partnership_or_rental: TrackedBool = Field(default_factory=TrackedBool)
    counterparty_name: TrackedStr = Field(default_factory=TrackedStr)
    revision: int = Field(default=1, ge=1)
    contradictions: list[ProfileContradiction] = Field(default_factory=list)
    clarification_history: list[ClarificationTurn] = Field(default_factory=list)


class ClarificationOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str
    label: str


class ClarificationQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: str
    field_path: str
    label: str
    prompt: str
    input_type: Literal["currency_vnd", "number", "percentage", "select", "text", "boolean"]
    unit: str | None = None
    options: list[ClarificationOption] = Field(default_factory=list)
    allow_unknown: bool = True
    priority: int = Field(ge=1, le=10)
    impact_reason: str
    placeholder: str | None = None


class ClarificationAnswerInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    field_path: str = Field(min_length=1, max_length=120)
    value: Any = None
    is_unknown: bool = False
    note: str | None = Field(default=None, max_length=300)


class ScamScreeningV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ScamAlertStatus = "none"
    scheme_type: str = "NONE"
    scheme_label: str = "Không phát hiện mô hình lừa đảo"
    evidence_quotes: list[str] = Field(default_factory=list)
    guardrail_overrides: list[str] = Field(default_factory=list)
    trap_mechanism_explanation: str | None = None
    protection_steps: list[str] = Field(default_factory=list)
    promised_return_pct_per_month: float | None = None


class ReferenceSourceMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    url_or_ref: str
    publisher_type: Literal[
        "official_platform_policy",
        "government_regulation",
        "industry_report",
        "internal_working_assumption",
        "synthetic_fixture",
    ]


class ReferenceScopeMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_categories: list[str] = Field(default_factory=lambda: ["*"])
    geographies: list[str] = Field(default_factory=lambda: ["VN"])
    sales_channels: list[str] = Field(default_factory=lambda: ["*"])
    platforms: list[str] = Field(default_factory=lambda: ["*"])
    scale_tiers: list[str] = Field(default_factory=lambda: ["micro_retail"])


class ReferenceDatumV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    datum_id: str
    parameter_key: str
    label: str
    value_min: float | None = Field(default=None, ge=0)
    value_mid: float | None = Field(default=None, ge=0)
    value_max: float | None = Field(default=None, ge=0)
    unit: str
    period: Literal["per_unit", "per_order", "per_month", "per_hour", "pct_of_revenue", "one_time"]
    source: ReferenceSourceMeta
    observed_at: str
    checked_at: str
    valid_from: str | None = None
    valid_until: str | None = None
    scope: ReferenceScopeMeta
    collection_method: str
    version: str
    usage_limits: str
    source_quality: SourceQuality


class ReferenceCatalogV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    catalog_version: str
    schema_version: int = 2
    created_at: str
    notes: str
    items: list[ReferenceDatumV2] = Field(default_factory=list)


class EvaluatedReferenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    datum_id: str
    parameter_key: str
    label: str
    value_min: float | None = None
    value_mid: float | None = None
    value_max: float | None = None
    unit: str
    period: str
    source: ReferenceSourceMeta
    observed_at: str
    checked_at: str
    valid_from: str | None = None
    valid_until: str | None = None
    scope: ReferenceScopeMeta
    collection_method: str
    version: str
    usage_limits: str
    freshness_status: FreshnessStatus
    scope_fit_status: ScopeFitStatus
    source_quality: SourceQuality
    decision: Literal["applied", "reference_only", "downgraded_assumption", "rejected_conflict", "rejected"]
    decision_reason: str


class ReferenceConflict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parameter_key: str
    datum_ids: list[str]
    message: str


class ReferenceSelectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    catalog_version: str
    as_of_date: str
    applied_references: list[EvaluatedReferenceItem] = Field(default_factory=list)
    advisory_references: list[EvaluatedReferenceItem] = Field(default_factory=list)
    rejected_references: list[EvaluatedReferenceItem] = Field(default_factory=list)
    conflicts: list[ReferenceConflict] = Field(default_factory=list)


class ExplanationInputRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_path: str
    label: str
    value: Any = None
    formatted_value: str
    status: FieldStatus | Literal["reference", "assumption"]
    source_label: str
    evidence_quote: str | None = None


class ExplanationTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conclusion_id: str
    title: str
    summary: str
    inputs_used: list[ExplanationInputRef] = Field(default_factory=list)
    formula_or_rule_id: str
    result_value: Any = None
    formatted_result: str
    applicable_conditions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    what_would_change_it: list[str] = Field(default_factory=list)


class ChannelUnitEconomicsV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    channel_id: str
    label: str
    revenue_share_pct: float
    selling_price_vnd: float
    landed_unit_cost_vnd: float
    variable_selling_cost_vnd: float
    return_defect_drag_vnd: float | None = None
    contribution_margin_vnd: float
    contribution_margin_pct: float
    unknown_cost_items: list[str] = Field(default_factory=list)


class UnitEconomicsResultV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    selling_price_vnd: float
    purchase_cost_per_unit_vnd: float
    inbound_shipping_per_unit_vnd: float | None = None
    packaging_and_prep_per_unit_vnd: float | None = None
    landed_unit_cost_vnd: float
    variable_selling_cost_per_unit_vnd: float
    return_defect_drag_per_unit_vnd: float | None = None
    contribution_margin_per_unit_vnd: float
    contribution_margin_pct: float
    is_upper_bound_due_to_unknown_costs: bool = False
    unknown_cost_items: list[str] = Field(default_factory=list)
    channel_breakdown: list[ChannelUnitEconomicsV2] = Field(default_factory=list)
    explanation_id: str = "UNIT_CONTRIBUTION_MARGIN"


class BreakevenResultV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    status: Literal[
        "computed",
        "zero_fixed_cost",
        "non_positive_contribution_margin",
        "missing_fixed_costs",
    ]
    monthly_fixed_cost_vnd: float | None = None
    breakeven_units_per_month: int | None = None
    breakeven_revenue_per_month_vnd: float | None = None
    upfront_capex_vnd: float | None = None
    capex_payback_units: int | None = None
    note: str
    explanation_id: str = "MONTHLY_BREAKEVEN"


class PeriodCashflowRow(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    period_index: int
    period_label: str
    demand_units: float
    opening_inventory_units: float
    restocked_units: float
    units_sold: float
    unmet_demand_units: float
    ending_inventory_units: float
    inventory_value_locked_vnd: float
    revenue_vnd: float
    cogs_vnd: float
    variable_selling_cost_vnd: float
    return_defect_cost_vnd: float
    fixed_cost_vnd: float
    operating_profit_vnd: float
    cash_inflow_vnd: float
    cash_outflow_inventory_vnd: float
    cash_outflow_fixed_vnd: float
    net_cashflow_vnd: float
    ending_cash_vnd: float
    receivables_ending_vnd: float
    cash_constrained_restock: bool = False


class ScenarioAssumption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parameter: str
    value_label: str
    basis: Literal["user_confirmed", "user_stated", "verified_reference", "explicit_assumption"]
    note: str


class ScenarioResultV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scenario_id: Literal["slow", "base", "good"]
    label: str
    horizon_months: int
    monthly_demand_units: float
    selling_price_vnd: float
    landed_unit_cost_vnd: float
    contribution_margin_per_unit_vnd: float
    total_units_sold: float
    total_unmet_demand_units: float
    total_revenue_vnd: float
    total_operating_profit_vnd: float
    average_monthly_operating_profit_vnd: float
    ending_cash_vnd: float
    min_cash_balance_vnd: float
    ending_inventory_units: float
    ending_inventory_value_vnd: float
    receivables_ending_vnd: float
    estimated_liquidation_value_vnd: float | None = None
    net_economic_result_if_exit_vnd: float | None = None
    profitable_but_cash_constrained: bool = False
    cash_shortfall_periods: list[int] = Field(default_factory=list)
    periods: list[PeriodCashflowRow] = Field(default_factory=list)
    assumptions: list[ScenarioAssumption] = Field(default_factory=list)
    explanation_id: str


class SensitivityRowV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    driver_key: str
    driver_label: str
    shock_label: str
    base_operating_profit_vnd: float
    shocked_operating_profit_vnd: float
    delta_operating_profit_vnd: float
    shocked_ending_cash_vnd: float
    delta_ending_cash_vnd: float
    note: str


class TrialBudgetResultV2(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    recommended_trial_budget_vnd: float | None = None
    trial_batch_units: int | None = None
    estimated_batch_cost_vnd: float | None = None
    binding_constraint: str
    constraints_considered: list[str] = Field(default_factory=list)
    note: str
    explanation_id: str = "TRIAL_BUDGET"


class VerificationItemV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str
    priority: Literal["high", "medium", "low"]
    title: str
    action: str
    why_it_matters: str
    target_fields: list[str] = Field(default_factory=list)


class OutOfScopeInfoV2(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str
    supported_v2_scope: str
    legacy_archetype_hint: str | None = None
    legacy_v1_available: bool = False
    guidance: str


class VentureV2Memo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    key_findings: list[str] = Field(default_factory=list)
    confirmed_vs_assumed_note: str
    missing_data_note: str | None = None
    next_verification_steps: list[str] = Field(default_factory=list)
    cashflow_note: str | None = None
    disclaimer: str
    memo_source: Literal["llm_primary_gpt", "llm_fallback_deepseek", "deterministic_template"]
    verification_status: Literal["verified_against_report", "fallback_due_to_unverified_llm"]


class VentureV2VersionMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = 2
    engine_version: str
    rules_version: str
    catalog_version: str
    intake_prompt_version: str
    memo_prompt_version: str
    intake_source: str | None = None
    intake_model: str | None = None
    as_of_date: str
    analyzed_at: str
    profile_revision: int


class VentureV2Report(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[2] = 2
    request_status: RequestStatus = "ok"
    request_status_message: str | None = None
    readiness_status: ReadinessStatus
    readiness_summary: str
    missing_for_unit_economics: list[str] = Field(default_factory=list)
    missing_for_scenarios: list[str] = Field(default_factory=list)
    scam_alert_status: ScamAlertStatus = "none"
    scam_screening: ScamScreeningV2 = Field(default_factory=ScamScreeningV2)
    profile: VentureProfileV2
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    reference_selection: ReferenceSelectionResult
    unit_economics: UnitEconomicsResultV2 | None = None
    breakeven: BreakevenResultV2 | None = None
    scenarios: list[ScenarioResultV2] = Field(default_factory=list)
    sensitivity: list[SensitivityRowV2] = Field(default_factory=list)
    trial_budget: TrialBudgetResultV2 | None = None
    personal_cashflow_stress: dict[str, Any] | None = None
    explanations: list[ExplanationTrace] = Field(default_factory=list)
    verification_checklist: list[VerificationItemV2] = Field(default_factory=list)
    out_of_scope_info: OutOfScopeInfoV2 | None = None
    versions: VentureV2VersionMeta
    ai_memo: VentureV2Memo | None = None
    parent_analysis_id: str | None = None


class VentureV2IntakeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[2] = 2
    request_status: RequestStatus
    request_status_message: str | None = None
    readiness_status: ReadinessStatus
    readiness_summary: str
    scam_alert_status: ScamAlertStatus
    scam_screening: ScamScreeningV2
    profile: VentureProfileV2
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    missing_for_unit_economics: list[str] = Field(default_factory=list)
    missing_for_scenarios: list[str] = Field(default_factory=list)
    out_of_scope_info: OutOfScopeInfoV2 | None = None
    intake_source: str
    intake_model: str | None = None
    stale_previous_analysis: bool = False
    conversation_id: str | None = None


def build_empty_profile(idea_text: str) -> VentureProfileV2:
    cleaned = " ".join(idea_text.strip().split())
    return VentureProfileV2(idea_text=cleaned)

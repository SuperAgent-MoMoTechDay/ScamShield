from datetime import datetime, timezone
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, TypeAdapter, field_validator, model_validator

Money = Annotated[int, Field(ge=0, le=10**12, strict=True)]
Hours = Annotated[float, Field(ge=0, le=168, allow_inf_nan=False)]
KINDS = (
    "exposure",
    "like",
    "compliment",
    "inquiry",
    "purchase_intent",
    "order",
    "payment",
    "cancellation",
    "refund",
    "fulfillment")
BLOCKERS = (
    "cannot_reach_customers",
    "cannot_start_conversation",
    "not_enough_time",
    "cost_increase",
    "changed_idea")
SECTIONS = (
    "first_customers",
    "competition",
    "sourcing",
    "unit_economics",
    "working_capital",
    "study_schedule",
    "customer_acquisition",
    "next_experiment")


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def dates_and_numbers(cls, data):
        if not isinstance(data, dict):
            return data
        data = dict(data)
        numeric = {
            "capital_vnd",
            "weekly_hours",
            "minimum_reserve_months",
            "time_cap",
            "budget_cap",
            "value",
            "quantity",
            "estimated_minutes",
            "available_hours",
            "hours_per_unit"}
        for key, value in data.items():
            if isinstance(value, bool) and (key in numeric or key.endswith("_vnd") or key.endswith("_hours")):
                raise ValueError(f"{key} must be numeric")
            if key in {"due_at", "start_at", "end_at", "expires_at"} and value:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    raise ValueError(f"{key} requires a timezone")
                data[key] = parsed.astimezone(timezone.utc).isoformat()
        return data


class Cashflow(Model):
    @model_validator(mode="before")
    @classmethod
    def reject_boolean(cls, data):
        if isinstance(data, dict) and any(isinstance(v, bool) for v in data.values()):
            raise ValueError("cashflow values must be numeric")
        return data

    income: Annotated[float, Field(ge=0)]
    essential_spending: Annotated[float, Field(ge=0)]
    non_essential: Annotated[float, Field(ge=0)]
    repay: Annotated[float, Field(ge=0)]
    liquidity: Annotated[float, Field(ge=0)]
    invest: Annotated[float, Field(ge=0)]


class Input(Model):
    idea_text: str = Field(min_length=5, max_length=4000)
    capital_vnd: Money
    weekly_hours: Hours
    minimum_reserve_months: float = Field(default=2, ge=0, le=36)
    use_saved_cashflow: bool = False
    personal_cashflow: Cashflow | None = None
    user_overrides: dict[str, Annotated[float, Field(ge=0)]] = Field(default_factory=dict, max_length=25)
    schema_version: Literal[2] = 2


class CreateProject(Model):
    source_project_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    title: str = Field(default="Dự án kinh doanh", min_length=1, max_length=160)
    current_input: Input


class Finding(Model):
    label: str = Field(min_length=1, max_length=200)
    value: str | float | None
    unit: str | None = None
    basis: Literal["user_input", "web_source", "calculated", "assumption", "missing"]
    source_ids: list[str] = Field(default_factory=list, max_length=15)
    input_refs: list[str] = Field(default_factory=list)
    assumption_ids: list[str] = Field(default_factory=list)
    observed_at: str | None = None
    limitation: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def provenance(self):
        if self.basis == "web_source" and not self.source_ids:
            raise ValueError("web_source requires source_ids")
        if self.value is None and not self.limitation:
            raise ValueError("unknown values require limitation")
        return self


class Section(Model):
    summary: str = Field(max_length=4000)
    findings: list[Finding] = Field(default_factory=list, max_length=25)
    unknowns: list[str] = Field(default_factory=list, max_length=20)


class Sections(Model):
    first_customers: Section
    competition: Section
    sourcing: Section
    unit_economics: Section
    working_capital: Section
    study_schedule: Section
    customer_acquisition: Section
    next_experiment: Section


class Source(Model):
    id: str
    url: HttpUrl
    title: str = Field(max_length=500)
    domain: str
    accessed_at: str
    published_at: str | None = None
    geography: str | None = None
    source_type: Literal["primary", "community", "other"] = "other"


class Research(Model):
    headline: str = Field(max_length=500)
    sections: Sections
    assumptions: list[str] = Field(default_factory=list, max_length=30)
    missing_information: list[str] = Field(default_factory=list, max_length=30)
    costs: "CostInput" = Field(default_factory=lambda: CostInput())
    cost_provenance: dict[str, Finding] = Field(default_factory=dict, max_length=20)


class ExperimentInput(Model):
    report_id: str | None = None
    hypothesis: str = Field(min_length=5, max_length=2000)
    segment: str = Field(min_length=1, max_length=1000)
    channel: str = Field(default="Tiếp cận trực tiếp", max_length=500)
    offer: str = Field(default="", max_length=2000)
    budget_cap: Money = 0
    time_cap: Hours = 2
    start_at: str | None = None
    end_at: str | None = None
    success_rule: str = Field(default="Thu thập bằng chứng đặt mua thực tế", max_length=2000)
    stop_rule: str = Field(default="Dừng khi hết ngân sách hoặc quỹ giờ", max_length=2000)
    metric_definitions: list[str] = Field(default_factory=list, max_length=20)


class CashEvent(Model):
    id: str = Field(min_length=1, max_length=120)
    at: str
    amount_vnd: Annotated[int, Field(ge=-10**12, le=10**12, strict=True)]

    @model_validator(mode="after")
    def date(self):
        parsed = datetime.fromisoformat(self.at.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("cash event requires timezone")
        self.at = parsed.astimezone(timezone.utc).isoformat()
        return self


class CostInput(Model):
    unit: str = Field(default="đơn", min_length=1, max_length=80)
    period: Literal["week", "month"] = "week"
    price_vnd: Money | None = None
    unit_cost_vnd: Money | None = None
    packaging_vnd: Money | None = None
    fees_vnd: Money | None = None
    shipping_vnd: Money | None = None
    acquisition_vnd: Money | None = None
    loss_vnd: Money | None = None
    fixed_cost_vnd: Money | None = None
    income_target_vnd: Money | None = None
    reserve_vnd: Money = 0
    weekly_hours: Hours | None = None
    acquisition_hours: Hours | None = None
    preparation_hours: Hours | None = None
    hours_per_unit: Annotated[float, Field(gt=0, le=168)] | None = None
    cash_events: list[CashEvent] = Field(default_factory=list, max_length=500)


class TaskInput(Model):
    title: str = Field(min_length=1, max_length=500)
    due_at: str | None = None
    estimated_minutes: int = Field(default=30, ge=0, le=10080)
    status: Literal["todo", "doing", "done", "blocked"] = "todo"
    blocker: str | None = Field(default=None, max_length=1000)
    evidence_refs: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)


class DraftOrderItem(Model):
    name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(default=1, ge=1, le=1000, strict=True)
    unit_price_vnd: Money | None = None


class DraftOrderForm(Model):
    title: str = Field(default="Đăng ký đặt hàng", min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    items: list[DraftOrderItem] = Field(default_factory=list, max_length=30)
    delivery_options: list[str] = Field(default_factory=lambda: ["Thỏa thuận sau"], min_length=1, max_length=10)
    require_contact: bool = True
    expires_at: str | None = None


class Artifacts(Model):
    sales_copy: str = Field(max_length=12000)
    order_form: dict[str, Any]
    costs: CostInput
    metrics: list[str] = Field(min_length=1, max_length=20)
    tasks: list[TaskInput] = Field(min_length=1, max_length=30)

    @field_validator("order_form")
    @classmethod
    def draft_form(cls, value):
        return DraftOrderForm.model_validate(value).model_dump()


class Kit(Model):
    artifacts: Artifacts
    rationale: str = Field(max_length=3000)


class PlanInput(Model):
    expected_version: int = Field(ge=0)
    artifacts: Artifacts
    change_reason: str = Field(min_length=1, max_length=2000)


class ObservationInput(Model):
    kind: Literal["exposure", "like", "compliment", "inquiry", "purchase_intent",
                  "order", "payment", "cancellation", "refund", "fulfillment"]
    value: float = Field(ge=0, le=10**12)
    unit: str = Field(min_length=1, max_length=80)
    period: str = Field(min_length=1, max_length=120)
    source_type: Literal["manual", "notes", "csv", "xlsx", "public_form"] = "manual"
    source_ref: str = Field(default="", max_length=200)
    customer_ref: str | None = Field(default=None, max_length=120)
    cohort: str | None = Field(default=None, max_length=120)
    notes: str = Field(default="", max_length=2000)
    supersedes_id: str | None = None


class OrderItem(Model):
    name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=1000, strict=True)
    unit_price_vnd: Money


class OrderInput(Model):
    items: list[OrderItem] = Field(min_length=1, max_length=30)
    contact: str = Field(default="", max_length=500)
    delivery: str = Field(default="", max_length=1000)
    source_ref: str = Field(min_length=1, max_length=200)


class OrderPatch(Model):
    expected_version: int = Field(ge=1)
    status: Literal["pending", "confirmed", "cancelled", "fulfilled"]
    amount_received_vnd: Money = 0
    refund_vnd: Money = 0

    @model_validator(mode="after")
    def refunds(self):
        if self.refund_vnd > self.amount_received_vnd:
            raise ValueError("refund exceeds received amount")
        return self


class CheckInInput(Model):
    execution_status: Literal["not_started", "in_progress", "has_results"]
    blocker_codes: list[Literal["cannot_reach_customers",
                                "cannot_start_conversation",
                                "not_enough_time",
                                "cost_increase",
                                "changed_idea"]] = Field(default_factory=list,
                                                         max_length=5)
    notes: str = Field(default="", max_length=6000)
    available_hours: Hours = 0
    observation_ids: list[str] = Field(default_factory=list, max_length=300)


class EvidenceClaim(Model):
    text: str = Field(max_length=4000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=100)


class Change(Model):
    field: Literal["sales_copy", "costs", "tasks", "metrics", "order_form"]
    value: str | CostInput | DraftOrderForm | list[str] | list[TaskInput]
    reason: str = Field(max_length=3000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=100)
    tradeoff: str = Field(max_length=2000)

    @model_validator(mode="before")
    @classmethod
    def replacement_value(cls, data):
        if not isinstance(data, dict):
            return data
        data = dict(data)
        field = data.get("field")
        if field == "order_form":
            data["value"] = DraftOrderForm.model_validate(data.get("value"))
        elif field in Artifacts.model_fields:
            adapter = TypeAdapter(Artifacts.model_fields[field].rebuild_annotation())
            data["value"] = adapter.validate_python(data.get("value"))
        return data


class ReviewOutput(Model):
    goal_comparison: str = Field(max_length=4000)
    observations: list[EvidenceClaim] = Field(max_length=30)
    interpretations: list[EvidenceClaim] = Field(max_length=30)
    hypothesis_assessment: Literal["supported", "contradicted", "unclear", "not_tested"]
    proposed_changes: list[Change] = Field(max_length=10)
    next_steps: list[TaskInput] = Field(min_length=1, max_length=15)
    limitations: list[str] = Field(min_length=1, max_length=30)


class FormInput(Model):
    experiment_id: str
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    items: list[OrderItem] = Field(min_length=1, max_length=30)
    expires_at: str | None = None
    require_contact: bool = True
    delivery_options: list[str] = Field(
        default_factory=lambda: ["Thỏa thuận sau"],
        min_length=1,
        max_length=10)


class PublicOrder(Model):
    quantities: dict[str, Annotated[int, Field(ge=0, le=1000, strict=True)]] = Field(max_length=30)
    contact: str = Field(default="", max_length=500)
    delivery: str = Field(max_length=1000)
    website: str = Field(default="", max_length=100)  # Honeypot, never included in business data.


Research.model_rebuild()

from datetime import date
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    field_validator,
    model_validator,
)

FiniteNumber = StrictInt | StrictFloat


class PersonalCashflowSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    income: FiniteNumber = Field(ge=0)
    essential_spending: FiniteNumber = Field(ge=0)
    non_essential: FiniteNumber = Field(ge=0)
    repay: FiniteNumber = Field(ge=0)
    liquidity: FiniteNumber = Field(ge=0)
    invest: FiniteNumber = Field(ge=0)


class PersonalCashflowPatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    income: FiniteNumber | None = Field(default=None, ge=0)
    essential_spending: FiniteNumber | None = Field(default=None, ge=0)
    non_essential: FiniteNumber | None = Field(default=None, ge=0)
    repay: FiniteNumber | None = Field(default=None, ge=0)
    liquidity: FiniteNumber | None = Field(default=None, ge=0)
    invest: FiniteNumber | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_has_updates(self) -> "PersonalCashflowPatchRequest":
        if not self.model_fields_set:
            raise ValueError("At least one PersonalCashflow field must be provided")
        for field_name in self.model_fields_set:
            if getattr(self, field_name) is None:
                raise ValueError(f"Field '{field_name}' must not be null")
        return self


class UserCashflowResponse(BaseModel):
    uid: str
    personal_cashflow: PersonalCashflowSchema | None = None


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    email: str
    password: str = Field(min_length=1)
    personal_cashflow: PersonalCashflowSchema | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be empty")
        return stripped

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Email must not be empty")
        return stripped


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Email must not be empty")
        return stripped


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        stripped = value.strip()
        local, separator, domain = stripped.partition("@")
        if not separator or not local or not domain or "@" in domain or any(char.isspace() for char in stripped):
            raise ValueError("Invalid email address")
        return stripped


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str

    @field_validator("refresh_token")
    @classmethod
    def validate_refresh_token(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Refresh token must not be empty")
        return stripped


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    personal_cashflow: PersonalCashflowSchema | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("Name must not be empty")
        return stripped

    @model_validator(mode="after")
    def validate_has_updates(self) -> "UpdateProfileRequest":
        if "name" not in self.model_fields_set and "personal_cashflow" not in self.model_fields_set:
            raise ValueError("At least one of 'name' or 'personal_cashflow' must be provided")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Name must not be null")
        return self


class AccountProfile(BaseModel):
    Name: str
    Email: str
    PersonalCashflow: PersonalCashflowSchema | None = None


class UserProfileResponse(BaseModel):
    uid: str
    account: AccountProfile


class AuthSessionResponse(BaseModel):
    uid: str
    idToken: str
    refreshToken: str
    expiresIn: str
    account: AccountProfile


class StockInfoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stock_name: str
    exchange: str = "HOSE"

    @field_validator("stock_name", "exchange")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be empty")
        return stripped


class StockInfoResponse(BaseModel):
    stock_name: str
    stock_info: str
    date: date


class GoldInfoResponse(BaseModel):
    gold_info: str


ReasoningEffort = Literal["minimal", "low", "medium", "high"]


class StockSymbolRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    symbol: str
    recompute_live: bool = False

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, value: str) -> str:
        stripped = value.strip().upper()
        if not stripped:
            raise ValueError("symbol must not be empty")
        return stripped


class StockQuantStepRequest(StockSymbolRequest):
    include_chart_series: bool = False
    chart_days: StrictInt = Field(default=120, ge=20, le=800)


class StockSuitabilityStepRequest(StockSymbolRequest):
    intended_investment_vnd: FiniteNumber | None = Field(default=None, ge=0)
    personal_cashflow: PersonalCashflowSchema | None = None
    use_saved_cashflow: bool = True
    income_drop_pct: FiniteNumber = Field(default=30.0, ge=0, le=100)
    expense_increase_pct: FiniteNumber = Field(default=10.0, ge=0)
    minimum_reserve_months: StrictInt = Field(default=6, ge=0, le=60)

    @field_validator("minimum_reserve_months", mode="before")
    @classmethod
    def normalize_integer_months(cls, value):
        if type(value) is float and value.is_integer():
            return int(value)
        return value


class StockMemoStepRequest(StockSuitabilityStepRequest):
    news_context: str | None = None
    include_web_search: bool = True
    reasoning_effort: ReasoningEffort | None = "low"


class StockAnalyzeRequest(StockMemoStepRequest):
    include_ai_memo: bool = True
    include_chart_series: bool = False
    chart_days: StrictInt = Field(default=120, ge=20, le=800)


class VentureUserOverridesSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    unit_cost_vnd: FiniteNumber | None = Field(default=None, ge=0)
    expected_price_vnd: FiniteNumber | None = Field(default=None, ge=0)
    expected_monthly_units: FiniteNumber | None = Field(default=None, ge=0)
    expected_daily_customers: FiniteNumber | None = Field(default=None, ge=0)
    monthly_fixed_rent_vnd: FiniteNumber | None = Field(default=None, ge=0)
    sunk_equipment_capex_vnd: FiniteNumber | None = Field(default=None, ge=0)
    promised_return_pct_per_month: FiniteNumber | None = Field(default=None, ge=0)


class VentureClarificationAnswerSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    question_id: str | None = Field(default=None, max_length=120)
    field_path: str = Field(min_length=1, max_length=120)
    label: str | None = Field(default=None, max_length=200)
    value: Any = None
    is_unknown: bool = False


class VentureAssumptionAdjustmentsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    inbound_shipping_per_unit_vnd: FiniteNumber | None = Field(default=None, ge=0)
    packaging_cost_per_unit_vnd: FiniteNumber | None = Field(default=None, ge=0)
    selling_fee_pct: FiniteNumber | None = Field(default=None, ge=0, le=95)
    marketing_cost_per_unit_vnd: FiniteNumber | None = Field(default=None, ge=0)
    return_rate_pct: FiniteNumber | None = Field(default=None, ge=0, le=95)
    return_handling_cost_vnd: FiniteNumber | None = Field(default=None, ge=0)
    minutes_per_order: FiniteNumber | None = Field(default=None, ge=0, le=600)
    payout_delay_days: FiniteNumber | None = Field(default=None, ge=0, le=180)
    initial_batch_units: FiniteNumber | None = Field(default=None, ge=0)
    deposit_vnd: FiniteNumber | None = Field(default=None, ge=0)
    max_acceptable_test_loss_vnd: FiniteNumber | None = Field(default=None, ge=0)
    material_cost_per_unit_vnd: FiniteNumber | None = Field(default=None, ge=0)
    waste_rate_pct: FiniteNumber | None = Field(default=None, ge=0, lt=100)
    production_minutes_per_unit: FiniteNumber | None = Field(default=None, ge=0, le=10080)
    owner_hourly_rate_vnd: FiniteNumber | None = Field(default=None, ge=0)
    outbound_shipping_per_unit_vnd: FiniteNumber | None = Field(default=None, ge=0)


class VentureAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    idea_text: str = Field(min_length=5, max_length=4000)
    capital_vnd: FiniteNumber = Field(ge=0)
    weekly_hours: FiniteNumber = Field(default=15.0, ge=0, le=100)
    user_overrides: VentureUserOverridesSchema | None = None
    assumption_adjustments: VentureAssumptionAdjustmentsSchema | None = None
    clarification_answers: list[VentureClarificationAnswerSchema] | None = None
    previous_market_search_snapshot: dict[str, Any] | None = None
    personal_cashflow: PersonalCashflowSchema | None = None
    use_saved_cashflow: bool = True
    include_web_signals: bool = True
    enable_market_web_search: bool = False
    include_ai_memo: bool = False
    minimum_reserve_months: StrictInt = Field(default=2, ge=0, le=36)
    n_simulations: StrictInt = Field(default=2000, ge=200, le=10000)
    seed: StrictInt | None = Field(default=None, ge=0, le=2**32 - 1)
    reasoning_effort: ReasoningEffort | None = "low"
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    conversation_title: str | None = Field(default=None, max_length=200)
    parent_analysis_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    client_request_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")

    @field_validator("idea_text")
    @classmethod
    def validate_idea_text(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 5:
            raise ValueError("idea_text must contain at least 5 non-whitespace characters")
        return stripped

    @field_validator("minimum_reserve_months", mode="before")
    @classmethod
    def normalize_venture_reserve_months(cls, value):
        if type(value) is float and value.is_integer():
            return int(value)
        return value


class VentureMemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    analysis_result: dict | None = None
    analyze_request: VentureAnalyzeRequest | None = None
    reasoning_effort: ReasoningEffort | None = "low"
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    analysis_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")

    @model_validator(mode="after")
    def validate_memo_source(self) -> "VentureMemoRequest":
        if self.analysis_result is None and self.analyze_request is None:
            raise ValueError("Either 'analysis_result' or 'analyze_request' must be provided")
        return self


FraudContractType = Literal["investment_contract", "employment_contract", "rental_contract"]
FraudDocumentType = Literal[
    "real_estate",
    "investment_contract",
    "employment_contract",
    "rental_contract",
]


class FraudContractTextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_type: FraudContractType
    contract_text: str = Field(min_length=1, max_length=200_000)
    include_web: bool = True
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    conversation_title: str | None = Field(default=None, max_length=200)

    @field_validator("contract_text")
    @classmethod
    def validate_contract_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("contract_text must not be empty")
        return stripped


class FraudEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: dict[str, Any]
    document_type: FraudDocumentType | None = None
    include_web: bool = False
    company_verification: dict[str, Any] | None = None
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    conversation_title: str | None = Field(default=None, max_length=200)

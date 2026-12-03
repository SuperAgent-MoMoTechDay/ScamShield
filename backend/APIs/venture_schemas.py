from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schemas import PersonalCashflowSchema, VentureAnalyzeRequest


class CreateVentureConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Hội thoại tư vấn kinh doanh mới", min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title must not be empty")
        return value


class VentureConversationResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    last_message_preview: str = ""
    latest_analysis_id: str | None = None
    active_analysis_id: str | None = None
    archived: bool = False
    schema_version: int = 1


class VentureConversationListResponse(BaseModel):
    items: list[VentureConversationResponse]
    next_page_token: str | None = None


class VentureMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    type: Literal["text", "analysis_result", "memo_result"]
    content: str | None = None
    analysis_ids: list[str] = Field(default_factory=list)
    reply_to_message_id: str | None = None
    request_id: str | None = None
    status: Literal["pending", "streaming", "completed", "failed"] = "completed"
    created_at: datetime


class VentureMessageListResponse(BaseModel):
    items: list[VentureMessageResponse]
    next_page_token: str | None = None


class VentureReportResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    verdict: Literal[
        "SCAM_BLOCK",
        "HIGH_RISK_AVOID",
        "CAUTION_MICRO_TEST",
        "VIABLE_WITH_GUARDRAILS",
        "INSUFFICIENT_DATA",
    ]
    risk_score: int | None = Field(default=None, ge=0, le=100)
    ml_classification: dict[str, Any]
    forensic_analysis: dict[str, Any]
    market_intelligence: dict[str, Any]
    polymorphic_simulation: dict[str, Any] | None = None
    opportunity_cost_comparison: list[dict[str, Any]]
    cashflow_stress_test: dict[str, Any]
    triggered_rules: list[dict[str, Any]]
    validation_playbook: dict[str, Any]
    ecosystem_links: dict[str, Any]
    ai_memo: dict[str, Any] | None = None


class VentureAnalysisError(BaseModel):
    code: str
    message: str


class VentureAnalysisResponse(BaseModel):
    id: str
    source_message_id: str
    request_id: str
    parent_analysis_id: str | None = None
    status: Literal["processing", "completed", "failed"]
    input_snapshot: VentureAnalyzeRequest
    cashflow_snapshot: PersonalCashflowSchema | None = None
    cashflow_source: Literal["request", "saved_profile", "none"]
    created_at: datetime
    completed_at: datetime | None = None
    result: VentureReportResponse | None = None
    error: VentureAnalysisError | None = None
    memo_status: Literal["not_requested", "processing", "completed", "failed"] = "not_requested"
    memo_generated_at: datetime | None = None
    execution_meta: dict[str, Any] = Field(default_factory=dict)
    schema_version: int = 1

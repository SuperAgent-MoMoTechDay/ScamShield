from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .schemas import FraudDocumentType


class CreateFraudConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Hội thoại kiểm tra gian lận mới", min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title must not be empty")
        return value


class FraudConversationResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    last_message_preview: str = ""
    latest_analysis_id: str | None = None
    active_analysis_id: str | None = None
    archived: bool = False
    schema_version: int = 1


class FraudConversationListResponse(BaseModel):
    items: list[FraudConversationResponse]
    next_page_token: str | None = None


class FraudAttachment(BaseModel):
    attachment_id: str
    filename: str
    content_type: str
    size_bytes: int = Field(ge=0)
    order: int = Field(ge=0)
    storage_path: str | None = None


class FraudMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    type: Literal["text", "document_upload", "structured_input", "analysis_result"]
    content: str | None = None
    attachments: list[FraudAttachment] = Field(default_factory=list)
    analysis_ids: list[str] = Field(default_factory=list)
    reply_to_message_id: str | None = None
    request_id: str | None = None
    status: Literal["pending", "streaming", "completed", "failed"] = "completed"
    created_at: datetime


class FraudMessageListResponse(BaseModel):
    items: list[FraudMessageResponse]
    next_page_token: str | None = None


class FraudReportResponse(BaseModel):
    document: dict[str, Any]
    risk: dict[str, Any]
    company_verification: dict[str, Any] | None = None
    verification_checklist: list[str]
    file_count: int | None = Field(default=None, ge=1)
    meta: dict[str, Any] = Field(default_factory=dict)


class FraudAnalysisError(BaseModel):
    code: str
    message: str


class FraudAnalysisResponse(BaseModel):
    id: str
    source_message_id: str
    request_id: str
    operation: Literal["analyze_file", "analyze_text", "evaluate"]
    document_type: FraudDocumentType
    status: Literal["processing", "completed", "failed"]
    include_web: bool
    verification_origin: Literal["backend_lookup", "client_supplied", "none"]
    created_at: datetime
    completed_at: datetime | None = None
    result: FraudReportResponse | None = None
    error: FraudAnalysisError | None = None
    schema_version: int = 1

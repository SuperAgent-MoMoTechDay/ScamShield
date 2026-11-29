from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreateRealEstateConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Hội thoại bất động sản mới", min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title must not be empty")
        return value


class RealEstateConversationResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    last_message_preview: str = ""
    latest_analysis_id: str | None = None
    active_analysis_id: str | None = None
    archived: bool = False
    schema_version: int = 1


class RealEstateConversationListResponse(BaseModel):
    items: list[RealEstateConversationResponse]
    next_page_token: str | None = None


class RealEstateAttachment(BaseModel):
    attachment_id: str
    filename: str
    content_type: str
    size_bytes: int = Field(ge=0)
    order: int = Field(ge=0)
    storage_path: str | None = None


class RealEstateMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    type: Literal["text", "document_upload", "analysis_result"]
    content: str | None = None
    attachments: list[RealEstateAttachment] = Field(default_factory=list)
    analysis_ids: list[str] = Field(default_factory=list)
    reply_to_message_id: str | None = None
    request_id: str | None = None
    status: Literal["pending", "streaming", "completed", "failed"] = "completed"
    created_at: datetime


class RealEstateMessageListResponse(BaseModel):
    items: list[RealEstateMessageResponse]
    next_page_token: str | None = None


class RealEstateReportResponse(BaseModel):
    document: dict[str, Any]
    risk: dict[str, Any]
    planning: dict[str, Any]
    verification_checklist: list[str]
    page_count: int = Field(ge=1)


class RealEstateAnalysisError(BaseModel):
    code: str
    message: str


class RealEstateAnalysisResponse(BaseModel):
    id: str
    source_message_id: str
    request_id: str
    status: Literal["processing", "completed", "failed"]
    include_web: bool
    created_at: datetime
    completed_at: datetime | None = None
    result: RealEstateReportResponse | None = None
    error: RealEstateAnalysisError | None = None
    schema_version: int = 1

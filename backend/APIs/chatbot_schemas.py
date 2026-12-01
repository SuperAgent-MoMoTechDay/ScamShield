"""Pydantic request/response schemas for ScamShield Chatbot APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChatbotModuleType = Literal[
    "fraud",
    "real-estate",
    "venture",
    "cashflow",
    "stock",
    "gold",
    "generic",
]
ImportableFirebaseModule = Literal["real-estate", "fraud", "venture"]
ChatbotIntentType = Literal["module_routing", "report_qa", "general"]
ChatbotModeType = Literal["auto", "module_router", "report_qa"]


class ChatHistoryItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12_000)


class ImportReportSource(BaseModel):
    """Reference to an existing report stored in Firebase under a ScamShield module."""

    model_config = ConfigDict(extra="forbid")

    module: ImportableFirebaseModule
    conversation_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    analysis_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    title: str | None = Field(default=None, max_length=200)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned[:200] if cleaned else None


class InlineReportContext(BaseModel):
    """Inline report JSON passed directly from the active workspace page."""

    model_config = ConfigDict(extra="forbid")

    module: ChatbotModuleType
    title: str | None = Field(default=None, max_length=200)
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    analysis_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    report: dict[str, Any]

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned[:200] if cleaned else None

    @field_validator("conversation_id", "analysis_id", mode="before")
    @classmethod
    def normalize_optional_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class ModuleSuggestionResponse(BaseModel):
    module: Literal["fraud", "real-estate", "venture", "cashflow", "stock", "gold"]
    title: str
    short_label: str
    description: str
    route: str
    cta_label: str
    available_in_ui: bool
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    prefill: str | None = None


class ReportContextMetaResponse(BaseModel):
    module: ChatbotModuleType
    module_label: str
    title: str
    conversation_id: str | None = None
    analysis_id: str | None = None
    verdict: str | None = None
    verdict_label: str | None = None
    risk_score: float | None = None
    summary: str = ""
    source: Literal["firebase", "inline"] = "inline"
    starter_questions: list[str] = Field(default_factory=list)


class ChatbotChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4_000)
    mode: ChatbotModeType = "auto"
    context_module: ChatbotModuleType | None = None
    conversation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")
    conversation_title: str | None = Field(default=None, max_length=200)
    history: list[ChatHistoryItem] | None = Field(default=None, max_length=40)
    report_context: InlineReportContext | None = None
    import_source: ImportReportSource | None = None
    persist_to_firebase: bool = True

    @field_validator("conversation_id", mode="before")
    @classmethod
    def normalize_conversation_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("conversation_title", mode="before")
    @classmethod
    def normalize_conversation_title(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned[:200] if cleaned else None

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Nội dung câu hỏi không được để trống.")
        return cleaned


class ChatbotChatResponse(BaseModel):
    reply: str
    intent: ChatbotIntentType
    suggested_modules: list[ModuleSuggestionResponse] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    used_llm: bool = False
    model: str | None = None
    history_window_used: int = 0
    conversation_id: str | None = None
    persistence_scheduled: bool = False
    report_meta: ReportContextMetaResponse | None = None


class DetectModuleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=2_000)
    allow_llm_fallback: bool = False

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Nội dung câu hỏi không được để trống.")
        return cleaned


class ImportReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    module: ImportableFirebaseModule
    conversation_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    analysis_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    title: str | None = Field(default=None, max_length=200)
    chatbot_conversation_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    create_chatbot_conversation: bool = False

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned[:200] if cleaned else None

    @field_validator("chatbot_conversation_id", mode="before")
    @classmethod
    def normalize_chatbot_conversation_id(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class ImportReportResponse(BaseModel):
    report_meta: ReportContextMetaResponse
    report: dict[str, Any]
    chatbot_conversation_id: str | None = None


class CreateChatbotConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="Cuộc trò chuyện AI mới", min_length=1, max_length=200)
    context_module: ChatbotModuleType | None = None
    context_conversation_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    context_analysis_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    context_title: str | None = Field(default=None, max_length=200)
    context_verdict: str | None = Field(default=None, max_length=60)
    context_risk_score: float | None = None
    context_summary: str | None = Field(default=None, max_length=500)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Title must not be empty")
        return cleaned


class UpdateChatbotContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context_module: ChatbotModuleType | None = None
    context_conversation_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    context_analysis_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    context_title: str | None = Field(default=None, max_length=200)
    context_verdict: str | None = Field(default=None, max_length=60)
    context_risk_score: float | None = None
    context_summary: str | None = Field(default=None, max_length=500)
    context_snapshot: dict[str, Any] | None = None


class SyncChatbotTurnRequest(BaseModel):
    """Explicitly sync a user+assistant turn to Firebase after answering."""

    model_config = ConfigDict(extra="forbid")

    user_message: str = Field(min_length=1, max_length=4_000)
    assistant_reply: str = Field(min_length=1, max_length=20_000)
    intent: ChatbotIntentType = "general"
    suggested_modules: list[ModuleSuggestionResponse] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    create_conversation_if_missing: bool = False
    conversation_title: str | None = Field(default=None, max_length=200)
    context_module: ChatbotModuleType | None = None
    context_conversation_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    context_analysis_id: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$"
    )
    context_title: str | None = Field(default=None, max_length=200)
    context_verdict: str | None = Field(default=None, max_length=60)
    context_risk_score: float | None = None
    context_summary: str | None = Field(default=None, max_length=500)
    context_snapshot: dict[str, Any] | None = None


class SyncChatbotTurnResponse(BaseModel):
    conversation_id: str
    user_message_id: str
    assistant_message_id: str
    request_id: str


class ChatbotConversationResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    last_message_preview: str = ""
    context_module: str | None = None
    context_conversation_id: str | None = None
    context_analysis_id: str | None = None
    context_title: str | None = None
    context_verdict: str | None = None
    context_risk_score: float | None = None
    context_summary: str | None = None
    context_snapshot: dict[str, Any] | None = None
    archived: bool = False
    schema_version: int = 1


class ChatbotConversationListResponse(BaseModel):
    items: list[ChatbotConversationResponse]
    next_page_token: str | None = None


class ChatbotMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    intent: ChatbotIntentType = "general"
    suggested_modules: list[ModuleSuggestionResponse] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    reply_to_message_id: str | None = None
    request_id: str | None = None
    created_at: datetime


class ChatbotMessageListResponse(BaseModel):
    items: list[ChatbotMessageResponse]
    next_page_token: str | None = None

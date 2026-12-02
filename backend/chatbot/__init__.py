"""ScamShield Chatbot module: lightweight module router + LangChain Report Q&A."""

from .chain import (
    MODULE_QA_PROMPT_FILES,
    build_general_assistant_chain,
    build_module_router_chain,
    build_report_qa_chain,
    load_prompt_text,
    load_report_qa_system_prompt,
)
from .context_formatter import (
    ImportedReportContext,
    format_report_for_prompt,
    normalize_report_context,
)
from .llm import ScamShieldChatModel
from .memory import MAX_HISTORY_MESSAGES, build_history_messages, trim_history_records
from .router import (
    MODULE_CATALOG,
    ModuleSuggestion,
    RoutingResult,
    detect_module_intent,
)
from .service import ChatStreamEvent, ChatbotReply, ChatbotService

__all__ = [
    "ChatStreamEvent",
    "ChatbotReply",
    "ChatbotService",
    "ImportedReportContext",
    "MAX_HISTORY_MESSAGES",
    "MODULE_CATALOG",
    "MODULE_QA_PROMPT_FILES",
    "ModuleSuggestion",
    "RoutingResult",
    "ScamShieldChatModel",
    "build_general_assistant_chain",
    "build_history_messages",
    "build_module_router_chain",
    "build_report_qa_chain",
    "detect_module_intent",
    "format_report_for_prompt",
    "load_prompt_text",
    "load_report_qa_system_prompt",
    "normalize_report_context",
    "trim_history_records",
]

"""LangChain LCEL chains for ScamShield Chatbot (prompts loaded from prompts/*.md)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import Runnable

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


@lru_cache(maxsize=8)
def load_prompt_text(filename: str) -> str:
    """Read and cache a Markdown system prompt from `backend/chatbot/prompts/`."""
    path = PROMPTS_DIR / filename
    return path.read_text(encoding="utf-8").strip()


def build_report_qa_prompt() -> ChatPromptTemplate:
    """ChatPromptTemplate for Function 2: grounded Report Q&A with 10-message history."""
    system_prompt = load_prompt_text("report_qa_system.md")
    return ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            (
                "system",
                "### BỐI CẢNH BÁO CÁO ĐÃ NHẬP (CHỈ DÙNG DỮ LIỆU DƯỚI ĐÂY)\n{report_context}",
            ),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{question}"),
        ]
    )


def build_report_qa_chain(llm: BaseChatModel) -> Runnable:
    """Build standard LCEL chain: `report_qa_prompt | llm | StrOutputParser()`."""
    return build_report_qa_prompt() | llm | StrOutputParser()


def build_module_router_prompt() -> ChatPromptTemplate:
    """ChatPromptTemplate for optional LLM fallback of Function 1 (module routing)."""
    system_prompt = load_prompt_text("module_router_system.md")
    return ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{question}"),
        ]
    )


def build_module_router_chain(llm: BaseChatModel) -> Runnable:
    """Build standard LCEL chain for LLM-assisted module detection."""
    return build_module_router_prompt() | llm | StrOutputParser()


def build_general_assistant_prompt() -> ChatPromptTemplate:
    """ChatPromptTemplate for general ScamShield guidance."""
    system_prompt = load_prompt_text("general_assistant_system.md")
    return ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            MessagesPlaceholder(variable_name="history"),
            ("human", "{question}"),
        ]
    )


def build_general_assistant_chain(llm: BaseChatModel) -> Runnable:
    """Build standard LCEL chain for general guidance with 10-message memory."""
    return build_general_assistant_prompt() | llm | StrOutputParser()

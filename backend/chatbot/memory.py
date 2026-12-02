"""Sliding-window conversation memory (keeps the 10 most recent messages)."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

MAX_HISTORY_MESSAGES = 10
MAX_HISTORY_MSG_CHARS = 2400


def trim_history_records(
    raw_messages: Sequence[Mapping[str, Any]] | None,
    *,
    max_messages: int = MAX_HISTORY_MESSAGES,
    max_chars_per_message: int = MAX_HISTORY_MSG_CHARS,
) -> list[dict[str, str]]:
    """Normalize and slice raw history dictionaries to the latest `max_messages` turns."""
    if not raw_messages or max_messages <= 0:
        return []

    cleaned: list[dict[str, str]] = []
    for item in raw_messages:
        role = str(item.get("role") or "").strip().lower()
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        if max_chars_per_message > 0 and len(content) > max_chars_per_message:
            content = content[: max_chars_per_message - 1].rstrip() + "…"
        if role in ("user", "human"):
            cleaned.append({"role": "user", "content": content})
        elif role in ("assistant", "ai"):
            cleaned.append({"role": "assistant", "content": content})

    if len(cleaned) > max_messages:
        return cleaned[-max_messages:]
    return cleaned


def build_history_messages(
    raw_messages: Sequence[Mapping[str, Any]] | None,
    *,
    max_messages: int = MAX_HISTORY_MESSAGES,
) -> list[BaseMessage]:
    """Convert raw history dicts to LangChain HumanMessage / AIMessage list (max 10)."""
    trimmed = trim_history_records(raw_messages, max_messages=max_messages)
    lc_messages: list[BaseMessage] = []
    for item in trimmed:
        if item["role"] == "user":
            lc_messages.append(HumanMessage(content=item["content"]))
        else:
            lc_messages.append(AIMessage(content=item["content"]))
    return lc_messages

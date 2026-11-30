"""LangChain-compatible ChatModel using ScamShield's configured OpenAI / DeepSeek endpoints."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, List, Optional

import httpx
from dotenv import load_dotenv
from langchain_core.callbacks.manager import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.summarize import DEEPSEEK_API_URL, DEEPSEEK_MODEL

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger("backend.chatbot.llm")

DEFAULT_CHATBOT_TIMEOUT_S = 60.0
DEFAULT_CHATBOT_TEMPERATURE = 0.25


def _role_for_message(message: BaseMessage) -> str:
    if isinstance(message, SystemMessage):
        return "system"
    if isinstance(message, HumanMessage):
        return "user"
    if isinstance(message, AIMessage):
        return "assistant"
    msg_type = getattr(message, "type", "user")
    if msg_type == "human":
        return "user"
    if msg_type == "ai":
        return "assistant"
    if msg_type == "system":
        return "system"
    return "user"


def _serialize_messages(messages: List[BaseMessage]) -> list[dict[str, str]]:
    serialized: list[dict[str, str]] = []
    for msg in messages:
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        serialized.append({"role": _role_for_message(msg), "content": content})
    return serialized


def _extract_choice_content(data: dict[str, Any]) -> str:
    if "error" in data:
        err = data["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise RuntimeError(f"LLM API error: {msg}")
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("LLM API returned empty choices")
    content = choices[0].get("message", {}).get("content")
    if not isinstance(content, str):
        content = str(content or "")
    return content.strip()


class ScamShieldChatModel(BaseChatModel):
    """LangChain BaseChatModel speaking OpenAI-compatible Chat Completions.

    Primary provider: `OPENAI_API_KEY` against `CHATBOT_API_BASE_URL` (defaults to
    project-wide `OCR_API_BASE_URL`) with model `CHATBOT_MODEL` (defaults to `OCR_DEFAULT_MODEL`).
    Optional fallback: `LLM_API_KEY` against DeepSeek if primary fails and fallback is enabled.
    """

    api_key: Optional[str] = Field(default=None)
    base_url: str = Field(default_factory=lambda: os.getenv("CHATBOT_API_BASE_URL") or OCR_API_BASE_URL)
    model_name: str = Field(default_factory=lambda: os.getenv("CHATBOT_MODEL") or OCR_DEFAULT_MODEL)
    fallback_api_key: Optional[str] = Field(default=None)
    fallback_url: str = Field(default=DEEPSEEK_API_URL)
    fallback_model: str = Field(default=DEEPSEEK_MODEL)
    temperature: float = Field(default=DEFAULT_CHATBOT_TEMPERATURE)
    timeout: float = Field(default=DEFAULT_CHATBOT_TIMEOUT_S)
    reasoning_effort: Optional[str] = Field(default="low")
    response_format: Optional[dict[str, Any]] = Field(default=None)
    enable_fallback: bool = Field(default=True)

    def _resolve_primary_key(self) -> Optional[str]:
        return (self.api_key or os.getenv("OPENAI_API_KEY") or "").strip() or None

    def _resolve_fallback_key(self) -> Optional[str]:
        return (self.fallback_api_key or os.getenv("LLM_API_KEY") or "").strip() or None

    @property
    def is_configured(self) -> bool:
        return bool(self._resolve_primary_key() or (self.enable_fallback and self._resolve_fallback_key()))

    @property
    def _llm_type(self) -> str:
        return "scamshield-openai-compatible"

    def _build_payload(
        self,
        serialized_messages: list[dict[str, str]],
        *,
        model: str,
        include_reasoning: bool,
        stop: Optional[List[str]] = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": serialized_messages,
            "temperature": self.temperature,
        }
        if include_reasoning and self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if self.response_format is not None:
            payload["response_format"] = self.response_format
        if stop:
            payload["stop"] = stop
        return payload

    def _to_chat_result(self, text: str, used_model: str) -> ChatResult:
        generation = ChatGeneration(
            message=AIMessage(content=text, response_metadata={"model": used_model})
        )
        return ChatResult(generations=[generation], llm_output={"model_name": used_model})

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        serialized = _serialize_messages(messages)
        primary_key = self._resolve_primary_key()
        fallback_key = self._resolve_fallback_key() if self.enable_fallback else None

        if not primary_key and not fallback_key:
            raise ValueError("Missing OPENAI_API_KEY (and LLM_API_KEY) in environment")

        last_exc: Exception | None = None
        if primary_key:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            payload = self._build_payload(
                serialized, model=self.model_name, include_reasoning=True, stop=stop
            )
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    resp = client.post(
                        url,
                        headers={"Authorization": f"Bearer {primary_key}"},
                        json=payload,
                    )
                    resp.raise_for_status()
                    text = _extract_choice_content(resp.json())
                return self._to_chat_result(text, self.model_name)
            except Exception as exc:
                last_exc = exc
                logger.warning("Primary chatbot LLM call failed (%s): %s", self.model_name, exc)

        if fallback_key:
            payload = self._build_payload(
                serialized, model=self.fallback_model, include_reasoning=False, stop=stop
            )
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    self.fallback_url,
                    headers={"Authorization": f"Bearer {fallback_key}"},
                    json=payload,
                )
                resp.raise_for_status()
                text = _extract_choice_content(resp.json())
            return self._to_chat_result(text, self.fallback_model)

        assert last_exc is not None
        raise last_exc

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        serialized = _serialize_messages(messages)
        primary_key = self._resolve_primary_key()
        fallback_key = self._resolve_fallback_key() if self.enable_fallback else None

        if not primary_key and not fallback_key:
            raise ValueError("Missing OPENAI_API_KEY (and LLM_API_KEY) in environment")

        last_exc: Exception | None = None
        if primary_key:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            payload = self._build_payload(
                serialized, model=self.model_name, include_reasoning=True, stop=stop
            )
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(
                        url,
                        headers={"Authorization": f"Bearer {primary_key}"},
                        json=payload,
                    )
                    resp.raise_for_status()
                    text = _extract_choice_content(resp.json())
                return self._to_chat_result(text, self.model_name)
            except Exception as exc:
                last_exc = exc
                logger.warning("Primary async chatbot LLM call failed (%s): %s", self.model_name, exc)

        if fallback_key:
            payload = self._build_payload(
                serialized, model=self.fallback_model, include_reasoning=False, stop=stop
            )
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    self.fallback_url,
                    headers={"Authorization": f"Bearer {fallback_key}"},
                    json=payload,
                )
                resp.raise_for_status()
                text = _extract_choice_content(resp.json())
            return self._to_chat_result(text, self.fallback_model)

        assert last_exc is not None
        raise last_exc

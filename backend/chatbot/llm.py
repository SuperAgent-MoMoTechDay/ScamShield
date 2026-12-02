"""LangChain-compatible ChatModel using ScamShield's configured OpenAI / DeepSeek endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, AsyncIterator, List, Optional
from weakref import WeakKeyDictionary

import httpx
from dotenv import load_dotenv
from langchain_core.callbacks.manager import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    SystemMessage,
)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field

from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.summarize import DEEPSEEK_API_URL, DEEPSEEK_MODEL

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger("backend.chatbot.llm")

DEFAULT_CHATBOT_TIMEOUT_S = 45.0
DEFAULT_CHATBOT_CONNECT_TIMEOUT_S = 10.0
DEFAULT_CHATBOT_TEMPERATURE = 0.25
DEFAULT_CHATBOT_MAX_TOKENS = 1400

# Keep one pooled AsyncClient per running event loop so production reuses TLS/TCP
# connections while IsolatedAsyncioTestCase (new loop per test) never sees closed-loop errors.
_LOOP_ASYNC_CLIENTS: WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = (
    WeakKeyDictionary()
)


def _get_shared_async_client() -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    client = _LOOP_ASYNC_CLIENTS.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            limits=httpx.Limits(
                max_keepalive_connections=20,
                max_connections=50,
                keepalive_expiry=60.0,
            ),
        )
        _LOOP_ASYNC_CLIENTS[loop] = client
    return client


def _default_reasoning_effort() -> Optional[str]:
    raw = os.getenv("CHATBOT_REASONING_EFFORT")
    if raw is None:
        return "low"
    cleaned = raw.strip().lower()
    if cleaned in ("", "none", "off", "false", "0"):
        return None
    return cleaned


def _default_max_tokens() -> Optional[int]:
    raw = (os.getenv("CHATBOT_MAX_TOKENS") or "").strip()
    if not raw:
        return DEFAULT_CHATBOT_MAX_TOKENS
    try:
        parsed = int(raw)
        return parsed if parsed > 0 else None
    except ValueError:
        return DEFAULT_CHATBOT_MAX_TOKENS


def _build_timeout(read_timeout: float) -> httpx.Timeout:
    connect = min(DEFAULT_CHATBOT_CONNECT_TIMEOUT_S, read_timeout)
    return httpx.Timeout(
        connect=connect,
        read=read_timeout,
        write=15.0,
        pool=connect,
    )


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


def _extract_stream_delta(data: dict[str, Any]) -> str:
    if "error" in data:
        err = data["error"]
        msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise RuntimeError(f"LLM API error: {msg}")
    choices = data.get("choices") or []
    if not choices:
        return ""
    choice = choices[0]
    delta = choice.get("delta")
    if isinstance(delta, dict):
        content = delta.get("content")
        return content if isinstance(content, str) else ""
    message = choice.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        return content if isinstance(content, str) else ""
    return ""


async def _iter_sse_content_chunks(
    client: httpx.AsyncClient,
    *,
    url: str,
    api_key: str,
    payload: dict[str, Any],
    timeout: httpx.Timeout,
) -> AsyncIterator[str]:
    """Stream text deltas from an OpenAI-compatible `/chat/completions` SSE endpoint.

    Also handles providers that ignore `stream=True` and return plain `application/json`.
    """
    stream_payload = {**payload, "stream": True}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "text/event-stream",
    }
    async with client.stream(
        "POST",
        url,
        headers=headers,
        json=stream_payload,
        timeout=timeout,
    ) as resp:
        resp.raise_for_status()
        content_type = (resp.headers.get("content-type") or "").lower()
        if "application/json" in content_type:
            raw_body = await resp.aread()
            text = _extract_choice_content(json.loads(raw_body.decode("utf-8")))
            if text:
                yield text
            return

        async for raw_line in resp.aiter_lines():
            line = raw_line.strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if not data_str:
                continue
            if data_str == "[DONE]":
                break
            try:
                event_obj = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            if not isinstance(event_obj, dict):
                continue
            delta_text = _extract_stream_delta(event_obj)
            if delta_text:
                yield delta_text


class ScamShieldChatModel(BaseChatModel):
    """LangChain BaseChatModel speaking OpenAI-compatible Chat Completions.

    Primary provider: `OPENAI_API_KEY` against `CHATBOT_API_BASE_URL` (defaults to
    project-wide `OCR_API_BASE_URL`) with model `CHATBOT_MODEL` (defaults to `OCR_DEFAULT_MODEL`).
    Optional fallback: `LLM_API_KEY` against DeepSeek if primary fails and fallback is enabled.
    """

    api_key: Optional[str] = Field(default=None)
    base_url: str = Field(
        default_factory=lambda: os.getenv("CHATBOT_API_BASE_URL") or OCR_API_BASE_URL
    )
    model_name: str = Field(
        default_factory=lambda: os.getenv("CHATBOT_MODEL") or OCR_DEFAULT_MODEL
    )
    fallback_api_key: Optional[str] = Field(default=None)
    fallback_url: str = Field(default=DEEPSEEK_API_URL)
    fallback_model: str = Field(default=DEEPSEEK_MODEL)
    temperature: float = Field(default=DEFAULT_CHATBOT_TEMPERATURE)
    max_tokens: Optional[int] = Field(default_factory=_default_max_tokens)
    timeout: float = Field(default=DEFAULT_CHATBOT_TIMEOUT_S)
    reasoning_effort: Optional[str] = Field(default_factory=_default_reasoning_effort)
    response_format: Optional[dict[str, Any]] = Field(default=None)
    enable_fallback: bool = Field(default=True)

    def _resolve_primary_key(self) -> Optional[str]:
        return (self.api_key or os.getenv("OPENAI_API_KEY") or "").strip() or None

    def _resolve_fallback_key(self) -> Optional[str]:
        return (self.fallback_api_key or os.getenv("LLM_API_KEY") or "").strip() or None

    @property
    def is_configured(self) -> bool:
        return bool(
            self._resolve_primary_key()
            or (self.enable_fallback and self._resolve_fallback_key())
        )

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
        if self.max_tokens is not None and self.max_tokens > 0:
            payload["max_tokens"] = self.max_tokens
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

        timeout_cfg = _build_timeout(self.timeout)
        last_exc: Exception | None = None
        if primary_key:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            payload = self._build_payload(
                serialized, model=self.model_name, include_reasoning=True, stop=stop
            )
            try:
                with httpx.Client(timeout=timeout_cfg) as client:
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
            with httpx.Client(timeout=timeout_cfg) as client:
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

        client = _get_shared_async_client()
        timeout_cfg = _build_timeout(self.timeout)
        last_exc: Exception | None = None
        if primary_key:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            payload = self._build_payload(
                serialized, model=self.model_name, include_reasoning=True, stop=stop
            )
            try:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {primary_key}"},
                    json=payload,
                    timeout=timeout_cfg,
                )
                resp.raise_for_status()
                text = _extract_choice_content(resp.json())
                return self._to_chat_result(text, self.model_name)
            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Primary async chatbot LLM call failed (%s): %s", self.model_name, exc
                )

        if fallback_key:
            payload = self._build_payload(
                serialized, model=self.fallback_model, include_reasoning=False, stop=stop
            )
            resp = await client.post(
                self.fallback_url,
                headers={"Authorization": f"Bearer {fallback_key}"},
                json=payload,
                timeout=timeout_cfg,
            )
            resp.raise_for_status()
            text = _extract_choice_content(resp.json())
            return self._to_chat_result(text, self.fallback_model)

        assert last_exc is not None
        raise last_exc

    async def _astream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        serialized = _serialize_messages(messages)
        primary_key = self._resolve_primary_key()
        fallback_key = self._resolve_fallback_key() if self.enable_fallback else None

        if not primary_key and not fallback_key:
            raise ValueError("Missing OPENAI_API_KEY (and LLM_API_KEY) in environment")

        client = _get_shared_async_client()
        timeout_cfg = _build_timeout(self.timeout)
        last_exc: Exception | None = None

        if primary_key:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            payload = self._build_payload(
                serialized, model=self.model_name, include_reasoning=True, stop=stop
            )
            emitted_any = False
            try:
                async for delta_text in _iter_sse_content_chunks(
                    client,
                    url=url,
                    api_key=primary_key,
                    payload=payload,
                    timeout=timeout_cfg,
                ):
                    emitted_any = True
                    if run_manager:
                        await run_manager.on_llm_new_token(delta_text)
                    yield ChatGenerationChunk(
                        message=AIMessageChunk(
                            content=delta_text,
                            response_metadata={"model": self.model_name},
                        )
                    )
                if emitted_any:
                    return
                raise RuntimeError("Primary streaming LLM returned empty response")
            except Exception as exc:
                if emitted_any:
                    raise
                last_exc = exc
                logger.warning(
                    "Primary streaming chatbot LLM call failed (%s): %s",
                    self.model_name,
                    exc,
                )

        if fallback_key:
            payload = self._build_payload(
                serialized, model=self.fallback_model, include_reasoning=False, stop=stop
            )
            emitted_fallback = False
            async for delta_text in _iter_sse_content_chunks(
                client,
                url=self.fallback_url,
                api_key=fallback_key,
                payload=payload,
                timeout=timeout_cfg,
            ):
                emitted_fallback = True
                if run_manager:
                    await run_manager.on_llm_new_token(delta_text)
                yield ChatGenerationChunk(
                    message=AIMessageChunk(
                        content=delta_text,
                        response_metadata={"model": self.fallback_model},
                    )
                )
            if emitted_fallback:
                return
            raise RuntimeError("Fallback streaming LLM returned empty response")

        assert last_exc is not None
        raise last_exc

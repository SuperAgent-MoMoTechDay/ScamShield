"""High-level ChatbotService combining Function 1 (Module Router) and Function 2 (Report Q&A)."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Mapping, Sequence

from langchain_core.language_models.chat_models import BaseChatModel

from .chain import (
    build_general_assistant_chain,
    build_module_router_chain,
    build_report_qa_chain,
)
from .context_formatter import (
    ImportedReportContext,
    build_starter_questions,
    format_report_for_prompt,
)
from .llm import ScamShieldChatModel
from .memory import MAX_HISTORY_MESSAGES, build_history_messages
from .router import (
    MODULE_CATALOG,
    ModuleSuggestion,
    build_module_overview_reply,
    build_suggestion_for_module,
    detect_module_intent,
)

logger = logging.getLogger("backend.chatbot.service")

ChatMode = Literal["auto", "module_router", "report_qa"]
ChatIntent = Literal["module_routing", "report_qa", "general"]

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


@dataclass
class ChatbotReply:
    reply: str
    intent: ChatIntent
    suggested_modules: list[ModuleSuggestion] = field(default_factory=list)
    follow_up_questions: list[str] = field(default_factory=list)
    used_llm: bool = False
    model: str | None = None
    history_window_used: int = 0
    report_meta: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "reply": self.reply,
            "intent": self.intent,
            "suggested_modules": [item.to_dict() for item in self.suggested_modules],
            "follow_up_questions": list(self.follow_up_questions),
            "used_llm": self.used_llm,
            "model": self.model,
            "history_window_used": self.history_window_used,
            "report_meta": self.report_meta,
        }


@dataclass
class ChatStreamEvent:
    """Single unit yielded by `ChatbotService.chat_stream`."""

    type: Literal["meta", "delta", "done"]
    text: str | None = None
    reply: ChatbotReply | None = None
    meta: dict[str, Any] | None = None


def _parse_router_json(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    match = _JSON_FENCE_RE.search(text)
    if match:
        text = match.group(1).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None


def _build_report_followup_questions(
    context: ImportedReportContext,
    user_question: str,
) -> list[str]:
    """Offer contextual follow-up chips excluding near-duplicates of the user's current question."""
    q_lower = user_question.strip().lower()
    candidates = build_starter_questions(context.module, context.report)
    filtered = [c for c in candidates if c.lower() != q_lower]
    return filtered[:3]


class ChatbotService:
    """Coordinates lightweight module detection (Fn 1) and LangChain Report Q&A (Fn 2)."""

    def __init__(
        self,
        llm: BaseChatModel | None = None,
        router_llm: BaseChatModel | None = None,
        max_history_messages: int = MAX_HISTORY_MESSAGES,
    ) -> None:
        self._llm = llm
        self._router_llm = router_llm
        self.max_history_messages = max_history_messages

    def _get_llm(self) -> BaseChatModel:
        if self._llm is None:
            self._llm = ScamShieldChatModel()
        return self._llm

    def _get_router_llm(self) -> BaseChatModel:
        if self._router_llm is None:
            if self._llm is not None:
                return self._llm
            self._router_llm = ScamShieldChatModel(
                temperature=0.0,
                max_tokens=320,
                response_format={"type": "json_object"},
            )
        return self._router_llm

    def _can_call_llm(self, model: BaseChatModel) -> bool:
        if isinstance(model, ScamShieldChatModel):
            return model.is_configured
        # Custom injected BaseChatModel (e.g. unit test fake) is assumed callable.
        return True

    def _model_label(self, model: BaseChatModel) -> str:
        return getattr(model, "model_name", None) or getattr(model, "_llm_type", "langchain")

    async def detect_module(
        self,
        message: str,
        *,
        history: Sequence[Mapping[str, Any]] | None = None,
        allow_llm_fallback: bool = True,
    ) -> ChatbotReply:
        """Function 1: Fast lightweight module router with optional LLM fallback."""
        lc_history = build_history_messages(history, max_messages=self.max_history_messages)
        routing = detect_module_intent(message)
        if routing.matched:
            return ChatbotReply(
                reply=routing.reply_markdown,
                intent="module_routing",
                suggested_modules=routing.suggestions,
                follow_up_questions=routing.follow_up_questions,
                used_llm=False,
                model="lightweight-keyword-router",
                history_window_used=len(lc_history),
            )

        if allow_llm_fallback:
            router_llm = self._get_router_llm()
            if self._can_call_llm(router_llm):
                try:
                    chain = build_module_router_chain(router_llm)
                    raw = await chain.ainvoke(
                        {"history": lc_history, "question": message.strip()}
                    )
                    parsed = _parse_router_json(raw)
                    if parsed:
                        module_key = str(parsed.get("module") or "none").strip()
                        reply_md = str(parsed.get("reply_markdown") or "").strip()
                        reason = str(parsed.get("reason") or "").strip()
                        raw_conf = parsed.get("confidence", 0.7)
                        confidence = float(raw_conf) if isinstance(raw_conf, (int, float)) else 0.7

                        if module_key in MODULE_CATALOG:
                            suggestion = build_suggestion_for_module(
                                module_key,  # type: ignore[arg-type]
                                confidence=confidence,
                                reason=reason,
                                original_message=message,
                            )
                            return ChatbotReply(
                                reply=reply_md or build_module_overview_reply(),
                                intent="module_routing",
                                suggested_modules=[suggestion],
                                follow_up_questions=[
                                    f"Cần chuẩn bị gì trước khi dùng {suggestion.short_label}?",
                                    "Tôi muốn xem danh sách các phân hệ khác của ScamShield",
                                ],
                                used_llm=True,
                                model=self._model_label(router_llm),
                                history_window_used=len(lc_history),
                            )

                        if reply_md:
                            return ChatbotReply(
                                reply=reply_md,
                                intent="general",
                                suggested_modules=[],
                                follow_up_questions=routing.follow_up_questions,
                                used_llm=True,
                                model=self._model_label(router_llm),
                                history_window_used=len(lc_history),
                            )
                except Exception as exc:
                    logger.warning("LLM router fallback failed, using template overview: %s", exc)

        return ChatbotReply(
            reply=routing.reply_markdown,
            intent="general",
            suggested_modules=[],
            follow_up_questions=routing.follow_up_questions,
            used_llm=False,
            model="lightweight-keyword-router",
            history_window_used=len(lc_history),
        )

    async def answer_about_report(
        self,
        message: str,
        *,
        report_context: ImportedReportContext,
        history: Sequence[Mapping[str, Any]] | None = None,
    ) -> ChatbotReply:
        """Function 2: Grounded LangChain Q&A over an imported module report (last 10 messages)."""
        lc_history = build_history_messages(history, max_messages=self.max_history_messages)
        formatted_context = format_report_for_prompt(report_context)

        llm = self._get_llm()
        if not self._can_call_llm(llm):
            raise ValueError(
                "Chưa cấu hình OPENAI_API_KEY (hoặc LLM_API_KEY) trên máy chủ để trả lời câu hỏi về báo cáo."
            )

        chain = build_report_qa_chain(llm, module=report_context.module)
        answer = await chain.ainvoke(
            {
                "report_context": formatted_context,
                "history": lc_history,
                "question": message.strip(),
            }
        )
        cleaned_answer = (answer or "").strip()
        if not cleaned_answer:
            raise RuntimeError("Mô hình AI không trả về nội dung phản hồi.")

        return ChatbotReply(
            reply=cleaned_answer,
            intent="report_qa",
            suggested_modules=[],
            follow_up_questions=_build_report_followup_questions(report_context, message),
            used_llm=True,
            model=self._model_label(llm),
            history_window_used=len(lc_history),
            report_meta=report_context.to_metadata_dict(),
        )

    async def chat(
        self,
        message: str,
        *,
        history: Sequence[Mapping[str, Any]] | None = None,
        report_context: ImportedReportContext | None = None,
        mode: ChatMode = "auto",
        context_module: str | None = None,
    ) -> ChatbotReply:
        """Unified entrypoint routing between Function 1 (module router) and Function 2 (report Q&A)."""
        cleaned_message = message.strip()
        if not cleaned_message:
            raise ValueError("Nội dung câu hỏi không được để trống.")

        if mode == "module_router":
            return await self.detect_module(
                cleaned_message, history=history, allow_llm_fallback=True
            )

        if report_context is not None:
            return await self.answer_about_report(
                cleaned_message,
                report_context=report_context,
                history=history,
            )

        if mode == "report_qa":
            return ChatbotReply(
                reply=(
                    "### Chưa có báo cáo nào được nhập vào cuộc trò chuyện\n\n"
                    "Để tôi phân tích và giải đáp chính xác theo dữ liệu báo cáo, bạn hãy:\n"
                    "- Nhấn nút **Nhập báo cáo** ngay phía trên để chọn báo cáo đã lưu từ **BĐS**, **Hợp đồng** hoặc **Khởi nghiệp**.\n"
                    "- Hoặc mở trực tiếp một báo cáo rồi bấm nút **Hỏi AI**.\n\n"
                    "> [!NOTE] Tôi chỉ phân tích dựa trên nội dung báo cáo đã được nhập để đảm bảo không suy diễn sai lệch."
                ),
                intent="general",
                suggested_modules=[],
                follow_up_questions=[
                    "Tôi muốn kiểm tra hợp đồng thuê nhà",
                    "Tôi muốn thẩm định sổ đỏ bất động sản",
                ],
                used_llm=False,
                model="lightweight-keyword-router",
                history_window_used=0,
            )

        # If the user is asking inside a pinned module workspace (without an attached report yet),
        # route only when they ask about a *different* module; otherwise answer directly using the
        # module-scoped general assistant prompt when LLM is available.
        if context_module and context_module in MODULE_CATALOG:
            quick_routing = detect_module_intent(cleaned_message)
            if (
                quick_routing.matched
                and quick_routing.primary is not None
                and quick_routing.primary.module != context_module
            ):
                lc_history = build_history_messages(
                    history, max_messages=self.max_history_messages
                )
                return ChatbotReply(
                    reply=quick_routing.reply_markdown,
                    intent="module_routing",
                    suggested_modules=quick_routing.suggestions,
                    follow_up_questions=quick_routing.follow_up_questions,
                    used_llm=False,
                    model="lightweight-keyword-router",
                    history_window_used=len(lc_history),
                )

            llm = self._get_llm()
            if self._can_call_llm(llm):
                lc_history = build_history_messages(
                    history, max_messages=self.max_history_messages
                )
                try:
                    chain = build_general_assistant_chain(
                        llm, context_module=context_module
                    )
                    answer = await chain.ainvoke(
                        {"history": lc_history, "question": cleaned_message}
                    )
                    if answer and answer.strip():
                        return ChatbotReply(
                            reply=answer.strip(),
                            intent="general",
                            suggested_modules=[],
                            follow_up_questions=quick_routing.follow_up_questions,
                            used_llm=True,
                            model=self._model_label(llm),
                            history_window_used=len(lc_history),
                        )
                except Exception as exc:
                    logger.warning(
                        "Module-scoped general assistant failed (%s): %s",
                        context_module,
                        exc,
                    )

        # mode == "auto" without attached report: run lightweight module router first,
        # and if unmatched and LLM is available, handle gracefully via LLM router/assistant.
        routing_reply = await self.detect_module(
            cleaned_message, history=history, allow_llm_fallback=True
        )
        if routing_reply.suggested_modules or routing_reply.used_llm:
            return routing_reply

        llm = self._get_llm()
        if self._can_call_llm(llm):
            lc_history = build_history_messages(history, max_messages=self.max_history_messages)
            try:
                chain = build_general_assistant_chain(
                    llm, context_module=context_module
                )
                answer = await chain.ainvoke(
                    {"history": lc_history, "question": cleaned_message}
                )
                if answer and answer.strip():
                    return ChatbotReply(
                        reply=answer.strip(),
                        intent="general",
                        suggested_modules=[],
                        follow_up_questions=routing_reply.follow_up_questions,
                        used_llm=True,
                        model=self._model_label(llm),
                        history_window_used=len(lc_history),
                    )
            except Exception as exc:
                logger.warning("General assistant fallback failed: %s", exc)

        return routing_reply

    async def _emit_instant_reply(
        self, reply: ChatbotReply
    ) -> AsyncIterator[ChatStreamEvent]:
        yield ChatStreamEvent(
            type="meta",
            meta={
                "intent": reply.intent,
                "used_llm": reply.used_llm,
                "model": reply.model,
                "report_meta": reply.report_meta,
            },
        )
        if reply.reply:
            yield ChatStreamEvent(type="delta", text=reply.reply)
        yield ChatStreamEvent(type="done", reply=reply)

    async def chat_stream(
        self,
        message: str,
        *,
        history: Sequence[Mapping[str, Any]] | None = None,
        report_context: ImportedReportContext | None = None,
        mode: ChatMode = "auto",
        context_module: str | None = None,
    ) -> AsyncIterator[ChatStreamEvent]:
        """Streaming entrypoint yielding token deltas immediately via LangChain `.astream()`."""
        cleaned_message = message.strip()
        if not cleaned_message:
            raise ValueError("Nội dung câu hỏi không được để trống.")

        if mode == "module_router":
            reply = await self.detect_module(
                cleaned_message, history=history, allow_llm_fallback=True
            )
            async for ev in self._emit_instant_reply(reply):
                yield ev
            return

        if report_context is not None:
            lc_history = build_history_messages(
                history, max_messages=self.max_history_messages
            )
            formatted_context = format_report_for_prompt(report_context)
            llm = self._get_llm()
            if not self._can_call_llm(llm):
                raise ValueError(
                    "Chưa cấu hình OPENAI_API_KEY (hoặc LLM_API_KEY) trên máy chủ để trả lời câu hỏi về báo cáo."
                )

            report_meta = report_context.to_metadata_dict()
            model_label = self._model_label(llm)
            yield ChatStreamEvent(
                type="meta",
                meta={
                    "intent": "report_qa",
                    "used_llm": True,
                    "model": model_label,
                    "report_meta": report_meta,
                },
            )

            chain = build_report_qa_chain(llm, module=report_context.module)
            parts: list[str] = []
            async for chunk in chain.astream(
                {
                    "report_context": formatted_context,
                    "history": lc_history,
                    "question": cleaned_message,
                }
            ):
                if isinstance(chunk, str) and chunk:
                    parts.append(chunk)
                    yield ChatStreamEvent(type="delta", text=chunk)

            cleaned_answer = "".join(parts).strip()
            if not cleaned_answer:
                raise RuntimeError("Mô hình AI không trả về nội dung phản hồi.")

            yield ChatStreamEvent(
                type="done",
                reply=ChatbotReply(
                    reply=cleaned_answer,
                    intent="report_qa",
                    suggested_modules=[],
                    follow_up_questions=_build_report_followup_questions(
                        report_context, cleaned_message
                    ),
                    used_llm=True,
                    model=model_label,
                    history_window_used=len(lc_history),
                    report_meta=report_meta,
                ),
            )
            return

        if mode == "report_qa":
            reply = await self.chat(
                cleaned_message,
                history=history,
                report_context=None,
                mode="report_qa",
                context_module=context_module,
            )
            async for ev in self._emit_instant_reply(reply):
                yield ev
            return

        lc_history = build_history_messages(
            history, max_messages=self.max_history_messages
        )
        quick_routing = detect_module_intent(cleaned_message)

        # In a pinned module workspace, route instantly only if the user asks about a different module.
        # Outside a module workspace, route instantly whenever deterministic keywords match.
        should_instant_route = (
            quick_routing.matched
            and quick_routing.primary is not None
            and (
                not (context_module and context_module in MODULE_CATALOG)
                or quick_routing.primary.module != context_module
            )
        )
        if should_instant_route:
            reply = ChatbotReply(
                reply=quick_routing.reply_markdown,
                intent="module_routing",
                suggested_modules=quick_routing.suggestions,
                follow_up_questions=quick_routing.follow_up_questions,
                used_llm=False,
                model="lightweight-keyword-router",
                history_window_used=len(lc_history),
            )
            async for ev in self._emit_instant_reply(reply):
                yield ev
            return

        # Stream directly with a single general assistant LLM call (eliminates double LLM routing).
        llm = self._get_llm()
        if self._can_call_llm(llm):
            model_label = self._model_label(llm)
            yield ChatStreamEvent(
                type="meta",
                meta={
                    "intent": "general",
                    "used_llm": True,
                    "model": model_label,
                    "report_meta": None,
                },
            )
            chain = build_general_assistant_chain(
                llm,
                context_module=(
                    context_module if context_module in MODULE_CATALOG else None
                ),
            )
            parts = []
            async for chunk in chain.astream(
                {"history": lc_history, "question": cleaned_message}
            ):
                if isinstance(chunk, str) and chunk:
                    parts.append(chunk)
                    yield ChatStreamEvent(type="delta", text=chunk)

            cleaned_answer = "".join(parts).strip()
            if cleaned_answer:
                yield ChatStreamEvent(
                    type="done",
                    reply=ChatbotReply(
                        reply=cleaned_answer,
                        intent="general",
                        suggested_modules=[],
                        follow_up_questions=quick_routing.follow_up_questions,
                        used_llm=True,
                        model=model_label,
                        history_window_used=len(lc_history),
                    ),
                )
                return

        # Fallback template overview when no LLM key is configured or stream produced nothing.
        fallback_reply = ChatbotReply(
            reply=quick_routing.reply_markdown,
            intent="general",
            suggested_modules=[],
            follow_up_questions=quick_routing.follow_up_questions,
            used_llm=False,
            model="lightweight-keyword-router",
            history_window_used=len(lc_history),
        )
        async for ev in self._emit_instant_reply(fallback_reply):
            yield ev

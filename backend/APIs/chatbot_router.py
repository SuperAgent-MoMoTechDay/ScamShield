"""FastAPI router for ScamShield Chatbot + Firebase history synchronization.

Endpoints:
    1. `POST  /api/chatbot/chat`                                — Unified chat (Module Router + Report Q&A with 10-msg memory; responds first, saves to Firebase in background)
    2. `POST  /api/chatbot/detect-module`                       — Fast lightweight module detection
    3. `POST  /api/chatbot/import-report`                       — GET saved report from Firebase (`real-estate` / `fraud` / `venture`) for Chatbot Q&A
    4. `POST  /api/chatbot/conversations`                       — Create Chatbot conversation in Firebase
    5. `GET   /api/chatbot/conversations`                       — List user's Chatbot conversations from Firebase
    6. `GET   /api/chatbot/conversations/{id}`                  — Read Chatbot conversation metadata
    7. `GET   /api/chatbot/conversations/{id}/messages`         — Read Chatbot messages from Firebase
    8. `POST  /api/chatbot/conversations/{id}/messages`         — Explicitly persist a chat turn to Firebase
    9. `PATCH /api/chatbot/conversations/{id}/context`          — Update attached report context metadata in Firebase
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Annotated, Any, AsyncIterator
from uuid import uuid4

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Path as PathParam,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials

from backend.Database import (
    ChatbotConversations,
    FirebaseError,
    FraudConversations,
    RealEstateConversations,
    UserAccount,
    VentureConversations,
)
from backend.chatbot import (
    ChatbotService,
    ImportedReportContext,
    MAX_HISTORY_MESSAGES,
    normalize_report_context,
)

from .chatbot_schemas import (
    ChatbotChatRequest,
    ChatbotChatResponse,
    ChatbotConversationListResponse,
    ChatbotConversationResponse,
    ChatbotMessageListResponse,
    CreateChatbotConversationRequest,
    DetectModuleRequest,
    ImportReportRequest,
    ImportReportResponse,
    SyncChatbotTurnRequest,
    SyncChatbotTurnResponse,
    UpdateChatbotContextRequest,
)
from .database_router import (
    _bearer_scheme,
    _firebase_http_exception,
    get_bearer_token,
    get_user_account,
)

logger = logging.getLogger("backend.APIs.chatbot_router")

chatbot_router = APIRouter(prefix="/api/chatbot", tags=["Chatbot"])

HistoryDocumentId = Annotated[str, PathParam(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
HistoryLimit = Annotated[int, Query(ge=1, le=100)]
HistoryPageToken = Annotated[str | None, Query(min_length=1, max_length=8192)]


_DEFAULT_CHATBOT_SERVICE: ChatbotService | None = None


def get_chatbot_service() -> ChatbotService:
    global _DEFAULT_CHATBOT_SERVICE
    if _DEFAULT_CHATBOT_SERVICE is None:
        _DEFAULT_CHATBOT_SERVICE = ChatbotService()
    return _DEFAULT_CHATBOT_SERVICE


def _sse_frame(event_name: str, data: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_chatbot_conversations(
    response: Response,
    accounts: UserAccount = Depends(get_user_account),
) -> ChatbotConversations:
    response.headers["Cache-Control"] = "no-store"
    return ChatbotConversations(accounts)


def _resolve_optional_accounts(request: Request) -> UserAccount | None:
    provider = request.app.dependency_overrides.get(get_user_account, get_user_account)
    try:
        return provider()
    except (HTTPException, ValueError):
        return None


def _extract_optional_bearer(
    credentials: HTTPAuthorizationCredentials | None,
) -> str | None:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        return None
    return credentials.credentials.strip()


async def _fetch_saved_module_report(
    accounts: UserAccount,
    *,
    id_token: str,
    module: str,
    conversation_id: str,
    analysis_id: str,
    title: str | None = None,
) -> ImportedReportContext:
    """GET a saved analysis document from Firebase for Real Estate, Fraud, or Venture."""
    if module == "real-estate":
        analysis = await RealEstateConversations(accounts).get_analysis(
            id_token, conversation_id, analysis_id
        )
    elif module == "fraud":
        analysis = await FraudConversations(accounts).get_analysis(
            id_token, conversation_id, analysis_id
        )
    elif module == "venture":
        analysis = await VentureConversations(accounts).get_analysis(
            id_token, conversation_id, analysis_id
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Phân hệ '{module}' chưa hỗ trợ nhập báo cáo từ Firebase.",
        )

    raw_result = analysis.get("result")
    if not isinstance(raw_result, dict) or not raw_result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Báo cáo này chưa có dữ liệu kết quả hoàn tất trong Firebase.",
        )

    return normalize_report_context(
        module=module,
        report=raw_result,
        title=title,
        conversation_id=conversation_id,
        analysis_id=analysis_id,
        source="firebase",
    )


async def _persist_chat_turn_background(
    history_store: ChatbotConversations,
    *,
    id_token: str,
    user_message: str,
    assistant_reply: str,
    intent: str,
    suggested_modules: list[dict[str, Any]],
    follow_up_questions: list[str],
    conversation_id: str,
    create_conversation_if_missing: bool,
    conversation_title: str | None,
    report_context: ImportedReportContext | None,
    request_id: str,
    created_at: datetime,
) -> None:
    """Non-blocking background persistence strictly AFTER chat reply is returned."""
    try:
        await history_store.save_chat_turn(
            id_token,
            user_message=user_message,
            assistant_reply=assistant_reply,
            intent=intent,
            suggested_modules=suggested_modules,
            follow_up_questions=follow_up_questions,
            conversation_id=conversation_id,
            create_conversation_if_missing=create_conversation_if_missing,
            conversation_title=conversation_title,
            context_module=report_context.module if report_context else None,
            context_conversation_id=report_context.conversation_id if report_context else None,
            context_analysis_id=report_context.analysis_id if report_context else None,
            context_title=report_context.title if report_context else None,
            context_verdict=report_context.verdict if report_context else None,
            context_risk_score=report_context.risk_score if report_context else None,
            context_summary=report_context.summary if report_context else None,
            context_snapshot=report_context.report if report_context else None,
            request_id=request_id,
            created_at=created_at,
        )
    except (FirebaseError, ValueError) as exc:
        logger.warning(
            "Background chatbot history persistence failed (conversation=%s): %s",
            conversation_id,
            exc,
        )
    except Exception:
        logger.exception(
            "Unexpected error during background chatbot persistence (conversation=%s)",
            conversation_id,
        )


@chatbot_router.post("/detect-module", response_model=ChatbotChatResponse)
async def detect_chatbot_module(
    payload: DetectModuleRequest,
    response: Response,
    service: ChatbotService = Depends(get_chatbot_service),
) -> dict[str, Any]:
    """Function 1: Lightweight module router returning suggested ScamShield module(s)."""
    response.headers["Cache-Control"] = "no-store"
    reply = await service.detect_module(
        payload.message,
        allow_llm_fallback=payload.allow_llm_fallback,
    )
    return {
        **reply.to_dict(),
        "conversation_id": None,
        "persistence_scheduled": False,
    }


@chatbot_router.post("/import-report", response_model=ImportReportResponse)
async def import_report_for_chatbot(
    payload: ImportReportRequest,
    response: Response,
    id_token: str = Depends(get_bearer_token),
    accounts: UserAccount = Depends(get_user_account),
) -> dict[str, Any]:
    """GET a saved report from Firebase (`real-estate` / `fraud` / `venture`) for Chatbot Q&A."""
    response.headers["Cache-Control"] = "no-store"
    try:
        context = await _fetch_saved_module_report(
            accounts,
            id_token=id_token,
            module=payload.module,
            conversation_id=payload.conversation_id,
            analysis_id=payload.analysis_id,
            title=payload.title,
        )
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None

    chatbot_conv_id = payload.chatbot_conversation_id
    history_store = ChatbotConversations(accounts)
    if chatbot_conv_id:
        try:
            await history_store.update_conversation_context(
                id_token,
                chatbot_conv_id,
                context_module=context.module,
                context_conversation_id=context.conversation_id,
                context_analysis_id=context.analysis_id,
                context_title=context.title,
                context_verdict=context.verdict,
                context_risk_score=context.risk_score,
                context_summary=context.summary,
                context_snapshot=context.report,
            )
        except FirebaseError as exc:
            logger.warning(
                "Could not update chatbot conversation context on Firebase (%s): %s",
                chatbot_conv_id,
                exc,
            )
    elif payload.create_chatbot_conversation:
        try:
            created = await history_store.create_conversation(
                id_token,
                f"Hỏi AI — {context.title}"[:200],
                context_module=context.module,
                context_conversation_id=context.conversation_id,
                context_analysis_id=context.analysis_id,
                context_title=context.title,
                context_verdict=context.verdict,
                context_risk_score=context.risk_score,
                context_summary=context.summary,
            )
            chatbot_conv_id = created["id"]
        except FirebaseError as exc:
            logger.warning("Could not pre-create chatbot conversation on Firebase: %s", exc)

    return {
        "report_meta": context.to_metadata_dict(),
        "report": context.report,
        "chatbot_conversation_id": chatbot_conv_id,
    }


async def _resolve_chat_inputs(
    payload: ChatbotChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> tuple[
    str | None,
    ChatbotConversations | None,
    ImportedReportContext | None,
    list[dict[str, Any]],
]:
    id_token = _extract_optional_bearer(credentials)
    accounts = _resolve_optional_accounts(request) if id_token else None
    history_store = ChatbotConversations(accounts) if accounts is not None else None

    # 1. Resolve imported report context (inline > Firebase import_source > stored conversation context)
    resolved_context: ImportedReportContext | None = None
    if payload.report_context is not None:
        resolved_context = normalize_report_context(
            module=payload.report_context.module,
            report=payload.report_context.report,
            title=payload.report_context.title,
            conversation_id=payload.report_context.conversation_id,
            analysis_id=payload.report_context.analysis_id,
            source="inline",
        )
    elif payload.import_source is not None:
        if not id_token or accounts is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Cần đăng nhập (Bearer token) để nhập báo cáo từ Firebase.",
            )
        try:
            resolved_context = await _fetch_saved_module_report(
                accounts,
                id_token=id_token,
                module=payload.import_source.module,
                conversation_id=payload.import_source.conversation_id,
                analysis_id=payload.import_source.analysis_id,
                title=payload.import_source.title,
            )
        except FirebaseError as exc:
            raise _firebase_http_exception(exc) from None

    # 2. Resolve 10-message sliding window history (client-provided or fetched from Firebase)
    history_items: list[dict[str, Any]] = []
    if payload.history is not None:
        history_items = [item.model_dump() for item in payload.history]
    elif payload.conversation_id and id_token and history_store is not None:
        try:
            recent = await history_store.get_recent_messages(
                id_token, payload.conversation_id, limit=MAX_HISTORY_MESSAGES
            )
            history_items = [
                {"role": item.get("role", ""), "content": item.get("content", "")}
                for item in recent
            ]
        except FirebaseError:
            history_items = []

    # Only query Firestore for saved report context when client did NOT supply session state
    # (e.g. direct API call without `history`) or explicitly asked for `report_qa` without inline context.
    # Avoids an extra Firestore round-trip before LLM call on every normal UI chat turn.
    should_lookup_saved_context = payload.history is None or payload.mode == "report_qa"
    if (
        should_lookup_saved_context
        and resolved_context is None
        and payload.conversation_id
        and id_token
        and history_store is not None
        and accounts is not None
    ):
        try:
            conv_doc = await history_store.get_conversation(id_token, payload.conversation_id)
            ctx_module = conv_doc.get("context_module")
            ctx_snapshot = conv_doc.get("context_snapshot")
            ctx_conv_id = conv_doc.get("context_conversation_id")
            ctx_analysis_id = conv_doc.get("context_analysis_id")
            ctx_title = conv_doc.get("context_title")
            if isinstance(ctx_snapshot, dict) and ctx_snapshot and ctx_module:
                resolved_context = normalize_report_context(
                    module=str(ctx_module),
                    report=ctx_snapshot,
                    title=str(ctx_title) if ctx_title else None,
                    conversation_id=str(ctx_conv_id) if ctx_conv_id else None,
                    analysis_id=str(ctx_analysis_id) if ctx_analysis_id else None,
                    source="firebase",
                )
            elif ctx_module in ("real-estate", "fraud", "venture") and ctx_conv_id and ctx_analysis_id:
                resolved_context = await _fetch_saved_module_report(
                    accounts,
                    id_token=id_token,
                    module=str(ctx_module),
                    conversation_id=str(ctx_conv_id),
                    analysis_id=str(ctx_analysis_id),
                    title=str(ctx_title) if ctx_title else None,
                )
        except (FirebaseError, HTTPException):
            pass

    return id_token, history_store, resolved_context, history_items


@chatbot_router.post("/chat", response_model=ChatbotChatResponse)
async def chat_with_assistant(
    payload: ChatbotChatRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    service: ChatbotService = Depends(get_chatbot_service),
) -> dict[str, Any]:
    """Unified Chatbot endpoint: answers FIRST, persists to Firebase asynchronously in background."""
    started_at = datetime.now(timezone.utc)
    id_token, history_store, resolved_context, history_items = await _resolve_chat_inputs(
        payload, request, credentials
    )

    # 3. Execute Chatbot logic FIRST to minimize user wait time
    try:
        reply = await service.chat(
            payload.message,
            history=history_items,
            report_context=resolved_context,
            mode=payload.mode,
            context_module=payload.context_module,
        )
    except ValueError as exc:
        detail = str(exc)
        code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if "OPENAI_API_KEY" in detail or "LLM_API_KEY" in detail
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        raise HTTPException(status_code=code, detail=detail) from None
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Trợ lý AI phản hồi quá chậm. Vui lòng thử lại sau giây lát.",
        ) from None
    except (httpx.HTTPError, RuntimeError) as exc:
        logger.warning("Chatbot LLM failure: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Không thể kết nối dịch vụ AI lúc này. Vui lòng thử lại.",
        ) from None

    response.headers["Cache-Control"] = "no-store"

    # 4. Schedule non-blocking Firebase persistence AFTER response returns
    target_conversation_id = payload.conversation_id
    persistence_scheduled = False
    if payload.persist_to_firebase and id_token and history_store is not None:
        create_if_missing = target_conversation_id is None
        target_conversation_id = target_conversation_id or uuid4().hex
        request_id = uuid4().hex
        response.headers["X-Chatbot-Conversation-Id"] = target_conversation_id
        background_tasks.add_task(
            _persist_chat_turn_background,
            history_store,
            id_token=id_token,
            user_message=payload.message,
            assistant_reply=reply.reply,
            intent=reply.intent,
            suggested_modules=[item.to_dict() for item in reply.suggested_modules],
            follow_up_questions=reply.follow_up_questions,
            conversation_id=target_conversation_id,
            create_conversation_if_missing=create_if_missing,
            conversation_title=payload.conversation_title,
            report_context=resolved_context,
            request_id=request_id,
            created_at=started_at,
        )
        persistence_scheduled = True

    return {
        **reply.to_dict(),
        "conversation_id": target_conversation_id,
        "persistence_scheduled": persistence_scheduled,
    }


@chatbot_router.post("/chat/stream")
async def chat_with_assistant_stream(
    payload: ChatbotChatRequest,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    service: ChatbotService = Depends(get_chatbot_service),
) -> StreamingResponse:
    """SSE streaming Chatbot endpoint (`meta` -> `delta`* -> `done` | `error`)."""
    started_at = datetime.now(timezone.utc)
    id_token, history_store, resolved_context, history_items = await _resolve_chat_inputs(
        payload, request, credentials
    )

    will_persist = bool(payload.persist_to_firebase and id_token and history_store is not None)
    create_if_missing = payload.conversation_id is None
    target_conversation_id = (
        payload.conversation_id or uuid4().hex if will_persist else payload.conversation_id
    )

    background_tasks = BackgroundTasks()
    headers: dict[str, str] = {
        "Cache-Control": "no-cache, no-store",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    if target_conversation_id:
        headers["X-Chatbot-Conversation-Id"] = target_conversation_id

    async def event_generator() -> AsyncIterator[str]:
        try:
            async for ev in service.chat_stream(
                payload.message,
                history=history_items,
                report_context=resolved_context,
                mode=payload.mode,
                context_module=payload.context_module,
            ):
                if ev.type == "meta" and ev.meta is not None:
                    yield _sse_frame(
                        "meta",
                        {
                            **ev.meta,
                            "conversation_id": target_conversation_id,
                        },
                    )
                elif ev.type == "delta" and ev.text:
                    yield _sse_frame("delta", {"text": ev.text})
                elif ev.type == "done" and ev.reply is not None:
                    reply = ev.reply
                    persistence_scheduled = False
                    if (
                        will_persist
                        and id_token
                        and history_store is not None
                        and target_conversation_id
                    ):
                        background_tasks.add_task(
                            _persist_chat_turn_background,
                            history_store,
                            id_token=id_token,
                            user_message=payload.message,
                            assistant_reply=reply.reply,
                            intent=reply.intent,
                            suggested_modules=[
                                item.to_dict() for item in reply.suggested_modules
                            ],
                            follow_up_questions=reply.follow_up_questions,
                            conversation_id=target_conversation_id,
                            create_conversation_if_missing=create_if_missing,
                            conversation_title=payload.conversation_title,
                            report_context=resolved_context,
                            request_id=uuid4().hex,
                            created_at=started_at,
                        )
                        persistence_scheduled = True

                    yield _sse_frame(
                        "done",
                        {
                            **reply.to_dict(),
                            "conversation_id": target_conversation_id,
                            "persistence_scheduled": persistence_scheduled,
                        },
                    )
        except ValueError as exc:
            detail = str(exc)
            code = (
                status.HTTP_503_SERVICE_UNAVAILABLE
                if "OPENAI_API_KEY" in detail or "LLM_API_KEY" in detail
                else status.HTTP_422_UNPROCESSABLE_ENTITY
            )
            yield _sse_frame("error", {"detail": detail, "status": code})
        except httpx.TimeoutException:
            yield _sse_frame(
                "error",
                {
                    "detail": "Trợ lý AI phản hồi quá chậm. Vui lòng thử lại sau giây lát.",
                    "status": status.HTTP_504_GATEWAY_TIMEOUT,
                },
            )
        except (httpx.HTTPError, RuntimeError) as exc:
            logger.warning("Chatbot streaming LLM failure: %s", exc)
            yield _sse_frame(
                "error",
                {
                    "detail": "Không thể kết nối dịch vụ AI lúc này. Vui lòng thử lại.",
                    "status": status.HTTP_502_BAD_GATEWAY,
                },
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers=headers,
        background=background_tasks,
    )


@chatbot_router.post(
    "/conversations",
    response_model=ChatbotConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_chatbot_conversation(
    payload: CreateChatbotConversationRequest,
    id_token: str = Depends(get_bearer_token),
    history: ChatbotConversations = Depends(get_chatbot_conversations),
) -> dict[str, Any]:
    try:
        return await history.create_conversation(
            id_token,
            payload.title,
            context_module=payload.context_module,
            context_conversation_id=payload.context_conversation_id,
            context_analysis_id=payload.context_analysis_id,
            context_title=payload.context_title,
            context_verdict=payload.context_verdict,
            context_risk_score=payload.context_risk_score,
            context_summary=payload.context_summary,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@chatbot_router.get("/conversations", response_model=ChatbotConversationListResponse)
async def list_chatbot_conversations(
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: ChatbotConversations = Depends(get_chatbot_conversations),
) -> dict[str, Any]:
    try:
        return await history.list_conversations(id_token, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@chatbot_router.get(
    "/conversations/{conversation_id}",
    response_model=ChatbotConversationResponse,
)
async def get_chatbot_conversation(
    conversation_id: HistoryDocumentId,
    id_token: str = Depends(get_bearer_token),
    history: ChatbotConversations = Depends(get_chatbot_conversations),
) -> dict[str, Any]:
    try:
        return await history.get_conversation(id_token, conversation_id)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@chatbot_router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ChatbotMessageListResponse,
)
async def list_chatbot_messages(
    conversation_id: HistoryDocumentId,
    limit: HistoryLimit = 50,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: ChatbotConversations = Depends(get_chatbot_conversations),
) -> dict[str, Any]:
    try:
        return await history.list_messages(
            id_token, conversation_id, limit=limit, page_token=page_token
        )
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@chatbot_router.post(
    "/conversations/{conversation_id}/messages",
    response_model=SyncChatbotTurnResponse,
    status_code=status.HTTP_201_CREATED,
)
async def sync_chatbot_turn(
    conversation_id: HistoryDocumentId,
    payload: SyncChatbotTurnRequest,
    id_token: str = Depends(get_bearer_token),
    history: ChatbotConversations = Depends(get_chatbot_conversations),
) -> dict[str, Any]:
    """Explicit endpoint to persist a completed chat turn to Firebase."""
    try:
        return await history.save_chat_turn(
            id_token,
            user_message=payload.user_message,
            assistant_reply=payload.assistant_reply,
            intent=payload.intent,
            suggested_modules=[item.model_dump() for item in payload.suggested_modules],
            follow_up_questions=payload.follow_up_questions,
            conversation_id=conversation_id,
            create_conversation_if_missing=payload.create_conversation_if_missing,
            conversation_title=payload.conversation_title,
            context_module=payload.context_module,
            context_conversation_id=payload.context_conversation_id,
            context_analysis_id=payload.context_analysis_id,
            context_title=payload.context_title,
            context_verdict=payload.context_verdict,
            context_risk_score=payload.context_risk_score,
            context_summary=payload.context_summary,
            context_snapshot=payload.context_snapshot,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@chatbot_router.patch(
    "/conversations/{conversation_id}/context",
    response_model=ChatbotConversationResponse,
)
async def update_chatbot_conversation_context(
    conversation_id: HistoryDocumentId,
    payload: UpdateChatbotContextRequest,
    id_token: str = Depends(get_bearer_token),
    history: ChatbotConversations = Depends(get_chatbot_conversations),
) -> dict[str, Any]:
    """Explicit endpoint to attach or update imported report context on Firebase."""
    try:
        return await history.update_conversation_context(
            id_token,
            conversation_id,
            context_module=payload.context_module,
            context_conversation_id=payload.context_conversation_id,
            context_analysis_id=payload.context_analysis_id,
            context_title=payload.context_title,
            context_verdict=payload.context_verdict,
            context_risk_score=payload.context_risk_score,
            context_summary=payload.context_summary,
            context_snapshot=payload.context_snapshot,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None

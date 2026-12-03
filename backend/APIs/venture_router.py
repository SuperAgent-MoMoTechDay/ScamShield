"""FastAPI Router cho Module Tư Vấn Đầu Tư 'Other' Sinh Viên (`VentureAdvisor`).

Endpoints:
    1. `GET  /api/market/other/benchmarks` — Danh mục 15 ngách chuẩn ngành Tier 1 (5 Archetypes)
    2. `POST /api/market/other/analyze`    — Phân tích 5 Layer (1-Call LLM Intake + Monte Carlo + Rules + Playbook)
    3. `POST /api/market/other/memo`       — Endpoint phụ sinh AI Devil's Advocate Memo (kèm TTL cache)

Conversation history: create/list conversations, list messages, read saved analyses,
and persist completed analyses/memos non-blockingly via Google IAM in BackgroundTasks.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, Dict, Literal, Optional, Tuple
from uuid import uuid4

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
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.Database import FirebaseError, UserAccount, VentureConversations
from backend.VentureAdvisor import (
    VentureDevilAdvocateMemoGenerator,
    VentureIntakeLLMClient,
    analyze_other_investment,
    list_all_benchmarks,
    load_venture_benchmarks,
)
from backend.web_search import WebSearch
from backend.VentureAdvisor.pipeline import VENTURE_REQUEST_TIMEOUT_S

from .database_router import _firebase_http_exception, get_bearer_token, get_user_account
from .schemas import VentureAnalyzeRequest, VentureMemoRequest
from .venture_schemas import (
    CreateVentureConversationRequest,
    VentureAnalysisResponse,
    VentureConversationListResponse,
    VentureConversationResponse,
    VentureMessageListResponse,
)

venture_router = APIRouter(prefix="/api/market/other", tags=["Venture Advisor"])
logger = logging.getLogger("backend.APIs.venture_router")

_optional_bearer = HTTPBearer(auto_error=False)

HistoryDocumentId = Annotated[str, PathParam(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
HistoryLimit = Annotated[int, Query(ge=1, le=100)]
HistoryPageToken = Annotated[str | None, Query(min_length=1, max_length=8192)]
CashflowSource = Literal["request", "saved_profile", "none"]

# In-memory TTL cache for optional Devil's Advocate Memo
_VENTURE_MEMO_CACHE_TTL_S = 1800.0
_VENTURE_MEMO_CACHE_MAX_SIZE = 256
_VENTURE_MEMO_CACHE: "OrderedDict[str, Tuple[float, Dict[str, Any]]]" = OrderedDict()


def get_venture_conversations(
    response: Response,
    accounts: UserAccount = Depends(get_user_account),
) -> VentureConversations:
    response.headers["Cache-Control"] = "no-store"
    return VentureConversations(accounts)


def _resolve_optional_accounts(
    request: Request,
    injected_accounts: UserAccount | None,
) -> UserAccount | None:
    if get_optional_user_account in request.app.dependency_overrides:
        return injected_accounts
    if get_user_account in request.app.dependency_overrides:
        try:
            return request.app.dependency_overrides[get_user_account]()
        except (HTTPException, ValueError):
            return None
    return injected_accounts


def _resolve_optional_history(
    request: Request,
    fallback_accounts: UserAccount | None = None,
) -> VentureConversations | None:
    if get_user_account in request.app.dependency_overrides:
        provider = request.app.dependency_overrides[get_user_account]
        try:
            accounts = provider()
        except (HTTPException, ValueError):
            return None
        return VentureConversations(accounts)
    if fallback_accounts is not None and isinstance(fallback_accounts, UserAccount):
        return VentureConversations(fallback_accounts)
    try:
        accounts = get_user_account()
    except (HTTPException, ValueError):
        return None
    return VentureConversations(accounts)


def _build_execution_meta(
    payload: VentureAnalyzeRequest,
    report: Dict[str, Any],
) -> Dict[str, Any]:
    benchmark_meta = load_venture_benchmarks().get("metadata") or {}
    diag = report.get("diagnostics") if isinstance(report.get("diagnostics"), dict) else {}
    return {
        "n_simulations": int(payload.n_simulations),
        "seed_requested": payload.seed,
        "reasoning_effort": payload.reasoning_effort,
        "intake_source": (report.get("ml_classification") or {}).get("intake_source"),
        "data_tier_used": (report.get("market_intelligence") or {}).get("data_tier_used"),
        "benchmark_version": benchmark_meta.get("version"),
        "request_id": diag.get("request_id"),
        "timings_ms": diag.get("timings_ms"),
        "provider_calls": diag.get("provider_calls"),
        "cache_hits": diag.get("cache_hits"),
    }


async def _persist_venture_analysis_background(
    history: VentureConversations,
    *,
    id_token: str,
    report: Dict[str, Any],
    input_snapshot: Dict[str, Any],
    cashflow_snapshot: Optional[Dict[str, Any]],
    cashflow_source: CashflowSource,
    conversation_id: str,
    create_conversation_if_missing: bool,
    conversation_title: Optional[str],
    parent_analysis_id: Optional[str],
    analysis_id: str,
    request_id: str,
    execution_meta: Dict[str, Any],
    created_at: datetime,
) -> None:
    try:
        await history.save_analysis_record(
            id_token,
            report,
            input_snapshot=input_snapshot,
            cashflow_snapshot=cashflow_snapshot,
            cashflow_source=cashflow_source,
            conversation_id=conversation_id,
            create_conversation_if_missing=create_conversation_if_missing,
            conversation_title=conversation_title,
            parent_analysis_id=parent_analysis_id,
            analysis_id=analysis_id,
            request_id=request_id,
            execution_meta=execution_meta,
            created_at=created_at,
        )
    except (FirebaseError, ValueError) as exc:
        logger.warning(
            "Background venture history persistence failed (conversation=%s, analysis=%s): %s",
            conversation_id,
            analysis_id,
            exc,
        )
    except Exception:
        logger.exception(
            "Unexpected error during background venture history persistence (conversation=%s, analysis=%s)",
            conversation_id,
            analysis_id,
        )


async def _persist_venture_memo_background(
    history: VentureConversations,
    *,
    id_token: str,
    conversation_id: str,
    analysis_id: str,
    memo: Dict[str, Any],
    request_id: str,
    generated_at: datetime,
) -> None:
    try:
        await history.save_memo_record(
            id_token,
            conversation_id=conversation_id,
            analysis_id=analysis_id,
            memo=memo,
            request_id=request_id,
            generated_at=generated_at,
        )
    except (FirebaseError, ValueError) as exc:
        logger.warning(
            "Background venture memo persistence failed (conversation=%s, analysis=%s): %s",
            conversation_id,
            analysis_id,
            exc,
        )
    except Exception:
        logger.exception(
            "Unexpected error during background venture memo persistence (conversation=%s, analysis=%s)",
            conversation_id,
            analysis_id,
        )


def _schedule_analysis_persistence(
    *,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    id_token: Optional[str],
    resolved_accounts: Optional[UserAccount],
    payload: VentureAnalyzeRequest,
    report: Dict[str, Any],
    cashflow_snapshot: Optional[Dict[str, Any]],
    cashflow_source: CashflowSource,
    conversation_id: Optional[str],
    conversation_title: Optional[str],
    parent_analysis_id: Optional[str],
    started_at: datetime,
) -> None:
    if not id_token:
        return
    history = _resolve_optional_history(request, resolved_accounts)
    if history is None:
        return

    target_conversation_id = conversation_id or uuid4().hex
    if payload.client_request_id:
        analysis_id = hashlib.sha256(
            f"{target_conversation_id}:{payload.client_request_id}".encode("utf-8")
        ).hexdigest()[:32]
        request_id = payload.client_request_id
    else:
        analysis_id = uuid4().hex
        request_id = uuid4().hex
    response.headers["X-Venture-Conversation-Id"] = target_conversation_id
    response.headers["X-Venture-Analysis-Id"] = analysis_id

    input_snapshot = payload.model_dump(
        exclude={
            "conversation_id",
            "conversation_title",
            "parent_analysis_id",
            "previous_market_search_snapshot",
            "client_request_id",
        }
    )
    execution_meta = _build_execution_meta(payload, report)

    background_tasks.add_task(
        _persist_venture_analysis_background,
        history,
        id_token=id_token,
        report=report,
        input_snapshot=input_snapshot,
        cashflow_snapshot=cashflow_snapshot,
        cashflow_source=cashflow_source,
        conversation_id=target_conversation_id,
        create_conversation_if_missing=conversation_id is None,
        conversation_title=conversation_title,
        parent_analysis_id=parent_analysis_id,
        analysis_id=analysis_id,
        request_id=request_id,
        execution_meta=execution_meta,
        created_at=started_at,
    )


@venture_router.post("/conversations", response_model=VentureConversationResponse, status_code=201)
async def create_venture_conversation(
    payload: CreateVentureConversationRequest,
    id_token: str = Depends(get_bearer_token),
    history: VentureConversations = Depends(get_venture_conversations),
) -> dict:
    try:
        return await history.create_conversation(id_token, payload.title)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@venture_router.get("/conversations", response_model=VentureConversationListResponse)
async def list_venture_conversations(
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: VentureConversations = Depends(get_venture_conversations),
) -> dict:
    try:
        return await history.list_conversations(id_token, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@venture_router.get(
    "/conversations/{conversation_id}/messages", response_model=VentureMessageListResponse,
)
async def list_venture_messages(
    conversation_id: HistoryDocumentId,
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: VentureConversations = Depends(get_venture_conversations),
) -> dict:
    try:
        return await history.list_messages(id_token, conversation_id, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@venture_router.get(
    "/conversations/{conversation_id}/analyses/{analysis_id}", response_model=VentureAnalysisResponse,
)
async def get_venture_analysis(
    conversation_id: HistoryDocumentId,
    analysis_id: HistoryDocumentId,
    id_token: str = Depends(get_bearer_token),
    history: VentureConversations = Depends(get_venture_conversations),
) -> dict:
    try:
        return await history.get_analysis(id_token, conversation_id, analysis_id)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


def clear_venture_memo_cache() -> None:
    _VENTURE_MEMO_CACHE.clear()


def _venture_memo_cache_key(analysis: Dict[str, Any], reasoning_effort: Optional[str]) -> str:
    payload = {
        "verdict": analysis.get("verdict"),
        "risk_score": analysis.get("risk_score"),
        "readiness_status": analysis.get("readiness_status"),
        "ml": analysis.get("ml_classification"),
        "econ": (analysis.get("economic_analysis") or {}).get("unit_economics"),
        "thresholds": (analysis.get("economic_analysis") or {}).get("thresholds"),
        "sim": (analysis.get("polymorphic_simulation") or {}).get("monte_carlo_summary"),
        "bp": (analysis.get("polymorphic_simulation") or {}).get("breaking_points"),
        "cf": analysis.get("cashflow_stress_test"),
        "rules": [r.get("rule_id") for r in (analysis.get("triggered_rules") or [])],
        "effort": reasoning_effort,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_cached_venture_memo(cache_key: str) -> Optional[Dict[str, Any]]:
    entry = _VENTURE_MEMO_CACHE.get(cache_key)
    if entry is None:
        return None
    expires_at, value = entry
    if time.monotonic() > expires_at:
        _VENTURE_MEMO_CACHE.pop(cache_key, None)
        return None
    _VENTURE_MEMO_CACHE.move_to_end(cache_key)
    return value


def _set_cached_venture_memo(cache_key: str, value: Dict[str, Any]) -> None:
    _VENTURE_MEMO_CACHE[cache_key] = (time.monotonic() + _VENTURE_MEMO_CACHE_TTL_S, value)
    _VENTURE_MEMO_CACHE.move_to_end(cache_key)
    while len(_VENTURE_MEMO_CACHE) > _VENTURE_MEMO_CACHE_MAX_SIZE:
        _VENTURE_MEMO_CACHE.popitem(last=False)


def get_optional_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
) -> str | None:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        return None
    return credentials.credentials.strip()


def get_optional_user_account() -> UserAccount | None:
    try:
        return UserAccount()
    except ValueError:
        return None


def get_optional_web_search() -> WebSearch | None:
    try:
        return WebSearch()
    except ValueError:
        return None


def get_venture_intake_client_factory() -> Callable[[Optional[str]], VentureIntakeLLMClient]:
    def _factory(reasoning_effort: Optional[str]) -> VentureIntakeLLMClient:
        return VentureIntakeLLMClient(primary_reasoning_effort=reasoning_effort)

    return _factory


def get_venture_memo_generator_factory() -> Callable[[Optional[str]], VentureDevilAdvocateMemoGenerator]:
    def _factory(reasoning_effort: Optional[str]) -> VentureDevilAdvocateMemoGenerator:
        return VentureDevilAdvocateMemoGenerator(reasoning_effort=reasoning_effort)

    return _factory


async def _resolve_personal_cashflow(
    payload: VentureAnalyzeRequest,
    *,
    id_token: Optional[str],
    accounts: Optional[UserAccount],
) -> Tuple[Optional[Dict[str, Any]], CashflowSource]:
    if payload.personal_cashflow is not None:
        return payload.personal_cashflow.model_dump(), "request"
    if payload.use_saved_cashflow and id_token and accounts is not None:
        try:
            saved = await accounts.get_personal_cashflow(id_token)
            cf = saved.get("personal_cashflow") if isinstance(saved, dict) else None
            if isinstance(cf, dict):
                return cf, "saved_profile"
        except FirebaseError as exc:
            raise _firebase_http_exception(exc) from None
        except Exception as exc:
            logger.warning("Could not load saved PersonalCashflow for venture analysis: %s", exc)
    return None, "none"


@venture_router.get("/benchmarks")
async def get_venture_benchmarks() -> Dict[str, Any]:
    """Trả về bảng chuẩn ngành Tier 1 (15 ngách sinh viên thuộc 5 Archetypes)."""
    return list_all_benchmarks()


async def _execute_venture_analysis(
    payload: VentureAnalyzeRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    id_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
    web_search: WebSearch | None = Depends(get_optional_web_search),
    intake_factory: Callable[[Optional[str]], VentureIntakeLLMClient] = Depends(
        get_venture_intake_client_factory
    ),
    memo_factory: Callable[[Optional[str]], VentureDevilAdvocateMemoGenerator] = Depends(
        get_venture_memo_generator_factory
    ),
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Phân tích 5 Layer cho ý tưởng kinh doanh/đầu tư 'other' của sinh viên."""
    started_at = datetime.now(timezone.utc)
    request_id = (payload.client_request_id or "").strip() or uuid4().hex[:16]
    resolved_accounts = _resolve_optional_accounts(request, accounts)

    cf_holder: Dict[str, Any] = {"snapshot": None, "source": "none"}
    inline_cashflow: Optional[Dict[str, Any]] = None
    cf_resolver = None

    if payload.personal_cashflow is not None:
        inline_cashflow = payload.personal_cashflow.model_dump()
        cf_holder["snapshot"] = inline_cashflow
        cf_holder["source"] = "request"
    elif payload.use_saved_cashflow and id_token and resolved_accounts is not None:
        async def _load_saved_cashflow() -> Tuple[Optional[Dict[str, Any]], CashflowSource]:
            snap, src = await _resolve_personal_cashflow(
                payload,
                id_token=id_token,
                accounts=resolved_accounts,
            )
            cf_holder["snapshot"] = snap
            cf_holder["source"] = src
            return snap, src

        cf_resolver = _load_saved_cashflow

    overrides: Optional[Dict[str, Any]] = None
    merged_ov: Dict[str, Any] = {}
    if payload.user_overrides is not None:
        merged_ov.update(payload.user_overrides.model_dump(exclude_none=True))
    if payload.assumption_adjustments is not None:
        merged_ov.update(payload.assumption_adjustments.model_dump(exclude_none=True))
    if merged_ov:
        overrides = merged_ov

    clarification_answers = (
        [ans.model_dump() for ans in payload.clarification_answers]
        if payload.clarification_answers
        else None
    )

    try:
        result = await analyze_other_investment(
            idea_text=payload.idea_text,
            capital_vnd=float(payload.capital_vnd),
            weekly_hours=float(payload.weekly_hours),
            user_overrides=overrides,
            clarification_answers=clarification_answers,
            previous_market_search_snapshot=payload.previous_market_search_snapshot,
            personal_cashflow=inline_cashflow,
            cashflow_resolver=cf_resolver,
            request_id=request_id,
            progress_callback=progress_callback,
            include_web_signals=payload.include_web_signals,
            enable_market_web_search=payload.enable_market_web_search,
            include_ai_memo=payload.include_ai_memo,
            minimum_reserve_months=int(payload.minimum_reserve_months),
            n_simulations=int(payload.n_simulations),
            seed=payload.seed,
            llm_client=intake_factory(payload.reasoning_effort),
            web_search=web_search,
            memo_generator=memo_factory(payload.reasoning_effort) if payload.include_ai_memo else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from None

    personal_cashflow = cf_holder["snapshot"]
    cashflow_source: CashflowSource = cf_holder["source"]
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Venture-Request-Id"] = request_id

    # Schedule non-blocking Firebase persistence strictly AFTER the response is returned to the client.
    _schedule_analysis_persistence(
        request=request,
        response=response,
        background_tasks=background_tasks,
        id_token=id_token,
        resolved_accounts=resolved_accounts,
        payload=payload,
        report=result,
        cashflow_snapshot=personal_cashflow,
        cashflow_source=cashflow_source,
        conversation_id=payload.conversation_id,
        conversation_title=payload.conversation_title,
        parent_analysis_id=payload.parent_analysis_id,
        started_at=started_at,
    )
    return result


@venture_router.post("/analyze")
async def analyze_student_venture(
    payload: VentureAnalyzeRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    id_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
    web_search: WebSearch | None = Depends(get_optional_web_search),
    intake_factory: Callable[[Optional[str]], VentureIntakeLLMClient] = Depends(
        get_venture_intake_client_factory
    ),
    memo_factory: Callable[[Optional[str]], VentureDevilAdvocateMemoGenerator] = Depends(
        get_venture_memo_generator_factory
    ),
) -> Any:
    """One analysis, JSON by default or SSE when requested by the browser."""
    request_id = payload.client_request_id or uuid4().hex[:16]
    payload = payload.model_copy(update={"client_request_id": request_id})
    queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()
    states: Dict[str, str] = {}

    def on_progress(event: Dict[str, Any]) -> None:
        states[event["step"]] = event["state"]
        queue.put_nowait({"type": "progress", **event})

    async def run() -> Dict[str, Any]:
        return await asyncio.wait_for(
            _execute_venture_analysis(
                payload, request, response, background_tasks, id_token, accounts,
                web_search, intake_factory, memo_factory,
                progress_callback=on_progress if wants_stream else None,
            ), timeout=VENTURE_REQUEST_TIMEOUT_S,
        )

    wants_stream = "text/event-stream" in request.headers.get("accept", "")
    if not wants_stream:
        try:
            return await run()
        except asyncio.TimeoutError:
            raise HTTPException(status_code=504, detail="Đã hết ngân sách thời gian phân tích; vui lòng thử lại.") from None

    async def produce() -> None:
        try:
            result = await run()
            queue.put_nowait({
                "type": "result", "request_id": request_id, "report": result,
                "conversation_id": response.headers.get("X-Venture-Conversation-Id"),
                "analysis_id": response.headers.get("X-Venture-Analysis-Id"),
            })
        except Exception as exc:
            for step in ("intake", "research", "economics", "report"):
                if states.get(step) == "running":
                    on_progress({"request_id": request_id, "step": step, "state": "error"})
                elif states.get(step, "pending") == "pending":
                    on_progress({"request_id": request_id, "step": step, "state": "skipped"})
            is_timeout = isinstance(exc, asyncio.TimeoutError)
            logger.warning("Venture stream failed request_id=%s error_type=%s", request_id, type(exc).__name__)
            queue.put_nowait({"type": "error", "request_id": request_id,
                "status": 504 if is_timeout else getattr(exc, "status_code", 500),
                "message": "Đã hết ngân sách thời gian phân tích; vui lòng thử lại." if is_timeout else "Không thể hoàn tất phân tích; dữ liệu trước đó vẫn được giữ.",
            })

    async def events():
        task = asyncio.create_task(produce())
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield "data: " + json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n\n"
                if event["type"] in {"result", "error"}:
                    break
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(events(), media_type="text/event-stream", background=background_tasks,
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "X-Venture-Request-Id": request_id})


@venture_router.post("/memo")
async def generate_venture_devil_advocate_memo(
    payload: VentureMemoRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    id_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
    web_search: WebSearch | None = Depends(get_optional_web_search),
    intake_factory: Callable[[Optional[str]], VentureIntakeLLMClient] = Depends(
        get_venture_intake_client_factory
    ),
    memo_factory: Callable[[Optional[str]], VentureDevilAdvocateMemoGenerator] = Depends(
        get_venture_memo_generator_factory
    ),
) -> Dict[str, Any]:
    """Endpoint phụ (2nd-call tùy chọn) sinh bài phản biện Devil's Advocate gắn chặt số Monte Carlo."""
    started_at = datetime.now(timezone.utc)
    resolved_accounts = _resolve_optional_accounts(request, accounts)
    ran_fresh_analysis = False
    fresh_cashflow: Optional[Dict[str, Any]] = None
    fresh_cashflow_source: CashflowSource = "none"

    analysis = payload.analysis_result
    if analysis is None:
        assert payload.analyze_request is not None
        req = payload.analyze_request
        ran_fresh_analysis = True
        fresh_cashflow, fresh_cashflow_source = await _resolve_personal_cashflow(
            req,
            id_token=id_token,
            accounts=resolved_accounts,
        )
        overrides_m: Optional[Dict[str, Any]] = None
        merged_m: Dict[str, Any] = {}
        if req.user_overrides is not None:
            merged_m.update(req.user_overrides.model_dump(exclude_none=True))
        if req.assumption_adjustments is not None:
            merged_m.update(req.assumption_adjustments.model_dump(exclude_none=True))
        if merged_m:
            overrides_m = merged_m
        clar_m = (
            [ans.model_dump() for ans in req.clarification_answers]
            if req.clarification_answers
            else None
        )
        analysis = await analyze_other_investment(
            idea_text=req.idea_text,
            capital_vnd=float(req.capital_vnd),
            weekly_hours=float(req.weekly_hours),
            user_overrides=overrides_m,
            clarification_answers=clar_m,
            previous_market_search_snapshot=req.previous_market_search_snapshot,
            personal_cashflow=fresh_cashflow,
            include_web_signals=req.include_web_signals,
            enable_market_web_search=req.enable_market_web_search,
            include_ai_memo=False,
            minimum_reserve_months=int(req.minimum_reserve_months),
            n_simulations=int(req.n_simulations),
            seed=req.seed,
            llm_client=intake_factory(req.reasoning_effort),
            web_search=web_search,
        )

    memo_req_id = uuid4().hex[:16]
    t_memo = time.perf_counter()
    cache_key = _venture_memo_cache_key(analysis, payload.reasoning_effort)
    cached = _get_cached_venture_memo(cache_key)
    if cached is not None:
        memo = cached
        is_cached = True
    else:
        generator = memo_factory(payload.reasoning_effort)
        memo = await generator.generate_memo(analysis)
        _set_cached_venture_memo(cache_key, memo)
        is_cached = False
    memo_ms = round((time.perf_counter() - t_memo) * 1000.0, 2)
    logger.info(
        "VentureAdvisor memo complete request_id=%s cached=%s source=%s memo_ms=%.2f",
        memo_req_id,
        is_cached,
        (memo or {}).get("memo_source"),
        memo_ms,
    )

    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Venture-Request-Id"] = memo_req_id

    if id_token:
        history = _resolve_optional_history(request, resolved_accounts)
        if history is not None:
            if payload.conversation_id and payload.analysis_id:
                response.headers["X-Venture-Conversation-Id"] = payload.conversation_id
                response.headers["X-Venture-Analysis-Id"] = payload.analysis_id
                background_tasks.add_task(
                    _persist_venture_memo_background,
                    history,
                    id_token=id_token,
                    conversation_id=payload.conversation_id,
                    analysis_id=payload.analysis_id,
                    memo=memo,
                    request_id=uuid4().hex,
                    generated_at=datetime.now(timezone.utc),
                )
            elif ran_fresh_analysis and payload.analyze_request is not None:
                req = payload.analyze_request
                _schedule_analysis_persistence(
                    request=request,
                    response=response,
                    background_tasks=background_tasks,
                    id_token=id_token,
                    resolved_accounts=resolved_accounts,
                    payload=req,
                    report={**analysis, "ai_memo": memo},
                    cashflow_snapshot=fresh_cashflow,
                    cashflow_source=fresh_cashflow_source,
                    conversation_id=payload.conversation_id or req.conversation_id,
                    conversation_title=req.conversation_title,
                    parent_analysis_id=req.parent_analysis_id,
                    started_at=started_at,
                )

    return {"ai_memo": memo, "cached": is_cached}

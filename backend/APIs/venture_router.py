"""FastAPI Router cho Module Tư Vấn Đầu Tư 'Other' Sinh Viên (`VentureAdvisor`).

Endpoints:
    1. `GET  /api/market/other/benchmarks` — Danh mục 15 ngách chuẩn ngành Tier 1 (5 Archetypes)
    2. `POST /api/market/other/analyze`    — Phân tích 5 Layer (1-Call LLM Intake + Monte Carlo + Rules + Playbook)
    3. `POST /api/market/other/memo`       — Endpoint phụ sinh AI Devil's Advocate Memo (kèm TTL cache)

Conversation history: create/list conversations, list messages, and read saved analyses.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import OrderedDict
from typing import Annotated, Any, Callable, Dict, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Query, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.Database import FirebaseError, UserAccount, VentureConversations
from backend.VentureAdvisor import (
    VentureDevilAdvocateMemoGenerator,
    VentureIntakeLLMClient,
    analyze_other_investment,
    list_all_benchmarks,
)
from backend.web_search import WebSearch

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
        "ml": analysis.get("ml_classification"),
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
) -> Optional[Dict[str, Any]]:
    if payload.personal_cashflow is not None:
        return payload.personal_cashflow.model_dump()
    if payload.use_saved_cashflow and id_token and accounts is not None:
        try:
            saved = await accounts.get_personal_cashflow(id_token)
            cf = saved.get("personal_cashflow") if isinstance(saved, dict) else None
            if isinstance(cf, dict):
                return cf
        except FirebaseError as exc:
            raise _firebase_http_exception(exc) from None
        except Exception as exc:
            logger.warning("Could not load saved PersonalCashflow for venture analysis: %s", exc)
    return None


@venture_router.get("/benchmarks")
async def get_venture_benchmarks() -> Dict[str, Any]:
    """Trả về bảng chuẩn ngành Tier 1 (15 ngách sinh viên thuộc 5 Archetypes)."""
    return list_all_benchmarks()


@venture_router.post("/analyze")
async def analyze_student_venture(
    payload: VentureAnalyzeRequest,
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
    """Phân tích 5 Layer cho ý tưởng kinh doanh/đầu tư 'other' của sinh viên."""
    personal_cashflow = await _resolve_personal_cashflow(
        payload,
        id_token=id_token,
        accounts=accounts,
    )
    overrides = (
        payload.user_overrides.model_dump(exclude_none=True)
        if payload.user_overrides is not None
        else None
    )

    try:
        return await analyze_other_investment(
            idea_text=payload.idea_text,
            capital_vnd=float(payload.capital_vnd),
            weekly_hours=float(payload.weekly_hours),
            user_overrides=overrides,
            personal_cashflow=personal_cashflow,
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


@venture_router.post("/memo")
async def generate_venture_devil_advocate_memo(
    payload: VentureMemoRequest,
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
    analysis = payload.analysis_result
    if analysis is None:
        assert payload.analyze_request is not None
        req = payload.analyze_request
        personal_cashflow = await _resolve_personal_cashflow(
            req,
            id_token=id_token,
            accounts=accounts,
        )
        overrides = (
            req.user_overrides.model_dump(exclude_none=True)
            if req.user_overrides is not None
            else None
        )
        analysis = await analyze_other_investment(
            idea_text=req.idea_text,
            capital_vnd=float(req.capital_vnd),
            weekly_hours=float(req.weekly_hours),
            user_overrides=overrides,
            personal_cashflow=personal_cashflow,
            include_web_signals=req.include_web_signals,
            enable_market_web_search=req.enable_market_web_search,
            include_ai_memo=False,
            minimum_reserve_months=int(req.minimum_reserve_months),
            n_simulations=int(req.n_simulations),
            seed=req.seed,
            llm_client=intake_factory(req.reasoning_effort),
            web_search=web_search,
        )

    cache_key = _venture_memo_cache_key(analysis, payload.reasoning_effort)
    cached = _get_cached_venture_memo(cache_key)
    if cached is not None:
        return {"ai_memo": cached, "cached": True}

    generator = memo_factory(payload.reasoning_effort)
    memo = await generator.generate_memo(analysis)
    _set_cached_venture_memo(cache_key, memo)
    return {"ai_memo": memo, "cached": False}

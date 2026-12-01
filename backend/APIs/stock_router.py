"""FastAPI router cho Module Tư vấn Cổ phiếu VN50 (hỗ trợ Step-by-Step REST + SSE Streaming).

Thiết kế tối ưu cho trải nghiệm Frontend hiển thị từng bước (Step-by-Step):
    1. `GET  /api/stock/universe`         — Danh sách 50 mã VN50 (dropdown/search + điểm tóm tắt)
    2. `POST /api/stock/analyze/stream`   — SSE Streaming đẩy kết quả từng bước 1 -> 2 -> 3 -> 4 ngay khi xong
       (Bước 1-3 hiển thị trong < 5ms; Bước 4 AI Memo chạy nền không khóa giao diện)
    3. `POST /api/stock/analyze`          — REST 1 lần lấy trọn bộ (có cờ `include_ai_memo`)
    4. `POST /api/stock/step/quant`       — Bước 1 độc lập (Quant Lite + tùy chọn chuỗi giá vẽ biểu đồ)
    5. `POST /api/stock/step/fundamental` — Bước 2 độc lập (Fundamental Scorecard 4 trụ cột + link BCTC gốc)
    6. `POST /api/stock/step/suitability` — Bước 3 độc lập (< 2ms, tối ưu khi kéo thanh trượt số tiền mua)
    7. `POST /api/stock/step/memo`        — Bước 4 độc lập (AI Investment Memo bằng `OPENAI_API_KEY` + TTL cache)
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections import OrderedDict
from functools import lru_cache
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Set, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.Database import FirebaseError, MarketInfo, UserAccount
from backend.web_search import WebSearch
from backend.stock.loader import (
    get_symbol_ohlcv,
    load_fundamentals,
    load_quant,
    load_scorecards,
)
from backend.stock.memo import StockMemoGenerator, format_official_filings
from backend.stock.pipeline import (
    _resolve_intended_investment,
    _step1_quant,
    _step2_fundamental_scorecard,
    _step3_suitability_and_rules,
    _step4_ai_memo,
)
from backend.stock.loader import (
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_OHLCV_PATH,
    DEFAULT_QUANT_PATH,
    DEFAULT_SCORECARDS_PATH,
)
from backend.stock.universe import VN50_BY_SYMBOL, VN50_UNIVERSE
from backend.stock.vci_client import StructuredMarketClient

from .database_router import _firebase_http_exception
from .schemas import (
    StockAnalyzeRequest,
    StockMemoStepRequest,
    StockQuantStepRequest,
    StockSuitabilityStepRequest,
    StockSymbolRequest,
)

stock_router = APIRouter(prefix="/api/stock", tags=["Stock Advisory"])
logger = logging.getLogger("backend.APIs.stock_router")

_optional_bearer = HTTPBearer(auto_error=False)

# Tập giữ reference các tác vụ lưu Firebase chạy nền (fire-and-forget, không chặn response)
_BACKGROUND_TASKS: Set[asyncio.Task[Any]] = set()

# In-memory TTL cache cho Bước 4 (AI Memo) để gọi lại cùng bối cảnh trả về < 1ms
_MEMO_CACHE_TTL_S = 1800.0
_MEMO_CACHE_MAX_SIZE = 256
_MEMO_CACHE: "OrderedDict[str, Tuple[float, Dict[str, Any]]]" = OrderedDict()

STEP_DEFINITIONS: Tuple[Dict[str, Any], ...] = (
    {"step": 1, "key": "quant", "label": "Định lượng Rủi ro & Xu hướng (Quant Lite)"},
    {"step": 2, "key": "fundamental_scorecard", "label": "Chấm điểm Sức khỏe Cơ bản (4 Trụ cột)"},
    {"step": 3, "key": "suitability_and_rules", "label": "Khiên Dòng tiền Cá nhân & Bộ lọc Cổ phiếu"},
    {"step": 4, "key": "ai_memo", "label": "Tổng hợp AI Investment Memo (Bull vs. Bear)"},
)


def clear_memo_cache() -> None:
    """Xóa bộ nhớ đệm AI Memo trong RAM (dùng cho test hoặc khi refresh dữ liệu)."""
    _MEMO_CACHE.clear()


def _memo_cache_key(
    *,
    symbol: str,
    as_of_date: Any,
    suitability: Dict[str, Any],
    news_context: Optional[str],
    reasoning_effort: Optional[str],
) -> str:
    cf_fit = suitability.get("cashflow_fit") or {}
    payload = {
        "symbol": symbol,
        "as_of_date": as_of_date,
        "verdict": suitability.get("suitability_status"),
        "intended": suitability.get("intended_investment_vnd"),
        "cashflow_checked": suitability.get("cashflow_checked"),
        "runway": cf_fit.get("post_investment_runway_months"),
        "stk_flags": [r.get("rule_id") for r in (suitability.get("stock_risk_flags") or [])],
        "cf_flags": [r.get("rule_id") for r in (suitability.get("cashflow_risk_flags") or [])],
        "news_sha1": hashlib.sha1((news_context or "").strip().encode("utf-8")).hexdigest()[:12],
        "effort": reasoning_effort,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _get_cached_memo(cache_key: str) -> Optional[Dict[str, Any]]:
    entry = _MEMO_CACHE.get(cache_key)
    if entry is None:
        return None
    expires_at, value = entry
    if time.monotonic() > expires_at:
        _MEMO_CACHE.pop(cache_key, None)
        return None
    _MEMO_CACHE.move_to_end(cache_key)
    return value


def _set_cached_memo(cache_key: str, value: Dict[str, Any]) -> None:
    _MEMO_CACHE[cache_key] = (time.monotonic() + _MEMO_CACHE_TTL_S, value)
    _MEMO_CACHE.move_to_end(cache_key)
    while len(_MEMO_CACHE) > _MEMO_CACHE_MAX_SIZE:
        _MEMO_CACHE.popitem(last=False)


def _validate_vn50_symbol(symbol: str) -> str:
    sym = symbol.strip().upper()
    if sym not in VN50_BY_SYMBOL:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Mã cổ phiếu '{sym}' không nằm trong danh sách VN50 được hỗ trợ.",
        )
    return sym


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


def get_optional_market_info() -> MarketInfo | None:
    try:
        return MarketInfo()
    except ValueError:
        return None


def get_optional_web_search() -> WebSearch | None:
    try:
        return WebSearch()
    except ValueError:
        return None


def get_memo_generator_factory() -> Callable[[Optional[str]], StockMemoGenerator]:
    def _factory(reasoning_effort: Optional[str]) -> StockMemoGenerator:
        return StockMemoGenerator(reasoning_effort=reasoning_effort)

    return _factory


def _schedule_background_stock_save(
    market: MarketInfo,
    symbol: str,
    exchange: str,
    stock_info: str,
) -> asyncio.Task[Any]:
    """Lưu tin tức cổ phiếu lên Firestore ở nền (chạy song song với Bước 4, không chặn trả kết quả)."""
    async def _persist() -> None:
        try:
            await market.save_stock_info(symbol, stock_info, exchange=exchange)
        except Exception as exc:
            logger.warning("Background Firestore save failed for %s:%s: %s", exchange, symbol, exc)

    task = asyncio.create_task(_persist())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return task


async def wait_for_background_saves() -> None:
    """Chờ tất cả tác vụ lưu Firebase chạy nền hoàn tất (hữu ích cho unit test / shutdown)."""
    if not _BACKGROUND_TASKS:
        return
    await asyncio.gather(*list(_BACKGROUND_TASKS), return_exceptions=True)


async def _fetch_today_stock_news(
    *,
    symbol: str,
    exchange: str,
    market: Optional[MarketInfo],
    web_search: Optional[WebSearch],
) -> Tuple[Optional[str], str, bool]:
    """Kiểm tra cache hôm nay trên Firebase -> nếu chưa có thì gọi WebSearch.

    Returns:
        `(news_text, news_source, needs_firebase_save)`
    """
    if market is not None:
        try:
            cached = await market.get_cached_stock_info(symbol, exchange=exchange)
            if cached is not None and cached.stock_info.strip():
                return cached.stock_info.strip(), "firebase_cache", False
        except Exception as exc:
            logger.warning("Firestore StockInfo read failed for %s:%s (%s); falling back to WebSearch.", exchange, symbol, exc)

    if web_search is not None:
        try:
            content = await web_search.search_with_input(f"{exchange}:{symbol}")
            if isinstance(content, str) and content.strip():
                return content.strip(), "web_search", True
        except Exception as exc:
            logger.warning("WebSearch failed for %s:%s: %s", exchange, symbol, exc)

    return None, "unavailable", False


def _start_news_prefetch_task(
    *,
    symbol: str,
    exchange: str,
    payload_news_context: Optional[str],
    include_web_search: bool,
    market: Optional[MarketInfo],
    web_search: Optional[WebSearch],
) -> Optional[asyncio.Task[Tuple[Optional[str], str, bool]]]:
    """Khởi chạy ngay tác vụ async tra cứu Firebase/WebSearch từ đầu request để triệt tiêu độ trễ."""
    if payload_news_context is not None and payload_news_context.strip():
        return None
    if not include_web_search:
        return None
    if market is None and web_search is None:
        return None
    return asyncio.create_task(
        _fetch_today_stock_news(
            symbol=symbol,
            exchange=exchange,
            market=market,
            web_search=web_search,
        )
    )


async def _cancel_task_if_pending(task: Optional[asyncio.Task[Any]]) -> None:
    if task is not None and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception:
            pass


async def _finalize_prefetched_news(
    *,
    symbol: str,
    exchange: str,
    payload_news_context: Optional[str],
    include_web_search: bool,
    news_task: Optional[asyncio.Task[Tuple[Optional[str], str, bool]]],
    market: Optional[MarketInfo],
) -> Tuple[Optional[str], str, bool]:
    """Thu nhận kết quả tin tức đã chạy async từ đầu và bắn lưu Firebase song song nếu mới WebSearch."""
    if payload_news_context is not None and payload_news_context.strip():
        return payload_news_context.strip(), "request_body", False
    if not include_web_search:
        return None, "skipped", False
    if news_task is None:
        return None, "unavailable", False

    news_text, news_source, needs_save = await news_task
    save_scheduled = False
    if needs_save and news_text and market is not None:
        # Bắn lưu lên Firestore song song ngay lúc bước vào Function 4 -> KHÔNG chờ khi trả response!
        _schedule_background_stock_save(market, symbol, exchange, news_text)
        save_scheduled = True
    return news_text, news_source, save_scheduled


async def _resolve_personal_cashflow(
    *,
    payload_cashflow: Any,
    use_saved_cashflow: bool,
    bearer_token: Optional[str],
    accounts: Optional[UserAccount],
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Xác định hồ sơ PersonalCashflow theo thứ tự ưu tiên: Request Body -> Firestore Profile -> Guest."""
    if payload_cashflow is not None:
        return payload_cashflow.model_dump(), "request_body"
    if use_saved_cashflow and bearer_token:
        if accounts is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Firebase UserAccount chưa được cấu hình để tải hồ sơ dòng tiền đã lưu.",
            )
        try:
            profile = await accounts.get_profile(bearer_token)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from None
        except FirebaseError as exc:
            raise _firebase_http_exception(exc) from None
        saved_cf = (profile.get("account") or {}).get("PersonalCashflow")
        if saved_cf is not None:
            return saved_cf, "saved_profile"
    return None, "guest"


def _build_chart_series(symbol: str, days: int) -> List[Dict[str, Any]]:
    df = get_symbol_ohlcv(symbol).tail(days)
    return [
        {
            "date": row["date"].strftime("%Y-%m-%d"),
            "open": round(float(row["open"]), 2),
            "high": round(float(row["high"]), 2),
            "low": round(float(row["low"]), 2),
            "close": round(float(row["close"]), 2),
            "volume": int(row["volume"]),
        }
        for _, row in df.iterrows()
    ]


@lru_cache(maxsize=128)
def _get_market_chart(symbol: str, days: int, refresh_bucket: int) -> List[Dict[str, Any]]:
    with StructuredMarketClient(timeout=8, max_retries=1) as client:
        rows = client.fetch_ohlcv(symbol, count_back=days)
    if not rows:
        raise ValueError(f"No market prices for {symbol}")
    return rows[-days:]


def _format_quant_step_data(
    symbol: str,
    quant: Dict[str, Any],
    *,
    include_chart_series: bool = False,
    chart_days: int = 120,
) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "symbol": symbol,
        "exchange": quant.get("exchange"),
        "sector": quant.get("sector_vi"),
        "as_of_date": quant.get("as_of_date"),
        "bars_count": quant.get("bars_count"),
        "quant_metrics": quant.get("summary"),
        "quant_details": {
            "trend": quant.get("trend"),
            "risk": quant.get("risk"),
            "spread_zscore": quant.get("spread_zscore"),
            "garch": quant.get("garch"),
            "monte_carlo_1m": quant.get("monte_carlo_1m"),
        },
    }
    if include_chart_series:
        data["chart_series"] = _build_chart_series(symbol, chart_days)
    return data


def _format_fundamental_step_data(
    symbol: str,
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "symbol": symbol,
        "company_name": fundamentals.get("company_name_vi"),
        "exchange": fundamentals.get("exchange"),
        "sector": fundamentals.get("sector_vi"),
        "accounting_regime": fundamentals.get("accounting_regime"),
        "latest_period": fundamentals.get("latest_period"),
        "fundamental_scorecard": {
            "overall_score": scorecard.get("overall_score"),
            "grade": scorecard.get("grade"),
            "rating_vi": scorecard.get("rating_vi"),
            "rank_vn50": scorecard.get("rank_vn50"),
            "rank_in_sector": scorecard.get("rank_in_sector"),
            "sector_size": scorecard.get("sector_size"),
            "valuation_score": scorecard.get("valuation_score"),
            "profitability_score": scorecard.get("profitability_score"),
            "growth_score": scorecard.get("growth_score"),
            "safety_score": scorecard.get("safety_score"),
            "key_ratios": scorecard.get("key_ratios"),
            "guards_triggered": scorecard.get("guards_triggered") or [],
        },
        "official_filings": format_official_filings(fundamentals),
    }


def _format_suitability_step_data(
    suitability: Dict[str, Any],
    *,
    cashflow_source: str,
) -> Dict[str, Any]:
    return {
        "symbol": suitability["symbol"],
        "suitability_status": suitability["suitability_status"],
        "cashflow_checked": suitability["cashflow_checked"],
        "cashflow_source": cashflow_source,
        "order_reality": suitability["order_reality"],
        "stress_test_vnd": suitability["stress_test_vnd"],
        "sizing_recommendation": suitability["sizing_recommendation"],
        "cashflow_fit": suitability["cashflow_fit"],
        "cashflow_analysis": suitability["cashflow_analysis"],
        "risk_flags": suitability["all_risk_flags"],
        "stock_risk_flags": suitability["stock_risk_flags"],
        "cashflow_risk_flags": suitability["cashflow_risk_flags"],
        "actionable_steps": suitability["actionable_steps"],
    }


async def _run_memo_with_cache(
    *,
    symbol: str,
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    suitability: Dict[str, Any],
    news_context: Optional[str],
    reasoning_effort: Optional[str],
    generator_factory: Callable[[Optional[str]], StockMemoGenerator],
) -> Tuple[Dict[str, Any], bool]:
    cache_key = _memo_cache_key(
        symbol=symbol,
        as_of_date=quant.get("as_of_date"),
        suitability=suitability,
        news_context=news_context,
        reasoning_effort=reasoning_effort,
    )
    cached = _get_cached_memo(cache_key)
    if cached is not None:
        return cached, True

    generator = generator_factory(reasoning_effort)
    memo = await _step4_ai_memo(
        fundamentals=fundamentals,
        scorecard=scorecard,
        quant=quant,
        suitability=suitability,
        news_context=news_context,
        memo_generator=generator,
        reasoning_effort=reasoning_effort,
    )
    _set_cached_memo(cache_key, memo)
    return memo, False


def _sse_event(event: str, payload: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


# ---------------------------------------------------------------------------
# 1. Danh sách 50 mã VN50 (cho Dropdown / Search Frontend)
# ---------------------------------------------------------------------------
@stock_router.get("/universe")
async def list_vn50_universe(
    sector: Optional[str] = Query(default=None, description="Lọc theo tên ngành (sector_vi)"),
    regime: Optional[str] = Query(default=None, description="Lọc theo chế độ kế toán: CORPORATE | BANK | SECURITIES"),
) -> Dict[str, Any]:
    fund_doc = load_fundamentals()
    sc_doc = load_scorecards()
    q_doc = load_quant()

    funds = fund_doc.get("stocks") or {}
    cards = sc_doc.get("scorecards") or {}
    quants = q_doc.get("stocks") or {}

    sector_filter = sector.strip().lower() if sector and sector.strip() else None
    regime_filter = regime.strip().upper() if regime and regime.strip() else None

    items: List[Dict[str, Any]] = []
    for u in VN50_UNIVERSE:
        if sector_filter and sector_filter not in u.sector_vi.lower():
            continue
        if regime_filter and u.accounting_regime.value != regime_filter:
            continue
        fd = funds.get(u.symbol) or {}
        sd = cards.get(u.symbol) or {}
        qd = (quants.get(u.symbol) or {}).get("summary") or {}
        items.append(
            {
                "symbol": u.symbol,
                "company_name": fd.get("company_name_vi") or u.symbol,
                "exchange": fd.get("exchange") or u.exchange,
                "sector": u.sector_vi,
                "sector_en": u.sector_en,
                "accounting_regime": u.accounting_regime.value,
                "close_price_vnd": qd.get("close_price_vnd") or fd.get("current_price_vnd"),
                "overall_score": sd.get("overall_score"),
                "grade": sd.get("grade"),
                "quant_stability_score": qd.get("quant_stability_score"),
                "risk_tier": qd.get("risk_tier"),
                "trend_regime": qd.get("trend_regime"),
            }
        )

    return {
        "universe": "VN50",
        "as_of_date": q_doc.get("as_of_date") or fund_doc.get("as_of_date"),
        "count": len(items),
        "benchmark": q_doc.get("benchmark"),
        "steps_metadata": list(STEP_DEFINITIONS),
        "items": items,
    }


@stock_router.get("/{symbol}/chart")
def get_stock_chart(symbol: str, days: int = Query(default=120, ge=20, le=800)) -> Dict[str, Any]:
    sym = _validate_vn50_symbol(symbol)
    try:
        series = _get_market_chart(sym, days, int(time.monotonic() // 600))
        source = "market"
    except (RuntimeError, ValueError, TypeError):
        logger.warning("Could not load market prices for %s", sym, exc_info=True)
        try:
            series = _build_chart_series(sym, days)
        except (FileNotFoundError, KeyError):
            raise HTTPException(status_code=503, detail="Stock price history is unavailable.") from None
        source = "snapshot"
    return {
        "symbol": sym,
        "as_of_date": series[-1]["date"],
        "source": source,
        "chart_series": series,
    }


# ---------------------------------------------------------------------------
# 2. Các Endpoint Step-by-Step Độc lập (REST)
# ---------------------------------------------------------------------------
@stock_router.post("/step/quant")
async def run_step_quant(payload: StockQuantStepRequest) -> Dict[str, Any]:
    sym = _validate_vn50_symbol(payload.symbol)
    t0 = time.perf_counter()
    quant = _step1_quant(
        sym,
        recompute_live=payload.recompute_live,
        quant_path=DEFAULT_QUANT_PATH,
        ohlcv_path=DEFAULT_OHLCV_PATH,
    )
    data = _format_quant_step_data(
        sym,
        quant,
        include_chart_series=payload.include_chart_series,
        chart_days=payload.chart_days,
    )
    return {
        **STEP_DEFINITIONS[0],
        "total_steps": 4,
        "status": "done",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "data": data,
    }


@stock_router.post("/step/fundamental")
async def run_step_fundamental(payload: StockSymbolRequest) -> Dict[str, Any]:
    sym = _validate_vn50_symbol(payload.symbol)
    t0 = time.perf_counter()
    fundamentals, scorecard = _step2_fundamental_scorecard(
        sym,
        recompute_live=payload.recompute_live,
        fundamentals_path=DEFAULT_FUNDAMENTALS_PATH,
        scorecards_path=DEFAULT_SCORECARDS_PATH,
    )
    data = _format_fundamental_step_data(sym, fundamentals, scorecard)
    return {
        **STEP_DEFINITIONS[1],
        "total_steps": 4,
        "status": "done",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "data": data,
    }


@stock_router.post("/step/suitability")
async def run_step_suitability(
    payload: StockSuitabilityStepRequest,
    bearer_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
) -> Dict[str, Any]:
    sym = _validate_vn50_symbol(payload.symbol)
    cashflow_dict, cashflow_source = await _resolve_personal_cashflow(
        payload_cashflow=payload.personal_cashflow,
        use_saved_cashflow=payload.use_saved_cashflow,
        bearer_token=bearer_token,
        accounts=accounts,
    )
    amount = _resolve_intended_investment(cashflow_dict, payload.intended_investment_vnd)

    t0 = time.perf_counter()
    quant = _step1_quant(
        sym,
        recompute_live=payload.recompute_live,
        quant_path=DEFAULT_QUANT_PATH,
        ohlcv_path=DEFAULT_OHLCV_PATH,
    )
    fundamentals, scorecard = _step2_fundamental_scorecard(
        sym,
        recompute_live=payload.recompute_live,
        fundamentals_path=DEFAULT_FUNDAMENTALS_PATH,
        scorecards_path=DEFAULT_SCORECARDS_PATH,
    )
    try:
        suitability = _step3_suitability_and_rules(
            fundamentals=fundamentals,
            scorecard=scorecard,
            quant=quant,
            intended_investment_vnd=amount,
            personal_cashflow=cashflow_dict,
            income_drop_pct=float(payload.income_drop_pct),
            expense_increase_pct=float(payload.expense_increase_pct),
            minimum_reserve_months=int(payload.minimum_reserve_months),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None

    return {
        **STEP_DEFINITIONS[2],
        "total_steps": 4,
        "status": "done",
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "data": _format_suitability_step_data(suitability, cashflow_source=cashflow_source),
    }


@stock_router.post("/step/memo")
async def run_step_memo(
    payload: StockMemoStepRequest,
    bearer_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
    market: MarketInfo | None = Depends(get_optional_market_info),
    web_search: WebSearch | None = Depends(get_optional_web_search),
    generator_factory: Callable[[Optional[str]], StockMemoGenerator] = Depends(get_memo_generator_factory),
) -> Dict[str, Any]:
    sym = _validate_vn50_symbol(payload.symbol)
    exchange = VN50_BY_SYMBOL[sym].exchange

    # Khởi chạy async tra cứu Firebase / WebSearch NGAY TỪ ĐẦU request
    news_task = _start_news_prefetch_task(
        symbol=sym,
        exchange=exchange,
        payload_news_context=payload.news_context,
        include_web_search=payload.include_web_search,
        market=market,
        web_search=web_search,
    )
    try:
        cashflow_dict, _ = await _resolve_personal_cashflow(
            payload_cashflow=payload.personal_cashflow,
            use_saved_cashflow=payload.use_saved_cashflow,
            bearer_token=bearer_token,
            accounts=accounts,
        )
        amount = _resolve_intended_investment(cashflow_dict, payload.intended_investment_vnd)

        t0 = time.perf_counter()
        quant = _step1_quant(
            sym,
            recompute_live=payload.recompute_live,
            quant_path=DEFAULT_QUANT_PATH,
            ohlcv_path=DEFAULT_OHLCV_PATH,
        )
        fundamentals, scorecard = _step2_fundamental_scorecard(
            sym,
            recompute_live=payload.recompute_live,
            fundamentals_path=DEFAULT_FUNDAMENTALS_PATH,
            scorecards_path=DEFAULT_SCORECARDS_PATH,
        )
        try:
            suitability = _step3_suitability_and_rules(
                fundamentals=fundamentals,
                scorecard=scorecard,
                quant=quant,
                intended_investment_vnd=amount,
                personal_cashflow=cashflow_dict,
                income_drop_pct=float(payload.income_drop_pct),
                expense_increase_pct=float(payload.expense_increase_pct),
                minimum_reserve_months=int(payload.minimum_reserve_months),
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None

        # Chờ kết quả tin tức đã chạy async từ đầu + bắn lưu Firebase song song ngay trước Bước 4
        resolved_news, news_source, news_save_scheduled = await _finalize_prefetched_news(
            symbol=sym,
            exchange=exchange,
            payload_news_context=payload.news_context,
            include_web_search=payload.include_web_search,
            news_task=news_task,
            market=market,
        )
        news_task = None

        try:
            memo, cached = await _run_memo_with_cache(
                symbol=sym,
                fundamentals=fundamentals,
                scorecard=scorecard,
                quant=quant,
                suitability=suitability,
                news_context=resolved_news,
                reasoning_effort=payload.reasoning_effort,
                generator_factory=generator_factory,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from None
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI Memo generation failed: {exc}") from None

        return {
            **STEP_DEFINITIONS[3],
            "total_steps": 4,
            "status": "done",
            "cached": cached,
            "news_source": news_source,
            "news_save_scheduled": news_save_scheduled,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "data": {"symbol": sym, "ai_memo": memo, "stock_news": resolved_news},
        }
    finally:
        await _cancel_task_if_pending(news_task)


# ---------------------------------------------------------------------------
# 3. Endpoint Tổng hợp 1 lần (`POST /api/stock/analyze`)
# ---------------------------------------------------------------------------
@stock_router.post("/analyze")
async def analyze_stock(
    payload: StockAnalyzeRequest,
    bearer_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
    market: MarketInfo | None = Depends(get_optional_market_info),
    web_search: WebSearch | None = Depends(get_optional_web_search),
    generator_factory: Callable[[Optional[str]], StockMemoGenerator] = Depends(get_memo_generator_factory),
) -> Dict[str, Any]:
    sym = _validate_vn50_symbol(payload.symbol)
    exchange = VN50_BY_SYMBOL[sym].exchange

    # Khởi chạy async tra cứu Firebase / WebSearch NGAY TỪ ĐẦU request để chạy song song với Bước 1-3
    news_task = (
        _start_news_prefetch_task(
            symbol=sym,
            exchange=exchange,
            payload_news_context=payload.news_context,
            include_web_search=payload.include_web_search,
            market=market,
            web_search=web_search,
        )
        if payload.include_ai_memo
        else None
    )

    try:
        cashflow_dict, cashflow_source = await _resolve_personal_cashflow(
            payload_cashflow=payload.personal_cashflow,
            use_saved_cashflow=payload.use_saved_cashflow,
            bearer_token=bearer_token,
            accounts=accounts,
        )
        amount = _resolve_intended_investment(cashflow_dict, payload.intended_investment_vnd)

        timings_ms: Dict[str, float] = {}
        steps_executed: List[str] = []
        t_total = time.perf_counter()

        # Bước 1: Quant Lite
        t0 = time.perf_counter()
        quant = _step1_quant(
            sym,
            recompute_live=payload.recompute_live,
            quant_path=DEFAULT_QUANT_PATH,
            ohlcv_path=DEFAULT_OHLCV_PATH,
        )
        quant_data = _format_quant_step_data(
            sym,
            quant,
            include_chart_series=payload.include_chart_series,
            chart_days=payload.chart_days,
        )
        timings_ms["step1_quant_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        steps_executed.append("quant")

        # Bước 2: Fundamental Health Scorecard
        t0 = time.perf_counter()
        fundamentals, scorecard = _step2_fundamental_scorecard(
            sym,
            recompute_live=payload.recompute_live,
            fundamentals_path=DEFAULT_FUNDAMENTALS_PATH,
            scorecards_path=DEFAULT_SCORECARDS_PATH,
        )
        fund_data = _format_fundamental_step_data(sym, fundamentals, scorecard)
        timings_ms["step2_fundamental_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        steps_executed.append("fundamental_scorecard")

        # Bước 3: Cashflow Suitability & Red-Flag Rules
        t0 = time.perf_counter()
        try:
            suitability = _step3_suitability_and_rules(
                fundamentals=fundamentals,
                scorecard=scorecard,
                quant=quant,
                intended_investment_vnd=amount,
                personal_cashflow=cashflow_dict,
                income_drop_pct=float(payload.income_drop_pct),
                expense_increase_pct=float(payload.expense_increase_pct),
                minimum_reserve_months=int(payload.minimum_reserve_months),
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None
        timings_ms["step3_suitability_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        steps_executed.append("suitability_and_rules")

        # Bước 4: AI Investment Memo (nhận tin tức từ Firebase/WebSearch + bắn lưu Firebase song song)
        ai_memo: Optional[Dict[str, Any]] = None
        memo_cached = False
        resolved_news: Optional[str] = None
        news_source = "skipped"
        news_save_scheduled = False
        if payload.include_ai_memo:
            t0 = time.perf_counter()
            resolved_news, news_source, news_save_scheduled = await _finalize_prefetched_news(
                symbol=sym,
                exchange=exchange,
                payload_news_context=payload.news_context,
                include_web_search=payload.include_web_search,
                news_task=news_task,
                market=market,
            )
            news_task = None
            try:
                ai_memo, memo_cached = await _run_memo_with_cache(
                    symbol=sym,
                    fundamentals=fundamentals,
                    scorecard=scorecard,
                    quant=quant,
                    suitability=suitability,
                    news_context=resolved_news,
                    reasoning_effort=payload.reasoning_effort,
                    generator_factory=generator_factory,
                )
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from None
            except Exception as exc:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"AI Memo generation failed: {exc}") from None
            timings_ms["step4_ai_memo_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
            steps_executed.append("ai_memo")

        timings_ms["total_ms"] = round((time.perf_counter() - t_total) * 1000.0, 2)

        response: Dict[str, Any] = {
            "symbol": sym,
            "company_name": fund_data["company_name"],
            "exchange": fund_data["exchange"],
            "sector": fund_data["sector"],
            "accounting_regime": fund_data["accounting_regime"],
            "as_of_date": quant_data["as_of_date"],
            "latest_period": fund_data["latest_period"],
            "quant_metrics": quant_data["quant_metrics"],
            "quant_details": quant_data["quant_details"],
            "fundamental_scorecard": fund_data["fundamental_scorecard"],
            "order_reality": suitability["order_reality"],
            "stress_test_vnd": suitability["stress_test_vnd"],
            "sizing_recommendation": suitability["sizing_recommendation"],
            "cashflow_fit": suitability["cashflow_fit"],
            "cashflow_checked": suitability["cashflow_checked"],
            "suitability_status": suitability["suitability_status"],
            "cashflow_analysis": suitability["cashflow_analysis"],
            "risk_flags": suitability["all_risk_flags"],
            "stock_risk_flags": suitability["stock_risk_flags"],
            "cashflow_risk_flags": suitability["cashflow_risk_flags"],
            "actionable_steps": suitability["actionable_steps"],
            "stock_news": resolved_news,
            "ai_memo": ai_memo,
            "official_filings": fund_data["official_filings"],
            "pipeline_meta": {
                "recompute_live": payload.recompute_live,
                "cashflow_source": cashflow_source,
                "news_source": news_source,
                "news_save_scheduled": news_save_scheduled,
                "memo_cached": memo_cached,
                "steps_executed": steps_executed,
                "timings_ms": timings_ms,
            },
        }
        if payload.include_chart_series:
            response["chart_series"] = quant_data["chart_series"]
        return response
    finally:
        await _cancel_task_if_pending(news_task)


# ---------------------------------------------------------------------------
# 4. Endpoint SSE Streaming Step-by-Step (`POST /api/stock/analyze/stream`)
# ---------------------------------------------------------------------------
@stock_router.post("/analyze/stream")
async def analyze_stock_stream(
    payload: StockAnalyzeRequest,
    bearer_token: str | None = Depends(get_optional_bearer_token),
    accounts: UserAccount | None = Depends(get_optional_user_account),
    market: MarketInfo | None = Depends(get_optional_market_info),
    web_search: WebSearch | None = Depends(get_optional_web_search),
    generator_factory: Callable[[Optional[str]], StockMemoGenerator] = Depends(get_memo_generator_factory),
) -> StreamingResponse:
    """Đẩy kết quả tuần tự từng bước qua Server-Sent Events (`text/event-stream`).

    Thứ tự event trả về cho Frontend:
        - `step_start`    -> `{step, total_steps, key, label, status: "running"}`
        - `step_complete` -> `{step, total_steps, key, label, status: "done", elapsed_ms, data}`
        - `step_error`    -> `{step, total_steps, key, label, status: "error", detail}` (nếu Bước 4 lỗi, Bước 1-3 vẫn nguyên vẹn)
        - `done`          -> Toàn bộ payload tổng hợp cuối cùng
    """
    sym = _validate_vn50_symbol(payload.symbol)
    exchange = VN50_BY_SYMBOL[sym].exchange

    # Khởi chạy async tra cứu Firebase / WebSearch NGAY TỪ ĐẦU request trước khi stream Bước 1-3!
    news_task = (
        _start_news_prefetch_task(
            symbol=sym,
            exchange=exchange,
            payload_news_context=payload.news_context,
            include_web_search=payload.include_web_search,
            market=market,
            web_search=web_search,
        )
        if payload.include_ai_memo
        else None
    )

    try:
        cashflow_dict, cashflow_source = await _resolve_personal_cashflow(
            payload_cashflow=payload.personal_cashflow,
            use_saved_cashflow=payload.use_saved_cashflow,
            bearer_token=bearer_token,
            accounts=accounts,
        )
    except Exception:
        await _cancel_task_if_pending(news_task)
        raise

    amount = _resolve_intended_investment(cashflow_dict, payload.intended_investment_vnd)
    total_steps = 4 if payload.include_ai_memo else 3

    async def _event_generator() -> AsyncIterator[str]:
        nonlocal news_task
        timings_ms: Dict[str, float] = {}
        steps_executed: List[str] = []
        t_total = time.perf_counter()

        try:
            # --- Step 1: Quant Lite ---
            s1 = STEP_DEFINITIONS[0]
            yield _sse_event("step_start", {**s1, "total_steps": total_steps, "status": "running"})
            t0 = time.perf_counter()
            quant = _step1_quant(
                sym,
                recompute_live=payload.recompute_live,
                quant_path=DEFAULT_QUANT_PATH,
                ohlcv_path=DEFAULT_OHLCV_PATH,
            )
            quant_data = _format_quant_step_data(
                sym,
                quant,
                include_chart_series=payload.include_chart_series,
                chart_days=payload.chart_days,
            )
            ms1 = round((time.perf_counter() - t0) * 1000.0, 2)
            timings_ms["step1_quant_ms"] = ms1
            steps_executed.append("quant")
            yield _sse_event(
                "step_complete",
                {**s1, "total_steps": total_steps, "status": "done", "elapsed_ms": ms1, "data": quant_data},
            )

            # --- Step 2: Fundamental Health Scorecard ---
            s2 = STEP_DEFINITIONS[1]
            yield _sse_event("step_start", {**s2, "total_steps": total_steps, "status": "running"})
            t0 = time.perf_counter()
            fundamentals, scorecard = _step2_fundamental_scorecard(
                sym,
                recompute_live=payload.recompute_live,
                fundamentals_path=DEFAULT_FUNDAMENTALS_PATH,
                scorecards_path=DEFAULT_SCORECARDS_PATH,
            )
            fund_data = _format_fundamental_step_data(sym, fundamentals, scorecard)
            ms2 = round((time.perf_counter() - t0) * 1000.0, 2)
            timings_ms["step2_fundamental_ms"] = ms2
            steps_executed.append("fundamental_scorecard")
            yield _sse_event(
                "step_complete",
                {**s2, "total_steps": total_steps, "status": "done", "elapsed_ms": ms2, "data": fund_data},
            )

            # --- Step 3: Suitability & Red-Flag Rules ---
            s3 = STEP_DEFINITIONS[2]
            yield _sse_event("step_start", {**s3, "total_steps": total_steps, "status": "running"})
            t0 = time.perf_counter()
            try:
                suitability = _step3_suitability_and_rules(
                    fundamentals=fundamentals,
                    scorecard=scorecard,
                    quant=quant,
                    intended_investment_vnd=amount,
                    personal_cashflow=cashflow_dict,
                    income_drop_pct=float(payload.income_drop_pct),
                    expense_increase_pct=float(payload.expense_increase_pct),
                    minimum_reserve_months=int(payload.minimum_reserve_months),
                )
            except ValueError as exc:
                yield _sse_event(
                    "step_error",
                    {**s3, "total_steps": total_steps, "status": "error", "detail": str(exc)},
                )
                return
            suit_data = _format_suitability_step_data(suitability, cashflow_source=cashflow_source)
            ms3 = round((time.perf_counter() - t0) * 1000.0, 2)
            timings_ms["step3_suitability_ms"] = ms3
            steps_executed.append("suitability_and_rules")
            yield _sse_event(
                "step_complete",
                {**s3, "total_steps": total_steps, "status": "done", "elapsed_ms": ms3, "data": suit_data},
            )

            # --- Step 4: AI Investment Memo (nhận tin tức từ async prefetch + lưu Firebase song song) ---
            ai_memo: Optional[Dict[str, Any]] = None
            memo_cached = False
            memo_error: Optional[str] = None
            resolved_news: Optional[str] = None
            news_source = "skipped"
            news_save_scheduled = False
            if payload.include_ai_memo:
                s4 = STEP_DEFINITIONS[3]
                yield _sse_event("step_start", {**s4, "total_steps": total_steps, "status": "running"})
                t0 = time.perf_counter()
                resolved_news, news_source, news_save_scheduled = await _finalize_prefetched_news(
                    symbol=sym,
                    exchange=exchange,
                    payload_news_context=payload.news_context,
                    include_web_search=payload.include_web_search,
                    news_task=news_task,
                    market=market,
                )
                news_task = None
                try:
                    ai_memo, memo_cached = await _run_memo_with_cache(
                        symbol=sym,
                        fundamentals=fundamentals,
                        scorecard=scorecard,
                        quant=quant,
                        suitability=suitability,
                        news_context=resolved_news,
                        reasoning_effort=payload.reasoning_effort,
                        generator_factory=generator_factory,
                    )
                    ms4 = round((time.perf_counter() - t0) * 1000.0, 2)
                    timings_ms["step4_ai_memo_ms"] = ms4
                    steps_executed.append("ai_memo")
                    yield _sse_event(
                        "step_complete",
                        {
                            **s4,
                            "total_steps": total_steps,
                            "status": "done",
                            "cached": memo_cached,
                            "news_source": news_source,
                            "news_save_scheduled": news_save_scheduled,
                            "elapsed_ms": ms4,
                            "data": {"symbol": sym, "ai_memo": ai_memo, "stock_news": resolved_news},
                        },
                    )
                except Exception as exc:
                    ms4 = round((time.perf_counter() - t0) * 1000.0, 2)
                    timings_ms["step4_ai_memo_ms"] = ms4
                    memo_error = str(exc)
                    yield _sse_event(
                        "step_error",
                        {
                            **s4,
                            "total_steps": total_steps,
                            "status": "error",
                            "elapsed_ms": ms4,
                            "detail": f"AI Memo generation failed: {memo_error}",
                        },
                    )

            timings_ms["total_ms"] = round((time.perf_counter() - t_total) * 1000.0, 2)
            final_payload: Dict[str, Any] = {
                "symbol": sym,
                "company_name": fund_data["company_name"],
                "exchange": fund_data["exchange"],
                "sector": fund_data["sector"],
                "accounting_regime": fund_data["accounting_regime"],
                "as_of_date": quant_data["as_of_date"],
                "latest_period": fund_data["latest_period"],
                "quant_metrics": quant_data["quant_metrics"],
                "quant_details": quant_data["quant_details"],
                "fundamental_scorecard": fund_data["fundamental_scorecard"],
                "order_reality": suitability["order_reality"],
                "stress_test_vnd": suitability["stress_test_vnd"],
                "sizing_recommendation": suitability["sizing_recommendation"],
                "cashflow_fit": suitability["cashflow_fit"],
                "cashflow_checked": suitability["cashflow_checked"],
                "suitability_status": suitability["suitability_status"],
                "cashflow_analysis": suitability["cashflow_analysis"],
                "risk_flags": suitability["all_risk_flags"],
                "stock_risk_flags": suitability["stock_risk_flags"],
                "cashflow_risk_flags": suitability["cashflow_risk_flags"],
                "actionable_steps": suitability["actionable_steps"],
                "stock_news": resolved_news,
                "ai_memo": ai_memo,
                "official_filings": fund_data["official_filings"],
                "pipeline_meta": {
                    "recompute_live": payload.recompute_live,
                    "cashflow_source": cashflow_source,
                    "news_source": news_source,
                    "news_save_scheduled": news_save_scheduled,
                    "memo_cached": memo_cached,
                    "memo_error": memo_error,
                    "steps_executed": steps_executed,
                    "timings_ms": timings_ms,
                },
            }
            if payload.include_chart_series:
                final_payload["chart_series"] = quant_data["chart_series"]
            yield _sse_event("done", final_payload)
        finally:
            await _cancel_task_if_pending(news_task)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

"""Quantitative analysis and personal cashflow suitability for gold."""

from collections import OrderedDict
from decimal import Decimal, DecimalException
import hashlib
from io import StringIO
import json
import time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.Database import FirebaseError, UserAccount
from backend.gold.market import PRODUCTS, get_gold_history
from backend.gold.prices import GoldPriceFeed
from backend.gold.quant import analyze_gold_quant_json
from backend.gold.suitability import evaluate_gold_suitability

from .database_router import _firebase_http_exception
from .schemas import PersonalCashflowSchema

gold_router = APIRouter(prefix="/api/gold", tags=["Gold"])
FeedLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]

_optional_bearer = HTTPBearer(auto_error=False)
_QUANT_CACHE_TTL_S = 1800.0
_QUANT_CACHE_MAX_SIZE = 48
_QUANT_CACHE: "OrderedDict[str, tuple[float, dict[str, Any]]]" = OrderedDict()


def clear_gold_quant_cache() -> None:
    _QUANT_CACHE.clear()


def _get_cached_quant(key: str) -> dict[str, Any] | None:
    entry = _QUANT_CACHE.get(key)
    if entry is None:
        return None
    expires_at, value = entry
    if time.monotonic() >= expires_at:
        _QUANT_CACHE.pop(key, None)
        return None
    _QUANT_CACHE.move_to_end(key)
    return value


def _set_cached_quant(key: str, value: dict[str, Any]) -> None:
    _QUANT_CACHE[key] = (time.monotonic() + _QUANT_CACHE_TTL_S, value)
    _QUANT_CACHE.move_to_end(key)
    while len(_QUANT_CACHE) > _QUANT_CACHE_MAX_SIZE:
        _QUANT_CACHE.popitem(last=False)


def _get_optional_bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
) -> str | None:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        return None
    return credentials.credentials.strip()


def _get_optional_user_account() -> UserAccount | None:
    try:
        return UserAccount()
    except ValueError:
        return None


@gold_router.get("/history")
async def gold_history(product: Literal["sjc", "pnj-ring"] = "sjc", days: int = 30) -> dict:
    if days not in (30, 90, 180, 365):
        raise HTTPException(status_code=422, detail="Chọn 1 tháng, 3 tháng, 6 tháng hoặc 1 năm.")
    try:
        return await get_gold_history(product, days)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class GoldFeedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gold_type: FeedLabel
    market: FeedLabel
    source: FeedLabel
    currency: FeedLabel
    weight_unit: FeedLabel


class GoldQuantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    feed: GoldFeedRequest
    quotes_csv: str = Field(min_length=1, max_length=500_000)
    horizon: int = Field(default=21, strict=True, ge=1, le=63)
    simulations: int = Field(default=5_000, strict=True, ge=100, le=20_000)
    confidence_level: float = Field(default=0.95, strict=True, ge=0.5, le=0.995)
    seed: int = Field(default=2026, strict=True, ge=0, le=2**32 - 1)
    investment_amount: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=4)
    include_returns: bool = Field(default=False, strict=True)


class GoldAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source_mode: Literal["pnj", "csv"] = "pnj"
    product: Literal["sjc", "pnj-ring"] = "sjc"
    lookback_days: int = Field(default=180, ge=30, le=365)
    feed: GoldFeedRequest | None = None
    quotes_csv: str | None = Field(default=None, max_length=500_000)
    horizon: int = Field(default=21, ge=1, le=63)
    simulations: int = Field(default=5_000, ge=100, le=20_000)
    confidence_level: float = Field(default=0.95, ge=0.5, le=0.995)
    seed: int = Field(default=2026, ge=0, le=2**32 - 1)
    intended_investment_vnd: float | None = Field(default=None, ge=0)
    personal_cashflow: PersonalCashflowSchema | None = None
    use_saved_cashflow: bool = True
    income_drop_pct: float = Field(default=30.0, ge=0, le=100)
    expense_increase_pct: float = Field(default=10.0, ge=0, le=200)
    minimum_reserve_months: int = Field(default=6, ge=0, le=36)


@gold_router.post("/quant", response_class=Response, responses={200: {"content": {"application/json": {}}}})
def analyze_gold(payload: GoldQuantRequest) -> Response:
    try:
        output = analyze_gold_quant_json(
            StringIO(payload.quotes_csv),
            GoldPriceFeed(**payload.feed.model_dump()),
            horizon=payload.horizon,
            simulations=payload.simulations,
            confidence_level=payload.confidence_level,
            seed=payload.seed,
            investment_amount=payload.investment_amount,
            include_returns=payload.include_returns,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DecimalException as exc:
        raise HTTPException(status_code=422, detail="Quote values exceed supported numeric precision") from exc
    return Response(content=output, media_type="application/json")


def _points_to_csv(points: list[dict[str, Any]]) -> str:
    lines = ["date,buy_price,sell_price"]
    for pt in points:
        lines.append(f"{pt['date']},{pt['buy']},{pt['sell']}")
    return "\n".join(lines)


async def _resolve_cashflow(
    *,
    payload_cashflow: PersonalCashflowSchema | None,
    use_saved_cashflow: bool,
    bearer_token: str | None,
    accounts: UserAccount | None,
) -> tuple[dict[str, Any] | None, str]:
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


@gold_router.post("/analyze")
async def analyze_gold_full(
    payload: GoldAnalyzeRequest,
    bearer_token: str | None = Depends(_get_optional_bearer_token),
    accounts: UserAccount | None = Depends(_get_optional_user_account),
) -> dict[str, Any]:
    """Chạy Gold Quant (từ lịch sử PNJ tự cập nhật hoặc CSV) + đánh giá Personal Cashflow (< 2ms khi cache hit)."""
    latest_quoted_at: str | None = None
    history_meta: dict[str, Any]

    if payload.source_mode == "pnj":
        try:
            history = await get_gold_history(payload.product, payload.lookback_days)
        except ValueError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None

        points = history["points"]
        latest = points[-1]
        latest_quoted_at = latest.get("quoted_at")
        product_name = history.get("name") or PRODUCTS[payload.product][0]
        feed = GoldPriceFeed(
            gold_type=product_name,
            market="VN",
            source=history.get("source", "PNJ"),
            currency=history.get("currency", "VND"),
            weight_unit=history.get("weight_unit", "lượng"),
        )
        cache_key = (
            f"pnj:{payload.product}:{payload.lookback_days}:{payload.horizon}:{payload.simulations}:"
            f"{payload.confidence_level}:{payload.seed}:{latest['date']}:{len(points)}:"
            f"{latest['buy']}:{latest['sell']}"
        )
        base_quant = _get_cached_quant(cache_key)
        cache_hit = base_quant is not None
        if base_quant is None:
            try:
                raw_json = analyze_gold_quant_json(
                    StringIO(_points_to_csv(points)),
                    feed,
                    horizon=payload.horizon,
                    simulations=payload.simulations,
                    confidence_level=payload.confidence_level,
                    seed=payload.seed,
                    investment_amount=None,
                    include_returns=False,
                )
                base_quant = json.loads(raw_json)
            except (ValueError, DecimalException) as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            _set_cached_quant(cache_key, base_quant)

        history_meta = {
            "source": history.get("source", "PNJ"),
            "source_url": history.get("source_url"),
            "observation_count": len(points),
            "missing_days": history.get("missing_days", 0),
            "failed_days": history.get("failed_days", 0),
            "lookback_days": payload.lookback_days,
            "quant_cache_hit": cache_hit,
        }
    else:
        if not payload.quotes_csv or not payload.quotes_csv.strip():
            raise HTTPException(status_code=422, detail="Vui lòng cung cấp nội dung CSV giá vàng.")
        feed_req = payload.feed or GoldFeedRequest(
            gold_type="Vàng tùy chỉnh",
            market="VN",
            source="CSV người dùng",
            currency="VND",
            weight_unit="lượng",
        )
        product_name = feed_req.gold_type
        csv_hash = hashlib.sha256(
            f"{feed_req.model_dump_json()}|{payload.quotes_csv}".encode("utf-8")
        ).hexdigest()[:24]
        cache_key = (
            f"csv:{csv_hash}:{payload.horizon}:{payload.simulations}:"
            f"{payload.confidence_level}:{payload.seed}"
        )
        base_quant = _get_cached_quant(cache_key)
        cache_hit = base_quant is not None
        if base_quant is None:
            try:
                raw_json = analyze_gold_quant_json(
                    StringIO(payload.quotes_csv),
                    GoldPriceFeed(**feed_req.model_dump()),
                    horizon=payload.horizon,
                    simulations=payload.simulations,
                    confidence_level=payload.confidence_level,
                    seed=payload.seed,
                    investment_amount=None,
                    include_returns=False,
                )
                base_quant = json.loads(raw_json)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            except DecimalException as exc:
                raise HTTPException(status_code=422, detail="Giá trị trong CSV vượt quá giới hạn chính xác.") from exc
            _set_cached_quant(cache_key, base_quant)

        meta = base_quant.get("series_metadata") or {}
        history_meta = {
            "source": feed_req.source,
            "source_url": None,
            "observation_count": meta.get("observation_count", 0),
            "missing_days": 0,
            "failed_days": 0,
            "lookback_days": meta.get("observation_count", 0),
            "quant_cache_hit": cache_hit,
        }

    resolved_cf, cf_source = await _resolve_cashflow(
        payload_cashflow=payload.personal_cashflow,
        use_saved_cashflow=payload.use_saved_cashflow,
        bearer_token=bearer_token,
        accounts=accounts,
    )

    if payload.intended_investment_vnd is not None:
        intended_vnd = float(payload.intended_investment_vnd)
    elif resolved_cf is not None and float(resolved_cf.get("invest") or 0) > 0:
        intended_vnd = float(resolved_cf["invest"])
    else:
        intended_vnd = 0.0

    suitability = evaluate_gold_suitability(
        base_quant,
        product=payload.product if payload.source_mode == "pnj" else "custom",
        product_name=product_name,
        intended_investment_vnd=intended_vnd,
        personal_cashflow=resolved_cf,
        income_drop_pct=payload.income_drop_pct,
        expense_increase_pct=payload.expense_increase_pct,
        minimum_reserve_months=payload.minimum_reserve_months,
    )

    quant_with_stress = dict(base_quant)
    if suitability["cash_stress"] is not None:
        quant_with_stress["cash_stress"] = suitability["cash_stress"]

    summary = base_quant.get("summary") or {}
    return {
        "source_mode": payload.source_mode,
        "product": payload.product if payload.source_mode == "pnj" else "custom",
        "product_name": product_name,
        "as_of_date": summary.get("as_of_date"),
        "latest_quoted_at": latest_quoted_at,
        "cashflow_source": cf_source,
        "history_meta": history_meta,
        "quant": quant_with_stress,
        **suitability,
    }

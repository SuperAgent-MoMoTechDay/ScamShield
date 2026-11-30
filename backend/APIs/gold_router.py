"""Quantitative analysis for an uploaded gold quote series."""

from decimal import Decimal, DecimalException
from io import StringIO
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.gold.prices import GoldPriceFeed
from backend.gold.quant import analyze_gold_quant_json
from backend.gold.market import get_gold_history


gold_router = APIRouter(prefix="/api/gold", tags=["Gold"])
FeedLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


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

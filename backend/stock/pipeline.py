"""Pipeline tổng hợp Tư vấn Cổ phiếu VN50 (chạy tuần tự đủ 4 tính năng của `backend/stock`).

Luồng xử lý tuần tự cho 1 mã cổ phiếu + `PersonalCashflow`:
    1. Tính năng 1 (Quant Lite):          `get_symbol_quant` / `analyze_symbol_quant`
    2. Tính năng 2 (Fundamental Score):   `get_symbol_fundamentals` + `get_symbol_scorecard` / `score_symbol`
    3. Tính năng 3 (Suitability & Rules): `assess_stock_suitability_from_records` (Lô 100 cp, CF-01..06, STK-RF01..06)
    4. Tính năng 4 (AI Investment Memo):  `StockMemoGenerator.generate_memo_from_records` (OPENAI_API_KEY)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from backend.DataContract.data_contracts import PersonalCashflow
from backend.stock.fundamental_scorer import score_symbol
from backend.stock.loader import (
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_OHLCV_PATH,
    DEFAULT_QUANT_PATH,
    DEFAULT_SCORECARDS_PATH,
    get_symbol_fundamentals,
    get_symbol_quant,
    get_symbol_scorecard,
)
from backend.stock.memo import (
    DEFAULT_MEMO_REASONING_EFFORT,
    StockMemoGenerator,
    format_official_filings,
)
from backend.stock.quant.engine import analyze_symbol_quant
from backend.stock.suitability import (
    DEFAULT_EXPENSE_INCREASE_PCT,
    DEFAULT_INCOME_DROP_PCT,
    DEFAULT_MINIMUM_RESERVE_MONTHS,
    assess_stock_suitability_from_records,
)
from backend.stock.universe import VN50_BY_SYMBOL


def _resolve_intended_investment(
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]],
    intended_investment_vnd: Optional[float],
) -> float:
    if intended_investment_vnd is not None:
        return float(intended_investment_vnd)
    if isinstance(personal_cashflow, PersonalCashflow):
        return float(personal_cashflow.invest)
    if isinstance(personal_cashflow, dict) and personal_cashflow.get("invest") is not None:
        return float(personal_cashflow["invest"])
    return 0.0


def _step1_quant(
    symbol: str,
    *,
    recompute_live: bool,
    quant_path: Path,
    ohlcv_path: Path,
) -> Dict[str, Any]:
    """Bước 1: Quant Lite — Xu hướng, Rủi ro, Spread Z-Score, GARCH(1,1) & Monte Carlo."""
    if recompute_live:
        return analyze_symbol_quant(symbol, ohlcv_path=ohlcv_path)
    return get_symbol_quant(symbol, path=quant_path)


def _step2_fundamental_scorecard(
    symbol: str,
    *,
    recompute_live: bool,
    fundamentals_path: Path,
    scorecards_path: Path,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Bước 2: Fundamental Health Scorecard — Dữ liệu BCTC chuẩn hóa & Chấm điểm 4 trụ cột."""
    fundamentals = get_symbol_fundamentals(symbol, path=fundamentals_path)
    scorecard = (
        score_symbol(symbol, fundamentals_path=fundamentals_path)
        if recompute_live
        else get_symbol_scorecard(symbol, path=scorecards_path)
    )
    return fundamentals, scorecard


def _step3_suitability_and_rules(
    *,
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    intended_investment_vnd: float,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]],
    income_drop_pct: float,
    expense_increase_pct: float,
    minimum_reserve_months: int,
) -> Dict[str, Any]:
    """Bước 3: Tương thích Dòng tiền Cá nhân (CF-01..06), Lô 100 cp & Bộ lọc Cổ phiếu (STK-RF01..06)."""
    return assess_stock_suitability_from_records(
        fundamentals=fundamentals,
        scorecard=scorecard,
        quant=quant,
        intended_investment_vnd=intended_investment_vnd,
        personal_cashflow=personal_cashflow,
        income_drop_pct=income_drop_pct,
        expense_increase_pct=expense_increase_pct,
        minimum_reserve_months=minimum_reserve_months,
    )


async def _step4_ai_memo(
    *,
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    suitability: Dict[str, Any],
    news_context: Optional[str],
    memo_generator: Optional[StockMemoGenerator],
    reasoning_effort: Optional[str] = DEFAULT_MEMO_REASONING_EFFORT,
) -> Dict[str, Any]:
    """Bước 4: AI Investment Memo đối xứng (Bull vs. Bear) sử dụng `OPENAI_API_KEY`."""
    generator = memo_generator or StockMemoGenerator(reasoning_effort=reasoning_effort)
    return await generator.generate_memo_from_records(
        fundamentals=fundamentals,
        scorecard=scorecard,
        quant=quant,
        suitability=suitability,
        news_context=news_context,
    )


async def run_stock_pipeline(
    symbol: str,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    *,
    intended_investment_vnd: Optional[float] = None,
    news_context: Optional[str] = None,
    include_ai_memo: bool = True,
    recompute_live: bool = False,
    reasoning_effort: Optional[str] = DEFAULT_MEMO_REASONING_EFFORT,
    memo_generator: Optional[StockMemoGenerator] = None,
    income_drop_pct: float = DEFAULT_INCOME_DROP_PCT,
    expense_increase_pct: float = DEFAULT_EXPENSE_INCREASE_PCT,
    minimum_reserve_months: int = DEFAULT_MINIMUM_RESERVE_MONTHS,
    fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH,
    scorecards_path: Path = DEFAULT_SCORECARDS_PATH,
    quant_path: Path = DEFAULT_QUANT_PATH,
    ohlcv_path: Path = DEFAULT_OHLCV_PATH,
) -> Dict[str, Any]:
    """Chạy tuần tự 4 tính năng của module cổ phiếu cho `(symbol, personal_cashflow)`.

    Args:
        symbol: Mã cổ phiếu thuộc rổ VN50 (VD: `"FPT"`, `"VCB"`, `"NVL"`).
        personal_cashflow: Hồ sơ `PersonalCashflow` (hoặc dict tương ứng) của người dùng.
            Nếu không truyền `intended_investment_vnd`, pipeline tự lấy `personal_cashflow.invest`.
        intended_investment_vnd: Tùy chọn ghi đè số tiền dự định đầu tư (hữu ích khi kéo thanh trượt UI).
        news_context: Tùy chọn văn bản tin tức 14 ngày gần nhất để đưa vào Bước 4.
        include_ai_memo: `True` để chạy Bước 4 sinh AI Memo bằng LLM; `False` để chạy nhanh offline 3 bước đầu.
        recompute_live: `False` (mặc định) đọc snapshot đã tính sẵn (<2ms); `True` tính lại trực tiếp từ OHLCV/BCTC.

    Returns:
        Dict JSON chuẩn hóa đầy đủ cho Frontend (Quant + Scorecard + Suitability/Rules + AI Memo + Filings).
    """
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a non-empty string")
    sym = symbol.strip().upper()
    if sym not in VN50_BY_SYMBOL:
        raise KeyError(f"Symbol '{sym}' is not in VN50 universe.")

    amount = _resolve_intended_investment(personal_cashflow, intended_investment_vnd)

    timings_ms: Dict[str, float] = {}
    steps_executed: List[str] = []
    t_total = time.perf_counter()

    # Bước 1: Quant Lite
    t0 = time.perf_counter()
    quant = _step1_quant(
        sym,
        recompute_live=recompute_live,
        quant_path=quant_path,
        ohlcv_path=ohlcv_path,
    )
    timings_ms["step1_quant_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    steps_executed.append("quant")

    # Bước 2: Fundamental Health Scorecard
    t0 = time.perf_counter()
    fundamentals, scorecard = _step2_fundamental_scorecard(
        sym,
        recompute_live=recompute_live,
        fundamentals_path=fundamentals_path,
        scorecards_path=scorecards_path,
    )
    timings_ms["step2_fundamental_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    steps_executed.append("fundamental_scorecard")

    # Bước 3: Cashflow Suitability & Stock Red-Flag Rules
    t0 = time.perf_counter()
    suitability = _step3_suitability_and_rules(
        fundamentals=fundamentals,
        scorecard=scorecard,
        quant=quant,
        intended_investment_vnd=amount,
        personal_cashflow=personal_cashflow,
        income_drop_pct=income_drop_pct,
        expense_increase_pct=expense_increase_pct,
        minimum_reserve_months=minimum_reserve_months,
    )
    timings_ms["step3_suitability_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
    steps_executed.append("suitability_and_rules")

    # Bước 4: AI Investment Memo
    ai_memo: Optional[Dict[str, Any]] = None
    if include_ai_memo:
        t0 = time.perf_counter()
        ai_memo = await _step4_ai_memo(
            fundamentals=fundamentals,
            scorecard=scorecard,
            quant=quant,
            suitability=suitability,
            news_context=news_context,
            memo_generator=memo_generator,
            reasoning_effort=reasoning_effort,
        )
        timings_ms["step4_ai_memo_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        steps_executed.append("ai_memo")

    timings_ms["total_ms"] = round((time.perf_counter() - t_total) * 1000.0, 2)

    return {
        "symbol": sym,
        "company_name": fundamentals.get("company_name_vi"),
        "exchange": fundamentals.get("exchange"),
        "sector": fundamentals.get("sector_vi"),
        "accounting_regime": fundamentals.get("accounting_regime"),
        "as_of_date": quant.get("as_of_date"),
        "latest_period": fundamentals.get("latest_period"),
        "quant_metrics": quant.get("summary"),
        "quant_details": {
            "trend": quant.get("trend"),
            "risk": quant.get("risk"),
            "spread_zscore": quant.get("spread_zscore"),
            "garch": quant.get("garch"),
            "monte_carlo_1m": quant.get("monte_carlo_1m"),
        },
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
        "order_reality": suitability["order_reality"],
        "stress_test_vnd": suitability["stress_test_vnd"],
        "sizing_recommendation": suitability["sizing_recommendation"],
        "cashflow_fit": suitability["cashflow_fit"],
        "risk_flags": suitability["all_risk_flags"],
        "stock_risk_flags": suitability["stock_risk_flags"],
        "cashflow_risk_flags": suitability["cashflow_risk_flags"],
        "actionable_steps": suitability["actionable_steps"],
        "ai_memo": ai_memo,
        "official_filings": format_official_filings(fundamentals),
        "pipeline_meta": {
            "recompute_live": recompute_live,
            "steps_executed": steps_executed,
            "timings_ms": timings_ms,
        },
    }

"""Fundamental Health Scorecard Engine (4 Pillars x 25 = 100 pts, Sector-Aware).

Implements the calibrated scoring methodology for VN50 across 3 accounting regimes:
- CORPORATE (Thông tư 200)
- BANK (Tổ chức tín dụng)
- SECURITIES (Công ty chứng khoán)

Usage:
    python3 -m backend.stock.fundamental_scorer
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.stock.loader import DEFAULT_DATA_DIR, DEFAULT_FUNDAMENTALS_PATH, load_fundamentals

ICT_TZ = timezone(timedelta(hours=7))
DEFAULT_SCORECARDS_PATH = DEFAULT_DATA_DIR / "vn50_scorecards.json"


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _piecewise_linear(value: Optional[float], knots: Sequence[Tuple[float, float]], default: float = 0.0) -> float:
    """Evaluate a piecewise linear curve defined by ascending-x (x, y) knots."""
    if value is None:
        return default
    if value <= knots[0][0]:
        return knots[0][1]
    if value >= knots[-1][0]:
        return knots[-1][1]
    for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
        if x0 <= value <= x1:
            if x1 == x0:
                return y1
            t = (value - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    return knots[-1][1]


def _compute_regime_fallback_medians(stocks: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Optional[float]]]:
    """Compute fallback P/E and P/B medians per accounting regime (used when sector count < 2)."""
    by_regime: Dict[str, List[Dict[str, Any]]] = {}
    for s in stocks.values():
        by_regime.setdefault(s["accounting_regime"], []).append(s)

    out: Dict[str, Dict[str, Optional[float]]] = {}
    for regime, members in by_regime.items():
        pes = [
            m["latest"]["pe"]
            for m in members
            if m.get("latest") and m["latest"].get("pe") is not None and 0 < m["latest"]["pe"] < 150
        ]
        pbs = [
            m["latest"]["pb"]
            for m in members
            if m.get("latest") and m["latest"].get("pb") is not None and 0 < m["latest"]["pb"] < 50
        ]
        out[regime] = {
            "median_pe": round(statistics.median(pes), 2) if pes else None,
            "median_pb": round(statistics.median(pbs), 2) if pbs else None,
        }
    return out


def _compute_ttm_growth(quarters: List[Dict[str, Any]], field: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Compute (ttm_current, ttm_previous, ttm_yoy_pct) from the last 8 quarterly records."""
    if len(quarters) < 8:
        return None, None, None
    curr_vals = [q.get(field) for q in quarters[-4:]]
    prev_vals = [q.get(field) for q in quarters[-8:-4]]
    if any(v is None for v in curr_vals) or any(v is None for v in prev_vals):
        return None, None, None
    curr_sum = float(sum(curr_vals))
    prev_sum = float(sum(prev_vals))
    if prev_sum <= 0:
        return curr_sum, prev_sum, None
    yoy = round(((curr_sum - prev_sum) / prev_sum) * 100.0, 2)
    return curr_sum, prev_sum, yoy


def _score_valuation(
    stock: Dict[str, Any],
    sector_median: Dict[str, Any],
    regime_fallback: Dict[str, Optional[float]],
) -> Tuple[float, Dict[str, Any], List[str]]:
    """Pillar 1: Valuation (0-25 pts) using 50% sector median + 50% 3Y own median + Value Trap Cap."""
    latest = stock.get("latest") or {}
    hist3 = stock.get("historical_valuation_3y") or {}
    pe = latest.get("pe")
    pb = latest.get("pb")
    roe = latest.get("roe_pct")
    d_e = latest.get("debt_to_equity")
    cfo_ttm = latest.get("cfo_ttm_vnd")
    regime = stock["accounting_regime"]

    use_regime_fallback = (sector_median.get("count") or 0) < 2
    sec_pe = regime_fallback.get("median_pe") if use_regime_fallback else sector_median.get("median_pe")
    sec_pb = regime_fallback.get("median_pb") if use_regime_fallback else sector_median.get("median_pb")
    hist_pe = hist3.get("pe_3y_median")
    hist_pb = hist3.get("pb_3y_median")

    def _blended_benchmark(sec_val: Optional[float], hist_val: Optional[float]) -> Optional[float]:
        vals = [v for v in (sec_val, hist_val) if v is not None and v > 0]
        if not vals:
            return None
        return round(sum(vals) / len(vals), 2)

    bench_pe = _blended_benchmark(sec_pe, hist_pe)
    bench_pb = _blended_benchmark(sec_pb, hist_pb)

    ratio_knots = ((0.70, 1.0), (1.00, 0.65), (1.35, 0.25), (1.75, 0.0))

    # P/E component (max 14 pts)
    if pe is None or pe <= 0 or pe > 50 or bench_pe is None:
        pe_ratio = None if (pe is None or bench_pe is None) else round(pe / bench_pe, 3)
        pe_pts = 0.0
    else:
        pe_ratio = round(pe / bench_pe, 3)
        pe_pts = 14.0 * _piecewise_linear(pe_ratio, ratio_knots)

    # P/B component (max 11 pts)
    if pb is None or pb <= 0 or bench_pb is None:
        pb_ratio = None
        pb_pts = 0.0
    else:
        pb_ratio = round(pb / bench_pb, 3)
        pb_pts = 11.0 * _piecewise_linear(pb_ratio, ratio_knots)

    raw_score = pe_pts + pb_pts
    guards: List[str] = []

    # Value Trap Cap: cap Valuation at 14/25 if severely distressed earnings or negative CFO + elevated debt
    is_cashflow_debt_trap = (
        regime != "BANK"
        and cfo_ttm is not None
        and cfo_ttm < 0
        and d_e is not None
        and d_e > 1.0
    )
    is_low_roe_trap = roe is not None and roe < 5.0
    final_score = raw_score
    if (is_cashflow_debt_trap or is_low_roe_trap) and raw_score > 14.0:
        final_score = 14.0
        reason = "CFO_TTM âm kèm Nợ vay/VCSH > 1.0" if is_cashflow_debt_trap else "ROE < 5%"
        guards.append(f"VALUE_TRAP_CAP: Khóa trần điểm Định giá ở 14/25 ({reason}).")

    if use_regime_fallback:
        guards.append(
            f"SECTOR_FALLBACK: Ngành '{stock['sector_vi']}' chỉ có 1 mã trong VN50, dùng trung vị nhóm {regime}."
        )

    # Classification label
    if pe is not None and (pe <= 0 or pe > 40):
        val_label = "EXPENSIVE"
    elif final_score >= 17.5:
        val_label = "ATTRACTIVE"
    elif final_score >= 11.0:
        val_label = "FAIR"
    else:
        val_label = "EXPENSIVE"

    details = {
        "pe": pe,
        "pb": pb,
        "sector_median_pe": sec_pe,
        "sector_median_pb": sec_pb,
        "hist_3y_median_pe": hist_pe,
        "hist_3y_median_pb": hist_pb,
        "blended_benchmark_pe": bench_pe,
        "blended_benchmark_pb": bench_pb,
        "pe_to_benchmark": pe_ratio,
        "pb_to_benchmark": pb_ratio,
        "pe_points": round(pe_pts, 2),
        "pb_points": round(pb_pts, 2),
        "raw_score": round(raw_score, 2),
        "valuation_label": val_label,
    }
    return round(_clamp(final_score, 0.0, 25.0), 2), details, guards


def _score_profitability(stock: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    """Pillar 2: Profitability (0-25 pts), branched by accounting regime."""
    latest = stock.get("latest") or {}
    regime = stock["accounting_regime"]
    roe = latest.get("roe_pct")
    roa = latest.get("roa_pct")
    npm = latest.get("net_profit_margin_pct")

    if regime == "BANK":
        nim = latest.get("nim_pct")
        cir = latest.get("cir_pct")
        casa = latest.get("casa_pct")

        roe_pts = _piecewise_linear(roe, ((6.0, 0.0), (16.0, 6.5), (21.0, 9.0)))
        roa_pts = _piecewise_linear(roa, ((0.5, 0.0), (1.5, 3.5), (2.2, 5.0)))
        nim_pts = _piecewise_linear(nim, ((1.8, 0.0), (3.0, 4.5), (4.5, 7.0)))
        # Lower CIR is better
        cir_pts = _piecewise_linear(cir, ((25.0, 2.0), (33.0, 1.0), (42.0, 0.0)), default=1.0)
        casa_pts = _piecewise_linear(casa, ((12.0, 0.0), (22.0, 1.0), (32.0, 2.0)), default=1.0)
        total = roe_pts + roa_pts + nim_pts + cir_pts + casa_pts
        details = {
            "regime": regime,
            "roe_pct": roe,
            "roa_pct": roa,
            "nim_pct": nim,
            "cir_pct": cir,
            "casa_pct": casa,
            "components": {
                "roe_points": round(roe_pts, 2),
                "roa_points": round(roa_pts, 2),
                "nim_points": round(nim_pts, 2),
                "cir_points": round(cir_pts, 2),
                "casa_points": round(casa_pts, 2),
            },
        }
    elif regime == "SECURITIES":
        roe_pts = _piecewise_linear(roe, ((4.0, 0.0), (10.0, 7.0), (18.0, 11.0)))
        roa_pts = _piecewise_linear(roa, ((1.0, 0.0), (4.0, 4.0), (7.0, 6.0)))
        npm_pts = _piecewise_linear(npm, ((10.0, 0.0), (28.0, 5.5), (40.0, 8.0)))
        total = roe_pts + roa_pts + npm_pts
        details = {
            "regime": regime,
            "roe_pct": roe,
            "roa_pct": roa,
            "net_profit_margin_pct": npm,
            "components": {
                "roe_points": round(roe_pts, 2),
                "roa_points": round(roa_pts, 2),
                "net_margin_points": round(npm_pts, 2),
            },
        }
    else:  # CORPORATE
        roe_pts = _piecewise_linear(roe, ((3.0, 0.0), (15.0, 8.0), (25.0, 12.0)))
        roa_pts = _piecewise_linear(roa, ((1.0, 0.0), (7.0, 4.5), (14.0, 7.0)))
        npm_pts = _piecewise_linear(npm, ((2.0, 0.0), (12.0, 4.0), (22.0, 6.0)))
        total = roe_pts + roa_pts + npm_pts
        details = {
            "regime": regime,
            "roe_pct": roe,
            "roa_pct": roa,
            "net_profit_margin_pct": npm,
            "components": {
                "roe_points": round(roe_pts, 2),
                "roa_points": round(roa_pts, 2),
                "net_margin_points": round(npm_pts, 2),
            },
        }

    return round(_clamp(total, 0.0, 25.0), 2), details


def _score_growth(stock: Dict[str, Any]) -> Tuple[float, Dict[str, Any], List[str]]:
    """Pillar 3: Growth (0-25 pts) blending Latest Quarter YoY (40%) + TTM YoY (60%) + Consistency."""
    quarters = stock.get("quarters") or []
    latest = stock.get("latest") or {}
    guards: List[str] = []

    rev_q_yoy = latest.get("revenue_yoy_pct")
    np_q_yoy = latest.get("net_profit_yoy_pct")
    rev_ttm_curr, rev_ttm_prev, rev_ttm_yoy = _compute_ttm_growth(quarters, "revenue_vnd")
    np_ttm_curr, np_ttm_prev, np_ttm_yoy = _compute_ttm_growth(quarters, "net_profit_parent_vnd")
    roe = latest.get("roe_pct")

    np_knots = ((-25.0, 0.0), (0.0, 0.40), (15.0, 0.75), (35.0, 1.00))
    rev_knots = ((-20.0, 0.0), (0.0, 0.40), (12.0, 0.75), (25.0, 1.00))

    # 1. Net Profit Growth (15 pts = 6 Q3 YoY + 9 TTM YoY), with turnaround handling
    np_q_curr = latest.get("net_profit_parent_vnd")
    np_q_prev = quarters[-5].get("net_profit_parent_vnd") if len(quarters) >= 5 else None

    if np_q_yoy is not None:
        np_q_pts = 6.0 * _piecewise_linear(np_q_yoy, np_knots)
    elif np_q_curr is not None and np_q_curr > 0 and (np_q_prev is not None and np_q_prev <= 0):
        # Turnaround from quarterly loss to profit
        np_q_pts = 3.6 if (roe is not None and roe >= 8.0) else 2.4
        guards.append("TURNAROUND_Q: Đảo chiều từ lỗ sang lãi theo quý (chấm trung tính-khá, tránh ảo giác nền âm).")
    else:
        np_q_pts = 0.0

    if np_ttm_yoy is not None:
        np_ttm_pts = 9.0 * _piecewise_linear(np_ttm_yoy, np_knots)
    elif np_ttm_curr is not None and np_ttm_curr > 0 and (np_ttm_prev is not None and np_ttm_prev <= 0):
        np_ttm_pts = 5.4 if (roe is not None and roe >= 8.0) else 3.6
        guards.append("TURNAROUND_TTM: Đảo chiều từ lỗ sang lãi 4 quý trượt (TTM).")
    else:
        np_ttm_pts = 0.0

    # 2. Revenue / TOI Growth (7 pts = 3 Q3 YoY + 4 TTM YoY)
    rev_q_pts = 3.0 * _piecewise_linear(rev_q_yoy, rev_knots, default=0.40)
    rev_ttm_pts = 4.0 * _piecewise_linear(rev_ttm_yoy, rev_knots, default=0.40)
    rev_total_pts = rev_q_pts + rev_ttm_pts

    # Deconsolidation Guard (e.g., FPT post-FOX deconsolidation):
    # If revenue declined YoY, yet both Q & TTM parent net profit grew > 10% AND net margin expanded YoY,
    # floor revenue points at neutral 3.5/7.0 so core profit compounders are not distorted by structural carve-outs.
    npm_curr = latest.get("net_profit_margin_pct")
    npm_prev = quarters[-5].get("net_profit_margin_pct") if len(quarters) >= 5 else None
    margin_expanded = npm_curr is not None and npm_prev is not None and npm_curr > npm_prev
    if (
        (rev_q_yoy is not None and rev_q_yoy < 0)
        and (np_q_yoy is not None and np_q_yoy >= 10.0)
        and (np_ttm_yoy is not None and np_ttm_yoy >= 10.0)
        and margin_expanded
        and rev_total_pts < 3.5
    ):
        rev_total_pts = 3.5
        guards.append(
            "DECONSOLIDATION_GUARD: Doanh thu giảm nhưng LNST mẹ tăng >10% cả Quý & TTM kèm mở rộng biên LN -> giữ sàn điểm Doanh thu 3.5/7."
        )

    # 3. Consistency Bonus (3 pts = 0.75 per positive-growth & profitable quarter in last 4 quarters)
    consistent_quarters = 0
    for q in quarters[-4:]:
        q_np = q.get("net_profit_parent_vnd")
        q_yoy = q.get("net_profit_yoy_pct")
        if q_np is not None and q_np > 0 and (q_yoy is not None and q_yoy > 0):
            consistent_quarters += 1
    consistency_pts = consistent_quarters * 0.75

    total = np_q_pts + np_ttm_pts + rev_total_pts + consistency_pts
    details = {
        "revenue_q_yoy_pct": rev_q_yoy,
        "revenue_ttm_yoy_pct": rev_ttm_yoy,
        "net_profit_q_yoy_pct": np_q_yoy,
        "net_profit_ttm_yoy_pct": np_ttm_yoy,
        "consistent_positive_quarters_last_4": consistent_quarters,
        "components": {
            "net_profit_q_points": round(np_q_pts, 2),
            "net_profit_ttm_points": round(np_ttm_pts, 2),
            "revenue_points": round(rev_total_pts, 2),
            "consistency_points": round(consistency_pts, 2),
        },
    }
    return round(_clamp(total, 0.0, 25.0), 2), details, guards


def _score_safety(stock: Dict[str, Any]) -> Tuple[float, Dict[str, Any], List[str]]:
    """Pillar 4: Financial Safety (0-25 pts), branched by accounting regime + BCTC filing penalty."""
    latest = stock.get("latest") or {}
    quarters = stock.get("quarters") or []
    regime = stock["accounting_regime"]
    filings = stock.get("official_filings") or []
    guards: List[str] = []

    if regime == "BANK":
        npl = latest.get("npl_pct")
        llr = latest.get("llr_pct")
        liab_eq = latest.get("liabilities_to_equity")

        # Lower NPL is better (max 13 pts)
        npl_pts = _piecewise_linear(npl, ((0.90, 13.0), (1.50, 9.5), (2.20, 5.0), (3.00, 2.0), (4.50, 0.0)))
        # Higher LLR buffer is better (max 9 pts)
        llr_pts = _piecewise_linear(llr, ((40.0, 0.0), (85.0, 5.0), (130.0, 7.5), (180.0, 9.0)))
        # Lower Liabilities / Equity is slightly safer (max 3 pts)
        lev_pts = _piecewise_linear(liab_eq, ((9.5, 3.0), (12.5, 1.5), (16.0, 0.0)), default=1.5)
        raw_score = npl_pts + llr_pts + lev_pts
        details: Dict[str, Any] = {
            "regime": regime,
            "npl_pct": npl,
            "llr_pct": llr,
            "liabilities_to_equity": liab_eq,
            "components": {
                "npl_points": round(npl_pts, 2),
                "llr_points": round(llr_pts, 2),
                "leverage_points": round(lev_pts, 2),
            },
        }
    else:
        d_e = latest.get("debt_to_equity")
        cr = latest.get("current_ratio")
        cfo_ttm = latest.get("cfo_ttm_vnd")
        neg_cfo_q = int(stock.get("consecutive_negative_cfo_quarters") or 0)
        np_ttm_vals = [q.get("net_profit_parent_vnd") for q in quarters[-4:]]
        np_ttm = sum(np_ttm_vals) if (len(np_ttm_vals) == 4 and all(v is not None for v in np_ttm_vals)) else None

        # 1. Interest-bearing Debt / Equity (max 10 pts)
        if regime == "SECURITIES":
            de_pts = _piecewise_linear(d_e, ((0.80, 10.0), (1.35, 7.0), (2.00, 3.0), (2.80, 0.0)))
        else:
            de_pts = _piecewise_linear(d_e, ((0.30, 10.0), (0.60, 7.5), (1.00, 4.5), (1.50, 1.5), (2.00, 0.0)))

        # 2. CFO Quality (max 10 pts)
        cfo_to_np = None
        if cfo_ttm is None:
            cfo_pts = 5.0
        elif cfo_ttm <= 0:
            cfo_pts = max(0.0, 2.0 - 1.5 * max(0, neg_cfo_q - 1))
            if neg_cfo_q >= 2:
                cfo_pts = 0.0
        else:
            if np_ttm is not None and np_ttm > 0:
                cfo_to_np = round(cfo_ttm / np_ttm, 2)
                cfo_pts = _piecewise_linear(cfo_to_np, ((0.0, 4.5), (0.5, 6.5), (0.8, 8.5), (1.1, 10.0)))
            else:
                cfo_pts = 7.0
            if neg_cfo_q >= 2:
                cfo_pts = max(0.0, cfo_pts - 2.0)

        # 3. Current Ratio (max 5 pts)
        cr_pts = _piecewise_linear(cr, ((0.90, 0.0), (1.20, 2.5), (1.80, 4.5), (2.20, 5.0)), default=2.5)
        raw_score = de_pts + cfo_pts + cr_pts
        details = {
            "regime": regime,
            "debt_to_equity": d_e,
            "current_ratio": cr,
            "cfo_ttm_vnd": cfo_ttm,
            "cfo_to_net_profit_ttm": cfo_to_np,
            "consecutive_negative_cfo_quarters": neg_cfo_q,
            "components": {
                "debt_to_equity_points": round(de_pts, 2),
                "cfo_quality_points": round(cfo_pts, 2),
                "current_ratio_points": round(cr_pts, 2),
            },
        }

    # Filing transparency penalty from BCTC/sources.csv
    has_restatement = any(bool(f.get("has_restatement_or_adjustment")) for f in filings)
    is_standalone_only = bool(filings) and all(bool(f.get("is_standalone_only")) for f in filings)
    filing_penalty = 0.0
    if has_restatement:
        filing_penalty = 2.0
        guards.append("FILING_RESTATEMENT_PENALTY: Trừ 2.0đ An toàn do BCTC kỳ gần nhất có bản điều chỉnh/đính chính.")

    final_score = _clamp(raw_score - filing_penalty, 0.0, 25.0)
    details["filing_penalty"] = filing_penalty
    details["has_restatement_or_adjustment"] = has_restatement
    details["is_standalone_only"] = is_standalone_only
    return round(final_score, 2), details, guards


def _grade_from_score(overall: float) -> Tuple[str, str]:
    if overall >= 80:
        return "A", "Rất mạnh"
    if overall >= 68:
        return "B+", "Tích cực"
    if overall >= 55:
        return "B", "Trung tính - Khá"
    if overall >= 40:
        return "C", "Thận trọng"
    return "D", "Rủi ro cao"


def score_stock_record(
    stock: Dict[str, Any],
    sector_medians: Dict[str, Dict[str, Any]],
    regime_fallbacks: Dict[str, Dict[str, Optional[float]]],
) -> Dict[str, Any]:
    """Compute the complete Fundamental Scorecard dict for a single normalized stock record."""
    sector_med = sector_medians.get(stock["sector_vi"], {})
    regime_fb = regime_fallbacks.get(stock["accounting_regime"], {})

    val_score, val_details, val_guards = _score_valuation(stock, sector_med, regime_fb)
    prof_score, prof_details = _score_profitability(stock)
    growth_score, growth_details, growth_guards = _score_growth(stock)
    safety_score, safety_details, safety_guards = _score_safety(stock)

    # Round pillar scores cleanly for Radar UI & exact sum consistency
    val_int = round(val_score, 1)
    prof_int = round(prof_score, 1)
    growth_int = round(growth_score, 1)
    safety_int = round(safety_score, 1)
    overall = round(val_int + prof_int + growth_int + safety_int, 1)
    grade, rating_vi = _grade_from_score(overall)

    latest = stock.get("latest") or {}
    key_ratios: Dict[str, Any] = {
        "pe": latest.get("pe"),
        "pb": latest.get("pb"),
        "eps_ttm_vnd": latest.get("eps_ttm_vnd"),
        "roe_pct": latest.get("roe_pct"),
        "roa_pct": latest.get("roa_pct"),
        "net_profit_margin_pct": latest.get("net_profit_margin_pct"),
        "debt_to_equity": latest.get("debt_to_equity"),
        "current_ratio": latest.get("current_ratio"),
        "revenue_yoy_pct": latest.get("revenue_yoy_pct"),
        "revenue_ttm_yoy_pct": growth_details["revenue_ttm_yoy_pct"],
        "net_profit_yoy_pct": latest.get("net_profit_yoy_pct"),
        "net_profit_ttm_yoy_pct": growth_details["net_profit_ttm_yoy_pct"],
        "cfo_ttm_vnd": latest.get("cfo_ttm_vnd"),
    }
    if stock["accounting_regime"] == "BANK":
        key_ratios["nim_pct"] = latest.get("nim_pct")
        key_ratios["npl_pct"] = latest.get("npl_pct")
        key_ratios["llr_pct"] = latest.get("llr_pct")
        key_ratios["cir_pct"] = latest.get("cir_pct")
        key_ratios["casa_pct"] = latest.get("casa_pct")

    return {
        "symbol": stock["symbol"],
        "company_name_vi": stock["company_name_vi"],
        "exchange": stock["exchange"],
        "sector_vi": stock["sector_vi"],
        "sector_en": stock["sector_en"],
        "accounting_regime": stock["accounting_regime"],
        "latest_period": stock.get("latest_period"),
        "current_price_vnd": stock.get("current_price_vnd"),
        "overall_score": overall,
        "grade": grade,
        "rating_vi": rating_vi,
        "valuation_score": val_int,
        "profitability_score": prof_int,
        "growth_score": growth_int,
        "safety_score": safety_int,
        "key_ratios": key_ratios,
        "pillar_details": {
            "valuation": val_details,
            "profitability": prof_details,
            "growth": growth_details,
            "safety": safety_details,
        },
        "guards_triggered": val_guards + growth_guards + safety_guards,
    }


def score_all_vn50(fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH) -> Dict[str, Any]:
    """Score all 50 VN50 stocks from the offline fundamentals snapshot."""
    doc = load_fundamentals(fundamentals_path)
    stocks = doc["stocks"]
    sector_medians = doc["sector_medians"]
    regime_fallbacks = _compute_regime_fallback_medians(stocks)

    scored: Dict[str, Dict[str, Any]] = {}
    for sym, record in stocks.items():
        scored[sym] = score_stock_record(record, sector_medians, regime_fallbacks)

    # Attach VN50 rank (1 = highest overall_score) and sector rank
    ordered = sorted(scored.values(), key=lambda x: (-x["overall_score"], -x["safety_score"], x["symbol"]))
    for idx, item in enumerate(ordered, start=1):
        item["rank_vn50"] = idx

    by_sector: Dict[str, List[Dict[str, Any]]] = {}
    for item in ordered:
        by_sector.setdefault(item["sector_vi"], []).append(item)
    for members in by_sector.values():
        for idx, item in enumerate(members, start=1):
            item["rank_in_sector"] = idx
            item["sector_size"] = len(members)

    return {
        "schema_version": "1.0.0",
        "generated_at_ict": datetime.now(ICT_TZ).isoformat(),
        "as_of_date": doc.get("as_of_date"),
        "source_snapshot": Path(fundamentals_path).name,
        "symbol_count": len(scored),
        "scoring_weights": {
            "valuation_max": 25,
            "profitability_max": 25,
            "growth_max": 25,
            "safety_max": 25,
            "overall_max": 100,
        },
        "regime_fallback_medians": regime_fallbacks,
        "ranking": [
            {
                "rank": item["rank_vn50"],
                "symbol": item["symbol"],
                "sector_vi": item["sector_vi"],
                "accounting_regime": item["accounting_regime"],
                "overall_score": item["overall_score"],
                "grade": item["grade"],
                "valuation_score": item["valuation_score"],
                "profitability_score": item["profitability_score"],
                "growth_score": item["growth_score"],
                "safety_score": item["safety_score"],
            }
            for item in ordered
        ],
        "scorecards": scored,
    }


def score_symbol(symbol: str, fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH) -> Dict[str, Any]:
    """Compute scorecard for a single VN50 ticker."""
    sym = symbol.strip().upper()
    all_doc = score_all_vn50(fundamentals_path)
    if sym not in all_doc["scorecards"]:
        raise KeyError(f"Symbol '{sym}' not found in VN50 fundamentals.")
    return all_doc["scorecards"][sym]


def build_scorecards_file(
    *,
    fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH,
    output_path: Path = DEFAULT_SCORECARDS_PATH,
) -> Dict[str, Any]:
    """Compute scorecards for all 50 VN50 stocks and write to `vn50_scorecards.json`."""
    result = score_all_vn50(fundamentals_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(
        f"Saved {result['symbol_count']} Fundamental Scorecards -> {output_path} "
        f"({output_path.stat().st_size / 1024:.1f} KB)",
        flush=True,
    )
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compute VN50 Fundamental Health Scorecards.")
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_FUNDAMENTALS_PATH,
        help="Path to vn50_fundamentals.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_SCORECARDS_PATH,
        help="Output path for vn50_scorecards.json",
    )
    args = parser.parse_args(argv)
    build_scorecards_file(fundamentals_path=args.input, output_path=args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())

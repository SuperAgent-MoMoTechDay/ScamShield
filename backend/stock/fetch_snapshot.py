"""Offline pre-fetch script for VN50 fundamentals & 3-year OHLCV snapshot (Task 2.1).

Usage:
    python -m backend.stock.fetch_snapshot
    python -m backend.stock.fetch_snapshot --symbols FPT VCB SSI
    python -m backend.stock.fetch_snapshot --include-intraday
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

from backend.stock.universe import (
    BENCHMARK_SYMBOL,
    VN50_BY_SYMBOL,
    VN50_SYMBOLS,
    AccountingRegime,
    StockUniverseItem,
    load_bctc_sources,
)
from backend.stock.vci_client import StructuredMarketClient

ICT_TZ = timezone(timedelta(hours=7))
DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"

EXCHANGE_MAP = {
    "VNINDEX": "HOSE",
    "HOSE": "HOSE",
    "HNXINDEX": "HNX",
    "HNX": "HNX",
    "UPCOMINDEX": "UPCOM",
    "UPCOM": "UPCOM",
}


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return f


def _round_opt(val: Optional[float], ndigits: int = 2) -> Optional[float]:
    return None if val is None else round(val, ndigits)


def _pct(val: Any, ndigits: int = 2, *, absolute: bool = False) -> Optional[float]:
    f = _to_float(val)
    if f is None:
        return None
    if absolute:
        f = abs(f)
    return round(f * 100.0, ndigits)


def _yoy_pct(current: Optional[float], previous: Optional[float], *, allow_negative_base: bool = False) -> Optional[float]:
    if current is None or previous is None:
        return None
    if previous == 0:
        return None
    if previous < 0 and not allow_negative_base:
        return None
    return round(((current - previous) / abs(previous)) * 100.0, 2)


def _extract_revenue(row: Dict[str, Any], regime: AccountingRegime) -> Optional[float]:
    if regime == AccountingRegime.BANK:
        val = _to_float(row.get("isb38"))  # Total Operating Income (TOI)
        if val is not None and val != 0:
            return val
        return _to_float(row.get("isb27"))  # Fallback to Net Interest Income
    if regime == AccountingRegime.SECURITIES:
        val = _to_float(row.get("isa1"))  # Operating Sales
        if val is not None and val != 0:
            return val
        return _to_float(row.get("isa3"))
    # Corporate (TT200)
    val = _to_float(row.get("isa3"))  # Net Sales
    if val is not None and val != 0:
        return val
    return _to_float(row.get("isa1"))


def _extract_operating_profit(row: Dict[str, Any], regime: AccountingRegime) -> Optional[float]:
    if regime == AccountingRegime.BANK:
        return _to_float(row.get("isb40"))  # Operating Profit Before Provision
    return _to_float(row.get("isa11"))


def _extract_net_profit(row: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    npat = _to_float(row.get("isa20"))
    npat_parent = _to_float(row.get("isa22"))
    if npat_parent is None or (npat_parent == 0 and npat not in (None, 0)):
        npat_parent = npat
    return npat, npat_parent


def _extract_debt_to_equity(
    ratio_row: Dict[str, Any],
    bs_row: Dict[str, Any],
    regime: AccountingRegime,
) -> Tuple[Optional[float], Optional[float]]:
    """Return (interest_bearing_debt_to_equity, total_liabilities_to_equity)."""
    equity = _to_float(bs_row.get("bsa78"))
    liabilities = _to_float(bs_row.get("bsa54"))

    liab_to_eq = _to_float(ratio_row.get("debtToEquity"))
    if (liab_to_eq is None or liab_to_eq == 0) and equity and equity > 0 and liabilities is not None:
        liab_to_eq = liabilities / equity

    if regime == AccountingRegime.BANK:
        return None, _round_opt(liab_to_eq, 3)

    dpe = _to_float(ratio_row.get("debtPerEquity"))
    st_debt = _to_float(bs_row.get("bsa56")) or 0.0
    lt_debt = _to_float(bs_row.get("bsa71")) or 0.0
    total_debt = st_debt + lt_debt
    if dpe is None and equity and equity > 0:
        dpe = total_debt / equity
    return _round_opt(dpe, 3), _round_opt(liab_to_eq, 3)


def _build_bank_metrics(ratio_row: Dict[str, Any], regime: AccountingRegime) -> Dict[str, Optional[float]]:
    if regime != AccountingRegime.BANK:
        return {
            "nim_pct": None,
            "npl_pct": None,
            "llr_pct": None,
            "casa_pct": None,
            "cir_pct": None,
            "car_pct": None,
            "ldr_pct": None,
        }
    car_raw = _to_float(ratio_row.get("car"))
    car_pct = round(car_raw * 100.0, 2) if (car_raw is not None and car_raw > 0) else None
    ldr_raw = _to_float(ratio_row.get("ldrLoanDepositRatio"))
    ldr_pct = round(ldr_raw * 100.0, 2) if (ldr_raw is not None and ldr_raw > 0) else None
    return {
        "nim_pct": _pct(ratio_row.get("netInterestMargin")),
        "npl_pct": _pct(ratio_row.get("npl")),
        "llr_pct": _pct(ratio_row.get("loansLossReservesToNPLs"), absolute=True),
        "casa_pct": _pct(ratio_row.get("casaRatio")),
        "cir_pct": _pct(ratio_row.get("cir"), absolute=True),
        "car_pct": car_pct,
        "ldr_pct": ldr_pct,
    }


def _compute_3y_valuation_summary(quarters: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    recent = quarters[-12:]
    pes = [q["pe"] for q in recent if q.get("pe") is not None and 0 < q["pe"] < 200]
    pbs = [q["pb"] for q in recent if q.get("pb") is not None and 0 < q["pb"] < 50]
    return {
        "quarters_sampled": len(recent),
        "pe_3y_avg": round(statistics.mean(pes), 2) if pes else None,
        "pe_3y_median": round(statistics.median(pes), 2) if pes else None,
        "pb_3y_avg": round(statistics.mean(pbs), 2) if pbs else None,
        "pb_3y_median": round(statistics.median(pbs), 2) if pbs else None,
    }


def build_symbol_fundamentals(
    item: StockUniverseItem,
    client: StructuredMarketClient,
    filings: List[dict],
    *,
    keep_quarters: int = 16,
    keep_years: int = 5,
) -> Dict[str, Any]:
    """Fetch and normalize all fundamental indicators (quarterly & annual) for one VN50 stock."""
    symbol = item.symbol
    regime = item.accounting_regime

    overview = client.fetch_company_overview(symbol)
    stats_rows = client.fetch_statistics_financial(symbol)
    inc = client.fetch_financial_statement(symbol, "INCOME_STATEMENT")
    bs = client.fetch_financial_statement(symbol, "BALANCE_SHEET")
    cf = client.fetch_financial_statement(symbol, "CASH_FLOW")

    # Index statistics rows by (year, quarter) for TTM and by year for annual
    ttm_ratio_map: Dict[Tuple[int, int], Dict[str, Any]] = {}
    year_ratio_map: Dict[int, Dict[str, Any]] = {}
    for row in stats_rows:
        yr = row.get("yearReport") or row.get("year")
        if yr is None:
            continue
        yr_int = int(yr)
        rtype = row.get("ratioType")
        q = int(row.get("quarter") or 0)
        if rtype == "RATIO_TTM" and 1 <= q <= 4:
            ttm_ratio_map[(yr_int, q)] = row
        elif rtype == "RATIO_YEAR":
            year_ratio_map[yr_int] = row

    # Index financial statements by (year, quarter) and by year
    inc_q = {(int(r["yearReport"]), int(r["lengthReport"])): r for r in inc.get("quarters", []) if r.get("lengthReport")}
    bs_q = {(int(r["yearReport"]), int(r["lengthReport"])): r for r in bs.get("quarters", []) if r.get("lengthReport")}
    cf_q = {(int(r["yearReport"]), int(r["lengthReport"])): r for r in cf.get("quarters", []) if r.get("lengthReport")}

    inc_y = {int(r["yearReport"]): r for r in inc.get("years", []) if r.get("yearReport")}
    bs_y = {int(r["yearReport"]): r for r in bs.get("years", []) if r.get("yearReport")}
    cf_y = {int(r["yearReport"]): r for r in cf.get("years", []) if r.get("yearReport")}

    # --- Quarterly normalized records ---
    all_q_keys = sorted(set(inc_q.keys()) | set(ttm_ratio_map.keys()))
    # Keep enough history to compute YoY and rolling TTM accurately, then slice to keep_quarters
    q_records_full: List[Dict[str, Any]] = []
    for yr, q in all_q_keys:
        i_row = inc_q.get((yr, q), {})
        b_row = bs_q.get((yr, q), {})
        c_row = cf_q.get((yr, q), {})
        r_row = ttm_ratio_map.get((yr, q), {})

        rev = _extract_revenue(i_row, regime)
        nii = _to_float(i_row.get("isb27")) if regime == AccountingRegime.BANK else None
        op_profit = _extract_operating_profit(i_row, regime)
        pbt = _to_float(i_row.get("isa16"))
        npat, npat_parent = _extract_net_profit(i_row)
        cfo = _to_float(c_row.get("cfa18"))
        cfi = _to_float(c_row.get("cfa26"))
        cff = _to_float(c_row.get("cfa34"))

        prev_i = inc_q.get((yr - 1, q), {})
        prev_rev = _extract_revenue(prev_i, regime) if prev_i else None
        _, prev_npat_parent = _extract_net_profit(prev_i) if prev_i else (None, None)

        debt_to_eq, liab_to_eq = _extract_debt_to_equity(r_row, b_row, regime)
        shares = _to_float(r_row.get("numberOfSharesMktCap")) or _to_float(overview.get("numberOfSharesMktCap"))
        equity = _to_float(b_row.get("bsa78"))
        bvps = round(equity / shares, 2) if (equity is not None and shares and shares > 0) else None
        reported_eps = _to_float(i_row.get("isa23"))
        if reported_eps == 0:
            reported_eps = None

        rec: Dict[str, Any] = {
            "period": f"{yr}Q{q}",
            "year": yr,
            "quarter": q,
            "pe": _round_opt(_to_float(r_row.get("pe")), 2),
            "pb": _round_opt(_to_float(r_row.get("pb")), 2),
            "ps": _round_opt(_to_float(r_row.get("ps")), 2),
            "price_to_cash_flow": _round_opt(_to_float(r_row.get("priceToCashFlow")), 2),
            "ev_to_ebitda": _round_opt(_to_float(r_row.get("evToEbitda")), 2) if regime != AccountingRegime.BANK else None,
            "dividend_yield_pct": _pct(r_row.get("dividendYield")),
            "eps_quarter_vnd": _round_opt(reported_eps, 2),
            "eps_ttm_vnd": None,  # Populated below via rolling 4Q sum
            "bvps_vnd": bvps,
            "roe_pct": _pct(r_row.get("roe")),
            "roa_pct": _pct(r_row.get("roa")),
            "gross_margin_pct": _pct(r_row.get("grossMargin")),
            "ebit_margin_pct": _pct(r_row.get("ebitMargin")) if regime != AccountingRegime.BANK else None,
            "net_profit_margin_pct": _pct(r_row.get("afterTaxProfitMargin")),
            "revenue_vnd": _round_opt(rev, 0),
            "net_interest_income_vnd": _round_opt(nii, 0),
            "revenue_yoy_pct": _yoy_pct(rev, prev_rev),
            "operating_profit_vnd": _round_opt(op_profit, 0),
            "profit_before_tax_vnd": _round_opt(pbt, 0),
            "net_profit_vnd": _round_opt(npat, 0),
            "net_profit_parent_vnd": _round_opt(npat_parent, 0),
            "net_profit_yoy_pct": _yoy_pct(npat_parent, prev_npat_parent),
            "debt_to_equity": debt_to_eq,
            "liabilities_to_equity": liab_to_eq,
            "current_ratio": _round_opt(_to_float(r_row.get("currentRatio")), 2) if regime != AccountingRegime.BANK else None,
            "quick_ratio": _round_opt(_to_float(r_row.get("quickRatio")), 2) if regime != AccountingRegime.BANK else None,
            "total_assets_vnd": _round_opt(_to_float(b_row.get("bsa53")), 0),
            "total_liabilities_vnd": _round_opt(_to_float(b_row.get("bsa54")), 0),
            "short_term_debt_vnd": _round_opt(_to_float(b_row.get("bsa56")), 0) if regime != AccountingRegime.BANK else None,
            "long_term_debt_vnd": _round_opt(_to_float(b_row.get("bsa71")), 0) if regime != AccountingRegime.BANK else None,
            "owners_equity_vnd": _round_opt(equity, 0),
            "cfo_vnd": _round_opt(cfo, 0),
            "cfo_ttm_vnd": None,  # Populated below via rolling 4Q sum
            "cfi_vnd": _round_opt(cfi, 0),
            "cff_vnd": _round_opt(cff, 0),
            "market_cap_vnd": _round_opt(_to_float(r_row.get("marketCap")), 0),
            "shares_outstanding": int(round(shares)) if shares and shares > 0 else None,
        }
        rec.update(_build_bank_metrics(r_row, regime))
        q_records_full.append(rec)

    # Compute rolling 4-quarter TTM CFO and TTM EPS
    for idx, rec in enumerate(q_records_full):
        if idx >= 3:
            window = q_records_full[idx - 3 : idx + 1]
            cfo_vals = [w["cfo_vnd"] for w in window]
            if all(v is not None for v in cfo_vals):
                rec["cfo_ttm_vnd"] = round(sum(cfo_vals), 0)
            np_vals = [w["net_profit_parent_vnd"] for w in window]
            sh = rec.get("shares_outstanding")
            if all(v is not None for v in np_vals) and sh and sh > 0:
                rec["eps_ttm_vnd"] = round(sum(np_vals) / sh, 2)

    q_records = q_records_full[-keep_quarters:]

    # --- Annual normalized records ---
    all_y_keys = sorted(set(inc_y.keys()) | set(year_ratio_map.keys()))
    y_records_full: List[Dict[str, Any]] = []
    for yr in all_y_keys:
        i_row = inc_y.get(yr, {})
        b_row = bs_y.get(yr, {})
        c_row = cf_y.get(yr, {})
        r_row = year_ratio_map.get(yr, {})

        rev = _extract_revenue(i_row, regime)
        nii = _to_float(i_row.get("isb27")) if regime == AccountingRegime.BANK else None
        op_profit = _extract_operating_profit(i_row, regime)
        pbt = _to_float(i_row.get("isa16"))
        npat, npat_parent = _extract_net_profit(i_row)
        cfo = _to_float(c_row.get("cfa18"))
        cfi = _to_float(c_row.get("cfa26"))
        cff = _to_float(c_row.get("cfa34"))

        prev_i = inc_y.get(yr - 1, {})
        prev_rev = _extract_revenue(prev_i, regime) if prev_i else None
        _, prev_npat_parent = _extract_net_profit(prev_i) if prev_i else (None, None)

        debt_to_eq, liab_to_eq = _extract_debt_to_equity(r_row, b_row, regime)
        shares = _to_float(r_row.get("numberOfSharesMktCap"))
        equity = _to_float(b_row.get("bsa78"))
        bvps = round(equity / shares, 2) if (equity is not None and shares and shares > 0) else None
        eps_annual = _to_float(i_row.get("isa23"))
        if (eps_annual is None or eps_annual == 0) and npat_parent is not None and shares and shares > 0:
            eps_annual = npat_parent / shares

        y_rec: Dict[str, Any] = {
            "period": f"FY{yr}",
            "year": yr,
            "pe": _round_opt(_to_float(r_row.get("pe")), 2),
            "pb": _round_opt(_to_float(r_row.get("pb")), 2),
            "ps": _round_opt(_to_float(r_row.get("ps")), 2),
            "price_to_cash_flow": _round_opt(_to_float(r_row.get("priceToCashFlow")), 2),
            "ev_to_ebitda": _round_opt(_to_float(r_row.get("evToEbitda")), 2) if regime != AccountingRegime.BANK else None,
            "dividend_yield_pct": _pct(r_row.get("dividendYield")),
            "eps_vnd": _round_opt(eps_annual, 2),
            "bvps_vnd": bvps,
            "roe_pct": _pct(r_row.get("roe")),
            "roa_pct": _pct(r_row.get("roa")),
            "gross_margin_pct": _pct(r_row.get("grossMargin")),
            "ebit_margin_pct": _pct(r_row.get("ebitMargin")) if regime != AccountingRegime.BANK else None,
            "net_profit_margin_pct": _pct(r_row.get("afterTaxProfitMargin")),
            "revenue_vnd": _round_opt(rev, 0),
            "net_interest_income_vnd": _round_opt(nii, 0),
            "revenue_yoy_pct": _yoy_pct(rev, prev_rev),
            "operating_profit_vnd": _round_opt(op_profit, 0),
            "profit_before_tax_vnd": _round_opt(pbt, 0),
            "net_profit_vnd": _round_opt(npat, 0),
            "net_profit_parent_vnd": _round_opt(npat_parent, 0),
            "net_profit_yoy_pct": _yoy_pct(npat_parent, prev_npat_parent),
            "debt_to_equity": debt_to_eq,
            "liabilities_to_equity": liab_to_eq,
            "current_ratio": _round_opt(_to_float(r_row.get("currentRatio")), 2) if regime != AccountingRegime.BANK else None,
            "quick_ratio": _round_opt(_to_float(r_row.get("quickRatio")), 2) if regime != AccountingRegime.BANK else None,
            "total_assets_vnd": _round_opt(_to_float(b_row.get("bsa53")), 0),
            "total_liabilities_vnd": _round_opt(_to_float(b_row.get("bsa54")), 0),
            "short_term_debt_vnd": _round_opt(_to_float(b_row.get("bsa56")), 0) if regime != AccountingRegime.BANK else None,
            "long_term_debt_vnd": _round_opt(_to_float(b_row.get("bsa71")), 0) if regime != AccountingRegime.BANK else None,
            "owners_equity_vnd": _round_opt(equity, 0),
            "cfo_vnd": _round_opt(cfo, 0),
            "cfi_vnd": _round_opt(cfi, 0),
            "cff_vnd": _round_opt(cff, 0),
            "market_cap_vnd": _round_opt(_to_float(r_row.get("marketCap")), 0),
            "shares_outstanding": int(round(shares)) if shares and shares > 0 else None,
        }
        y_rec.update(_build_bank_metrics(r_row, regime))
        y_records_full.append(y_rec)

    y_records = y_records_full[-keep_years:]

    # Latest snapshot summary & consecutive negative CFO count (for STK-RF02)
    latest_q = q_records[-1] if q_records else {}
    consec_neg_cfo = 0
    for q_row in reversed(q_records):
        val = q_row.get("cfo_vnd")
        if val is not None and val < 0:
            consec_neg_cfo += 1
        else:
            break

    raw_grp = str(overview.get("comGroupCode") or "").upper()
    exchange = EXCHANGE_MAP.get(raw_grp, item.exchange)

    return {
        "symbol": symbol,
        "company_name_vi": overview.get("viOrganName") or symbol,
        "company_name_en": overview.get("enOrganName") or symbol,
        "exchange": exchange,
        "sector_vi": item.sector_vi,
        "sector_en": item.sector_en,
        "vci_sector_vi": overview.get("sectorVn"),
        "vci_sector_en": overview.get("sector"),
        "accounting_regime": regime.value,
        "vci_com_type_code": overview.get("comTypeCode"),
        "current_price_vnd": _round_opt(_to_float(overview.get("currentPrice")), 2),
        "market_cap_vnd": _round_opt(_to_float(overview.get("marketCap")), 0),
        "shares_outstanding": int(round(_to_float(overview.get("numberOfSharesMktCap")) or 0)) or None,
        "foreign_ownership_pct": _pct(overview.get("foreignerPercentage")),
        "latest_period": latest_q.get("period"),
        "latest": latest_q,
        "historical_valuation_3y": _compute_3y_valuation_summary(q_records),
        "consecutive_negative_cfo_quarters": consec_neg_cfo,
        "quarters": q_records,
        "years": y_records,
        "official_filings": filings,
    }


def compute_sector_medians(stocks: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Compute cross-sectional sector medians across the VN50 universe for benchmarking."""
    by_sector: Dict[str, List[Dict[str, Any]]] = {}
    for data in stocks.values():
        sec = data["sector_vi"]
        by_sector.setdefault(sec, []).append(data)

    metrics_to_aggregate = [
        ("pe", lambda v: 0 < v < 150),
        ("pb", lambda v: 0 < v < 50),
        ("roe_pct", lambda v: -100 < v < 200),
        ("roa_pct", lambda v: -100 < v < 100),
        ("net_profit_margin_pct", lambda v: -200 < v < 200),
        ("debt_to_equity", lambda v: 0 <= v < 20),
        ("nim_pct", lambda v: 0 < v < 25),
        ("npl_pct", lambda v: 0 <= v < 30),
    ]

    medians: Dict[str, Dict[str, Any]] = {}
    for sec, members in sorted(by_sector.items()):
        entry: Dict[str, Any] = {
            "count": len(members),
            "symbols": [m["symbol"] for m in members],
        }
        for key, predicate in metrics_to_aggregate:
            vals = []
            for m in members:
                val = (m.get("latest") or {}).get(key)
                if val is not None and predicate(val):
                    vals.append(val)
            entry[f"median_{key}"] = round(statistics.median(vals), 2) if vals else None
        medians[sec] = entry
    return medians


def run_snapshot(
    *,
    symbols: Optional[Iterable[str]] = None,
    output_dir: Path = DEFAULT_DATA_DIR,
    ohlcv_count_back: int = 800,
    include_intraday: bool = False,
) -> Dict[str, Any]:
    """Execute full offline snapshot fetch and write artifacts into `output_dir`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    target_symbols = list(symbols) if symbols is not None else list(VN50_SYMBOLS)
    unknown = [s for s in target_symbols if s not in VN50_BY_SYMBOL]
    if unknown:
        raise ValueError(f"Unknown symbols not in VN50 universe: {unknown}")

    filings_map = load_bctc_sources()
    stocks_payload: Dict[str, Dict[str, Any]] = {}
    ohlcv_frames: List[pd.DataFrame] = []
    warnings: List[str] = []

    with StructuredMarketClient() as client:
        # 1. Fetch benchmark VNINDEX OHLCV
        print(f"[OHLCV] Fetching benchmark {BENCHMARK_SYMBOL}...", flush=True)
        bench_rows = client.fetch_ohlcv(
            BENCHMARK_SYMBOL,
            count_back=ohlcv_count_back,
            include_intraday=include_intraday,
        )
        if not bench_rows:
            raise RuntimeError(f"Failed to fetch OHLCV for benchmark {BENCHMARK_SYMBOL}")
        ohlcv_frames.append(pd.DataFrame(bench_rows))

        # 2. Fetch all target symbols
        total = len(target_symbols)
        for idx, sym in enumerate(target_symbols, start=1):
            item = VN50_BY_SYMBOL[sym]
            print(f"[{idx:02d}/{total:02d}] Fetching {sym} ({item.accounting_regime.value})...", flush=True)

            # OHLCV
            ohlcv_rows = client.fetch_ohlcv(
                sym,
                count_back=ohlcv_count_back,
                include_intraday=include_intraday,
            )
            if not ohlcv_rows:
                warnings.append(f"{sym}: empty OHLCV series")
            else:
                ohlcv_frames.append(pd.DataFrame(ohlcv_rows))

            # Fundamentals
            fund = build_symbol_fundamentals(item, client, filings_map.get(sym, []))
            if not fund["quarters"]:
                warnings.append(f"{sym}: empty quarterly fundamentals")
            if item.accounting_regime == AccountingRegime.BANK:
                lat = fund.get("latest") or {}
                if lat.get("nim_pct") is None or lat.get("npl_pct") is None:
                    warnings.append(f"{sym}: missing bank NIM/NPL on latest period")
            stocks_payload[sym] = fund

    # Assemble OHLCV DataFrame
    ohlcv_df = pd.concat(ohlcv_frames, ignore_index=True)
    ohlcv_df["date"] = pd.to_datetime(ohlcv_df["date"])
    ohlcv_df["open"] = ohlcv_df["open"].astype("float64")
    ohlcv_df["high"] = ohlcv_df["high"].astype("float64")
    ohlcv_df["low"] = ohlcv_df["low"].astype("float64")
    ohlcv_df["close"] = ohlcv_df["close"].astype("float64")
    ohlcv_df["volume"] = ohlcv_df["volume"].astype("int64")
    ohlcv_df = ohlcv_df.sort_values(["symbol", "date"]).reset_index(drop=True)

    as_of_date = ohlcv_df["date"].max().strftime("%Y-%m-%d")
    start_date = ohlcv_df["date"].min().strftime("%Y-%m-%d")
    fetched_at = datetime.now(ICT_TZ).isoformat()

    fundamentals_doc = {
        "schema_version": "1.0.0",
        "source": "Vietcap IQ (iq.vietcap.com.vn) & Vietcap Trading (trading.vietcap.com.vn)",
        "fetched_at_ict": fetched_at,
        "as_of_date": as_of_date,
        "universe_name": "VN50",
        "benchmark_symbol": BENCHMARK_SYMBOL,
        "symbol_count": len(stocks_payload),
        "sector_medians": compute_sector_medians(stocks_payload),
        "stocks": stocks_payload,
    }

    fundamentals_path = output_dir / "vn50_fundamentals.json"
    ohlcv_path = output_dir / "vn50_ohlcv.parquet"
    metadata_path = output_dir / "snapshot_metadata.json"

    with fundamentals_path.open("w", encoding="utf-8") as f:
        json.dump(fundamentals_doc, f, ensure_ascii=False, indent=2)

    ohlcv_df.to_parquet(ohlcv_path, index=False, engine="pyarrow", compression="snappy")

    per_symbol_counts = ohlcv_df.groupby("symbol").size().to_dict()
    metadata = {
        "schema_version": "1.0.0",
        "fetched_at_ict": fetched_at,
        "as_of_date": as_of_date,
        "ohlcv_start_date": start_date,
        "ohlcv_end_date": as_of_date,
        "include_intraday": include_intraday,
        "fundamentals_symbol_count": len(stocks_payload),
        "ohlcv_symbol_count": int(ohlcv_df["symbol"].nunique()),
        "ohlcv_total_rows": int(len(ohlcv_df)),
        "ohlcv_min_rows_per_symbol": int(min(per_symbol_counts.values())),
        "ohlcv_max_rows_per_symbol": int(max(per_symbol_counts.values())),
        "files": {
            "fundamentals_json": str(fundamentals_path.name),
            "ohlcv_parquet": str(ohlcv_path.name),
            "fundamentals_bytes": fundamentals_path.stat().st_size,
            "ohlcv_bytes": ohlcv_path.stat().st_size,
        },
        "warnings": warnings,
    }
    with metadata_path.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, ensure_ascii=False, indent=2)

    print(
        f"Done! Saved {len(stocks_payload)} stocks -> {fundamentals_path} "
        f"({metadata['files']['fundamentals_bytes'] / 1024:.1f} KB) and "
        f"{len(ohlcv_df)} OHLCV rows -> {ohlcv_path} "
        f"({metadata['files']['ohlcv_bytes'] / 1024:.1f} KB).",
        flush=True,
    )
    if warnings:
        print(f"Warnings ({len(warnings)}):", warnings, flush=True)
    return metadata


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Pre-fetch VN50 fundamentals and 3Y OHLCV snapshot.")
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=None,
        help="Optional subset of VN50 symbols to fetch (defaults to all 50).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Target directory for snapshot files (default: backend/stock/data).",
    )
    parser.add_argument(
        "--count-back",
        type=int,
        default=800,
        help="Number of daily OHLCV bars to request per symbol (~800 = >3 years).",
    )
    parser.add_argument(
        "--include-intraday",
        action="store_true",
        help="Keep today's in-progress intraday bar even before market close (15:00 ICT).",
    )
    args = parser.parse_args(argv)
    run_snapshot(
        symbols=[s.upper() for s in args.symbols] if args.symbols else None,
        output_dir=args.output_dir,
        ohlcv_count_back=args.count_back,
        include_intraday=args.include_intraday,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

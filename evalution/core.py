import json
import math
from itertools import product
from pathlib import Path

import pandas as pd

from tests.test_fraud_rules import (
    _base_employment_contract, _base_investment_contract, _base_real_estate, _base_rental_contract,
)

BACKEND = Path(__file__).resolve().parents[1] / "backend"
STOCK = BACKEND / "stock/data/vn50_ohlcv.parquet"
GOLD = BACKEND / "gold/data/pnj_history_cache.json"


def rule_cases():
    # Freeze expectations here, independently of runtime rule_config.json.
    for days, pct, fee in product([60, 61], [84, 85], [0, 1000000]):
        doc = _base_employment_contract(contract={"probation_days": days},
                                        compensation={"probation_salary_pct": pct, "upfront_fee_vnd": fee})
        yield "employment_contract", doc, {"EMP-L02": days > 60, "EMP-C02": pct < 85, "EMP-F01": fee > 0}
    for deposit, electricity, third in product([12000000, 12000001], [4500, 4501], [False, True]):
        doc = _base_rental_contract(financials={"deposit_vnd": deposit, "electricity_rate_vnd_per_kwh": electricity})
        if third:
            doc["parties_and_property"]["payment_recipient_name"] = "Bên thứ ba"
        yield "rental_contract", doc, {"RNT-F02": deposit > 12000000, "RNT-F03": electricity > 4500, "RNT-P02": third}
    for area, warning, missing in product([89, 90, 301], [False, True], [False, True]):
        doc = _base_real_estate(property_info={"residential_area_m2": area, "parcel_number": None if missing else "134"},
                                legal_info={"mortgage_status": "warning" if warning else "not_checked"})
        yield "real_estate", doc, {"RE-P01": missing, "RE-P02": area > 300, "RE-P03": area < 90, "RE-L01": warning}
    for rate, guaranteed, third in product([14.99, 15, 19.99, 20, 23.99, 24], [False, True], [False, True]):
        doc = _base_investment_contract(
            contract={"maturity_date": "2027-11-23"}, investment={"duration": "12 tháng"},
            returns={"annual_return_rate": rate, "guaranteed_return": guaranteed,
                     "return_type": "fixed" if guaranteed else "variable"})
        if third:
            doc["parties"]["payment_recipient_name"] = "Bên thứ ba"
        yield "investment_contract", doc, {
            "IC-R01": guaranteed and rate >= 20, "IC-R02": guaranteed and 15 <= rate < 20,
            "IC-R03": not guaranteed and rate >= 24, "IC-P03": third}

    for maturity in [None, "2027-11-23"]:
        doc = _base_investment_contract(contract={"maturity_date": maturity}, investment={"duration": "12 tháng"},
                                        returns={"annual_return_rate": 12, "guaranteed_return": True, "return_type": "fixed"})
        yield "investment_contract", doc, {"IC-K02": maturity is None}


def stock_prices():
    prices = pd.read_parquet(STOCK).pivot(index="date", columns="symbol", values="close").sort_index()
    if len(prices.columns) != 51 or prices.count().min() < 253 or (prices <= 0).any().any():
        raise ValueError("Expected complete VN50 + VNINDEX daily closes")
    returns = prices.loc[prices.VNINDEX.notna()].pct_change(fill_method=None).iloc[1:]
    return prices, returns


def stock_cases():
    prices, returns = stock_prices()
    market = returns.VNINDEX
    for symbol in prices.columns.drop("VNINDEX"):
        close = prices[symbol].dropna()
        year = close.tail(253)
        daily = returns[symbol].dropna()
        last = daily.loc[daily.index > year.index[0]]
        q = daily.quantile(.05)
        metrics = {
            "close_price_vnd": close.iloc[-1],
            **{f"ma{n}_vnd": close.tail(n).mean() for n in (20, 50, 200)},
            "return_1m_pct": 100 * (close.iloc[-1] / close.iloc[-22] - 1),
            "annualized_volatility_pct": 100 * last.std() * math.sqrt(252),
            "max_drawdown_1y_pct": 100 * (year / year.cummax() - 1).min(),
            "beta_vnindex": last.cov(market) / market.loc[last.index].var(),
            "correlation_vnindex": last.corr(market),
            "var_95_daily_pct": 100 * q,
            "cvar_95_daily_pct": 100 * daily[daily <= q].mean(),
        }
        yield "stock", symbol, "/api/stock/step/quant", {"symbol": symbol, "recompute_live": False}, {
            "symbol": symbol, "date": str(close.index[-1].date()), "bars": len(close),
            "metrics": {key: float(value) for key, value in metrics.items()}}


def gold_cases():
    days = json.loads(GOLD.read_text())["days"]
    for code in ("sjc", "pnj-ring"):
        rows = [r for day in sorted(days) for r in days[day] if r["product"] == code]
        if len(rows) <= 100 or any(a["date"] >= b["date"] for a, b in zip(rows, rows[1:])):
            raise ValueError("Need >100 unique chronological quotes per product")
        csv = "date,buy_price,sell_price\n"
        losses = []
        for i, current in enumerate(rows[:-1]):
            csv += f'{current["date"]},{current["buy"]},{current["sell"]}\n'
            if i:
                losses.append(1 - current["buy"] / rows[i - 1]["sell"])
            if i < 99:
                continue
            following = rows[i + 1]
            body = {"feed": {"gold_type": code, "market": "VN", "source": "PNJ",
                             "currency": "VND", "weight_unit": "luong"},
                    "quotes_csv": csv, "horizon": 1, "simulations": 500, "seed": 42,
                    "investment_amount": 100000000, "confidence_level": .95}
            ordered = sorted(losses)
            threshold = ordered[math.ceil(.95 * len(ordered)) - 1]
            shortfall = threshold + sum(max(0, x - threshold) for x in ordered) / (.05 * len(ordered))
            target = {"historical_var": threshold, "historical_cvar": shortfall, "date": current["date"], "product": code, "n": i + 1,
                      "spread": 1 - current["buy"] / current["sell"],
                      "next_date": following["date"], "loss": 1 - following["buy"] / current["sell"]}
            yield "gold", code + "-" + current["date"], "/api/gold/quant", body, target


def core_cases():
    for i, (kind, doc, labels) in enumerate(rule_cases()):
        yield "rules", f"{kind}-{i}", "/api/fraud/evaluate", {
            "document_type": kind, "document": doc, "include_web": False
        }, {"rules": sorted(k for k, v in labels.items() if v), "type": kind}
    yield from stock_cases()
    for symbol, months in product(["FPT", "VCB", "HPG"], [0, 2.99, 3, 5.99, 6, 9]):
        cash = dict(income=20000000, essential_spending=8000000, non_essential=3000000, repay=2000000,
                    liquidity=100000000, invest=round((10 - months) * 10000000))
        yield "cashflow", f"{symbol}-{months}", "/api/stock/step/suitability", {
            "symbol": symbol, "personal_cashflow": cash, "intended_investment_vnd": cash["invest"],
            "use_saved_cashflow": False, "minimum_reserve_months": 6
        }, {"months": months, "flags": ["CF-03"] if months < 3 else ["CF-04"] if months < 6 else []}
    yield from gold_cases()
    for path, payload, code in [
        ("stock/step/quant", {"symbol": "XYZINVALID"}, 404),
        ("stock/step/quant", {"symbol": "FPT", "chart_days": 801}, 422),
        ("gold/quant", {"feed": {"gold_type": "SJC", "market": "VN", "source": "test", "currency": "VND", "weight_unit": "luong"}, "quotes_csv": "date,buy_price,sell_price\n2026-01-01,98,100\n2026-01-02,99,100", "simulations": 20001}, 422),
        ("fraud/evaluate", {"document": {}, "document_type": "unsupported"}, 422),
        ("fraud/contracts/analyze-text", {"contract_type": "rental_contract", "contract_text": " "}, 422),
        ("market/other/analyze", {"idea_text": "Thử nghiệm", "capital_vnd": -1}, 422),
    ]:
        yield "invalid", path + "-" + str(code), "/api/" + path, payload, {"status": code}


def score_core(group, data, target):
    if group == "invalid":
        return {"checks": {"error_body": bool(data.get("detail"))}}
    if group == "rules":
        rules = data["triggered_rules"]
        ids = sorted(r["rule_id"] for r in rules)
        score = data["risk_score"]
        verdict = "CRITICAL" if score >= 70 else "HIGH" if score >= 40 else "MEDIUM" if score >= 15 else "SAFE"
        critical = bool({"EMP-F01", "IC-R01"}.intersection(target["rules"]))
        return {"rules": ids, "score": score, "verdict": data["verdict"], "checks": {
            "exact": ids == target["rules"], "type": data["pipeline_type"] == target["type"],
            "evidence": all(r["evidence_fields"] for r in rules),
            "verdict": 0 <= score <= 100 and verdict == data["verdict"],
            "override": not critical or score >= 80}}
    if group == "stock":
        d = data["data"]
        metrics = d["quant_details"]["trend"] | d["quant_details"]["risk"]
        observed = {k: metrics[k] for k in target["metrics"]}
        checks = {k: math.isclose(observed[k], v, abs_tol=.005001, rel_tol=0) for k, v in target["metrics"].items()}
        checks["identity"] = (d["symbol"], d["as_of_date"], d["bars_count"]) == (
            target["symbol"], target["date"], target["bars"])
        return {"observed": observed, "checks": checks}
    if group == "cashflow":
        d = data["data"]
        cf = d["cashflow_analysis"]
        impact = cf["investment_impact"]
        flags = [r["rule_id"] for r in d["cashflow_risk_flags"] if r["rule_id"] in ("CF-03", "CF-04")]
        return {"flags": flags, "checks": {
            "flags": flags == target["flags"], "surplus": cf["financial_health"]["monthly_surplus"] == 7000000,
            "liquidity": impact["remaining_liquidity"] == round(target["months"] * 10000000),
            "months": impact["emergency_runway_months"] == target["months"]}}
    meta = data["series_metadata"]
    risk = data["historical_horizon_risk"]
    var, cvar = risk["after_spread_var"], risk["after_spread_cvar"]
    return {"var": var, "cvar": cvar, "sim_var": data["simulation"]["after_spread_var"], "breach": target["loss"] > var + 1e-12, "checks": {
        "cutoff": meta["end_date"] == target["date"] and meta["observation_count"] == target["n"],
        "spread": abs(data["summary"]["spread_ratio"] - target["spread"]) < 1e-8,
        "cash_loss": abs(data["cash_stress"]["immediate_exit_loss"] - target["spread"] * 1e8) < 1,
        "var": abs(var - target["historical_var"]) < 1e-8,
        "cvar": abs(cvar - target["historical_cvar"]) < 1e-8,
        "tail": math.isfinite(cvar) and var <= cvar <= 1}}

"""Unit tests for Feature 3: Stock Red-Flag Rules (`STK-RF01..06`) & Cashflow Suitability (`CF-01..06`)."""

from __future__ import annotations

import unittest

from backend.DataContract.data_contracts import PersonalCashflow
from backend.stock import (
    VN50_SYMBOLS,
    assess_stock_suitability,
    assess_stock_suitability_from_records,
    compute_vn_order_reality,
    evaluate_stock_red_flags,
    evaluate_symbol_red_flags,
)


def _synthetic_records(
    *,
    symbol: str = "SYN",
    exchange: str = "HOSE",
    regime: str = "CORPORATE",
    close_price: float = 50_000.0,
    overall_score: float = 75.0,
    stability_score: float = 68.0,
    risk_tier: str = "LOW",
    pe: float = 12.0,
    roe: float = 18.0,
    debt_to_equity: float | None = 0.4,
    cfo_ttm: float | None = 1_000_000_000_000.0,
    neg_cfo_quarters: int = 0,
    np_yoy: float = 15.0,
    np_ttm_yoy: float = 14.0,
    pe_to_benchmark: float = 1.0,
    npl: float | None = None,
    llr: float | None = None,
    rsi_14: float = 52.0,
    ma20_gap: float = 1.5,
    vol_ratio: float = 1.0,
    trend_regime: str = "UPTREND",
    zscore_20d: float = 0.3,
    beta: float = 0.85,
    var_1m: float = -8.0,
    cvar_1m: float = -12.0,
    mc_var_1m: float = -8.5,
    mc_cvar_1m: float = -12.5,
    mdd_1y: float = -18.0,
    garch_regime: str = "NORMAL",
    garch_ratio: float = 1.0,
):
    fundamentals = {
        "symbol": symbol,
        "exchange": exchange,
        "accounting_regime": regime,
        "current_price_vnd": close_price,
        "consecutive_negative_cfo_quarters": neg_cfo_quarters,
        "latest": {
            "pe": pe,
            "roe_pct": roe,
            "debt_to_equity": debt_to_equity,
            "cfo_ttm_vnd": cfo_ttm,
            "net_profit_yoy_pct": np_yoy,
            "npl_pct": npl,
            "llr_pct": llr,
        },
        "official_filings": [],
    }
    scorecard = {
        "symbol": symbol,
        "accounting_regime": regime,
        "overall_score": overall_score,
        "pillar_details": {
            "valuation": {"pe_to_benchmark": pe_to_benchmark},
            "growth": {"net_profit_ttm_yoy_pct": np_ttm_yoy},
        },
    }
    quant = {
        "symbol": symbol,
        "exchange": exchange,
        "summary": {
            "risk_tier": risk_tier,
            "quant_stability_score": stability_score,
        },
        "trend": {
            "close_price_vnd": close_price,
            "rsi_14": rsi_14,
            "ma20_gap_pct": ma20_gap,
            "volume_vs_ma20": vol_ratio,
            "trend_regime": trend_regime,
        },
        "risk": {
            "beta_vnindex": beta,
            "var_95_monthly_pct": var_1m,
            "cvar_95_monthly_pct": cvar_1m,
            "max_drawdown_1y_pct": mdd_1y,
        },
        "spread_zscore": {"zscore_20d": zscore_20d},
        "garch": {"vol_regime": garch_regime, "vol_regime_ratio": garch_ratio},
        "monte_carlo_1m": {
            "mc_var_95_pct": mc_var_1m,
            "mc_cvar_95_pct": mc_cvar_1m,
            "prob_loss_gt_10pct": 8.0,
        },
    }
    return fundamentals, scorecard, quant


class StockRedFlagRulesTests(unittest.TestCase):
    def test_clean_stock_triggers_zero_rules(self):
        fd, sd, qd = _synthetic_records()
        self.assertEqual(evaluate_stock_red_flags(fd, sd, qd), [])

    def test_stk_rf01_overheated_fomo_medium_vs_high(self):
        # Strong fundamental -> medium
        fd, sd, qd = _synthetic_records(rsi_14=76.0, ma20_gap=12.5, overall_score=78.0, np_yoy=18.0)
        flags = evaluate_stock_red_flags(fd, sd, qd)
        self.assertEqual([r.rule_id for r in flags], ["STK-RF01"])
        self.assertEqual(flags[0].severity, "medium")

        # Weak fundamental + spread/volume spike -> high
        fd2, sd2, qd2 = _synthetic_records(zscore_20d=2.2, vol_ratio=2.6, overall_score=45.0, np_yoy=-10.0)
        flags2 = evaluate_stock_red_flags(fd2, sd2, qd2)
        self.assertEqual([r.rule_id for r in flags2], ["STK-RF01"])
        self.assertEqual(flags2[0].severity, "high")

    def test_stk_rf02_corporate_only_and_never_flags_banks(self):
        # Corporate with negative CFO + leverage -> STK-RF02 high
        fd, sd, qd = _synthetic_records(
            regime="CORPORATE",
            debt_to_equity=1.35,
            cfo_ttm=-500_000_000_000.0,
            neg_cfo_quarters=3,
        )
        flags = evaluate_stock_red_flags(fd, sd, qd)
        self.assertEqual([r.rule_id for r in flags], ["STK-RF02"])
        self.assertEqual(flags[0].severity, "high")

        # Bank with negative CFO quarters must NOT trigger STK-RF02
        fd_bank, sd_bank, qd_bank = _synthetic_records(
            regime="BANK",
            debt_to_equity=None,
            cfo_ttm=-500_000_000_000.0,
            neg_cfo_quarters=5,
            npl=1.1,
            llr=120.0,
        )
        self.assertEqual(evaluate_stock_red_flags(fd_bank, sd_bank, qd_bank), [])

    def test_stk_rf03_bank_asset_quality(self):
        # Moderate NPL + thin LLR -> medium
        fd_m, sd_m, qd_m = _synthetic_records(regime="BANK", debt_to_equity=None, npl=2.7, llr=68.0)
        flags_m = evaluate_stock_red_flags(fd_m, sd_m, qd_m)
        self.assertEqual([r.rule_id for r in flags_m], ["STK-RF03"])
        self.assertEqual(flags_m[0].severity, "medium")

        # NPL >= 3% or LLR < 50% -> high
        fd_h, sd_h, qd_h = _synthetic_records(regime="BANK", debt_to_equity=None, npl=4.2, llr=42.0)
        flags_h = evaluate_stock_red_flags(fd_h, sd_h, qd_h)
        self.assertEqual([r.rule_id for r in flags_h], ["STK-RF03"])
        self.assertEqual(flags_h[0].severity, "high")

    def test_stk_rf04_securities_leverage_only(self):
        fd_m, sd_m, qd_m = _synthetic_records(regime="SECURITIES", debt_to_equity=1.7, roe=6.5)
        flags_m = evaluate_stock_red_flags(fd_m, sd_m, qd_m)
        self.assertEqual([r.rule_id for r in flags_m], ["STK-RF04"])
        self.assertEqual(flags_m[0].severity, "medium")

        fd_h, sd_h, qd_h = _synthetic_records(regime="SECURITIES", debt_to_equity=2.3, roe=14.0)
        flags_h = evaluate_stock_red_flags(fd_h, sd_h, qd_h)
        self.assertEqual([r.rule_id for r in flags_h], ["STK-RF04"])
        self.assertEqual(flags_h[0].severity, "high")

    def test_stk_rf05_valuation_trap(self):
        fd_neg, sd_neg, qd_neg = _synthetic_records(pe=-15.0, roe=-5.0)
        flags_neg = evaluate_stock_red_flags(fd_neg, sd_neg, qd_neg)
        self.assertEqual([r.rule_id for r in flags_neg], ["STK-RF05"])
        self.assertEqual(flags_neg[0].severity, "high")

        fd_hi, sd_hi, qd_hi = _synthetic_records(pe=85.0, roe=2.5)
        flags_hi = evaluate_stock_red_flags(fd_hi, sd_hi, qd_hi)
        self.assertEqual([r.rule_id for r in flags_hi], ["STK-RF05"])
        self.assertEqual(flags_hi[0].severity, "high")

    def test_stk_rf06_volatility_cluster_and_tail_risk(self):
        fd, sd, qd = _synthetic_records(garch_regime="ELEVATED", garch_ratio=1.38, cvar_1m=-26.0)
        flags = evaluate_stock_red_flags(fd, sd, qd)
        self.assertEqual([r.rule_id for r in flags], ["STK-RF06"])
        self.assertEqual(flags[0].severity, "high")

        # Falling knife: high beta in downtrend -> medium
        fd2, sd2, qd2 = _synthetic_records(beta=1.55, trend_regime="DOWNTREND")
        flags2 = evaluate_stock_red_flags(fd2, sd2, qd2)
        self.assertEqual([r.rule_id for r in flags2], ["STK-RF06"])
        self.assertEqual(flags2[0].severity, "medium")

    def test_real_vn50_separation_and_no_stk_rf07(self):
        # Clean bluechips should have 0 flags
        for clean_sym in ("VCB", "ACB", "REE", "HPG", "MWG", "FPT"):
            self.assertEqual(evaluate_symbol_red_flags(clean_sym), [], f"{clean_sym} should have 0 flags")

        # Distressed / speculative / high-NPL cases trigger expected rules
        nvl_ids = {r.rule_id for r in evaluate_symbol_red_flags("NVL")}
        self.assertIn("STK-RF02", nvl_ids)
        self.assertIn("STK-RF06", nvl_ids)

        stb_ids = {r.rule_id for r in evaluate_symbol_red_flags("STB")}
        self.assertEqual(stb_ids, {"STK-RF03", "STK-RF05"})

        dxg_ids = {r.rule_id for r in evaluate_symbol_red_flags("DXG")}
        self.assertIn("STK-RF05", dxg_ids)

        hvn_ids = {r.rule_id for r in evaluate_symbol_red_flags("HVN")}
        self.assertEqual(hvn_ids, {"STK-RF01", "STK-RF06"})

        # Verify STK-RF07 is completely excluded across all 50 symbols
        for sym in VN50_SYMBOLS:
            ids = {r.rule_id for r in evaluate_symbol_red_flags(sym)}
            self.assertNotIn("STK-RF07", ids)


class VNOrderRealityTests(unittest.TestCase):
    def test_board_lot_calculation_and_fees(self):
        res = compute_vn_order_reality(46_850.0, 18_000_000.0, exchange="HOSE")
        self.assertTrue(res["can_buy_board_lot"])
        self.assertEqual(res["affordable_board_lots"], 3)
        self.assertEqual(res["affordable_shares"], 300)
        self.assertEqual(res["estimated_order_value_vnd"], 14_055_000)
        self.assertGreater(res["estimated_buy_fee_vnd"], 0)
        self.assertEqual(
            res["estimated_total_cost_vnd"] + res["unallocated_cash_vnd"],
            18_000_000,
        )
        self.assertEqual(res["estimated_round_trip_cost_pct"], 0.4)
        self.assertEqual(res["settlement_cycle"], "T+2.5")

    def test_below_one_board_lot_warns_user(self):
        # VIC at 245,700 VND -> 1 lot costs ~24.61M > 18M
        res = compute_vn_order_reality(245_700.0, 18_000_000.0, exchange="HOSE")
        self.assertFalse(res["can_buy_board_lot"])
        self.assertEqual(res["affordable_board_lots"], 0)
        self.assertEqual(res["affordable_shares"], 0)
        self.assertGreater(res["min_lot_cost_vnd"], 24_570_000)

    def test_negative_intended_amount_raises(self):
        with self.assertRaises(ValueError):
            compute_vn_order_reality(50_000.0, -1.0)
        with self.assertRaises(ValueError):
            compute_vn_order_reality(50_000.0, True)
        with self.assertRaises(ValueError):
            compute_vn_order_reality(True, 10_000_000.0)
        with self.assertRaises(ValueError):
            compute_vn_order_reality(0.0, 10_000_000.0)
        with self.assertRaises(ValueError):
            compute_vn_order_reality(-10_000.0, 10_000_000.0)

    def test_exact_multi_lot_fee_rounding_boundary_and_zero_amount(self):
        # At price = 10,005 VND:
        # 1 lot = 1,000,500 + ceil(1500.75) = 1,002,001 VND
        # 4 lots = 4,002,000 + ceil(6003.00) = 4,008,003 VND (1 VND less than 4 * 1,002,001 = 4,008,004)
        res_4 = compute_vn_order_reality(10_005.0, 4_008_003.0)
        self.assertEqual(res_4["min_lot_cost_vnd"], 1_002_001)
        self.assertEqual(res_4["affordable_board_lots"], 4)
        self.assertEqual(res_4["affordable_shares"], 400)
        self.assertEqual(res_4["estimated_order_value_vnd"], 4_002_000)
        self.assertEqual(res_4["estimated_buy_fee_vnd"], 6_003)
        self.assertEqual(res_4["estimated_total_cost_vnd"], 4_008_003)
        self.assertEqual(res_4["unallocated_cash_vnd"], 0)

        # 1 VND less (4,008,002) -> drops to 3 lots
        res_3 = compute_vn_order_reality(10_005.0, 4_008_002.0)
        self.assertEqual(res_3["affordable_board_lots"], 3)
        self.assertEqual(res_3["affordable_shares"], 300)

        # Zero amount -> 0 lots, valid explanatory note
        res_0 = compute_vn_order_reality(50_000.0, 0.0)
        self.assertFalse(res_0["can_buy_board_lot"])
        self.assertEqual(res_0["affordable_board_lots"], 0)
        self.assertEqual(res_0["estimated_total_cost_vnd"], 0)
        self.assertEqual(res_0["unallocated_cash_vnd"], 0)

    def test_exact_threshold_boundaries_across_all_stk_rules(self):
        # STK-RF01 exact thresholds: RSI 71.99 vs 72.0, MA20 gap 9.99 vs 10.0
        self.assertEqual(
            evaluate_stock_red_flags(*_synthetic_records(rsi_14=71.99, ma20_gap=10.0)),
            [],
        )
        self.assertEqual(
            evaluate_stock_red_flags(*_synthetic_records(rsi_14=72.0, ma20_gap=9.99)),
            [],
        )
        rf01_hit = evaluate_stock_red_flags(*_synthetic_records(rsi_14=72.0, ma20_gap=10.0))
        self.assertEqual([r.rule_id for r in rf01_hit], ["STK-RF01"])

        # STK-RF02 chronic negative CFO (4 quarters) with positive TTM CFO -> medium; negative TTM CFO -> high
        rf02_med = evaluate_stock_red_flags(
            *_synthetic_records(regime="CORPORATE", debt_to_equity=0.5, cfo_ttm=10_000_000.0, neg_cfo_quarters=4)
        )
        self.assertEqual([(r.rule_id, r.severity) for r in rf02_med], [("STK-RF02", "medium")])

        rf02_hi = evaluate_stock_red_flags(
            *_synthetic_records(regime="CORPORATE", debt_to_equity=0.5, cfo_ttm=-10_000_000.0, neg_cfo_quarters=4)
        )
        self.assertEqual([(r.rule_id, r.severity) for r in rf02_hi], [("STK-RF02", "high")])

        # STK-RF03 exact boundaries for BANK: NPL=2.5 & LLR=79.9 -> medium; NPL=2.5 & LLR=80.0 -> clean
        self.assertEqual(
            evaluate_stock_red_flags(*_synthetic_records(regime="BANK", npl=2.5, llr=80.0)),
            [],
        )
        rf03_med = evaluate_stock_red_flags(*_synthetic_records(regime="BANK", npl=2.5, llr=79.9))
        self.assertEqual([(r.rule_id, r.severity) for r in rf03_med], [("STK-RF03", "medium")])

        # STK-RF04 exact boundaries for SECURITIES: D/E=1.5 & ROE=8.0 -> clean; ROE=7.99 -> medium
        self.assertEqual(
            evaluate_stock_red_flags(*_synthetic_records(regime="SECURITIES", debt_to_equity=1.5, roe=8.0)),
            [],
        )
        rf04_med = evaluate_stock_red_flags(
            *_synthetic_records(regime="SECURITIES", debt_to_equity=1.5, roe=7.99)
        )
        self.assertEqual([(r.rule_id, r.severity) for r in rf04_med], [("STK-RF04", "medium")])

        # STK-RF05 medium branches: P/E > 40 with moderate ROE (<15%), and pe_to_benchmark > 1.6 with declining TTM profit
        rf05_mod = evaluate_stock_red_flags(*_synthetic_records(pe=42.0, roe=12.0))
        self.assertEqual([(r.rule_id, r.severity) for r in rf05_mod], [("STK-RF05", "medium")])
        rf05_bench = evaluate_stock_red_flags(
            *_synthetic_records(pe=22.0, roe=18.0, pe_to_benchmark=1.65, np_ttm_yoy=-5.0)
        )
        self.assertEqual([(r.rule_id, r.severity) for r in rf05_bench], [("STK-RF05", "medium")])

        # STK-RF06: 2 medium conditions combined escalate to high
        rf06_comb = evaluate_stock_red_flags(
            *_synthetic_records(garch_regime="ELEVATED", garch_ratio=1.26, beta=1.45, trend_regime="STRONG_DOWNTREND")
        )
        self.assertEqual([(r.rule_id, r.severity) for r in rf06_comb], [("STK-RF06", "high")])


class CashflowSuitabilityTests(unittest.TestCase):
    def test_cf01_blocks_insufficient_liquidity_or_negative_surplus(self):
        fd, sd, qd = _synthetic_records()

        # Case 1: invest > liquidity
        cf_over = PersonalCashflow(
            income=30_000_000,
            essential_spending=12_000_000,
            non_essential=4_000_000,
            repay=2_000_000,
            liquidity=50_000_000,
            invest=60_000_000,
        )
        res_over = assess_stock_suitability_from_records(
            fundamentals=fd, scorecard=sd, quant=qd,
            intended_investment_vnd=60_000_000,
            personal_cashflow=cf_over,
        )
        self.assertEqual(res_over["suitability_status"], "BLOCKED")
        self.assertIn("CF-01", {r["rule_id"] for r in res_over["cashflow_risk_flags"]})

        # Case 2: monthly_surplus <= 0
        cf_deficit = PersonalCashflow(
            income=15_000_000,
            essential_spending=12_000_000,
            non_essential=3_000_000,
            repay=2_000_000,
            liquidity=150_000_000,
            invest=10_000_000,
        )
        res_def = assess_stock_suitability_from_records(
            fundamentals=fd, scorecard=sd, quant=qd,
            intended_investment_vnd=10_000_000,
            personal_cashflow=cf_deficit,
        )
        self.assertEqual(res_def["suitability_status"], "BLOCKED")
        self.assertIn("CF-01", {r["rule_id"] for r in res_def["cashflow_risk_flags"]})
        self.assertEqual(res_def["sizing_recommendation"]["recommended_max_for_stock_vnd"], 0)

    def test_cf02_high_dti_with_volatile_stock(self):
        cf_high_dti = PersonalCashflow(
            income=30_000_000,
            essential_spending=6_000_000,
            non_essential=3_000_000,
            repay=13_000_000,  # DTI = 43.3%
            liquidity=200_000_000,
            invest=20_000_000,
        )
        # Volatile stock -> CF-02 high
        fd_v, sd_v, qd_v = _synthetic_records(risk_tier="HIGH", stability_score=38.0)
        res_v = assess_stock_suitability_from_records(
            fundamentals=fd_v, scorecard=sd_v, quant=qd_v,
            intended_investment_vnd=20_000_000,
            personal_cashflow=cf_high_dti,
        )
        self.assertIn("CF-02", {r["rule_id"] for r in res_v["cashflow_risk_flags"]})
        self.assertEqual(res_v["suitability_status"], "NOT_SUITABLE")

        # Stable low-risk stock -> CF-02 not triggered
        fd_s, sd_s, qd_s = _synthetic_records(risk_tier="LOW", stability_score=75.0)
        res_s = assess_stock_suitability_from_records(
            fundamentals=fd_s, scorecard=sd_s, quant=qd_s,
            intended_investment_vnd=20_000_000,
            personal_cashflow=cf_high_dti,
        )
        self.assertNotIn("CF-02", {r["rule_id"] for r in res_s["cashflow_risk_flags"]})

    def test_cf03_runway_below_3_months(self):
        fd, sd, qd = _synthetic_records()
        cf = PersonalCashflow(
            income=30_000_000,
            essential_spending=15_000_000,
            non_essential=3_000_000,
            repay=5_000_000,  # essential+repay = 20M
            liquidity=100_000_000,
            invest=50_000_000,  # remaining = 50M -> 2.5 months < 3.0
        )
        res = assess_stock_suitability_from_records(
            fundamentals=fd, scorecard=sd, quant=qd,
            intended_investment_vnd=50_000_000,
            personal_cashflow=cf,
        )
        self.assertIn("CF-03", {r["rule_id"] for r in res["cashflow_risk_flags"]})
        self.assertEqual(res["suitability_status"], "NOT_SUITABLE")

    def test_cf04_thin_buffer_differentiates_bluechip_vs_weak_stock(self):
        # essential+repay = 18M, liquidity = 126M, invest = 54M -> remaining = 72M = 4.0 months (3 <= 4 < 6)
        cf = PersonalCashflow(
            income=32_000_000,
            essential_spending=14_000_000,
            non_essential=4_000_000,
            repay=4_000_000,
            liquidity=126_000_000,
            invest=54_000_000,
        )
        # Bluechip -> CF-04 medium
        fd_ok, sd_ok, qd_ok = _synthetic_records(overall_score=82.0, stability_score=74.0, cvar_1m=-10.0, mc_cvar_1m=-10.0)
        res_ok = assess_stock_suitability_from_records(
            fundamentals=fd_ok, scorecard=sd_ok, quant=qd_ok,
            intended_investment_vnd=54_000_000,
            personal_cashflow=cf,
        )
        cf04_ok = [r for r in res_ok["cashflow_risk_flags"] if r["rule_id"] == "CF-04"]
        self.assertEqual(len(cf04_ok), 1)
        self.assertEqual(cf04_ok[0]["severity"], "medium")

        # Weak/volatile stock -> CF-04 high
        fd_wk, sd_wk, qd_wk = _synthetic_records(overall_score=48.0, stability_score=39.0)
        res_wk = assess_stock_suitability_from_records(
            fundamentals=fd_wk, scorecard=sd_wk, quant=qd_wk,
            intended_investment_vnd=54_000_000,
            personal_cashflow=cf,
        )
        cf04_wk = [r for r in res_wk["cashflow_risk_flags"] if r["rule_id"] == "CF-04"]
        self.assertEqual(len(cf04_wk), 1)
        self.assertEqual(cf04_wk[0]["severity"], "high")
        self.assertEqual(res_wk["suitability_status"], "NOT_SUITABLE")

    def test_cf05_concentration_cap_on_large_single_stock_bet(self):
        fd, sd, qd = _synthetic_records(overall_score=82.0, stability_score=74.0)
        # suggested_max = 300M - 108M = 192M; investing 120M (>50% & >=50M) -> CF-05
        cf = PersonalCashflow(
            income=45_000_000,
            essential_spending=15_000_000,
            non_essential=5_000_000,
            repay=3_000_000,
            liquidity=300_000_000,
            invest=120_000_000,
        )
        res = assess_stock_suitability_from_records(
            fundamentals=fd, scorecard=sd, quant=qd,
            intended_investment_vnd=120_000_000,
            personal_cashflow=cf,
        )
        self.assertIn("CF-05", {r["rule_id"] for r in res["cashflow_risk_flags"]})

    def test_cf06_double_shock_stress_test(self):
        # Moderate surplus (8M), high CVaR stock (-25%), 60M invest -> ~15M loss (~1.88 months surplus)
        fd, sd, qd = _synthetic_records(cvar_1m=-25.0, mc_cvar_1m=-23.0)
        cf = PersonalCashflow(
            income=28_000_000,
            essential_spending=14_000_000,
            non_essential=4_000_000,
            repay=2_000_000,  # monthly_surplus = 8M; at 30% income drop + 10% expense up -> stressed_surplus = -2.2M
            liquidity=100_000_000,
            invest=60_000_000,
        )
        res = assess_stock_suitability_from_records(
            fundamentals=fd, scorecard=sd, quant=qd,
            intended_investment_vnd=60_000_000,
            personal_cashflow=cf,
        )
        self.assertIn("CF-06", {r["rule_id"] for r in res["cashflow_risk_flags"]})
        self.assertEqual(res["suitability_status"], "NOT_SUITABLE")

    def test_guest_mode_without_personal_cashflow(self):
        res_vcb = assess_stock_suitability("VCB", 18_000_000)
        self.assertFalse(res_vcb["cashflow_checked"])
        self.assertIsNone(res_vcb["cashflow_analysis"])
        self.assertEqual(res_vcb["suitability_status"], "SUITABLE")
        self.assertTrue(res_vcb["order_reality"]["can_buy_board_lot"])
        self.assertGreater(res_vcb["stress_test_vnd"]["conservative_monthly_cvar_loss_vnd"], 0)

        # Guest buying VIC with 18M -> below 1 board lot -> CAUTION
        res_vic = assess_stock_suitability("VIC", 18_000_000)
        self.assertFalse(res_vic["order_reality"]["can_buy_board_lot"])
        self.assertEqual(res_vic["suitability_status"], "CAUTION")

    def test_proposal_demo_scenario_vcb_vs_nvl(self):
        # Demo profile: liquidity 126M, essential+repay 18M -> 6-month reserve = 108M, investable = 18M
        demo_profile = {
            "income": 32_000_000,
            "essential_spending": 14_000_000,
            "non_essential": 4_000_000,
            "repay": 4_000_000,
            "liquidity": 126_000_000,
        }

        # Turn 1: VCB 18M -> SUITABLE, 0 flags, 300 shares
        res_vcb = assess_stock_suitability("VCB", 18_000_000, personal_cashflow=demo_profile)
        self.assertEqual(res_vcb["suitability_status"], "SUITABLE")
        self.assertEqual(res_vcb["all_risk_flags"], [])
        self.assertEqual(res_vcb["cashflow_fit"]["post_investment_runway_months"], 6.0)
        self.assertEqual(res_vcb["order_reality"]["affordable_shares"], 300)
        self.assertEqual(res_vcb["sizing_recommendation"]["recommended_max_for_stock_vnd"], 18_000_000)

        # Turn 2: NVL 60M -> NOT_SUITABLE with both Stock & Cashflow shields firing
        res_nvl = assess_stock_suitability("NVL", 60_000_000, personal_cashflow=demo_profile)
        self.assertEqual(res_nvl["suitability_status"], "NOT_SUITABLE")
        stk_ids = {r["rule_id"] for r in res_nvl["stock_risk_flags"]}
        cf_ids = {r["rule_id"] for r in res_nvl["cashflow_risk_flags"]}
        self.assertIn("STK-RF02", stk_ids)
        self.assertIn("STK-RF06", stk_ids)
        self.assertIn("CF-04", cf_ids)
        self.assertIn("CF-05", cf_ids)
        self.assertLess(res_nvl["cashflow_fit"]["post_investment_runway_months"], 4.0)
        self.assertEqual(res_nvl["sizing_recommendation"]["stock_allocation_cap_ratio"], 0.20)
        self.assertEqual(res_nvl["sizing_recommendation"]["recommended_max_for_stock_vnd"], 3_600_000)

    def test_all_50_vn50_symbols_run_cleanly(self):
        demo_profile = PersonalCashflow(
            income=32_000_000,
            essential_spending=14_000_000,
            non_essential=4_000_000,
            repay=4_000_000,
            liquidity=126_000_000,
            invest=18_000_000,
        )
        valid_statuses = {"SUITABLE", "CAUTION", "NOT_SUITABLE", "BLOCKED"}
        for sym in VN50_SYMBOLS:
            res = assess_stock_suitability(sym, 18_000_000, personal_cashflow=demo_profile)
            self.assertIn(res["suitability_status"], valid_statuses, sym)
            self.assertEqual(res["symbol"], sym)
            self.assertIn("order_reality", res)
            self.assertIn("cashflow_fit", res)
            self.assertIn("sizing_recommendation", res)

            # Verify exact board-lot arithmetic invariant for every VN50 stock
            ord_real = res["order_reality"]
            price = ord_real["close_price_vnd"]
            lots = ord_real["affordable_board_lots"]
            self.assertEqual(ord_real["affordable_shares"], lots * 100, sym)
            self.assertEqual(
                ord_real["estimated_total_cost_vnd"] + ord_real["unallocated_cash_vnd"],
                18_000_000,
                sym,
            )
            # Next board lot (lots + 1) must cost strictly more than 18,000,000 VND
            next_val = int(round((lots + 1) * 100 * price))
            next_fee = int((next_val * 0.0015) if (next_val * 0.0015).is_integer() else int(next_val * 0.0015) + 1)
            self.assertGreater(next_val + next_fee, 18_000_000, sym)

    def test_allocation_cap_tiers_and_verdict_escalation_matrix(self):
        cf_safe = PersonalCashflow(
            income=40_000_000,
            essential_spending=12_000_000,
            non_essential=4_000_000,
            repay=3_000_000,  # essential+repay = 15M -> 6M reserve = 90M -> suggested_max = 110M
            liquidity=200_000_000,
            invest=15_000_000,
        )

        # Tier 1 (100% cap): overall >= 68, stability >= 55, 0 flags -> SUITABLE
        fd1, sd1, qd1 = _synthetic_records(overall_score=75.0, stability_score=65.0)
        r1 = assess_stock_suitability_from_records(
            fundamentals=fd1, scorecard=sd1, quant=qd1,
            intended_investment_vnd=15_000_000, personal_cashflow=cf_safe,
        )
        self.assertEqual(r1["sizing_recommendation"]["stock_allocation_cap_ratio"], 1.0)
        self.assertEqual(r1["sizing_recommendation"]["recommended_max_for_stock_vnd"], 110_000_000)
        self.assertEqual(r1["suitability_status"], "SUITABLE")

        # Tier 2 (60% cap): overall in [55, 68) or 1 medium flag -> CAUTION when flag or over cap
        fd2, sd2, qd2 = _synthetic_records(overall_score=62.0, stability_score=65.0)
        r2 = assess_stock_suitability_from_records(
            fundamentals=fd2, scorecard=sd2, quant=qd2,
            intended_investment_vnd=80_000_000, personal_cashflow=cf_safe,
        )
        self.assertEqual(r2["sizing_recommendation"]["stock_allocation_cap_ratio"], 0.60)
        self.assertEqual(r2["sizing_recommendation"]["recommended_max_for_stock_vnd"], 66_000_000)
        self.assertEqual(r2["suitability_status"], "CAUTION")

        # Tier 3 (20% cap): 1 high stock flag with strong overall_score (>=55) -> 20% cap, CAUTION if within cap
        fd3, sd3, qd3 = _synthetic_records(overall_score=72.0, stability_score=60.0, pe=45.0, roe=5.0)
        r3 = assess_stock_suitability_from_records(
            fundamentals=fd3, scorecard=sd3, quant=qd3,
            intended_investment_vnd=15_000_000, personal_cashflow=cf_safe,
        )
        self.assertEqual(r3["sizing_recommendation"]["stock_allocation_cap_ratio"], 0.20)
        self.assertEqual(r3["sizing_recommendation"]["recommended_max_for_stock_vnd"], 22_000_000)
        self.assertEqual(r3["suitability_status"], "CAUTION")

        # Tier 4 (0% cap): overall < 40 or >=2 high stock flags -> recommended_max = 0, NOT_SUITABLE
        fd4, sd4, qd4 = _synthetic_records(overall_score=35.0, stability_score=60.0)
        r4 = assess_stock_suitability_from_records(
            fundamentals=fd4, scorecard=sd4, quant=qd4,
            intended_investment_vnd=10_000_000, personal_cashflow=cf_safe,
        )
        self.assertEqual(r4["sizing_recommendation"]["stock_allocation_cap_ratio"], 0.0)
        self.assertEqual(r4["sizing_recommendation"]["recommended_max_for_stock_vnd"], 0)
        self.assertEqual(r4["suitability_status"], "NOT_SUITABLE")


if __name__ == "__main__":
    unittest.main()

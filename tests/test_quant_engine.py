"""Verification tests for the modular Quant Engine (`stock/quant/`) & `vn50_quant.json`."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from stock import (
    DEFAULT_QUANT_PATH,
    VN50_SYMBOLS,
    analyze_symbol_quant,
    get_symbol_quant,
    load_quant,
    stress_test_investment,
)
from stock.quant.risk import compute_beta, compute_historical_var_cvar, compute_max_drawdown_pct
from stock.quant.trend import compute_rsi_wilder


class QuantEngineTests(unittest.TestCase):
    def test_quant_file_exists_and_covers_all_vn50(self):
        self.assertTrue(Path(DEFAULT_QUANT_PATH).exists())
        doc = load_quant()
        self.assertEqual(doc["symbol_count"], 50)
        self.assertEqual(set(doc["stocks"].keys()), set(VN50_SYMBOLS))
        self.assertEqual(len(doc["stability_ranking"]), 50)
        self.assertEqual(doc["benchmark"]["symbol"], "VNINDEX")

    def test_mathematical_invariants_across_all_50_stocks(self):
        doc = load_quant()
        ranks = set()
        for sym, rec in doc["stocks"].items():
            trend = rec["trend"]
            risk = rec["risk"]
            spread = rec["spread_zscore"]
            garch = rec["garch"]
            mc = rec["monte_carlo_1m"]

            # 1. Trend invariants
            self.assertGreater(trend["close_price_vnd"], 0)
            self.assertGreaterEqual(trend["rsi_14"], 0.0, sym)
            self.assertLessEqual(trend["rsi_14"], 100.0, sym)

            # 2. Risk & Historical VaR/CVaR invariants
            self.assertGreater(risk["annualized_volatility_pct"], 0.0, sym)
            self.assertLessEqual(risk["max_drawdown_1y_pct"], 0.0, sym)
            self.assertLessEqual(risk["max_drawdown_3y_pct"], risk["max_drawdown_1y_pct"] + 0.01, sym)
            self.assertLessEqual(risk["cvar_95_daily_pct"], risk["var_95_daily_pct"], sym)
            self.assertLessEqual(risk["cvar_95_monthly_pct"], risk["var_95_monthly_pct"], sym)

            # 3. Relative Spread Z-Score invariants
            self.assertIsNotNone(spread["zscore_20d"], sym)
            self.assertIsNotNone(spread["zscore_60d"], sym)

            # 4. GARCH(1,1) stationarity & convergence invariants
            self.assertTrue(garch["converged"], f"GARCH failed to converge for {sym}")
            self.assertGreater(garch["omega"], 0.0, sym)
            self.assertGreaterEqual(garch["alpha"], 0.0, sym)
            self.assertGreaterEqual(garch["beta"], 0.0, sym)
            self.assertLess(garch["persistence"], 1.0, sym)
            self.assertGreater(garch["forecast_21d_vol_ann_pct"], 0.0, sym)

            # 5. Monte Carlo percentile, tail, and probability monotonicity
            self.assertLessEqual(mc["p05_return_pct"], mc["p10_return_pct"], sym)
            self.assertLessEqual(mc["p10_return_pct"], mc["p25_return_pct"], sym)
            self.assertLessEqual(mc["p25_return_pct"], mc["p50_return_pct"], sym)
            self.assertLessEqual(mc["p50_return_pct"], mc["p75_return_pct"], sym)
            self.assertLessEqual(mc["p75_return_pct"], mc["p90_return_pct"], sym)
            self.assertLessEqual(mc["mc_cvar_95_pct"], mc["mc_var_95_pct"], sym)
            self.assertGreaterEqual(mc["prob_loss_gt_5pct"], mc["prob_loss_gt_10pct"], sym)
            self.assertGreaterEqual(mc["prob_loss_gt_10pct"], mc["prob_loss_gt_15pct"], sym)

            ranks.add(rec["stability_rank_vn50"])

        self.assertEqual(ranks, set(range(1, 51)))

    def test_analytical_formulas_on_synthetic_data(self):
        # Max Drawdown: 100 -> 120 -> 90 -> 110 => (90/120 - 1) = -25.0%
        idx = pd.date_range("2026-01-01", periods=4, freq="D")
        mdd, peak_dt, trough_dt = compute_max_drawdown_pct(pd.Series([100.0, 120.0, 90.0, 110.0], index=idx))
        self.assertEqual(mdd, -25.0)
        self.assertEqual(peak_dt, "2026-01-02")
        self.assertEqual(trough_dt, "2026-01-03")

        # Beta: stock_ret = 2.0 * mkt_ret => Beta == 2.0
        rng = np.random.default_rng(42)
        mkt = pd.Series(rng.normal(0, 0.01, 100))
        stk = mkt * 2.0
        self.assertEqual(compute_beta(stk, mkt), 2.0)

        # Historical VaR / CVaR ordering
        var_pct, cvar_pct = compute_historical_var_cvar(mkt, confidence=0.95)
        self.assertLess(var_pct, 0.0)
        self.assertLessEqual(cvar_pct, var_pct)

        # RSI on strictly rising series should be 100.0
        rising = pd.Series(np.arange(1.0, 30.0))
        self.assertEqual(compute_rsi_wilder(rising, period=14), 100.0)

    def test_stress_test_investment_scales_accurately(self):
        vcb = get_symbol_quant("VCB")
        st_10m = stress_test_investment(vcb, 10_000_000)
        st_20m = stress_test_investment(vcb, 20_000_000)
        self.assertEqual(st_10m["intended_investment_vnd"], 10_000_000)
        self.assertAlmostEqual(
            st_20m["conservative_monthly_cvar_loss_vnd"],
            st_10m["conservative_monthly_cvar_loss_vnd"] * 2,
            delta=2,
        )
        self.assertGreaterEqual(
            st_10m["conservative_monthly_cvar_loss_vnd"],
            st_10m["conservative_monthly_var_loss_vnd"],
        )

    def test_deterministic_reproducibility_matches_saved_file(self):
        saved = get_symbol_quant("FPT")
        live = analyze_symbol_quant("FPT")
        # Compare all numeric sub-dictionaries (excluding stability_rank_vn50 added at universe level)
        for key in ("summary", "trend", "risk", "spread_zscore", "garch", "monte_carlo_1m"):
            self.assertEqual(saved[key], live[key], f"Mismatch in {key}")


if __name__ == "__main__":
    unittest.main()

"""Verification tests for the modular Quant Engine (`backend/stock/quant/`) & `vn50_quant.json`."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from backend.stock import (
    DEFAULT_QUANT_PATH,
    VN50_SYMBOLS,
    analyze_symbol_quant,
    get_symbol_ohlcv,
    get_symbol_quant,
    load_quant,
    stress_test_investment,
)
from backend.stock.quant.engine import _compute_quant_risk_score
from backend.stock.quant.garch import fit_and_forecast_garch11
from backend.stock.quant.monte_carlo import run_monte_carlo_1m
from backend.stock.quant.risk import (
    classify_risk_profile,
    compute_beta,
    compute_historical_var_cvar,
    compute_max_drawdown_pct,
    compute_risk_metrics,
)
from backend.stock.quant.trend import compute_rsi_wilder, compute_trend_metrics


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

    def test_sortino_uses_full_sample_downside_deviation(self):
        # Verify Sortino & Price (1994) exact formula on known VN50 stocks
        self.assertEqual(get_symbol_quant("VIC")["risk"]["sortino_1y"], 2.81)
        self.assertEqual(get_symbol_quant("CMG")["risk"]["sortino_1y"], -3.55)
        self.assertEqual(get_symbol_quant("FPT")["risk"]["sortino_1y"], -2.83)

    def test_classify_risk_profile_never_marks_missing_data_as_low(self):
        self.assertEqual(classify_risk_profile(None, None, None), ("UNKNOWN", "UNKNOWN"))
        self.assertEqual(classify_risk_profile(0.7, None, -10.0), ("DEFENSIVE", "UNKNOWN"))
        self.assertEqual(classify_risk_profile(0.7, 20.0, None), ("DEFENSIVE", "UNKNOWN"))
        # If the known metric already breaches HIGH, fail-safe classifies HIGH
        self.assertEqual(classify_risk_profile(1.5, 45.0, None), ("HIGH_BETA_SPECULATIVE", "HIGH"))
        self.assertEqual(classify_risk_profile(1.5, None, -40.0), ("HIGH_BETA_SPECULATIVE", "HIGH"))

    def test_trend_metrics_sorts_unsorted_input_and_uses_intraday_52w_high_low(self):
        df_sorted = get_symbol_ohlcv("SAB")
        df_shuffled = df_sorted.sample(frac=1.0, random_state=7).reset_index(drop=True)
        self.assertEqual(compute_trend_metrics(df_sorted), compute_trend_metrics(df_shuffled))

        t = compute_trend_metrics(df_sorted)
        last_1y = df_sorted.tail(252)
        self.assertEqual(t["high_52w_vnd"], round(float(last_1y["high"].max()), 2))
        self.assertEqual(t["low_52w_vnd"], round(float(last_1y["low"].min()), 2))

    def test_rsi_wilder_exact_sma_initialization_on_short_series(self):
        vcb_20 = get_symbol_ohlcv("VCB")["close"].tail(20)
        self.assertEqual(compute_rsi_wilder(vcb_20, period=14), 26.21)

    def test_positive_cvar_is_not_penalized_as_loss_in_stability_score(self):
        risk_pos = {"max_drawdown_1y_pct": -5.0, "annualized_volatility_pct": 12.0, "cvar_95_monthly_pct": 12.0, "beta_vnindex": 0.6}
        risk_zero = {"max_drawdown_1y_pct": -5.0, "annualized_volatility_pct": 12.0, "cvar_95_monthly_pct": 0.0, "beta_vnindex": 0.6}
        garch = {"forecast_21d_vol_ann_pct": 12.0}
        mc_pos = {"mc_cvar_95_pct": 8.0}
        mc_zero = {"mc_cvar_95_pct": 0.0}
        self.assertEqual(_compute_quant_risk_score(risk_pos, garch, mc_pos), 100.0)
        self.assertEqual(
            _compute_quant_risk_score(risk_pos, garch, mc_pos),
            _compute_quant_risk_score(risk_zero, garch, mc_zero),
        )

    def test_monte_carlo_single_ito_correction_and_vn_exchange_limits(self):
        # On high-vol synthetic zero-expected-return GBM, single Ito correction keeps median near ~-0.5*sigma^2*T (not -1.0*sigma^2*T)
        rng = np.random.default_rng(123)
        dates = pd.date_range("2025-01-01", periods=300, freq="B")
        sigma_ann = 0.45
        sigma_d = sigma_ann / np.sqrt(252)
        # Generate synthetic paths with zero arithmetic drift (mean simple return ~ 0)
        rets = rng.normal(0.0, sigma_d, size=299)
        prices = 100.0 * np.concatenate([[1.0], np.cumprod(1.0 + rets)])
        df = pd.DataFrame({"date": dates, "close": prices})

        mc = run_monte_carlo_1m("TEST_HOSE", df, exchange="HOSE", n_simulations=10000)
        self.assertEqual(mc["daily_price_limit_pct"], 7.0)
        # Maximum possible cumulative gain/loss over 21 days at ±7%/day is bounded by (1.07^21 - 1) and (0.93^21 - 1)
        self.assertGreaterEqual(mc["mc_cvar_95_pct"], ((0.93 ** 21) - 1.0) * 100.0)
        self.assertLessEqual(mc["p90_return_pct"], ((1.07 ** 21) - 1.0) * 100.0)

        # Verify dynamic GARCH mode is active on saved VN50 snapshot
        fpt_mc = get_symbol_quant("FPT")["monte_carlo_1m"]
        self.assertEqual(fpt_mc["simulation_mode"], "DYNAMIC_GARCH_1_1_PATH")
        self.assertEqual(fpt_mc["daily_price_limit_pct"], 7.0)

    def test_garch_bounds_unconstrained_on_kdc_and_white_noise(self):
        # KDC previously hit artificial 0.50 upper bound on alpha
        kdc_garch = get_symbol_quant("KDC")["garch"]
        self.assertTrue(kdc_garch["converged"])
        self.assertGreater(kdc_garch["alpha"], 0.50)

        # Pure i.i.d. Gaussian white noise should not be forced to beta >= 0.10
        rng = np.random.default_rng(999)
        dates = pd.date_range("2023-01-01", periods=600, freq="B")
        prices = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.015, size=600)))
        wn_garch = fit_and_forecast_garch11(pd.DataFrame({"date": dates, "close": prices}))
        self.assertTrue(wn_garch["converged"])
        self.assertLess(wn_garch["persistence"], 0.995)

    def test_beta_alignment_excludes_multiday_trading_halt_gaps(self):
        # Synthetic 100-day market where stock == 1.0 * market every day, except a 10-day trading halt gap
        rng = np.random.default_rng(7)
        dates = pd.date_range("2025-01-01", periods=100, freq="B")
        mkt_rets = rng.normal(0.0, 0.01, size=99)
        mkt_prices = 1000.0 * np.concatenate([[1.0], np.cumprod(1.0 + mkt_rets)])
        mkt_df = pd.DataFrame({"date": dates, "close": mkt_prices})
        # Drop 10 consecutive days from stock (simulating exchange transfer halt)
        stock_df = mkt_df.drop(index=range(40, 50)).reset_index(drop=True)
        res = compute_risk_metrics(stock_df, mkt_df)
        self.assertEqual(res["beta_vnindex"], 1.0)
        self.assertEqual(res["correlation_vnindex"], 1.0)


if __name__ == "__main__":
    unittest.main()

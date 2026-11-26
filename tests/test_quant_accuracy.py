"""Comprehensive accuracy verification tests for the Stock Quant module (`backend/stock/quant/`).

Covers:
    1. Exact analytical / closed-form verification on synthetic ground-truth data
       (Trend, Risk, Spread Z-Score, GARCH(1,1), Monte Carlo, Stress Test, Stability Score).
    2. Statistical accuracy verification:
       - GARCH(1,1) MLE parameter recovery on simulated GARCH(1,1) series
       - Monte Carlo convergence to closed-form Black-Scholes GBM quantiles & CVaR
       - Dynamic GARCH(1,1) 21-day path fat-tail & VN exchange price limit enforcement
       - Out-of-sample 1-month VaR 95% backtest on real VN50 data
    3. Independent cross-validation across all 50 VN50 stocks (`vn50_ohlcv.parquet` vs `vn50_quant.json`),
       including canonical Sortino & Price (1994), intraday 52W High/Low, and Wilder RSI.
    4. Regression coverage for previously identified accuracy defects (all verified fixed).
"""

from __future__ import annotations

import math
import unittest

import numpy as np
import pandas as pd
from scipy.stats import norm

from backend.stock.loader import load_ohlcv, load_quant
from backend.stock.quant.engine import _compute_quant_risk_score, analyze_symbol_quant
from backend.stock.quant.garch import (
    _garch_variance_path,
    _neg_log_likelihood,
    fit_and_forecast_garch11,
)
from backend.stock.quant.monte_carlo import run_monte_carlo_1m, stress_test_investment
from backend.stock.quant.risk import (
    TRADING_DAYS_PER_YEAR,
    classify_risk_profile,
    compute_beta,
    compute_historical_var_cvar,
    compute_max_drawdown_pct,
    compute_risk_metrics,
)
from backend.stock.quant.spread_zscore import (
    classify_spread_signal,
    compute_relative_spread_zscore,
)
from backend.stock.quant.trend import (
    classify_trend_regime,
    compute_period_return_pct,
    compute_rsi_wilder,
    compute_trend_metrics,
)


def _make_ohlcv(
    closes: list[float] | np.ndarray,
    volumes: list[float] | np.ndarray | None = None,
    start: str = "2024-01-01",
) -> pd.DataFrame:
    """Build a synthetic daily OHLCV DataFrame from a close price sequence."""
    close_arr = np.asarray(closes, dtype=float)
    n = len(close_arr)
    vol_arr = np.full(n, 1_000_000.0) if volumes is None else np.asarray(volumes, dtype=float)
    dates = pd.bdate_range(start=start, periods=n)
    return pd.DataFrame(
        {
            "date": dates,
            "open": close_arr,
            "high": close_arr * 1.01,
            "low": close_arr * 0.99,
            "close": close_arr,
            "volume": vol_arr,
        }
    )


def _canonical_rsi_wilder(close: pd.Series, period: int = 14) -> float | None:
    """Independent reference implementation of J. Welles Wilder's 1978 RSI (SMA seed + Wilder smoothing)."""
    if len(close) < period + 1:
        return None
    delta = np.diff(close.to_numpy(dtype=float))
    gains = np.maximum(delta, 0.0)
    losses = np.maximum(-delta, 0.0)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - 100.0 / (1.0 + rs), 2)


class TrendAccuracyTests(unittest.TestCase):
    """Accuracy tests for `backend/stock/quant/trend.py`."""

    def test_period_return_exact_formula_and_boundaries(self):
        # Need lookback + 1 bars to compute lookback-day return
        s21 = pd.Series([100.0] * 21)
        self.assertIsNone(compute_period_return_pct(s21, 21))

        s22 = pd.Series([100.0] + [105.0] * 20 + [125.0])
        self.assertEqual(compute_period_return_pct(s22, 21), 25.0)

        # Decline by 20%
        s_down = pd.Series([50.0] + [45.0] * 20 + [40.0])
        self.assertEqual(compute_period_return_pct(s_down, 21), -20.0)

        # Zero / negative start price safely returns None
        self.assertIsNone(compute_period_return_pct(pd.Series([0.0, 10.0]), 1))
        self.assertIsNone(compute_period_return_pct(pd.Series([-5.0, 10.0]), 1))

    def test_sma_ma_gaps_volume_ratios_and_52w_exact(self):
        # 260 sessions: close increases linearly by +100 VND/session from 10,000 to 35,900
        closes = [10_000.0 + 100.0 * i for i in range(260)]
        volumes = [1_000_000.0] * 255 + [2_000_000.0] * 4 + [4_000_000.0]
        df = _make_ohlcv(closes, volumes)

        res = compute_trend_metrics(df)
        last_close = 35_900.0
        exp_ma20 = round(float(np.mean(closes[-20:])), 2)
        exp_ma50 = round(float(np.mean(closes[-50:])), 2)
        exp_ma200 = round(float(np.mean(closes[-200:])), 2)

        self.assertEqual(res["close_price_vnd"], last_close)
        self.assertEqual(res["ma20_vnd"], exp_ma20)
        self.assertEqual(res["ma50_vnd"], exp_ma50)
        self.assertEqual(res["ma200_vnd"], exp_ma200)
        self.assertEqual(res["ma20_gap_pct"], round((last_close / exp_ma20 - 1.0) * 100.0, 2))
        self.assertEqual(res["ma50_gap_pct"], round((last_close / exp_ma50 - 1.0) * 100.0, 2))
        self.assertEqual(res["ma200_gap_pct"], round((last_close / exp_ma200 - 1.0) * 100.0, 2))

        # Exact returns
        self.assertEqual(res["return_1m_pct"], round((closes[-1] / closes[-22] - 1.0) * 100.0, 2))
        self.assertEqual(res["return_3m_pct"], round((closes[-1] / closes[-64] - 1.0) * 100.0, 2))
        self.assertEqual(res["return_1y_pct"], round((closes[-1] / closes[-253] - 1.0) * 100.0, 2))

        # Volume ratios: last 20 vols = 15*1M + 4*2M + 1*4M = 27M => ma20 = 1.35M
        # last 5 vols = 4*2M + 1*4M = 12M => avg 5d = 2.4M
        self.assertEqual(res["volume_last"], 4_000_000)
        self.assertEqual(res["volume_ma20"], 1_350_000)
        self.assertEqual(res["volume_vs_ma20"], round(4_000_000 / 1_350_000, 2))
        self.assertEqual(res["volume_5d_vs_ma20"], round(2_400_000 / 1_350_000, 2))

        # 52w high/low uses intraday high/low columns (high = close * 1.01, low = close * 0.99)
        exp_high_52w = round(35_900.0 * 1.01, 2)
        exp_low_52w = round(closes[-252] * 0.99, 2)
        self.assertEqual(res["high_52w_vnd"], exp_high_52w)
        self.assertEqual(res["low_52w_vnd"], exp_low_52w)
        self.assertEqual(res["distance_from_52w_high_pct"], round((last_close / exp_high_52w - 1.0) * 100.0, 2))
        self.assertEqual(res["trend_regime"], "STRONG_UPTREND")
        self.assertEqual(res["rsi_14"], 100.0)
        self.assertEqual(res["rsi_zone"], "OVERBOUGHT")

        # Fallback to close when high/low columns are omitted
        res_close_only = compute_trend_metrics(df[["date", "close", "volume"]])
        self.assertEqual(res_close_only["high_52w_vnd"], 35_900.0)
        self.assertEqual(res_close_only["low_52w_vnd"], closes[-252])
        self.assertEqual(res_close_only["distance_from_52w_high_pct"], 0.0)

    def test_classify_trend_regime_all_branches(self):
        self.assertEqual(classify_trend_regime(120, 110, 100, 90), "STRONG_UPTREND")
        self.assertEqual(classify_trend_regime(120, 125, 110, 100), "UPTREND")
        self.assertEqual(classify_trend_regime(80, 90, 100, 110), "STRONG_DOWNTREND")
        self.assertEqual(classify_trend_regime(80, 75, 100, 110), "DOWNTREND")
        self.assertEqual(classify_trend_regime(105, 102, 100, 110), "RECOVERY")
        self.assertEqual(classify_trend_regime(105, 108, 110, 100), "PULLBACK")
        self.assertEqual(classify_trend_regime(100, 100, 100, 100), "SIDEWAYS")
        self.assertEqual(classify_trend_regime(100, 95, 90, None), "SIDEWAYS")

    def test_rsi_wilder_extremes_symmetry_and_long_series_accuracy(self):
        # Insufficient length
        self.assertIsNone(compute_rsi_wilder(pd.Series([100.0] * 14), period=14))
        # Flat series -> 50.0
        self.assertEqual(compute_rsi_wilder(pd.Series([100.0] * 30), period=14), 50.0)
        # Strictly rising -> 100.0
        self.assertEqual(compute_rsi_wilder(pd.Series(np.arange(1.0, 30.0)), period=14), 100.0)
        # Strictly falling -> 0.0
        self.assertEqual(compute_rsi_wilder(pd.Series(np.arange(30.0, 1.0, -1.0)), period=14), 0.0)

        # Long alternating +1/-1 series must converge close to 50.0
        alt = [100.0 + (1.0 if i % 2 == 0 else 0.0) for i in range(400)]
        rsi_alt = compute_rsi_wilder(pd.Series(alt), period=14)
        self.assertAlmostEqual(rsi_alt, 50.0, delta=2.0)

        # Cross-check against canonical Wilder RSI across all 50 VN50 stocks (799 bars)
        df = load_ohlcv()
        q = load_quant()
        for sym in q["stocks"]:
            s_close = df[df["symbol"] == sym].sort_values("date")["close"].astype(float)
            expected_rsi = _canonical_rsi_wilder(s_close, period=14)
            actual_rsi = compute_rsi_wilder(s_close, period=14)
            self.assertAlmostEqual(actual_rsi, expected_rsi, delta=0.01, msg=f"RSI mismatch for {sym}")

    def test_rsi_wilder_short_window_matches_canonical_sma_seed(self):
        """Verify Wilder RSI uses exact SMA(period) initialization on short windows (15–30 bars)."""
        prices = [100.0, 110.0] + [110.0 - i for i in range(1, 14)]  # 15 points, 14 deltas
        series = pd.Series(prices)
        expected = _canonical_rsi_wilder(series, period=14)  # 43.48
        actual = compute_rsi_wilder(series, period=14)
        self.assertAlmostEqual(actual, expected, delta=0.01)

    def test_compute_trend_metrics_invariant_to_unsorted_input(self):
        """Verify compute_trend_metrics sorts by `date` regardless of input row order."""
        closes = [10_000.0 + 150.0 * i for i in range(260)]
        df_asc = _make_ohlcv(closes)
        df_desc = df_asc.iloc[::-1].reset_index(drop=True)
        self.assertEqual(compute_trend_metrics(df_asc), compute_trend_metrics(df_desc))


class RiskAccuracyTests(unittest.TestCase):
    """Accuracy tests for `backend/stock/quant/risk.py`."""

    def test_max_drawdown_exact_multiple_peaks_and_edge_cases(self):
        self.assertEqual(compute_max_drawdown_pct(pd.Series([100.0])), (None, None, None))

        # Strictly rising -> MDD = 0.0%
        idx_up = pd.date_range("2026-01-01", periods=5, freq="D")
        mdd, _, _ = compute_max_drawdown_pct(pd.Series([10, 20, 30, 40, 50], index=idx_up))
        self.assertEqual(mdd, 0.0)

        # Two drawdowns: first 100 -> 60 (-40%), then rally to 200 -> 150 (-25%).
        # Deepest MDD must be -40% from peak 2026-01-01 to trough 2026-01-02 (NOT from global peak 200!).
        idx = pd.date_range("2026-01-01", periods=5, freq="D")
        s = pd.Series([100.0, 60.0, 200.0, 150.0, 180.0], index=idx)
        mdd, peak_dt, trough_dt = compute_max_drawdown_pct(s)
        self.assertEqual(mdd, -40.0)
        self.assertEqual(peak_dt, "2026-01-01")
        self.assertEqual(trough_dt, "2026-01-02")

    def test_beta_and_correlation_analytical_capm(self):
        rng = np.random.default_rng(7)
        mkt_ret = pd.Series(rng.normal(0.0005, 0.012, 200))

        # Exact CAPM: R_s = alpha + beta * R_m; alpha must not affect Beta
        for true_beta in (-0.8, 0.0, 0.5, 1.0, 1.5, 2.3):
            stk_ret = 0.002 + true_beta * mkt_ret
            self.assertAlmostEqual(compute_beta(stk_ret, mkt_ret), true_beta, places=2)

        # Fewer than 30 aligned observations -> None
        self.assertIsNone(compute_beta(mkt_ret.iloc[:29], mkt_ret.iloc[:29]))

        # Zero-variance market -> None
        self.assertIsNone(compute_beta(mkt_ret, pd.Series(np.zeros(200))))

        # Real VNINDEX vs VNINDEX must have Beta == 1.0 and Correlation == 1.0
        df = load_ohlcv()
        mkt_df = df[df["symbol"] == "VNINDEX"].sort_values("date")
        mkt_risk = compute_risk_metrics(mkt_df, mkt_df)
        self.assertEqual(mkt_risk["beta_vnindex"], 1.0)
        self.assertEqual(mkt_risk["correlation_vnindex"], 1.0)

    def test_volatility_and_sharpe_exact_closed_form(self):
        # Deterministic 253-bar price series with alternating +1.5% / -0.5% daily returns
        rets = np.array([0.015 if i % 2 == 0 else -0.005 for i in range(252)], dtype=float)
        prices = np.concatenate([[10_000.0], 10_000.0 * np.cumprod(1.0 + rets)])
        stk_df = _make_ohlcv(prices)
        mkt_df = _make_ohlcv(prices)

        rf = 0.045
        res = compute_risk_metrics(stk_df, mkt_df, risk_free_rate=rf)

        expected_vol = round(float(np.std(rets, ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0), 2)
        excess = rets - (rf / TRADING_DAYS_PER_YEAR)
        expected_sharpe = round(
            float((np.mean(excess) / np.std(rets, ddof=1)) * math.sqrt(TRADING_DAYS_PER_YEAR)),
            2,
        )

        self.assertEqual(res["annualized_volatility_pct"], expected_vol)
        self.assertEqual(res["sharpe_1y"], expected_sharpe)

        # Higher risk-free rate strictly lowers Sharpe Ratio
        res_rf0 = compute_risk_metrics(stk_df, mkt_df, risk_free_rate=0.0)
        res_rf10 = compute_risk_metrics(stk_df, mkt_df, risk_free_rate=0.10)
        self.assertGreater(res_rf0["sharpe_1y"], res["sharpe_1y"])
        self.assertGreater(res["sharpe_1y"], res_rf10["sharpe_1y"])

    def test_historical_var_cvar_exact_percentiles_and_tail_mean(self):
        # Too few observations -> (None, None)
        self.assertEqual(compute_historical_var_cvar(pd.Series(np.zeros(19))), (None, None))

        # 100 exact linearly spaced returns: -0.50, -0.49, ..., +0.49
        returns = pd.Series(np.linspace(-0.50, 0.49, 100))
        var_pct, cvar_pct = compute_historical_var_cvar(returns, confidence=0.95)

        exp_var = float(np.percentile(returns, 5.0))
        exp_cvar = float(returns[returns <= exp_var].mean())
        self.assertEqual(var_pct, round(exp_var * 100.0, 2))
        self.assertEqual(cvar_pct, round(exp_cvar * 100.0, 2))
        self.assertLessEqual(cvar_pct, var_pct)

        # Higher confidence (99%) must produce deeper (more negative) VaR and CVaR than 95%
        var_99, cvar_99 = compute_historical_var_cvar(returns, confidence=0.99)
        self.assertLess(var_99, var_pct)
        self.assertLess(cvar_99, cvar_pct)

    def test_classify_risk_profile_exact_thresholds(self):
        self.assertEqual(classify_risk_profile(None, 20.0, -10.0), ("UNKNOWN", "LOW"))
        self.assertEqual(classify_risk_profile(0.79, 25.9, -21.9), ("DEFENSIVE", "LOW"))
        self.assertEqual(classify_risk_profile(0.80, 26.0, -10.0), ("MARKET_LIKE", "MEDIUM"))
        self.assertEqual(classify_risk_profile(1.20, 15.0, -22.0), ("MARKET_LIKE", "MEDIUM"))
        self.assertEqual(classify_risk_profile(1.21, 40.0, -10.0), ("HIGH_BETA_SPECULATIVE", "HIGH"))
        self.assertEqual(classify_risk_profile(0.50, 10.0, -35.0), ("DEFENSIVE", "HIGH"))

    def test_sortino_ratio_canonical_downside_deviation(self):
        """Verify Sortino & Price (1994) divides squared downside excess by total sample N."""
        rf = 0.0
        rets = np.array([0.01] * 242 + [-0.005] * 10, dtype=float)
        prices = np.concatenate([[10_000.0], 10_000.0 * np.cumprod(1.0 + rets)])
        df = _make_ohlcv(prices)

        res = compute_risk_metrics(df, df, risk_free_rate=rf)
        canonical_dd = float(np.sqrt(np.mean(np.square(np.minimum(rets, 0.0)))))
        canonical_sortino = round(float((np.mean(rets) / canonical_dd) * math.sqrt(TRADING_DAYS_PER_YEAR)), 2)

        self.assertAlmostEqual(res["sortino_1y"], canonical_sortino, delta=0.01)

    def test_classify_risk_profile_missing_vol_and_mdd_fail_safe(self):
        """Missing vol or mdd must never be classified as LOW (UNKNOWN or fail-safe HIGH)."""
        self.assertEqual(classify_risk_profile(None, None, None), ("UNKNOWN", "UNKNOWN"))
        self.assertEqual(classify_risk_profile(0.6, None, -15.0), ("DEFENSIVE", "UNKNOWN"))
        self.assertEqual(classify_risk_profile(0.6, 20.0, None), ("DEFENSIVE", "UNKNOWN"))
        self.assertEqual(classify_risk_profile(1.4, 42.0, None), ("HIGH_BETA_SPECULATIVE", "HIGH"))
        self.assertEqual(classify_risk_profile(1.4, None, -36.0), ("HIGH_BETA_SPECULATIVE", "HIGH"))


class SpreadZScoreAccuracyTests(unittest.TestCase):
    """Accuracy tests for `backend/stock/quant/spread_zscore.py`."""

    def test_spread_zscore_exact_algebra_and_scale_invariance(self):
        # 80 days of market + stock with known sinusoidal relative log-spread
        t = np.arange(80, dtype=float)
        mkt_close = 1200.0 * np.exp(0.001 * t)
        log_rel = 0.05 * np.sin(t / 5.0)
        stk_close = mkt_close * np.exp(log_rel)

        stk_df = _make_ohlcv(stk_close)
        mkt_df = _make_ohlcv(mkt_close)
        res = compute_relative_spread_zscore(stk_df, mkt_df)

        # Manual ground truth for 20D and 60D Z-score
        s = np.log(stk_close) - np.log(mkt_close)
        exp_z20 = round(float((s[-1] - np.mean(s[-20:])) / np.std(s[-20:], ddof=1)), 2)
        exp_z60 = round(float((s[-1] - np.mean(s[-60:])) / np.std(s[-60:], ddof=1)), 2)
        exp_rel20 = round(
            float(((stk_close[-1] / stk_close[-21] - 1.0) - (mkt_close[-1] / mkt_close[-21] - 1.0)) * 100.0),
            2,
        )
        exp_rel60 = round(
            float(((stk_close[-1] / stk_close[-61] - 1.0) - (mkt_close[-1] / mkt_close[-61] - 1.0)) * 100.0),
            2,
        )

        self.assertEqual(res["zscore_20d"], exp_z20)
        self.assertEqual(res["zscore_60d"], exp_z60)
        self.assertEqual(res["relative_return_20d_pct"], exp_rel20)
        self.assertEqual(res["relative_return_60d_pct"], exp_rel60)

        # Scale invariance: multiplying stock price by 42.5x (unit/split invariance) changes NOTHING
        res_scaled = compute_relative_spread_zscore(_make_ohlcv(stk_close * 42.5), mkt_df)
        self.assertEqual(res_scaled, res)

    def test_spread_overextended_oversold_and_inline_detection(self):
        mkt_close = np.full(70, 1200.0)
        # Constant ratio -> Z == 0.0, IN_LINE_WITH_MARKET
        res_flat = compute_relative_spread_zscore(_make_ohlcv(mkt_close * 20.0), _make_ohlcv(mkt_close))
        self.assertEqual(res_flat["zscore_20d"], 0.0)
        self.assertEqual(res_flat["zscore_60d"], 0.0)
        self.assertEqual(res_flat["signal"], "IN_LINE_WITH_MARKET")

        # Sudden +30% breakout on final day -> OVEREXTENDED_ABOVE_MARKET
        stk_spike = mkt_close * 20.0
        stk_spike[-1] *= 1.30
        res_up = compute_relative_spread_zscore(_make_ohlcv(stk_spike), _make_ohlcv(mkt_close))
        self.assertGreaterEqual(res_up["zscore_20d"], 2.0)
        self.assertEqual(res_up["signal"], "OVEREXTENDED_ABOVE_MARKET")

        # Sudden -25% crash on final day -> OVERSOLD_BELOW_MARKET
        stk_drop = mkt_close * 20.0
        stk_drop[-1] *= 0.75
        res_dn = compute_relative_spread_zscore(_make_ohlcv(stk_drop), _make_ohlcv(mkt_close))
        self.assertLessEqual(res_dn["zscore_20d"], -2.0)
        self.assertEqual(res_dn["signal"], "OVERSOLD_BELOW_MARKET")

    def test_classify_spread_signal_all_branches_and_short_series(self):
        self.assertEqual(classify_spread_signal(None, None), "UNKNOWN")
        self.assertEqual(classify_spread_signal(2.0, 0.0), "OVEREXTENDED_ABOVE_MARKET")
        self.assertEqual(classify_spread_signal(-2.0, 0.5), "OVERSOLD_BELOW_MARKET")
        self.assertEqual(classify_spread_signal(1.5, 1.3), "OUTPERFORMING")
        self.assertEqual(classify_spread_signal(-1.5, -1.3), "UNDERPERFORMING")
        self.assertEqual(classify_spread_signal(1.5, 0.5), "IN_LINE_WITH_MARKET")
        self.assertEqual(classify_spread_signal(0.3, -0.4), "IN_LINE_WITH_MARKET")

        # Fewer than 25 aligned dates -> UNKNOWN
        short_df = _make_ohlcv(np.full(24, 10_000.0))
        res_short = compute_relative_spread_zscore(short_df, short_df)
        self.assertEqual(res_short["signal"], "UNKNOWN")
        self.assertIsNone(res_short["zscore_20d"])


class GarchAccuracyTests(unittest.TestCase):
    """Accuracy tests for `backend/stock/quant/garch.py`."""

    def test_garch_variance_recursion_and_neg_log_likelihood_exact(self):
        eps = np.array([1.0, -2.0, 0.5, 1.5], dtype=float)
        omega, alpha, beta, init_var = 0.1, 0.15, 0.80, 1.2

        # Manual step-by-step recursion
        v0 = init_var
        v1 = omega + alpha * (1.0**2) + beta * v0
        v2 = omega + alpha * ((-2.0) ** 2) + beta * v1
        v3 = omega + alpha * (0.5**2) + beta * v2
        expected_vars = np.array([v0, v1, v2, v3])

        actual_vars = _garch_variance_path(eps, omega, alpha, beta, init_var)
        np.testing.assert_allclose(actual_vars, expected_vars, rtol=1e-12, atol=1e-12)

        # Manual Negative Gaussian Log-Likelihood
        expected_nll = float(0.5 * np.sum(np.log(expected_vars) + (eps**2) / expected_vars))
        actual_nll = _neg_log_likelihood(np.array([omega, alpha, beta]), eps, init_var)
        self.assertAlmostEqual(actual_nll, expected_nll, places=12)

        # Infeasible parameters must trigger smooth quadratic barrier (>= 1e6 and strictly increasing with violation)
        p_omega_small = _neg_log_likelihood(np.array([0.0, 0.1, 0.8]), eps, init_var)
        p_omega_big = _neg_log_likelihood(np.array([-0.1, 0.1, 0.8]), eps, init_var)
        self.assertGreaterEqual(p_omega_small, 1e6)
        self.assertGreater(p_omega_big, p_omega_small)

        p_alpha_small = _neg_log_likelihood(np.array([0.1, -0.01, 0.8]), eps, init_var)
        p_alpha_big = _neg_log_likelihood(np.array([0.1, -0.05, 0.8]), eps, init_var)
        self.assertGreaterEqual(p_alpha_small, 1e6)
        self.assertGreater(p_alpha_big, p_alpha_small)

        p_pers_small = _neg_log_likelihood(np.array([0.1, 0.2, 0.8]), eps, init_var)
        p_pers_big = _neg_log_likelihood(np.array([0.1, 0.3, 0.8]), eps, init_var)
        self.assertGreaterEqual(p_pers_small, 1e6)
        self.assertGreater(p_pers_big, p_pers_small)

    def test_garch_mle_recovers_true_parameters_on_synthetic_data(self):
        # Generate a 3,000-bar synthetic GARCH(1,1) path with known ground truth
        rng = np.random.default_rng(12345)
        n = 3000
        true_omega, true_alpha, true_beta = 0.08, 0.10, 0.85
        true_persistence = true_alpha + true_beta
        true_lr_var = true_omega / (1.0 - true_persistence)
        true_lr_vol_ann = math.sqrt(true_lr_var * TRADING_DAYS_PER_YEAR)

        z = rng.standard_normal(n)
        eps = np.zeros(n)
        var = np.zeros(n)
        var[0] = true_lr_var
        for t in range(n):
            if t > 0:
                var[t] = true_omega + true_alpha * (eps[t - 1] ** 2) + true_beta * var[t - 1]
            eps[t] = math.sqrt(var[t]) * z[t]

        prices = np.concatenate([[100.0], 100.0 * np.exp(np.cumsum(eps / 100.0))])
        df_syn = _make_ohlcv(prices)

        res = fit_and_forecast_garch11(df_syn)
        self.assertTrue(res["converged"])
        self.assertAlmostEqual(res["alpha"], true_alpha, delta=0.03)
        self.assertAlmostEqual(res["beta"], true_beta, delta=0.05)
        self.assertAlmostEqual(res["persistence"], true_persistence, delta=0.03)
        self.assertAlmostEqual(res["long_run_vol_ann_pct"], true_lr_vol_ann, delta=1.5)

    def test_garch_multistep_mean_reversion_and_regime_detection(self):
        # Real FPT series: verify forecast_21d_vol lies strictly between forecast_1d_vol and long_run_vol
        # (mathematical consequence of mean-reverting stationary GARCH(1,1)!)
        df = load_ohlcv()
        for sym in ("VCB", "FPT", "HPG", "SSI", "VIC"):
            sub = df[df["symbol"] == sym].sort_values("date")
            g = fit_and_forecast_garch11(sub)
            lo = min(g["forecast_1d_vol_ann_pct"], g["long_run_vol_ann_pct"])
            hi = max(g["forecast_1d_vol_ann_pct"], g["long_run_vol_ann_pct"])
            self.assertGreaterEqual(g["forecast_21d_vol_ann_pct"], lo - 0.02, sym)
            self.assertLessEqual(g["forecast_21d_vol_ann_pct"], hi + 0.02, sym)
            self.assertAlmostEqual(
                g["vol_regime_ratio"],
                round(g["forecast_21d_vol_ann_pct"] / g["long_run_vol_ann_pct"], 2),
                delta=0.02,
                msg=sym,
            )

        # Synthetic series ending in an extreme shock cluster -> ELEVATED regime
        rng = np.random.default_rng(99)
        calm_rets = rng.normal(0.0, 0.008, 480)
        shock_rets = np.array([-0.06, 0.05, -0.065, -0.055, 0.06, -0.07] * 3)
        all_rets = np.concatenate([calm_rets, shock_rets])
        prices = np.concatenate([[20_000.0], 20_000.0 * np.exp(np.cumsum(all_rets))])
        g_shock = fit_and_forecast_garch11(_make_ohlcv(prices))
        self.assertEqual(g_shock["vol_regime"], "ELEVATED")
        self.assertGreaterEqual(g_shock["vol_regime_ratio"], 1.25)

    def test_garch_edge_cases_and_row_order_invariance(self):
        # Fewer than 60 bars -> UNKNOWN
        g_short = fit_and_forecast_garch11(_make_ohlcv(np.full(59, 10_000.0)))
        self.assertFalse(g_short["converged"])
        self.assertEqual(g_short["vol_regime"], "UNKNOWN")
        self.assertIsNone(g_short["forecast_21d_vol_ann_pct"])

        # Completely flat series -> safe fallback, no NaN
        g_flat = fit_and_forecast_garch11(_make_ohlcv(np.full(100, 10_000.0)))
        self.assertFalse(g_flat["converged"])
        self.assertTrue(math.isfinite(g_flat["forecast_21d_vol_ann_pct"]))

        # Unsorted input produces identical result
        df = load_ohlcv()
        vcb_asc = df[df["symbol"] == "VCB"].sort_values("date")
        vcb_desc = vcb_asc.iloc[::-1].reset_index(drop=True)
        self.assertEqual(fit_and_forecast_garch11(vcb_asc), fit_and_forecast_garch11(vcb_desc))


class MonteCarloAndStressTestAccuracyTests(unittest.TestCase):
    """Accuracy tests for `backend/stock/quant/monte_carlo.py`."""

    def test_monte_carlo_converges_to_analytical_gbm_quantiles_and_cvar(self):
        # Constant price history => raw_mu_ann == 0 => shrunk_mu_ann == 0 exactly.
        # Large df=1000 approaches Gaussian GBM where exact closed-form quantiles & CVaR exist.
        sigma_ann = 0.30
        horizon = 21
        T = horizon / TRADING_DAYS_PER_YEAR
        df_flat = _make_ohlcv(np.full(300, 50_000.0))

        mc = run_monte_carlo_1m(
            "ANALYTICAL_CHECK",
            df_flat,
            garch_forecast_vol_ann_pct=sigma_ann * 100.0,
            horizon_days=horizon,
            n_simulations=100_000,
            student_t_df=1000,
        )

        self.assertEqual(mc["vol_source"], "GARCH_1_1_21D")
        self.assertEqual(mc["input_vol_ann_pct"], 30.0)
        self.assertEqual(mc["assumed_annual_drift_pct"], 0.0)

        for label, q in (("p05", 0.05), ("p10", 0.10), ("p25", 0.25), ("p50", 0.50), ("p75", 0.75), ("p90", 0.90)):
            theo_pct = (math.exp(-0.5 * sigma_ann**2 * T + sigma_ann * math.sqrt(T) * norm.ppf(q)) - 1.0) * 100.0
            self.assertAlmostEqual(mc[f"{label}_return_pct"], theo_pct, delta=0.20, msg=f"Quantile {label}")

        # Exact closed-form lognormal Expected Shortfall (CVaR 95%)
        z05 = float(norm.ppf(0.05))
        theo_cvar_pct = (float(norm.cdf(z05 - sigma_ann * math.sqrt(T))) / 0.05 - 1.0) * 100.0
        self.assertAlmostEqual(mc["mc_cvar_95_pct"], theo_cvar_pct, delta=0.25)

        # Exact closed-form loss probabilities P(S_T/S_0 - 1 < -L)
        for loss_thresh, key in ((0.05, "prob_loss_gt_5pct"), (0.10, "prob_loss_gt_10pct"), (0.15, "prob_loss_gt_15pct")):
            log_thresh = math.log(1.0 - loss_thresh)
            z_cut = (log_thresh + 0.5 * sigma_ann**2 * T) / (sigma_ann * math.sqrt(T))
            theo_prob = float(norm.cdf(z_cut) * 100.0)
            self.assertAlmostEqual(mc[key], theo_prob, delta=0.5, msg=key)

    def test_student_t_produces_heavier_tail_loss_than_gaussian(self):
        # At horizon_days=1 (before 21-day i.i.d. CLT averages away excess kurtosis 3/21 = 0.14),
        # unit-variance Student-t(df=6) must have strictly deeper CVaR95 than Gaussian (df=1000).
        df_flat = _make_ohlcv(np.full(300, 50_000.0))
        mc_fat = run_monte_carlo_1m(
            "TAIL_TEST",
            df_flat,
            garch_forecast_vol_ann_pct=35.0,
            horizon_days=1,
            n_simulations=100_000,
            student_t_df=6,
        )
        mc_norm = run_monte_carlo_1m(
            "TAIL_TEST",
            df_flat,
            garch_forecast_vol_ann_pct=35.0,
            horizon_days=1,
            n_simulations=100_000,
            student_t_df=1000,
        )
        # Same volatility & median, but Student-t(df=6) has strictly deeper 1-day tail CVaR95
        self.assertLess(mc_fat["mc_cvar_95_pct"], mc_norm["mc_cvar_95_pct"] - 0.2)

    def test_shrunk_drift_clipping_and_historical_vol_fallback(self):
        # Huge +200% rally over 252 days -> raw_mu_ann ~ +110% -> 30% shrunk = +33% -> clipped at +12.0%
        rally = 10_000.0 * np.exp(np.linspace(0.0, math.log(3.0), 260))
        mc_up = run_monte_carlo_1m("RALLY", _make_ohlcv(rally), garch_forecast_vol_ann_pct=None, n_simulations=2000)
        self.assertEqual(mc_up["assumed_annual_drift_pct"], 12.0)
        self.assertEqual(mc_up["vol_source"], "HISTORICAL_1Y")

        # Huge -80% crash over 252 days -> clipped at -10.0%
        crash = 10_000.0 * np.exp(np.linspace(0.0, math.log(0.2), 260))
        mc_dn = run_monte_carlo_1m("CRASH", _make_ohlcv(crash), garch_forecast_vol_ann_pct=25.0, n_simulations=2000)
        self.assertEqual(mc_dn["assumed_annual_drift_pct"], -10.0)
        self.assertEqual(mc_dn["vol_source"], "GARCH_1_1_21D")

        # Insufficient history (< 30 bars) -> UNAVAILABLE
        mc_short = run_monte_carlo_1m("SHORT", _make_ohlcv(np.full(29, 10_000.0)))
        self.assertEqual(mc_short["vol_source"], "UNAVAILABLE")
        self.assertIsNone(mc_short["mc_var_95_pct"])

    def test_monte_carlo_sampling_precision_across_seeds(self):
        df = load_ohlcv()
        fpt = df[df["symbol"] == "FPT"].sort_values("date")
        vars_95 = [
            run_monte_carlo_1m(f"FPT_S{i}", fpt, garch_forecast_vol_ann_pct=30.0, n_simulations=5000)["mc_var_95_pct"]
            for i in range(15)
        ]
        # Seed-to-seed standard deviation at N=5000 should remain tightly bounded (< 0.5 pct pts)
        self.assertLess(float(np.std(vars_95)), 0.5)

    def test_stress_test_investment_exact_vnd_arithmetic_and_edge_cases(self):
        record = {
            "symbol": "TEST",
            "risk": {
                "var_95_monthly_pct": -12.5,
                "cvar_95_monthly_pct": -18.2,
                "max_drawdown_1y_pct": -25.0,
            },
            "monte_carlo_1m": {
                "mc_var_95_pct": -14.0,
                "mc_cvar_95_pct": -17.5,
                "prob_loss_gt_10pct": 11.3,
            },
        }
        st = stress_test_investment(record, 100_000_000)
        self.assertEqual(st["intended_investment_vnd"], 100_000_000)
        self.assertEqual(st["historical_monthly_var_95_loss_vnd"], 12_500_000)
        self.assertEqual(st["historical_monthly_cvar_95_loss_vnd"], 18_200_000)
        self.assertEqual(st["monte_carlo_monthly_var_95_loss_vnd"], 14_000_000)
        self.assertEqual(st["monte_carlo_monthly_cvar_95_loss_vnd"], 17_500_000)
        self.assertEqual(st["conservative_monthly_var_loss_vnd"], 14_000_000)
        self.assertEqual(st["conservative_monthly_cvar_loss_vnd"], 18_200_000)
        self.assertEqual(st["historical_worst_1y_drawdown_loss_vnd"], 25_000_000)
        self.assertEqual(st["prob_loss_gt_10pct_in_1m"], 11.3)

        # Positive VaR/CVaR (gain even in worst 5%) must map to 0 VND loss, never negative
        pos_rec = {"symbol": "POS", "risk": {"var_95_monthly_pct": 3.5}, "monte_carlo_1m": {"mc_var_95_pct": 2.0}}
        st_pos = stress_test_investment(pos_rec, 50_000_000)
        self.assertEqual(st_pos["historical_monthly_var_95_loss_vnd"], 0)
        self.assertEqual(st_pos["conservative_monthly_var_loss_vnd"], 0)

        # Negative investment clamped to 0
        st_neg = stress_test_investment(record, -10_000_000)
        self.assertEqual(st_neg["intended_investment_vnd"], 0)
        self.assertEqual(st_neg["conservative_monthly_cvar_loss_vnd"], 0)

    def test_monte_carlo_no_double_ito_drift_bias_on_high_vol_zero_drift_stock(self):
        """Verify arithmetic drift is estimated from simple returns (no double -0.5*sigma^2 subtraction)."""
        rets = np.array([0.031 if i % 2 == 0 else -0.031 for i in range(252)], dtype=float)
        prices = np.concatenate([[20_000.0], 20_000.0 * np.cumprod(1.0 + rets)])
        mc = run_monte_carlo_1m("ZERO_DRIFT", _make_ohlcv(prices), n_simulations=10_000)
        self.assertAlmostEqual(mc["assumed_annual_drift_pct"], 0.0, delta=0.1)

    def test_dynamic_garch_path_preserves_21d_fat_tails_and_exchange_limits(self):
        """Dynamic GARCH(1,1) path simulation must preserve heavier 21-day tails than constant-vol GBM
        and respect HOSE (±7%), HNX (±10%), UPCOM (±15%) daily price limits.
        """
        df = load_ohlcv()
        vic = df[df["symbol"] == "VIC"].sort_values("date")
        g_vic = fit_and_forecast_garch11(vic)

        mc_dyn = run_monte_carlo_1m("VIC", vic, garch_params=g_vic, exchange="HOSE", n_simulations=20_000)
        mc_const = run_monte_carlo_1m(
            "VIC",
            vic,
            garch_forecast_vol_ann_pct=g_vic["forecast_21d_vol_ann_pct"],
            exchange="HOSE",
            n_simulations=20_000,
        )
        self.assertEqual(mc_dyn["simulation_mode"], "DYNAMIC_GARCH_1_1_PATH")
        self.assertEqual(mc_const["simulation_mode"], "CONSTANT_VOL_GBM")
        self.assertEqual(mc_dyn["daily_price_limit_pct"], 7.0)
        # Dynamic volatility clustering yields strictly deeper 21-day tail loss (CVaR95)
        self.assertLess(mc_dyn["mc_cvar_95_pct"], mc_const["mc_cvar_95_pct"] - 0.3)

        # Verify exchange daily limit metadata & theoretical 21-day cap for HNX & UPCOM
        pvs = df[df["symbol"] == "PVS"].sort_values("date")
        qns = df[df["symbol"] == "QNS"].sort_values("date")
        mc_hnx = run_monte_carlo_1m("PVS", pvs, garch_params=fit_and_forecast_garch11(pvs), exchange="HNX", n_simulations=3000)
        mc_upcom = run_monte_carlo_1m("QNS", qns, garch_params=fit_and_forecast_garch11(qns), exchange="UPCOM", n_simulations=3000)
        self.assertEqual(mc_hnx["daily_price_limit_pct"], 10.0)
        self.assertEqual(mc_upcom["daily_price_limit_pct"], 15.0)
        self.assertGreaterEqual(mc_hnx["mc_cvar_95_pct"], ((0.90**21) - 1.0) * 100.0)
        self.assertGreaterEqual(mc_upcom["mc_cvar_95_pct"], ((0.85**21) - 1.0) * 100.0)


class EngineAndVN50CrossValidationTests(unittest.TestCase):
    """End-to-end accuracy & independent cross-validation across all 50 VN50 stocks."""

    def test_quant_stability_score_exact_linear_interpolation(self):
        # Best boundary -> 100.0
        best = _compute_quant_risk_score(
            {"max_drawdown_1y_pct": -5.0, "cvar_95_monthly_pct": -5.0, "beta_vnindex": 0.50},
            {"forecast_21d_vol_ann_pct": 10.0},
            {"mc_cvar_95_pct": -6.0},
        )
        self.assertEqual(best, 100.0)

        # Worst boundary -> 0.0
        worst = _compute_quant_risk_score(
            {"max_drawdown_1y_pct": -60.0, "cvar_95_monthly_pct": -40.0, "beta_vnindex": 1.80},
            {"forecast_21d_vol_ann_pct": 60.0},
            {"mc_cvar_95_pct": -38.0},
        )
        self.assertEqual(worst, 0.0)

        # Exact midpoints of all 4 components -> 50.0
        # MDD mid=(10+50)/2=30, Vol mid=(15+55)/2=35, CVaR mid=(8+35)/2=21.5, Beta mid=(0.80+1.60)/2=1.20
        mid = _compute_quant_risk_score(
            {"max_drawdown_1y_pct": -30.0, "cvar_95_monthly_pct": -21.5, "beta_vnindex": 1.20},
            {"forecast_21d_vol_ann_pct": 35.0},
            {"mc_cvar_95_pct": -20.0},
        )
        self.assertEqual(mid, 50.0)

        # All missing -> neutral 50.0
        self.assertEqual(_compute_quant_risk_score({}, {}, {}), 50.0)

    def test_quant_stability_score_positive_cvar_not_penalized_as_loss(self):
        """Positive CVaR (gain even in worst 5% months) must be treated as 0% loss, not penalized."""
        score = _compute_quant_risk_score(
            {"max_drawdown_1y_pct": 0.0, "cvar_95_monthly_pct": 35.0, "beta_vnindex": 0.50},
            {"forecast_21d_vol_ann_pct": 10.0},
            {"mc_cvar_95_pct": 30.0},
        )
        self.assertEqual(score, 100.0)

    def test_cross_check_all_50_vn50_stocks_against_independent_formulas(self):
        """Independently recompute core Trend, Risk, and Spread Z-Score metrics from raw
        `vn50_ohlcv.parquet` and assert exact match against `vn50_quant.json` for all 50 tickers.
        """
        df = load_ohlcv()
        q = load_quant()
        mkt_s = df[df["symbol"] == "VNINDEX"].set_index("date")["close"].astype(float).sort_index()
        mkt_ret_all = mkt_s.pct_change().dropna()

        for sym, rec in q["stocks"].items():
            sub = df[df["symbol"] == sym].sort_values("date")
            close = sub["close"].astype(float).to_numpy()
            close_s = sub.set_index("date")["close"].astype(float).sort_index()

            # 1. Trend cross-check
            self.assertEqual(rec["trend"]["close_price_vnd"], round(float(close[-1]), 2), sym)
            self.assertEqual(rec["trend"]["return_1m_pct"], round(float((close[-1] / close[-22] - 1.0) * 100.0), 2), sym)
            self.assertEqual(rec["trend"]["return_3m_pct"], round(float((close[-1] / close[-64] - 1.0) * 100.0), 2), sym)
            self.assertEqual(rec["trend"]["return_1y_pct"], round(float((close[-1] / close[-253] - 1.0) * 100.0), 2), sym)
            self.assertEqual(rec["trend"]["ma20_vnd"], round(float(np.mean(close[-20:])), 2), sym)
            self.assertEqual(rec["trend"]["ma50_vnd"], round(float(np.mean(close[-50:])), 2), sym)
            self.assertEqual(rec["trend"]["ma200_vnd"], round(float(np.mean(close[-200:])), 2), sym)
            self.assertEqual(rec["trend"]["high_52w_vnd"], round(float(sub["high"].tail(252).max()), 2), sym)
            self.assertEqual(rec["trend"]["low_52w_vnd"], round(float(sub["low"].tail(252).min()), 2), sym)

            # 2. Risk cross-check (1Y volatility, 1Y MDD, Beta, Correlation, Sharpe, Sortino, Daily VaR/CVaR)
            s_1y = close_s.tail(253)
            r_1y = s_1y.pct_change().dropna()
            exp_vol = round(float(r_1y.std(ddof=1) * math.sqrt(252) * 100.0), 2)
            self.assertEqual(rec["risk"]["annualized_volatility_pct"], exp_vol, sym)

            dd_1y = (s_1y / s_1y.cummax()) - 1.0
            self.assertEqual(rec["risk"]["max_drawdown_1y_pct"], round(float(dd_1y.min() * 100.0), 2), sym)

            aligned_ret = pd.concat([r_1y.rename("s"), mkt_ret_all.rename("m")], axis=1, sort=True).dropna()
            exp_beta = round(float(aligned_ret["s"].cov(aligned_ret["m"]) / aligned_ret["m"].var(ddof=1)), 2)
            exp_corr = round(float(aligned_ret["s"].corr(aligned_ret["m"])), 2)
            self.assertEqual(rec["risk"]["beta_vnindex"], exp_beta, sym)
            self.assertEqual(rec["risk"]["correlation_vnindex"], exp_corr, sym)

            excess = r_1y - (0.045 / 252.0)
            exp_sharpe = round(float((excess.mean() / r_1y.std(ddof=1)) * math.sqrt(252)), 2)
            self.assertEqual(rec["risk"]["sharpe_1y"], exp_sharpe, sym)

            # Canonical Sortino & Price (1994) using full-sample N denominator
            dd_canon = float(np.sqrt(np.mean(np.square(np.minimum(excess.to_numpy(dtype=float), 0.0)))))
            exp_sortino = round(float((excess.mean() / dd_canon) * math.sqrt(252)), 2)
            self.assertEqual(rec["risk"]["sortino_1y"], exp_sortino, sym)

            r_all = close_s.pct_change().dropna().to_numpy(dtype=float)
            v95 = float(np.percentile(r_all, 5.0))
            cv95 = float(r_all[r_all <= v95].mean())
            self.assertEqual(rec["risk"]["var_95_daily_pct"], round(v95 * 100.0, 2), sym)
            self.assertEqual(rec["risk"]["cvar_95_daily_pct"], round(cv95 * 100.0, 2), sym)

            # 3. Spread Z-Score cross-check
            aligned_px = pd.concat([close_s.rename("s"), mkt_s.rename("m")], axis=1, sort=True).dropna()
            log_sp = (np.log(aligned_px["s"]) - np.log(aligned_px["m"])).to_numpy(dtype=float)
            exp_z20 = round(float((log_sp[-1] - np.mean(log_sp[-20:])) / np.std(log_sp[-20:], ddof=1)), 2)
            exp_z60 = round(float((log_sp[-1] - np.mean(log_sp[-60:])) / np.std(log_sp[-60:], ddof=1)), 2)
            self.assertEqual(rec["spread_zscore"]["zscore_20d"], exp_z20, sym)
            self.assertEqual(rec["spread_zscore"]["zscore_60d"], exp_z60, sym)

            # 4. Summary consistency check against submodules
            summary = rec["summary"]
            self.assertEqual(summary["close_price_vnd"], rec["trend"]["close_price_vnd"], sym)
            self.assertEqual(summary["garch_forecast_21d_vol_pct"], rec["garch"]["forecast_21d_vol_ann_pct"], sym)
            self.assertEqual(summary["mc_var_95_monthly_pct"], rec["monte_carlo_1m"]["mc_var_95_pct"], sym)
            self.assertEqual(summary["mc_cvar_95_monthly_pct"], rec["monte_carlo_1m"]["mc_cvar_95_pct"], sym)
            self.assertEqual(summary["spread_zscore_20d"], rec["spread_zscore"]["zscore_20d"], sym)

        # 5. Stability ranking strictly ordered by (-quant_stability_score, symbol)
        ranking = q["stability_ranking"]
        keys = [(-row["quant_stability_score"], row["symbol"]) for row in ranking]
        self.assertEqual(keys, sorted(keys))

    def test_out_of_sample_var95_calibration_backtest(self):
        """Out-of-sample 1M VaR 95% empirical backtest across 15 diverse VN50 stocks.

        Train on first 550 trading sessions, evaluate non-overlapping 21-session forward returns
        on the held-out ~249 sessions (~165 stock-months). Exceedance rate should stay well-calibrated
        near nominal 5% (acceptable empirical band [1%, 15%]).
        """
        df = load_ohlcv()
        sample_symbols = (
            "VCB", "ACB", "FPT", "VIC", "VHM", "MWG", "VNM", "HPG",
            "DGC", "GAS", "SSI", "VJC", "REE", "VHC", "DHG",
        )
        exceed_mc = 0
        total_months = 0
        for sym in sample_symbols:
            sub = df[df["symbol"] == sym].sort_values("date").reset_index(drop=True)
            train = sub.iloc[:550]
            test = sub.iloc[550:]
            g = fit_and_forecast_garch11(train)
            mc = run_monte_carlo_1m(
                sym,
                train,
                garch_params=g,
                exchange="HOSE",
                n_simulations=3000,
            )
            test_close = test["close"].to_numpy(dtype=float)
            for k in range(0, len(test_close) - 21, 21):
                fwd_1m_pct = (test_close[k + 21] / test_close[k] - 1.0) * 100.0
                if fwd_1m_pct < mc["mc_var_95_pct"]:
                    exceed_mc += 1
                total_months += 1

        self.assertGreaterEqual(total_months, 150)
        exceed_rate = exceed_mc / total_months
        self.assertGreaterEqual(exceed_rate, 0.01, f"MC VaR95 overly conservative: {exceed_rate:.2%}")
        self.assertLessEqual(exceed_rate, 0.15, f"MC VaR95 underestimating tail risk: {exceed_rate:.2%}")

    def test_invalid_symbol_raises_key_error(self):
        with self.assertRaises(KeyError):
            analyze_symbol_quant("NOT_IN_VN50")


if __name__ == "__main__":
    unittest.main()

import unittest
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from math import expm1, log1p, sqrt

import numpy as np

from backend.gold.garch import GoldGarchForecast, GoldGarchParameters, GoldGarchResult
from backend.gold.historical import measure_gold_horizon_risk, summarize_gold_market
from backend.gold.monte_carlo import simulate_gold_risk
from backend.gold.prices import GoldPriceFeed, load_gold_price_series


FEED = GoldPriceFeed("SJC", "VN", "test", "VND", "luong")


def quotes(rows):
    csv = "date,buy_price,sell_price\n" + "\n".join(
        f"{date(2024, 1, 1) + timedelta(days=index)},{buy},{sell}"
        for index, (buy, sell) in enumerate(rows)
    )
    return load_gold_price_series(StringIO(csv), FEED)


class GoldHistoryTests(unittest.TestCase):
    def test_horizon_uses_entry_ask_and_exit_bid(self):
        series = quotes([(98, 100), (88, 90), (108, 110), (78, 80)])
        risk = measure_gold_horizon_risk(series, 2, 0.5)
        self.assertEqual(risk.sample_count, 2)
        self.assertEqual(risk.non_overlapping_sample_count, 1)
        self.assertEqual(risk.quote_var, Decimal("-0.1"))
        self.assertEqual(risk.quote_cvar, Decimal(10) / 90)
        self.assertEqual(risk.after_spread_var, Decimal("-0.08"))
        self.assertEqual(risk.after_spread_cvar, Decimal(12) / 90)
        self.assertEqual(risk.status, "limited_tail_data")

    def test_flat_ask_still_has_exit_cost(self):
        series = quotes([(98, 100)] * 101)
        risk = measure_gold_horizon_risk(series, 1, 0.95)
        self.assertEqual(risk.status, "ok")
        self.assertEqual(risk.quote_cvar, 0)
        self.assertEqual(risk.after_spread_cvar, Decimal("0.02"))
        self.assertIsNone(summarize_gold_market(series).relative_spread_z_score_20)

    def test_horizon_without_observations(self):
        risk = measure_gold_horizon_risk(quotes([(98, 100)] * 2), 2, 0.95)
        self.assertEqual(risk.status, "insufficient_data")
        self.assertIsNone(risk.after_spread_var)

    def test_market_summary_uses_prior_spreads_and_latest_drawdown(self):
        series = quotes([(98, 100), (99, 100)] * 126 + [(75, 80)])
        summary = summarize_gold_market(series)
        self.assertEqual(summary.spread_ratio, Decimal("0.0625"))
        self.assertEqual(summary.return_21, Decimal("-0.2"))
        self.assertEqual(summary.max_drawdown_252, Decimal("-0.2"))
        self.assertGreater(summary.relative_spread_z_score_20, 8)
        self.assertGreater(summary.relative_spread_z_score_60, 8)


class GoldSimulationTests(unittest.TestCase):
    def test_dynamic_garch_uses_realized_shock_for_second_step(self):
        initial_variance = 0.01
        fit = GoldGarchResult(
            "ok", 100,
            (GoldGarchForecast(1, initial_variance, 0.1), GoldGarchForecast(2, 0.01, 0.1)),
            GoldGarchParameters(0.001, 0.3, 0.6),
        )
        seed = 51
        rng = np.random.default_rng(seed)
        first, second = rng.standard_normal(2)
        first_log_variance = log1p(initial_variance)
        first_return = first * sqrt(first_log_variance) - first_log_variance / 2
        second_variance = 0.001 + 0.3 * expm1(first_return) ** 2 + 0.6 * initial_variance
        second_log_variance = log1p(second_variance)
        second_return = second * sqrt(second_log_variance) - second_log_variance / 2
        result = simulate_gold_risk(
            fit, horizon=2, simulations=1, confidence_level=0.95, seed=seed, exit_spread_ratio=0.02,
        )
        self.assertEqual(result.method, "monte_carlo_dynamic_garch_lognormal")
        self.assertAlmostEqual(float(result.var), -expm1(first_return + second_return))
        self.assertEqual(result.after_spread_var, Decimal("0.02") + Decimal("0.98") * result.var)

    def test_constant_quote_loses_exactly_the_exit_spread(self):
        fit = GoldGarchResult("ok", 100, (GoldGarchForecast(1, 0.0, 0.0),))
        settings = dict(horizon=1, simulations=20, confidence_level=0.95, seed=-1, exit_spread_ratio=0.02)
        result = simulate_gold_risk(fit, **settings)
        self.assertEqual(result, simulate_gold_risk(fit, **settings))
        self.assertEqual(result.var, 0)
        self.assertEqual(result.after_spread_cvar, Decimal("0.02"))
        self.assertEqual(result.probability_of_loss_after_spread, 1)

    def test_invalid_garch_returns_explicit_status(self):
        fit = GoldGarchResult(
            "ok", 100, (GoldGarchForecast(1, 0.01, 0.1),), GoldGarchParameters(0.0, 0.6, 0.6),
        )
        result = simulate_gold_risk(fit, horizon=1, simulations=20, confidence_level=0.95, seed=1)
        self.assertEqual(result.status, "invalid_garch_forecast")
        self.assertIsNone(result.after_spread_cvar)

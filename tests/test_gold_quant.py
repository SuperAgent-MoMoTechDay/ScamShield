import json
import unittest
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from math import expm1, log1p, sqrt

import numpy as np

from backend.gold.garch import GoldGarchForecast, GoldGarchParameters, GoldGarchResult
from backend.gold.historical import estimate_loss_tail, measure_gold_horizon_risk, summarize_gold_market
from backend.gold.monte_carlo import simulate_gold_risk
from backend.gold.prices import GoldPriceFeed, load_gold_price_series
from backend.gold.quant import analyze_gold_quant_json


FEED = GoldPriceFeed("SJC", "VN", "test", "VND", "luong")


def quote_csv(rows):
    return "date,buy_price,sell_price\n" + "\n".join(
        f"{date(2024, 1, 1) + timedelta(days=index)},{buy},{sell}"
        for index, (buy, sell) in enumerate(rows)
    )


def quotes(rows):
    return load_gold_price_series(StringIO(quote_csv(rows)), FEED)


class GoldHistoryTests(unittest.TestCase):
    def test_nearest_rank_stays_in_bounds_for_small_confidence(self):
        losses = [Decimal(1), Decimal(2), Decimal(3)]
        self.assertEqual(estimate_loss_tail(losses, Decimal("1e-100")), (Decimal(1), Decimal(2)))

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
    def test_partition_matches_exact_weighted_tail_for_fractional_sample(self):
        fit = GoldGarchResult("ok", 100, (GoldGarchForecast(1, 0.01, 0.1),))
        result = simulate_gold_risk(fit, horizon=1, simulations=7, confidence_level=0.8, seed=1)
        log_variance = np.log1p(0.01)
        normals = np.random.default_rng(1).standard_normal(7)
        losses = -np.expm1(normals * np.sqrt(log_variance) - log_variance / 2)
        var, cvar = estimate_loss_tail((Decimal(str(loss)) for loss in losses), Decimal("0.8"))
        self.assertEqual(result.var, var)
        self.assertAlmostEqual(float(result.cvar), float(cvar))
        self.assertEqual(result.effective_tail_simulations, Decimal("1.4"))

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


class GoldPipelineTests(unittest.TestCase):
    def test_forecast_uses_only_the_latest_756_quotes(self):
        csv = quote_csv([(48, 50), (198, 200)] + [(98, 100)] * 756)
        header, _, _, *latest = csv.splitlines()
        truncated = "\n".join([header, *latest])
        settings = dict(horizon=21, simulations=100, confidence_level=0.95, seed=1)
        full = json.loads(analyze_gold_quant_json(StringIO(csv), FEED, **settings))
        short = json.loads(analyze_gold_quant_json(StringIO(truncated), FEED, **settings))
        self.assertEqual(full["series_metadata"]["observation_count"], 758)
        self.assertEqual(full["training_window"]["observation_count"], 756)
        self.assertEqual(full["training_window"], short["training_window"])
        for field in ("historical_horizon_risk", "garch", "simulation"):
            self.assertEqual(full[field], short[field])

    def test_short_series_preserves_historical_risk_and_reports_unavailable_models(self):
        output = json.loads(analyze_gold_quant_json(
            StringIO(quote_csv([(98, 100)] * 3)), FEED,
            horizon=2, simulations=20, confidence_level=0.95, seed=1,
            investment_amount=Decimal("100000000"),
        ))
        self.assertEqual(output["summary"]["historical_after_spread_cvar"], 0.02)
        self.assertEqual(output["historical_risk"]["returns"][0]["simple_return"], 0)
        self.assertEqual(output["cash_stress"]["immediate_exit_loss"], 2_000_000)
        self.assertEqual(output["cash_stress"]["historical_cvar_loss"], 2_000_000)
        self.assertEqual(output["cash_stress"]["selected_cvar_loss"], 2_000_000)
        self.assertIsNone(output["cash_stress"]["simulated_cvar_loss"])
        self.assertEqual(output["garch"]["status"], "insufficient_data")
        self.assertEqual(output["summary"]["selected_risk"], {
            "method": "historical", "status": "limited_tail_data", "var": 0.02, "cvar": 0.02,
        })

    def test_selected_risk_is_unavailable_without_a_complete_horizon(self):
        output = json.loads(analyze_gold_quant_json(
            StringIO(quote_csv([(98, 100)] * 2)), FEED,
            horizon=21, simulations=20, confidence_level=0.95, seed=1,
        ))
        self.assertEqual(output["summary"]["selected_risk"], {
            "method": "unavailable", "status": "insufficient_data", "var": None, "cvar": None,
        })
        self.assertEqual(output["stress_scenario"]["status"], "insufficient_data")

    def test_joint_stress_replays_price_decline_and_spread_widening(self):
        output = json.loads(analyze_gold_quant_json(
            StringIO(quote_csv([(98, 100), (81, 90), (95, 100)])), FEED,
            horizon=1, simulations=20, confidence_level=0.95, seed=1, investment_amount=Decimal(100_000_000),
        ))
        stress = output["stress_scenario"]
        self.assertEqual(stress["status"], "ok")
        self.assertEqual(stress["historical_entry_date"], "2024-01-01")
        self.assertEqual(stress["historical_exit_date"], "2024-01-02")
        self.assertEqual(stress["quote_decline"], 0.10)
        self.assertEqual(stress["spread_widening"], 0.08)
        self.assertEqual(stress["exit_spread"], 0.13)
        self.assertEqual(stress["loss"], 0.217)
        self.assertEqual(output["cash_stress"]["historical_joint_stress_loss"], 21_700_000)

    def test_joint_stress_identifies_window_with_no_joint_shock(self):
        output = json.loads(analyze_gold_quant_json(
            StringIO(quote_csv([(98, 100), (96, 100)])), FEED,
            horizon=1, simulations=20, confidence_level=0.95, seed=1,
        ))
        self.assertEqual(output["stress_scenario"]["status"], "no_joint_shock")
        self.assertIsNone(output["stress_scenario"]["loss"])

    def test_pipeline_fits_garch_and_uses_the_latest_spread(self):
        rng = np.random.default_rng(2026)
        asks = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 160)))
        csv = quote_csv((f"{ask * 0.98:.6f}", f"{ask:.6f}") for ask in asks)
        settings = dict(horizon=21, simulations=1_000, confidence_level=0.95, seed=1)
        output = json.loads(analyze_gold_quant_json(StringIO(csv), FEED, **settings, include_returns=False))
        self.assertEqual(output["garch"]["status"], "ok")
        self.assertEqual(len(output["garch"]["forecasts"]), 21)
        self.assertEqual(output["simulation"]["status"], "ok")
        self.assertEqual(output["simulation"]["method"], "monte_carlo_dynamic_garch_lognormal")
        self.assertGreater(output["simulation"]["after_spread_var"], output["simulation"]["var"])
        self.assertEqual(output["summary"]["selected_risk"]["method"], "garch_monte_carlo")
        self.assertEqual(output["summary"]["selected_risk"]["var"], output["simulation"]["after_spread_var"])
        self.assertNotIn("returns", output["historical_risk"])

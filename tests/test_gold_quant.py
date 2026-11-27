import unittest
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO

from backend.gold.historical import measure_gold_horizon_risk, summarize_gold_market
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

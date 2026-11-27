import unittest
from dataclasses import replace
from datetime import date
from io import StringIO

from backend.gold.backtest import calibration_summary, walk_forward
from backend.gold.prices import GoldPriceFeed, load_gold_price_series


class GoldBacktestTests(unittest.TestCase):
    def setUp(self):
        self.feed = GoldPriceFeed("SJC", "VN", "test", "VND", "luong")

    def _series(self, quotes):
        return load_gold_price_series(
            StringIO("date,buy_price,sell_price\n" + "\n".join(quotes)), self.feed,
        )

    def test_entry_ask_exit_bid_and_no_future_quote_in_forecast(self):
        common = ["2024-01-01,98,100", "2024-01-02,98,100", "2024-01-03,98,100"]
        original = self._series(common + ["2024-01-04,90,100"])
        revised = self._series(common + ["2024-01-04,95,110"])
        settings = dict(lookback=3, horizon=1, stride=1)
        first, = walk_forward(original, **settings)
        second, = walk_forward(revised, **settings)
        self.assertEqual(first.entry_date, date(2024, 1, 3))
        self.assertEqual(first.exit_date, date(2024, 1, 4))
        self.assertEqual(first.historical, second.historical)
        self.assertEqual(first.historical.var, 0.02)
        self.assertEqual(first.realized_loss, 0.10)
        self.assertEqual(second.realized_loss, 0.05)
        self.assertIsNone(first.simulated)
        self.assertEqual(first.selected_method, "historical")
        self.assertEqual(first.selected, first.historical)
        self.assertIsNone(first.joint_stress_loss)
        self.assertEqual(first.joint_stress_loss, second.joint_stress_loss)

    def test_summary_uses_strict_breaches_and_explicit_missing_forecasts(self):
        quotes = self._series([f"2024-01-0{day},98,100" for day in range(1, 5)])
        sample, = walk_forward(quotes, lookback=3, horizon=1, stride=1)
        breached = replace(sample, realized_loss=0.10)
        metrics = calibration_summary([sample, breached], "historical", 0.95)
        self.assertEqual(metrics["var_breaches"], 1)
        self.assertEqual(metrics["var_breach_rate"], 0.5)
        self.assertEqual(metrics["mean_realized_loss_when_breached"], 0.10)
        self.assertEqual(metrics["mean_forecast_cvar_when_breached"], 0.02)
        self.assertEqual(calibration_summary([sample], "simulated", 0.95)["forecasts"], 0)

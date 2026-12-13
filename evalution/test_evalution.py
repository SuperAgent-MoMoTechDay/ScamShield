import unittest

import httpx

from .ai import ai_cases, score_ai
from .core import rule_cases, score_core
from .report import classification, quantile_stats, summarize
from .run import digest, evaluate, score_market


class EvaluationTests(unittest.TestCase):
    def test_micro_not_document_accuracy(self):
        score = classification([({"A", "B"}, {"B", "C"}), (set(), set())])
        self.assertEqual((score["tp"], score["fp"], score["fn"]), (1, 1, 1))
        self.assertEqual(score["f1"], .5)
        self.assertIsNone(classification([])["f1"])

    def test_threshold_tie_and_loss_units(self):
        stats = quantile_stats([{"target": {"loss": x}, "var": .02} for x in (.01, .02, .03)], "var")
        self.assertEqual(stats["breaches"], 1)
        self.assertAlmostEqual(stats["pinball_bp"], 100 / 3)

    def test_distinct_inputs(self):
        cases = list(rule_cases())
        self.assertEqual(len({digest(doc) for _, doc, _ in cases}), 54)
        self.assertEqual(len({digest(body) for _, _, _, body, _ in ai_cases()}), 15)

    def test_bad_rule_override(self):
        data = {"triggered_rules": [{"rule_id": "EMP-F01", "evidence_fields": ["x"]}],
                "pipeline_type": "employment_contract", "risk_score": 45, "verdict": "HIGH"}
        target = {"rules": ["EMP-F01"], "type": "employment_contract"}
        self.assertFalse(score_core("rules", data, target)["checks"]["override"])

    def test_zero_is_not_false(self):
        data = {"document": {"a": {"b": False}}, "meta": {"model": "test"}, "risk": {"triggered_rules": []}}
        target = {"fields": {"a.b": 0}, "rule": "EMP-F01", "alert": False}
        self.assertFalse(score_ai("text", data, target)["checks"]["facts"])

    def test_fallback_is_not_live(self):
        data = {"ml_classification": {"intake_source": "offline_rule_fallback",
                                     "predicted_label": "SCAM_TASK_CTV", "is_scam_blocked": True},
                "polymorphic_simulation": None}
        target = {"label": "SCAM_TASK_CTV", "blocked": True}
        self.assertFalse(score_ai("venture", data, target)["checks"]["provider"])
        chart = {"symbol": "FPT", "source": "snapshot", "chart_series": [], "as_of_date": "2026-01-01"}
        self.assertFalse(score_market("market", chart, {"symbol": "FPT"})["checks"]["market"])

    def test_http_errors_not_dropped(self):
        def failure(request):
            return httpx.Response(502, text="private response")
        with httpx.Client(base_url="http://local", transport=httpx.MockTransport(failure)) as client:
            row = evaluate(client, next(ai_cases()), score_ai)
        self.assertFalse(row["passed"])
        self.assertNotIn("private response", str(row))
        result = summarize([dict(suite="ai", planned=1, rows=[row], host="local", revision="a")])
        self.assertEqual(result["groups"]["text"]["passed"], 0)
        self.assertEqual(result["text"]["total"], 2)

    def test_incomplete_and_duplicate_runs_rejected(self):
        run = dict(suite="core", planned=1, rows=[], host="local", revision="a")
        with self.assertRaises(ValueError):
            summarize([run])
        with self.assertRaises(ValueError):
            summarize([run, run])

    def test_time_split_excludes_test_observation(self):
        import pandas as pd
        from .backtest import predict

        daily = pd.Series([.01] * 252 + [-.95, -.5], index=pd.date_range("2024-01-01", periods=254))
        before = predict(daily, daily.index[-2:])
        daily.iloc[-2:] = [.9, .75]
        after = predict(daily, daily.index[-2:])
        self.assertEqual(before.var_pct.iloc[0], after.var_pct.iloc[0])
        self.assertTrue((before.cutoff < before.date).all())
        self.assertEqual(before.n.tolist(), [252, 253])
        self.assertEqual(before.fixed_pct.nunique(), 1)

    def test_gold_holdout_not_sent(self):
        from .core import gold_cases, GOLD
        if not GOLD.exists():
            self.skipTest("PNJ history is absent")
        for _, _, _, payload, target in gold_cases():
            lines = payload["quotes_csv"].splitlines()[1:]
            self.assertEqual(len(lines), target["n"])
            self.assertEqual(lines[-1].split(",")[0], target["date"])
            self.assertLess(target["date"], target["next_date"])
            self.assertNotIn(target["next_date"], payload["quotes_csv"])

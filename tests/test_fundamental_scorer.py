"""Verification tests for Fundamental Health Scorecard engine & vn50_scorecards.json."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.stock import (
    DEFAULT_SCORECARDS_PATH,
    VN50_SYMBOLS,
    VN50_UNIVERSE,
    AccountingRegime,
    get_symbol_scorecard,
    load_scorecards,
    score_all_vn50,
    score_symbol,
)


class FundamentalScorerTests(unittest.TestCase):
    def test_scorecards_file_exists_and_covers_all_vn50(self):
        self.assertTrue(Path(DEFAULT_SCORECARDS_PATH).exists())
        doc = load_scorecards()
        self.assertEqual(doc["symbol_count"], 50)
        self.assertEqual(set(doc["scorecards"].keys()), set(VN50_SYMBOLS))
        self.assertEqual(len(doc["ranking"]), 50)

    def test_all_scores_within_bounds_and_sum_consistent(self):
        doc = load_scorecards()
        ranks = set()
        for sym, card in doc["scorecards"].items():
            for pillar in ("valuation_score", "profitability_score", "growth_score", "safety_score"):
                val = card[pillar]
                self.assertGreaterEqual(val, 0.0, f"{sym} {pillar} < 0")
                self.assertLessEqual(val, 25.0, f"{sym} {pillar} > 25")

            expected_sum = round(
                card["valuation_score"]
                + card["profitability_score"]
                + card["growth_score"]
                + card["safety_score"],
                1,
            )
            self.assertEqual(card["overall_score"], expected_sum, f"{sym} overall != sum of pillars")
            self.assertGreaterEqual(card["overall_score"], 0.0)
            self.assertLessEqual(card["overall_score"], 100.0)
            self.assertIn(card["grade"], {"A", "B+", "B", "C", "D"})
            ranks.add(card["rank_vn50"])

        self.assertEqual(ranks, set(range(1, 51)))

    def test_regime_specific_fields_present(self):
        for item in VN50_UNIVERSE:
            card = get_symbol_scorecard(item.symbol)
            self.assertEqual(card["accounting_regime"], item.accounting_regime.value)
            if item.accounting_regime == AccountingRegime.BANK:
                self.assertIn("nim_pct", card["key_ratios"])
                self.assertIn("npl_pct", card["key_ratios"])
                self.assertIn("llr_pct", card["key_ratios"])
                self.assertIn("npl_points", card["pillar_details"]["safety"]["components"])
            else:
                self.assertNotIn("nim_pct", card["key_ratios"])
                self.assertIn("debt_to_equity_points", card["pillar_details"]["safety"]["components"])
                self.assertIn("cfo_quality_points", card["pillar_details"]["safety"]["components"])

    def test_guards_triggered_accurately_on_known_cases(self):
        # 1. NVL: Value trap cap (negative CFO_TTM + D/E > 1) & turnaround handling
        nvl = get_symbol_scorecard("NVL")
        self.assertLessEqual(nvl["valuation_score"], 14.0)
        self.assertTrue(any(g.startswith("VALUE_TRAP_CAP") for g in nvl["guards_triggered"]))
        self.assertTrue(any(g.startswith("TURNAROUND_") for g in nvl["guards_triggered"]))

        # 2. FPT: Deconsolidation guard protects core net-profit growth
        fpt = get_symbol_scorecard("FPT")
        self.assertTrue(any(g.startswith("DECONSOLIDATION_GUARD") for g in fpt["guards_triggered"]))
        self.assertGreaterEqual(fpt["overall_score"], 80.0)

        # 3. MWG: Filing restatement penalty (-2.0 safety)
        mwg = get_symbol_scorecard("MWG")
        self.assertEqual(mwg["pillar_details"]["safety"]["filing_penalty"], 2.0)
        self.assertTrue(any(g.startswith("FILING_RESTATEMENT_PENALTY") for g in mwg["guards_triggered"]))

        # 4. DHG: Single-stock sector fallback
        dhg = get_symbol_scorecard("DHG")
        self.assertTrue(any(g.startswith("SECTOR_FALLBACK") for g in dhg["guards_triggered"]))

    def test_economic_separation_between_strong_and_distressed_stocks(self):
        fpt = get_symbol_scorecard("FPT")
        vcb = get_symbol_scorecard("VCB")
        hpg = get_symbol_scorecard("HPG")
        nvl = get_symbol_scorecard("NVL")
        stb = get_symbol_scorecard("STB")

        # Strong bluechips should materially outscore distressed/high-risk peers
        self.assertGreater(fpt["overall_score"], nvl["overall_score"] + 25)
        self.assertGreater(hpg["overall_score"], nvl["overall_score"] + 25)
        self.assertGreater(vcb["overall_score"], stb["overall_score"] + 50)
        self.assertGreater(vcb["safety_score"], stb["safety_score"] + 20)
        self.assertEqual(stb["grade"], "D")

    def test_live_scorer_matches_saved_file(self):
        saved = get_symbol_scorecard("VCB")
        live = score_symbol("VCB")
        self.assertEqual(saved, live)
        all_live = score_all_vn50()
        self.assertEqual(all_live["ranking"], load_scorecards()["ranking"])


if __name__ == "__main__":
    unittest.main()

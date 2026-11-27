"""Unit tests for `backend/stock/pipeline.py` (`run_stock_pipeline`)."""

from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from backend.DataContract.data_contracts import PersonalCashflow
from backend.stock import StockMemoGenerator, run_stock_pipeline
from backend.stock.memo import STANDARD_DISCLAIMER_VI
from backend.stock import pipeline as stock_pipeline_mod


class StockPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_runs_all_4_steps_in_exact_order_with_personal_cashflow(self):
        cf = PersonalCashflow(
            income=32_000_000,
            essential_spending=14_000_000,
            non_essential=4_000_000,
            repay=4_000_000,
            liquidity=126_000_000,
            invest=18_000_000,
        )

        call_order: list[str] = []
        orig_step1 = stock_pipeline_mod._step1_quant
        orig_step2 = stock_pipeline_mod._step2_fundamental_scorecard
        orig_step3 = stock_pipeline_mod._step3_suitability_and_rules

        def wrapped_step1(*args, **kwargs):
            call_order.append("step1_quant")
            return orig_step1(*args, **kwargs)

        def wrapped_step2(*args, **kwargs):
            call_order.append("step2_fundamental")
            return orig_step2(*args, **kwargs)

        def wrapped_step3(*args, **kwargs):
            call_order.append("step3_suitability")
            return orig_step3(*args, **kwargs)

        fake_memo = {
            "archetype_code": "DEFENSIVE_DIVIDEND",
            "stock_archetype": "Ngân hàng Phòng thủ",
            "stance_badge": "NEUTRAL",
            "summary": "VCB có nền tảng mạnh 81,6/100.",
            "bull_case": ["A", "B", "C"],
            "bear_case": ["X", "Y", "Z"],
            "cashflow_fit_note": "Phù hợp.",
            "suitable_investor_profile": "Trung dài hạn.",
            "next_quarter_watchlist": ["W1", "W2", "W3"],
            "disclaimer": STANDARD_DISCLAIMER_VI,
        }

        async def wrapped_step4(*args, **kwargs):
            call_order.append("step4_ai_memo")
            return fake_memo

        with (
            patch.object(stock_pipeline_mod, "_step1_quant", side_effect=wrapped_step1),
            patch.object(stock_pipeline_mod, "_step2_fundamental_scorecard", side_effect=wrapped_step2),
            patch.object(stock_pipeline_mod, "_step3_suitability_and_rules", side_effect=wrapped_step3),
            patch.object(stock_pipeline_mod, "_step4_ai_memo", side_effect=wrapped_step4),
        ):
            res = await run_stock_pipeline(" vcb ", cf)

        self.assertEqual(
            call_order,
            ["step1_quant", "step2_fundamental", "step3_suitability", "step4_ai_memo"],
        )
        self.assertEqual(res["symbol"], "VCB")
        self.assertEqual(res["cashflow_fit"]["intended_amount_vnd"], 18_000_000)
        self.assertEqual(res["cashflow_fit"]["suitability_status"], "SUITABLE")
        self.assertEqual(res["ai_memo"], fake_memo)
        self.assertEqual(
            res["pipeline_meta"]["steps_executed"],
            ["quant", "fundamental_scorecard", "suitability_and_rules", "ai_memo"],
        )
        self.assertEqual(len(res["official_filings"]), 2)

    async def test_intended_investment_override_and_offline_mode(self):
        cf = PersonalCashflow(
            income=32_000_000,
            essential_spending=14_000_000,
            non_essential=4_000_000,
            repay=4_000_000,
            liquidity=126_000_000,
            invest=18_000_000,
        )
        # Override invest to 60M on NVL without calling LLM
        res = await run_stock_pipeline(
            "NVL",
            cf,
            intended_investment_vnd=60_000_000,
            include_ai_memo=False,
        )
        self.assertEqual(res["cashflow_fit"]["intended_amount_vnd"], 60_000_000)
        self.assertEqual(res["cashflow_fit"]["suitability_status"], "NOT_SUITABLE")
        self.assertIsNone(res["ai_memo"])
        self.assertEqual(
            res["pipeline_meta"]["steps_executed"],
            ["quant", "fundamental_scorecard", "suitability_and_rules"],
        )

    async def test_recompute_live_and_guest_mode(self):
        fake_gen = MagicMock(spec=StockMemoGenerator)
        fake_gen.generate_memo_from_records = AsyncMock(
            return_value={
                "archetype_code": "GROWTH_BLUECHIP",
                "stock_archetype": "Bluechip Tăng trưởng",
                "stance_badge": "NEUTRAL",
                "summary": "FPT.",
                "bull_case": ["A", "B", "C"],
                "bear_case": ["X", "Y", "Z"],
                "cashflow_fit_note": "OK.",
                "suitable_investor_profile": "Dài hạn.",
                "next_quarter_watchlist": ["Q1", "Q2", "Q3"],
                "disclaimer": STANDARD_DISCLAIMER_VI,
            }
        )
        res = await run_stock_pipeline(
            "FPT",
            None,
            intended_investment_vnd=18_000_000,
            recompute_live=True,
            memo_generator=fake_gen,
        )
        self.assertEqual(res["symbol"], "FPT")
        self.assertTrue(res["pipeline_meta"]["recompute_live"])
        self.assertIsNone(res["cashflow_fit"]["post_investment_runway_months"])
        self.assertEqual(res["order_reality"]["affordable_shares"], 300)
        fake_gen.generate_memo_from_records.assert_awaited_once()

    async def test_invalid_symbol_raises(self):
        with self.assertRaises(ValueError):
            await run_stock_pipeline("   ", include_ai_memo=False)
        with self.assertRaises(KeyError):
            await run_stock_pipeline("NOT_A_VN50_TICKER", include_ai_memo=False)


if __name__ == "__main__":
    unittest.main()

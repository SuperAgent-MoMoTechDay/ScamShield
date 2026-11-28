"""Unit tests for Feature 4: AI Investment Memo (`backend/stock/memo.py`) using OPENAI_API_KEY."""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from backend.stock import (
    StockMemoGenerator,
    analyze_stock_full,
    assess_stock_suitability,
    build_memo_input_payload,
    get_symbol_fundamentals,
    get_symbol_quant,
    get_symbol_scorecard,
)
from backend.stock.memo import (
    STANDARD_DISCLAIMER_VI,
    VALID_ARCHETYPE_CODES,
    VALID_STANCE_BADGES,
    _extract_json_object,
    _normalize_memo_output,
)


def _mock_httpx_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.json.return_value = payload
    return resp


class StockMemoTests(unittest.IsolatedAsyncioTestCase):
    def test_requires_openai_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                StockMemoGenerator(api_key=None)

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-openai-key"}, clear=True):
            gen = StockMemoGenerator()
            self.assertEqual(gen.api_key, "test-openai-key")

    def test_build_memo_input_payload_is_compact_and_regime_aware(self):
        # Bank (VCB)
        fd = get_symbol_fundamentals("VCB")
        sd = get_symbol_scorecard("VCB")
        qd = get_symbol_quant("VCB")
        suit = assess_stock_suitability("VCB", 18_000_000)

        payload = build_memo_input_payload(
            fundamentals=fd,
            scorecard=sd,
            quant=qd,
            suitability=suit,
            news_context="x" * 3000,
        )
        serialized = json.dumps(payload, ensure_ascii=False)
        self.assertLess(len(serialized), 5500)
        self.assertEqual(payload["company"]["symbol"], "VCB")
        self.assertEqual(payload["company"]["accounting_regime"], "BANK")
        self.assertIn("nim_pct", payload["fundamental_scorecard"]["key_ratios"])
        self.assertIn("npl_pct", payload["fundamental_scorecard"]["key_ratios"])
        self.assertEqual(len(payload["recent_news_14d"]), 2000)

    def test_normalize_memo_enforces_guardrails_and_frontend_contract(self):
        # Even if LLM erroneously returns POSITIVE on STB (score 12.5, 2 high stock flags), guardrail forces AVOID
        sd_stb = get_symbol_scorecard("STB")
        qd_stb = get_symbol_quant("STB")
        suit_stb = assess_stock_suitability("STB", 18_000_000)

        bad_llm_output = {
            "archetype_code": "INVALID_CODE",
            "stock_archetype": "",
            "stance_badge": "POSITIVE",
            "summary": "  STB đang có định giá hấp dẫn.  ",
            "bull_case": ["Ý 1", "Ý 2", "Ý 3", "Ý thừa 4"],
            "bear_case": [],
            "cashflow_fit_note": "",
            "suitable_investor_profile": "Nhà đầu tư chấp nhận rủi ro cao.",
            "next_quarter_watchlist": ["Theo dõi NPL", "Theo dõi LLR", "Theo dõi trích lập", "Ý thừa"],
        }

        norm = _normalize_memo_output(
            bad_llm_output,
            scorecard=sd_stb,
            quant=qd_stb,
            suitability=suit_stb,
        )
        self.assertIn(norm["archetype_code"], VALID_ARCHETYPE_CODES)
        self.assertEqual(norm["stance_badge"], "AVOID")
        self.assertIn(norm["stance_badge"], VALID_STANCE_BADGES)
        self.assertEqual(len(norm["bull_case"]), 3)
        self.assertGreaterEqual(len(norm["bear_case"]), 1)
        self.assertEqual(len(norm["next_quarter_watchlist"]), 3)
        self.assertTrue(norm["cashflow_fit_note"])
        self.assertEqual(norm["disclaimer"], STANDARD_DISCLAIMER_VI)

    def test_extract_json_repairs_missing_array_closing_bracket(self):
        malformed = (
            '{"archetype_code":"GROWTH_BLUECHIP","stock_archetype":"Bluechip",'
            '"stance_badge":"NEUTRAL","summary":"Tóm tắt.",'
            '"bull_case":["Ý 1.","Ý 2.","Ý 3.","bear_case":["Rủi ro 1.","Rủi ro 2.","Rủi ro 3.",'
            '"cashflow_fit_note":"OK.","suitable_investor_profile":"Dài hạn.",'
            '"next_quarter_watchlist":["W1","W2","W3"}'
        )
        parsed = _extract_json_object(malformed)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["bull_case"], ["Ý 1.", "Ý 2.", "Ý 3."])
        self.assertEqual(parsed["bear_case"], ["Rủi ro 1.", "Rủi ro 2.", "Rủi ro 3."])
        self.assertEqual(parsed["next_quarter_watchlist"], ["W1", "W2", "W3"])

    def test_blocked_verdict_always_forces_avoid_stance_badge(self):
        sd_fpt = get_symbol_scorecard("FPT")
        qd_fpt = get_symbol_quant("FPT")
        suit_blocked = assess_stock_suitability(
            "FPT",
            15_000_000,
            personal_cashflow={
                "income": 15_000_000,
                "essential_spending": 12_000_000,
                "non_essential": 3_000_000,
                "repay": 2_000_000,
                "liquidity": 120_000_000,
            },
        )
        norm = _normalize_memo_output(
            {"stance_badge": "CAUTIOUS", "summary": "FPT tốt."},
            scorecard=sd_fpt,
            quant=qd_fpt,
            suitability=suit_blocked,
        )
        self.assertEqual(norm["stance_badge"], "AVOID")

    async def test_generate_symbol_memo_uses_openai_api_key_and_parses_json(self):
        llm_json = {
            "archetype_code": "DEFENSIVE_DIVIDEND",
            "stock_archetype": "Ngân hàng Phòng thủ",
            "stance_badge": "POSITIVE",
            "summary": "VCB có nền tảng tài chính dẫn đầu (81,6/100) với NPL thấp 0,71% và LLR 243,2%.",
            "bull_case": [
                "Chất lượng tài sản đầu ngành với nợ xấu 0,71% và bao phủ 243,2%.",
                "ROE đạt 17,34% kèm P/E 10,09x hợp lý so với lịch sử.",
                "Điểm ổn định định lượng 72,0/100 và CVaR 1 tháng chỉ -12,61%.",
            ],
            "bear_case": [
                "Xu hướng giá hiện ở pha giảm (STRONG_DOWNTREND) với RSI 24,15.",
                "Mức sụt giảm tối đa 1 năm đạt -33,39% khi thị trường điều chỉnh sâu.",
                "Dư địa bứt phá ngắn hạn phụ thuộc nhịp hồi phục chung của VN-Index.",
            ],
            "cashflow_fit_note": "Khoản 18 triệu mua được 300 cp chẵn, giữ nguyên quỹ dự phòng 6,0 tháng và CVaR 1 tháng khoảng 2,38 triệu ₫.",
            "suitable_investor_profile": "Phù hợp nhà đầu tư ưu tiên an toàn, nắm giữ trung-dài hạn.",
            "next_quarter_watchlist": [
                "Biên lãi thuần (NIM) và tăng trưởng tín dụng quý tới.",
                "Duy trì tỷ lệ nợ xấu dưới 1% và bộ đệm LLR trên 200%.",
                "Tín hiệu giá lấy lại đường MA20/MA50 kèm cải thiện thanh khoản.",
            ],
        }
        # Wrap in markdown fences to verify resilient JSON parsing too
        api_payload = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": f"```json\n{json.dumps(llm_json, ensure_ascii=False)}\n```"},
                }
            ]
        }

        demo_profile = {
            "income": 32_000_000,
            "essential_spending": 14_000_000,
            "non_essential": 4_000_000,
            "repay": 4_000_000,
            "liquidity": 126_000_000,
        }

        mock_post = AsyncMock(return_value=_mock_httpx_response(api_payload))
        with patch("backend.stock.memo.httpx.AsyncClient") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.post = mock_post
            mock_client_cls.return_value = mock_client

            gen = StockMemoGenerator(api_key="my-ocr-secret-key")
            memo = await gen.generate_symbol_memo(
                "VCB",
                18_000_000,
                personal_cashflow=demo_profile,
            )

        # Verify request headers & JSON mode
        mock_post.assert_awaited_once()
        _, kwargs = mock_post.call_args
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer my-ocr-secret-key")
        self.assertEqual(kwargs["json"]["response_format"], {"type": "json_object"})
        self.assertEqual(len(kwargs["json"]["messages"]), 2)

        # Verify Frontend-ready output structure
        self.assertEqual(memo["archetype_code"], "DEFENSIVE_DIVIDEND")
        self.assertEqual(memo["stance_badge"], "POSITIVE")
        self.assertEqual(len(memo["bull_case"]), 3)
        self.assertEqual(len(memo["bear_case"]), 3)
        self.assertEqual(len(memo["next_quarter_watchlist"]), 3)
        self.assertEqual(memo["disclaimer"], STANDARD_DISCLAIMER_VI)

    async def test_llm_error_and_truncated_output_raise(self):
        gen = StockMemoGenerator(api_key="test-key")

        # 1. API error object
        with patch("backend.stock.memo.httpx.AsyncClient") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.post = AsyncMock(
                return_value=_mock_httpx_response({"error": {"message": "rate limited"}})
            )
            mock_client_cls.return_value = mock_client
            with self.assertRaises(RuntimeError):
                await gen.generate_symbol_memo("VCB", 18_000_000)

        # 2. Truncated output (finish_reason == length)
        with patch("backend.stock.memo.httpx.AsyncClient") as mock_client_cls:
            mock_client = MagicMock()
            mock_client.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client.__aexit__ = AsyncMock(return_value=None)
            mock_client.post = AsyncMock(
                return_value=_mock_httpx_response(
                    {"choices": [{"finish_reason": "length", "message": {"content": '{"summary": "cut'}}]}
                )
            )
            mock_client_cls.return_value = mock_client
            with self.assertRaises(RuntimeError):
                await gen.generate_symbol_memo("VCB", 18_000_000)

    async def test_analyze_stock_full_returns_unified_frontend_payload(self):
        # Fast offline mode (include_ai_memo=False)
        res_offline = await analyze_stock_full("FPT", 18_000_000, include_ai_memo=False)
        self.assertEqual(res_offline["symbol"], "FPT")
        self.assertIsNone(res_offline["ai_memo"])
        self.assertIn("quant_metrics", res_offline)
        self.assertIn("fundamental_scorecard", res_offline)
        self.assertIn("order_reality", res_offline)
        self.assertIn("cashflow_fit", res_offline)
        self.assertEqual(len(res_offline["official_filings"]), 2)
        self.assertTrue(all(f["source_url"].startswith("https://") for f in res_offline["official_filings"]))

        # Full mode with injected mocked memo generator
        fake_gen = MagicMock(spec=StockMemoGenerator)
        fake_gen.generate_memo_from_records = AsyncMock(
            return_value={
                "archetype_code": "GROWTH_BLUECHIP",
                "stock_archetype": "Bluechip Tăng trưởng",
                "stance_badge": "POSITIVE",
                "summary": "FPT đạt 86,1/100 điểm cơ bản với ROE 26,02%.",
                "bull_case": ["A", "B", "C"],
                "bear_case": ["X", "Y", "Z"],
                "cashflow_fit_note": "Ổn.",
                "suitable_investor_profile": "Trung dài hạn.",
                "next_quarter_watchlist": ["Q1", "Q2", "Q3"],
                "disclaimer": STANDARD_DISCLAIMER_VI,
            }
        )
        res_full = await analyze_stock_full(
            "FPT",
            18_000_000,
            include_ai_memo=True,
            memo_generator=fake_gen,
        )
        self.assertEqual(res_full["ai_memo"]["archetype_code"], "GROWTH_BLUECHIP")
        fake_gen.generate_memo_from_records.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()

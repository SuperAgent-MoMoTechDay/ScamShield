"""Unit tests for Stock Advisory FastAPI endpoints (`backend/APIs/stock_router.py`)."""

from __future__ import annotations

import asyncio
from datetime import date
import json
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from backend.APIs.app import create_app
from backend.APIs.stock_router import (
    clear_memo_cache,
    get_memo_generator_factory,
    get_optional_market_info,
    get_optional_user_account,
    get_optional_web_search,
    wait_for_background_saves,
)
from backend.DataContract.data_contracts import StockInfo
from backend.stock.memo import STANDARD_DISCLAIMER_VI, StockMemoGenerator

DEMO_CASHFLOW = {
    "income": 32_000_000,
    "essential_spending": 14_000_000,
    "non_essential": 4_000_000,
    "repay": 4_000_000,
    "liquidity": 126_000_000,
    "invest": 18_000_000,
}

FAKE_MEMO = {
    "archetype_code": "DEFENSIVE_DIVIDEND",
    "stock_archetype": "Ngân hàng Phòng thủ",
    "stance_badge": "NEUTRAL",
    "summary": "VCB có nền tảng mạnh 81,6/100 với NPL 0,71% và LLR 243,17%.",
    "bull_case": ["Bull 1", "Bull 2", "Bull 3"],
    "bear_case": ["Bear 1", "Bear 2", "Bear 3"],
    "cashflow_fit_note": "Khoản 18 triệu mua được 300 cp, giữ quỹ dự phòng 6 tháng.",
    "suitable_investor_profile": "Phù hợp nhà đầu tư ưu tiên an toàn trung-dài hạn.",
    "next_quarter_watchlist": ["Watch 1", "Watch 2", "Watch 3"],
    "disclaimer": STANDARD_DISCLAIMER_VI,
}


def _parse_sse(raw_body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_body.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_name = ""
        ev_data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                ev_data = line.split(":", 1)[1].strip()
        if ev_name and ev_data:
            events.append((ev_name, json.loads(ev_data)))
    return events


class StockAdvisoryAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        clear_memo_cache()
        self.app = create_app()
        self.accounts = AsyncMock()
        self.market = AsyncMock()
        self.market.get_cached_stock_info = AsyncMock(return_value=None)
        self.market.save_stock_info = AsyncMock()
        self.web_search = AsyncMock()
        self.web_search.search_with_input = AsyncMock(return_value="Tin tức 14 ngày gần nhất về cổ phiếu.")
        self.fake_generator = MagicMock(spec=StockMemoGenerator)
        self.fake_generator.generate_memo_from_records = AsyncMock(return_value=FAKE_MEMO)

        self.app.dependency_overrides[get_optional_user_account] = lambda: self.accounts
        self.app.dependency_overrides[get_optional_market_info] = lambda: self.market
        self.app.dependency_overrides[get_optional_web_search] = lambda: self.web_search
        self.app.dependency_overrides[get_memo_generator_factory] = lambda: (
            lambda _effort: self.fake_generator
        )
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://test",
        )

    async def asyncTearDown(self):
        await wait_for_background_saves()
        clear_memo_cache()
        await self.client.aclose()

    async def test_get_universe_and_filters(self):
        resp = await self.client.get("/api/stock/universe")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["universe"], "VN50")
        self.assertEqual(body["count"], 50)
        self.assertEqual(len(body["items"]), 50)
        self.assertEqual(len(body["steps_metadata"]), 4)

        resp_banks = await self.client.get("/api/stock/universe?regime=BANK")
        self.assertEqual(resp_banks.status_code, 200)
        self.assertEqual(resp_banks.json()["count"], 8)

    async def test_step1_quant_and_chart_series(self):
        resp = await self.client.post(
            "/api/stock/step/quant",
            json={"symbol": " vcb ", "include_chart_series": True, "chart_days": 30},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["step"], 1)
        self.assertEqual(body["key"], "quant")
        self.assertEqual(body["status"], "done")
        self.assertEqual(body["data"]["symbol"], "VCB")
        self.assertEqual(len(body["data"]["chart_series"]), 30)

        # Unknown symbol -> 404
        resp_404 = await self.client.post("/api/stock/step/quant", json={"symbol": "INVALID99"})
        self.assertEqual(resp_404.status_code, 404)

    async def test_chart_uses_market_prices_for_the_requested_symbol(self):
        rows = [{"date": "2026-11-27", "close": 44600}]
        with patch("backend.APIs.stock_router._get_market_chart", return_value=rows) as market:
            response = await self.client.get("/api/stock/fpt/chart", params={"days": 60})
            unknown = await self.client.get("/api/stock/INVALID99/chart")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "symbol": "FPT", "as_of_date": "2026-11-27", "source": "market", "chart_series": rows,
        })
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(market.call_args.args[:2], ("FPT", 60))
        self.assertEqual(market.call_count, 1)

    async def test_chart_falls_back_to_snapshot_or_reports_unavailable(self):
        rows = [{"date": "2026-11-23", "close": 46850}]
        with (
            patch("backend.APIs.stock_router._get_market_chart", side_effect=RuntimeError),
            patch("backend.APIs.stock_router._build_chart_series", side_effect=[rows, FileNotFoundError]),
        ):
            fallback = await self.client.get("/api/stock/FPT/chart")
            unavailable = await self.client.get("/api/stock/FPT/chart")
        self.assertEqual(fallback.status_code, 200)
        self.assertEqual(fallback.json()["source"], "snapshot")
        self.assertEqual(fallback.json()["chart_series"], rows)
        self.assertEqual(unavailable.status_code, 503)

    async def test_step2_fundamental_scorecard_and_filings(self):
        resp = await self.client.post("/api/stock/step/fundamental", json={"symbol": "FPT"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["step"], 2)
        self.assertEqual(body["key"], "fundamental_scorecard")
        self.assertEqual(body["data"]["fundamental_scorecard"]["grade"], "A")
        self.assertEqual(len(body["data"]["official_filings"]), 2)

    async def test_step3_suitability_request_body_vs_bearer_vs_guest(self):
        # 1. Request body cashflow
        r1 = await self.client.post(
            "/api/stock/step/suitability",
            json={"symbol": "VCB", "personal_cashflow": DEMO_CASHFLOW},
        )
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()["data"]
        self.assertEqual(d1["suitability_status"], "SUITABLE")
        self.assertEqual(d1["cashflow_source"], "request_body")
        self.assertEqual(d1["order_reality"]["affordable_shares"], 300)
        self.assertIsNotNone(d1["cashflow_analysis"])
        self.assertIn("stress_test", d1["cashflow_analysis"])

        # 2. Bearer token loads saved PersonalCashflow from Firestore + slider override
        self.accounts.get_profile.return_value = {
            "uid": "u1",
            "account": {"Name": "Minh", "Email": "m@e.com", "PersonalCashflow": DEMO_CASHFLOW},
        }
        r2 = await self.client.post(
            "/api/stock/step/suitability",
            headers={"Authorization": "Bearer test-token"},
            json={"symbol": "NVL", "intended_investment_vnd": 60_000_000},
        )
        self.assertEqual(r2.status_code, 200)
        d2 = r2.json()["data"]
        self.assertEqual(d2["cashflow_source"], "saved_profile")
        self.assertEqual(d2["suitability_status"], "NOT_SUITABLE")
        self.accounts.get_profile.assert_awaited_once_with("test-token")

        # 3. Guest mode (no body cashflow, no Bearer token)
        r3 = await self.client.post(
            "/api/stock/step/suitability",
            json={"symbol": "VIC", "intended_investment_vnd": 18_000_000},
        )
        self.assertEqual(r3.status_code, 200)
        d3 = r3.json()["data"]
        self.assertEqual(d3["cashflow_source"], "guest")
        self.assertFalse(d3["cashflow_checked"])
        self.assertIsNone(d3["cashflow_analysis"])
        self.assertEqual(d3["suitability_status"], "CAUTION")

    async def test_step4_memo_and_ttl_cache_hit(self):
        req = {"symbol": "VCB", "personal_cashflow": DEMO_CASHFLOW}
        r1 = await self.client.post("/api/stock/step/memo", json=req)
        self.assertEqual(r1.status_code, 200)
        self.assertFalse(r1.json()["cached"])
        self.assertEqual(r1.json()["data"]["ai_memo"], FAKE_MEMO)
        self.assertEqual(self.fake_generator.generate_memo_from_records.await_count, 1)

        # Second identical request hits TTL cache without calling LLM
        r2 = await self.client.post("/api/stock/step/memo", json=req)
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json()["cached"])
        self.assertEqual(self.fake_generator.generate_memo_from_records.await_count, 1)

    async def test_analyze_full_and_fast_offline_mode(self):
        r_full = await self.client.post(
            "/api/stock/analyze",
            json={"symbol": "VCB", "personal_cashflow": DEMO_CASHFLOW, "include_ai_memo": True},
        )
        self.assertEqual(r_full.status_code, 200)
        body = r_full.json()
        self.assertEqual(body["symbol"], "VCB")
        self.assertEqual(body["ai_memo"], FAKE_MEMO)
        self.assertEqual(
            body["pipeline_meta"]["steps_executed"],
            ["quant", "fundamental_scorecard", "suitability_and_rules", "ai_memo"],
        )

        # Fast offline mode (no LLM call)
        r_fast = await self.client.post(
            "/api/stock/analyze",
            json={"symbol": "FPT", "personal_cashflow": DEMO_CASHFLOW, "include_ai_memo": False},
        )
        self.assertEqual(r_fast.status_code, 200)
        self.assertIsNone(r_fast.json()["ai_memo"])
        self.assertEqual(
            r_fast.json()["pipeline_meta"]["steps_executed"],
            ["quant", "fundamental_scorecard", "suitability_and_rules"],
        )

    async def test_analyze_stream_emits_ordered_sse_steps(self):
        resp = await self.client.post(
            "/api/stock/analyze/stream",
            json={
                "symbol": "VCB",
                "personal_cashflow": DEMO_CASHFLOW,
                "include_ai_memo": True,
                "include_chart_series": True,
                "chart_days": 20,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.headers["content-type"].startswith("text/event-stream"))

        events = _parse_sse(resp.text)
        sequence = [(name, payload.get("step"), payload.get("key")) for name, payload in events]
        self.assertEqual(
            sequence,
            [
                ("step_start", 1, "quant"),
                ("step_complete", 1, "quant"),
                ("step_start", 2, "fundamental_scorecard"),
                ("step_complete", 2, "fundamental_scorecard"),
                ("step_start", 3, "suitability_and_rules"),
                ("step_complete", 3, "suitability_and_rules"),
                ("step_start", 4, "ai_memo"),
                ("step_complete", 4, "ai_memo"),
                ("done", None, None),
            ],
        )
        done_payload = events[-1][1]
        self.assertEqual(done_payload["symbol"], "VCB")
        self.assertEqual(len(done_payload["chart_series"]), 20)
        self.assertEqual(done_payload["ai_memo"], FAKE_MEMO)

    async def test_analyze_stream_gracefully_preserves_steps_1_to_3_when_step4_fails(self):
        self.fake_generator.generate_memo_from_records = AsyncMock(
            side_effect=RuntimeError("LLM upstream timeout")
        )
        resp = await self.client.post(
            "/api/stock/analyze/stream",
            json={"symbol": "NVL", "personal_cashflow": DEMO_CASHFLOW, "intended_investment_vnd": 60_000_000},
        )
        self.assertEqual(resp.status_code, 200)
        events = _parse_sse(resp.text)
        names = [name for name, _ in events]
        self.assertEqual(
            names,
            [
                "step_start", "step_complete",
                "step_start", "step_complete",
                "step_start", "step_complete",
                "step_start", "step_error",
                "done",
            ],
        )
        step4_err = events[-2][1]
        self.assertEqual(step4_err["step"], 4)
        self.assertIn("LLM upstream timeout", step4_err["detail"])

        done_payload = events[-1][1]
        self.assertIsNone(done_payload["ai_memo"])
        self.assertEqual(done_payload["cashflow_fit"]["suitability_status"], "NOT_SUITABLE")
        self.assertIn("LLM upstream timeout", done_payload["pipeline_meta"]["memo_error"])

    async def test_firebase_cache_hit_skips_websearch_and_passes_news_to_step4(self):
        self.market.get_cached_stock_info = AsyncMock(
            return_value=StockInfo(
                stock_name="VCB",
                stock_info="VCB công bố tăng trưởng tín dụng tích cực hôm nay.",
                date=date(2026, 11, 26),
            )
        )
        resp = await self.client.post(
            "/api/stock/analyze",
            json={"symbol": "VCB", "personal_cashflow": DEMO_CASHFLOW},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["pipeline_meta"]["news_source"], "firebase_cache")
        self.assertFalse(body["pipeline_meta"]["news_save_scheduled"])
        self.assertEqual(body["stock_news"], "VCB công bố tăng trưởng tín dụng tích cực hôm nay.")

        # WebSearch & Firebase save must NOT be called when today's cache exists
        self.web_search.search_with_input.assert_not_awaited()
        self.market.save_stock_info.assert_not_awaited()

        # Step 4 LLM received Firebase cached news as `news_context`
        _, memo_kwargs = self.fake_generator.generate_memo_from_records.call_args
        self.assertEqual(memo_kwargs["news_context"], "VCB công bố tăng trưởng tín dụng tích cực hôm nay.")

    async def test_firebase_miss_runs_websearch_and_saves_in_background_without_blocking_response(self):
        save_started = asyncio.Event()
        release_save = asyncio.Event()

        async def slow_firebase_save(stock_name: str, stock_info: str, exchange: str = "HOSE"):
            save_started.set()
            await release_save.wait()
            return StockInfo(stock_name=stock_name, stock_info=stock_info, date=date(2026, 11, 26))

        self.market.get_cached_stock_info = AsyncMock(return_value=None)
        self.market.save_stock_info = AsyncMock(side_effect=slow_firebase_save)
        self.web_search.search_with_input = AsyncMock(return_value="Tin mới WebSearch cho FPT hôm nay.")

        t0 = time.perf_counter()
        resp = await self.client.post(
            "/api/stock/analyze",
            json={"symbol": "FPT", "personal_cashflow": DEMO_CASHFLOW},
        )
        elapsed_s = time.perf_counter() - t0

        # API MUST return immediately without waiting for `release_save`!
        self.assertEqual(resp.status_code, 200)
        self.assertLess(elapsed_s, 1.0)
        body = resp.json()
        self.assertEqual(body["pipeline_meta"]["news_source"], "web_search")
        self.assertTrue(body["pipeline_meta"]["news_save_scheduled"])
        self.assertEqual(body["stock_news"], "Tin mới WebSearch cho FPT hôm nay.")

        # Step 4 received the WebSearch text
        _, memo_kwargs = self.fake_generator.generate_memo_from_records.call_args
        self.assertEqual(memo_kwargs["news_context"], "Tin mới WebSearch cho FPT hôm nay.")
        self.web_search.search_with_input.assert_awaited_once_with("HOSE:FPT")

        # Background save was indeed kicked off and finishes once released
        await asyncio.wait_for(save_started.wait(), timeout=1.0)
        release_save.set()
        await wait_for_background_saves()
        self.market.save_stock_info.assert_awaited_once_with(
            "FPT",
            "Tin mới WebSearch cho FPT hôm nay.",
            exchange="HOSE",
        )

    async def test_stream_starts_news_prefetch_before_steps_and_saves_parallel_with_step4(self):
        prefetch_started = False
        save_called_before_memo_finished = False

        async def fake_cached_lookup(stock_name: str, exchange: str = "HOSE"):
            nonlocal prefetch_started
            prefetch_started = True
            await asyncio.sleep(0.02)
            return None

        async def fake_memo_gen(**kwargs):
            nonlocal save_called_before_memo_finished
            await asyncio.sleep(0.02)
            save_called_before_memo_finished = self.market.save_stock_info.await_count >= 1
            return FAKE_MEMO

        self.market.get_cached_stock_info = AsyncMock(side_effect=fake_cached_lookup)
        self.web_search.search_with_input = AsyncMock(return_value="Tin mới cho PVS sàn HNX.")
        self.fake_generator.generate_memo_from_records = AsyncMock(side_effect=fake_memo_gen)

        resp = await self.client.post(
            "/api/stock/analyze/stream",
            json={"symbol": "PVS", "personal_cashflow": DEMO_CASHFLOW},
        )
        self.assertEqual(resp.status_code, 200)
        await wait_for_background_saves()

        events = _parse_sse(resp.text)
        done_payload = events[-1][1]
        self.assertTrue(prefetch_started)
        self.assertTrue(save_called_before_memo_finished)
        self.assertEqual(done_payload["stock_news"], "Tin mới cho PVS sàn HNX.")
        self.assertEqual(done_payload["pipeline_meta"]["news_source"], "web_search")
        self.assertTrue(done_payload["pipeline_meta"]["news_save_scheduled"])
        self.web_search.search_with_input.assert_awaited_once_with("HNX:PVS")
        self.market.save_stock_info.assert_awaited_once_with(
            "PVS",
            "Tin mới cho PVS sàn HNX.",
            exchange="HNX",
        )


if __name__ == "__main__":
    unittest.main()

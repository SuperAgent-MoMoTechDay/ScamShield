import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, patch

import httpx

from backend.DataContract.data_contracts import GoldInfo, StockInfo
from backend.Database import FirebaseError, MarketInfo


class MarketInfoTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.documents = {}
        self.requests = []
        self.error_status = None
        self.conflict = False
        self.now = datetime(2026, 11, 23, 0, 30, tzinfo=timezone.utc)
        self.search = AsyncMock()
        self.search.search.return_value = "Gold prices and sources"
        self.search.search_with_input.return_value = "Stock information and sources"
        self.market = MarketInfo(project_id="test-project", search=self.search)

        def respond(request):
            self.requests.append(request)
            if self.error_status:
                return httpx.Response(self.error_status, json={"error": {"message": "UNAVAILABLE"}})
            path = request.url.path
            if request.method == "GET":
                if path not in self.documents:
                    return httpx.Response(404, json={"error": {"message": "NOT_FOUND"}})
                return httpx.Response(200, json={"fields": self.documents[path]})
            self.assertEqual(request.method, "POST")
            path += "/" + request.url.params["documentId"]
            fields = json.loads(request.content)["fields"]
            if self.conflict:
                fields["gold_info"] = {"stringValue": "Concurrent winner"}
                self.documents[path] = fields
                return httpx.Response(409, json={"error": {"message": "ALREADY_EXISTS"}})
            if path in self.documents:
                return httpx.Response(409, json={"error": {"message": "ALREADY_EXISTS"}})
            self.documents[path] = fields
            return httpx.Response(200, json={"fields": fields})

        client = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        patches = [
            patch("backend.Database.market_info.httpx.AsyncClient",
                  side_effect=lambda **kwargs: client(transport=transport, **kwargs)),
            patch.object(self.market, "_headers", AsyncMock(return_value={"Authorization": "Bearer test-backend-token"})),
            patch("backend.Database.market_info.datetime", wraps=datetime),
        ]
        for patcher in patches:
            result = patcher.start()
            self.addCleanup(patcher.stop)
        result.now.side_effect = lambda tz: self.now.astimezone(tz)

    async def test_stock_first_request_saves_and_second_request_reuses(self):
        first = await self.market.get_stock_info(" fpt ")
        second = await self.market.get_stock_info("FPT")
        self.assertIsInstance(first, StockInfo)
        self.assertEqual(first, second)
        self.assertEqual(first.stock_name, "FPT")
        self.search.search_with_input.assert_awaited_once_with("HOSE:FPT")
        self.assertEqual(len(self.documents), 1)
        self.assertTrue(next(iter(self.documents)).endswith("/StockInfo/HOSE_FPT_2026-11-23"))
        fields = next(iter(self.documents.values()))
        self.assertEqual(set(fields), {"stock_name", "stock_info", "date", "updated_at"})
        self.assertIn("timestampValue", fields["updated_at"])

    async def test_gold_first_request_saves_and_second_request_reuses(self):
        first = await self.market.get_gold_info()
        self.assertEqual(first, GoldInfo("Gold prices and sources"))
        self.assertEqual(first, await self.market.get_gold_info())
        self.search.search.assert_awaited_once_with()
        self.assertTrue(next(iter(self.documents)).endswith("/GoldInfo/2026-11-23"))

    async def test_new_day_fetches_again_and_preserves_history(self):
        await self.market.get_stock_info("FPT")
        await self.market.get_gold_info()
        self.now += timedelta(days=1)
        await self.market.get_stock_info("FPT")
        await self.market.get_gold_info()
        self.assertEqual(len(self.documents), 4)
        self.assertEqual(self.search.search.await_count, 2)
        self.assertEqual(self.search.search_with_input.await_count, 2)

    async def test_vietnam_midnight_is_used_even_when_utc_day_is_previous(self):
        self.now = datetime(2026, 11, 22, 17, 1, tzinfo=timezone.utc)
        stock = await self.market.get_stock_info("FPT")
        await self.market.get_gold_info()
        self.assertEqual(stock.date.isoformat(), "2026-11-23")
        self.assertTrue(all(path.endswith("2026-11-23") for path in self.documents))

    async def test_distinct_symbols_and_exchanges_use_distinct_documents(self):
        await self.market.get_stock_info("FPT")
        await self.market.get_stock_info("VNM")
        await self.market.get_stock_info("FPT", exchange="HNX")
        self.assertEqual(len(self.documents), 3)
        self.assertEqual(self.search.search_with_input.await_count, 3)

    async def test_cache_hit_does_not_require_search_credentials(self):
        await self.market.get_gold_info()
        self.market.search = None
        with patch("backend.Database.market_info.WebSearch", side_effect=AssertionError("Cache hit called search")):
            self.assertEqual(await self.market.get_gold_info(), GoldInfo("Gold prices and sources"))

    async def test_invalid_symbol_does_not_request_firestore_or_search(self):
        for symbol in ("", "FPT/invalid", "../FPT"):
            with self.assertRaises(ValueError):
                await self.market.get_stock_info(symbol)
        self.assertEqual(self.requests, [])
        self.search.search_with_input.assert_not_awaited()

    async def test_firestore_read_failure_is_not_treated_as_cache_miss(self):
        self.error_status = 403
        with self.assertRaisesRegex(FirebaseError, "UNAVAILABLE"):
            await self.market.get_gold_info()
        self.search.search.assert_not_awaited()
        self.assertEqual(self.documents, {})

    async def test_empty_search_result_is_not_cached(self):
        self.search.search.return_value = "   "
        with self.assertRaisesRegex(ValueError, "empty"):
            await self.market.get_gold_info()
        self.assertEqual(self.documents, {})
        self.assertEqual(len(self.requests), 1)

    async def test_search_failure_is_not_cached(self):
        self.search.search.side_effect = RuntimeError("Search unavailable")
        with self.assertRaisesRegex(RuntimeError, "Search unavailable"):
            await self.market.get_gold_info()
        self.assertEqual(self.documents, {})

    async def test_concurrent_create_preserves_winning_document(self):
        self.conflict = True
        gold = await self.market.get_gold_info()
        self.assertEqual(gold, GoldInfo("Concurrent winner"))
        self.assertEqual([request.method for request in self.requests], ["GET", "POST", "GET"])

    async def test_backend_authorization_uses_and_refreshes_adc_credentials(self):
        credentials = Mock()
        credentials.before_request.side_effect = (
            lambda request, method, url, headers: headers.update({"authorization": "Bearer test-token"})
        )
        market = MarketInfo(project_id="test-project")
        with (
            patch("google.auth.default", return_value=(credentials, "test-project")) as default,
            patch("backend.Database.market_info.asyncio.to_thread", AsyncMock(side_effect=lambda function: function())),
        ):
            for _ in range(2):
                headers = await market._headers("GET", market.documents_url)
                self.assertEqual(headers["authorization"], "Bearer test-token")
        default.assert_called_once_with(scopes=["https://www.googleapis.com/auth/datastore"])
        self.assertEqual(credentials.before_request.call_count, 2)

    async def test_missing_adc_reports_setup_error_without_credential_details(self):
        from google.auth.exceptions import DefaultCredentialsError

        market = MarketInfo(project_id="test-project")
        with (
            patch("google.auth.default", side_effect=DefaultCredentialsError("private credential details")),
            patch("backend.Database.market_info.asyncio.to_thread", AsyncMock(side_effect=lambda function: function())),
        ):
            with self.assertRaisesRegex(FirebaseError, "Application Default Credentials") as caught:
                await market._headers("GET", market.documents_url)
        self.assertNotIn("private credential details", str(caught.exception))

    async def test_get_cached_and_save_stock_info_split_flow(self):
        # 1. Cache miss returns None without calling WebSearch
        cached_before = await self.market.get_cached_stock_info("VCB", exchange="HOSE")
        self.assertIsNone(cached_before)
        self.search.search_with_input.assert_not_awaited()

        # 2. Save explicitly -> stored in Firestore under StockInfo/HOSE_VCB_2026-11-23
        saved = await self.market.save_stock_info("VCB", "VCB news today", exchange="HOSE")
        self.assertEqual(saved.stock_name, "VCB")
        self.assertEqual(saved.stock_info, "VCB news today")

        # 3. Subsequent cached lookup returns saved StockInfo
        cached_after = await self.market.get_cached_stock_info(" vcb ", exchange=" hose ")
        self.assertEqual(cached_after, saved)
        self.search.search_with_input.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()

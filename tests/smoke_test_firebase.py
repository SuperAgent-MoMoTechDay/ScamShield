import asyncio
import sys
from datetime import datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.Database import MarketInfo
from backend.Database.market_info import VIETNAM_TIMEZONE


class SmokeSearch:
    def __init__(self):
        self.stock_calls = 0
        self.gold_calls = 0

    async def search_with_input(self, stock):
        self.stock_calls += 1
        return "SMOKE TEST: Firebase stock insert/read verification. This is test data, not financial information."

    async def search(self):
        self.gold_calls += 1
        return "SMOKE TEST: Firebase gold insert/read verification. This is test data, not a gold price."


async def main():
    search = SmokeSearch()
    market = MarketInfo(search=search)
    today = datetime.now(VIETNAM_TIMEZONE).date()
    stock_id = f"TEST_SMOKETEST_{today.isoformat()}"
    gold_id = f"SMOKE_TEST_{today.isoformat()}"
    first_stock = await market.get_stock_info("SMOKETEST", exchange="TEST")
    second_stock = await market.get_stock_info("SMOKETEST", exchange="TEST")
    assert first_stock == second_stock
    first_gold = await market._get_or_fetch("GoldInfo", gold_id, today)
    second_gold = await market._get_or_fetch("GoldInfo", gold_id, today)
    assert first_gold == second_gold
    assert search.stock_calls <= 1 and search.gold_calls <= 1
    async with httpx.AsyncClient(timeout=20) as client:
        for collection, document_id, expected in (
            ("StockInfo", stock_id, {"stock_name", "stock_info", "date", "updated_at"}),
            ("GoldInfo", gold_id, {"gold_info", "date", "updated_at"}),
        ):
            response = await market._request(client, "GET", f"{market.documents_url}/{collection}/{document_id}")
            fields = market._check_response(response)["fields"]
            assert set(fields) == expected
            assert fields["date"]["stringValue"] == today.isoformat()
            assert "timestampValue" in fields["updated_at"]
            print(f"PASS: insert/read/cache {collection}/{document_id}")
    print("PASS: test data is isolated from the daily real gold cache; no LLM calls")


if __name__ == "__main__":
    asyncio.run(main())

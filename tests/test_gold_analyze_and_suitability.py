import json
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.APIs.app import create_app
from backend.APIs.gold_router import clear_gold_quant_cache
import backend.gold.market as gold_market


def _make_synthetic_pnj_points(count: int = 75, *, end: date = date(2026, 11, 30)) -> list[dict]:
    points: list[dict] = []
    sell = 120_000_000
    for i in range(count):
        day = end - timedelta(days=count - 1 - i)
        # Gentle oscillating movement + a realistic dip in the middle with wider spread
        delta = ((i % 7) - 3) * 350_000 + (220_000 if i % 5 == 0 else -120_000)
        if 30 <= i <= 38:
            delta -= 1_200_000
        sell = max(90_000_000, sell + delta)
        spread = 3_800_000 if 30 <= i <= 40 else 2_400_000
        buy = sell - spread
        points.append({
            "product": "sjc",
            "date": day.isoformat(),
            "buy": buy,
            "sell": sell,
            "quoted_at": f"{day.isoformat()}T15:00:00+07:00",
        })
    return points


class GoldDiskCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_disk_cache_reads_past_days_and_backfills_new_day(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_path = Path(tmpdir) / "pnj_history_cache.json"
            today = date(2026, 12, 1)
            day_minus_2 = (today - timedelta(days=2)).isoformat()
            day_minus_1 = (today - timedelta(days=1)).isoformat()
            today_iso = today.isoformat()

            # Pre-seed disk cache with day_minus_2 settled quote
            cache_path.write_text(
                json.dumps({
                    "schema_version": 1,
                    "days": {
                        day_minus_2: [
                            {
                                "product": "sjc",
                                "date": day_minus_2,
                                "buy": 130_000_000,
                                "sell": 133_000_000,
                                "quoted_at": f"{day_minus_2}T15:00:00+07:00",
                            }
                        ]
                    },
                }),
                encoding="utf-8",
            )

            fetched_dates: list[str] = []

            class FakeResponse:
                def __init__(self, payload: dict):
                    self._payload = payload

                def raise_for_status(self):
                    return None

                def json(self):
                    return self._payload

            class FakeClient:
                def __init__(self, *args, **kwargs):
                    pass

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return None

                async def get(self, url, params=None):
                    raw_d = params["date"]
                    fetched_dates.append(raw_d)
                    dd_mm_yyyy = f"{raw_d[6:8]}/{raw_d[4:6]}/{raw_d[0:4]} 14:00:00"
                    return FakeResponse({
                        "locations": [
                            {
                                "name": "TPHCM",
                                "gold_type": [
                                    {
                                        "name": "SJC",
                                        "data": [
                                            {"gia_mua": "131.000", "gia_ban": "134.500", "updated_at": dd_mm_yyyy}
                                        ],
                                    }
                                ],
                            }
                        ]
                    })

            class FakeDatetime:
                @classmethod
                def now(cls, tz=None):
                    from datetime import datetime
                    return datetime(2026, 12, 1, 14, 0, 0, tzinfo=tz)

                @classmethod
                def strptime(cls, val, fmt):
                    from datetime import datetime
                    return datetime.strptime(val, fmt)

            with (
                patch.object(gold_market, "CACHE_FILE", cache_path),
                patch.object(gold_market, "_CACHE", {}),
                patch.object(gold_market, "_DISK_CACHE", {}),
                patch.object(gold_market, "_DISK_LOADED", False),
                patch.object(gold_market, "datetime", FakeDatetime),
                patch.object(gold_market.httpx, "AsyncClient", FakeClient),
            ):
                result = await gold_market.get_gold_history("sjc", 2)

            # day_minus_2 came from disk without hitting network; day_minus_1 and today were fetched
            self.assertNotIn(day_minus_2.replace("-", ""), fetched_dates)
            self.assertIn(day_minus_1.replace("-", ""), fetched_dates)
            self.assertIn(today_iso.replace("-", ""), fetched_dates)
            self.assertEqual(len(result["points"]), 3)

            # Verify newly fetched days were persisted back to disk
            persisted = json.loads(cache_path.read_text(encoding="utf-8"))
            self.assertIn(day_minus_1, persisted["days"])
            self.assertIn(today_iso, persisted["days"])


class GoldAnalyzeAndSuitabilityTests(unittest.TestCase):
    def setUp(self):
        clear_gold_quant_cache()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.points = _make_synthetic_pnj_points(75)

    def test_analyze_pnj_mode_with_cashflow_and_quant_cache_hit(self):
        mock_history = {
            "product": "sjc",
            "name": "Vàng miếng SJC",
            "source": "PNJ",
            "source_url": "https://giavang.pnj.com.vn/",
            "currency": "VND",
            "weight_unit": "lượng",
            "points": self.points,
            "requested_start": self.points[0]["date"],
            "requested_end": self.points[-1]["date"],
            "missing_days": 0,
            "failed_days": 0,
        }
        healthy_cashflow = {
            "income": 35_000_000,
            "essential_spending": 12_000_000,
            "non_essential": 4_000_000,
            "repay": 2_000_000,
            "liquidity": 220_000_000,
            "invest": 30_000_000,
        }

        with patch("backend.APIs.gold_router.get_gold_history", new_callable=AsyncMock) as hist:
            hist.return_value = mock_history
            resp1 = self.client.post(
                "/api/gold/analyze",
                json={
                    "source_mode": "pnj",
                    "product": "sjc",
                    "horizon": 21,
                    "intended_investment_vnd": 30_000_000,
                    "personal_cashflow": healthy_cashflow,
                    "use_saved_cashflow": False,
                },
            )
            self.assertEqual(resp1.status_code, 200)
            data1 = resp1.json()
            self.assertEqual(data1["product"], "sjc")
            self.assertTrue(data1["cashflow_checked"])
            self.assertFalse(data1["history_meta"]["quant_cache_hit"])
            self.assertIn(data1["suitability_status"], ("SUITABLE", "CAUTION", "NOT_SUITABLE", "BLOCKED"))
            self.assertIsNotNone(data1["cash_stress"])
            self.assertIsNotNone(data1["cashflow_analysis"])
            self.assertGreater(data1["order_reality"]["estimated_chi"], 0)
            self.assertGreater(data1["order_reality"]["breakeven_gain_pct"], 0)
            self.assertGreater(data1["sizing_recommendation"]["recommended_max_for_gold_vnd"], 0)

            # Second request changes only intended_investment_vnd -> must hit quant cache (< 2ms path)
            resp2 = self.client.post(
                "/api/gold/analyze",
                json={
                    "source_mode": "pnj",
                    "product": "sjc",
                    "horizon": 21,
                    "intended_investment_vnd": 300_000_000,  # exceeds liquidity -> BLOCKED
                    "personal_cashflow": healthy_cashflow,
                    "use_saved_cashflow": False,
                },
            )
            self.assertEqual(resp2.status_code, 200)
            data2 = resp2.json()
            self.assertTrue(data2["history_meta"]["quant_cache_hit"])
            self.assertEqual(data2["suitability_status"], "BLOCKED")
            self.assertTrue(any(f["rule_id"] == "CF-01" for f in data2["cashflow_risk_flags"]))

    def test_analyze_csv_mode_works_without_pnj_network(self):
        csv_lines = ["date,buy_price,sell_price"]
        for pt in self.points[:20]:
            csv_lines.append(f"{pt['date']},{pt['buy']},{pt['sell']}")
        resp = self.client.post(
            "/api/gold/analyze",
            json={
                "source_mode": "csv",
                "quotes_csv": "\n".join(csv_lines),
                "feed": {
                    "gold_type": "Vàng DOJI 9999",
                    "market": "VN",
                    "source": "DOJI CSV",
                    "currency": "VND",
                    "weight_unit": "lượng",
                },
                "horizon": 7,
                "intended_investment_vnd": 25_000_000,
                "use_saved_cashflow": False,
            },
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["source_mode"], "csv")
        self.assertEqual(data["product_name"], "Vàng DOJI 9999")
        self.assertFalse(data["cashflow_checked"])
        self.assertIsNotNone(data["cash_stress"])


if __name__ == "__main__":
    unittest.main()

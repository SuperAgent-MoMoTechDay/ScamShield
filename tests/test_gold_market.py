import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.APIs.app import create_app
from backend.gold.market import normalize_quotes


class GoldMarketTests(unittest.TestCase):
    def test_product_identity_units_and_latest_daily_quote(self):
        payload = {"locations": [
            {"name": "TPHCM", "gold_type": [
                {"name": "PNJ", "data": [{"gia_mua": "1.000", "gia_ban": "2.000", "updated_at": "30/11/2026 15:00:00"}]},
                {"name": "SJC", "data": [
                    {"gia_mua": "130.000", "gia_ban": "134.000", "updated_at": "30/11/2026 08:00:00"},
                    {"gia_mua": "131.200", "gia_ban": "135.700", "updated_at": "30/11/2026 13:20:28"},
                ]},
            ]},
            {"name": "Giá vàng nữ trang", "gold_type": [
                {"name": "Nhẫn Trơn PNJ 999.9", "data": [
                    {"gia_mua": "127.500", "gia_ban": "133.700", "updated_at": "30/11/2026 07:50:11"},
                ]},
            ]},
        ]}
        rows = normalize_quotes(payload, "2026-11-30")
        self.assertEqual([(row["product"], row["buy"], row["sell"]) for row in rows], [
            ("sjc", 131_200_000, 135_700_000), ("pnj-ring", 127_500_000, 133_700_000),
        ])
        with self.assertRaises(ValueError):
            normalize_quotes(payload, "2026-11-29")

    def test_history_contract_and_invalid_query(self):
        with TestClient(create_app()) as client:
            with patch("backend.APIs.gold_router.get_gold_history", new_callable=AsyncMock) as history:
                history.return_value = {"points": []}
                response = client.get("/api/gold/history?product=pnj-ring&days=90")
                self.assertEqual(response.status_code, 200)
                history.assert_awaited_once_with("pnj-ring", 90)
                self.assertEqual(client.get("/api/gold/history?product=other").status_code, 422)
                self.assertEqual(client.get("/api/gold/history?days=999").status_code, 422)
                history.side_effect = ValueError("Chưa đủ lịch sử giá")
                self.assertEqual(client.get("/api/gold/history").status_code, 503)

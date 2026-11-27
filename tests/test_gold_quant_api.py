import unittest

from fastapi.testclient import TestClient

from backend.APIs.app import create_app


class GoldQuantApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.payload = {
            "feed": {
                "gold_type": "SJC",
                "market": "VN",
                "source": "test",
                "currency": "VND",
                "weight_unit": "luong",
            },
            "quotes_csv": "date,buy_price,sell_price\n2024-01-01,98,100\n2024-01-02,98,100",
            "horizon": 1,
            "investment_amount": "100000000",
        }

    def test_registered_route_returns_compact_json(self):
        response = self.client.post("/api/gold/quant", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/json")
        output = response.json()
        self.assertEqual(output["summary"]["spread_ratio"], 0.02)
        self.assertEqual(output["cash_stress"]["immediate_exit_loss"], 2_000_000)
        self.assertNotIn("returns", output["historical_risk"])

    def test_bad_csv_has_validation_error(self):
        self.payload["quotes_csv"] += "\n2024-01-02,99,100"
        response = self.client.post("/api/gold/quant", json=self.payload)
        self.assertEqual(response.status_code, 422)
        self.assertIn("duplicate date", response.json()["detail"])

    def test_request_rejects_oversized_simulation(self):
        self.payload["simulations"] = 20_001
        response = self.client.post("/api/gold/quant", json=self.payload)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "simulations"])

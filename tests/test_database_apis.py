import unittest
from datetime import date
from unittest.mock import AsyncMock

import httpx

from backend.APIs.app import create_app
from backend.APIs.database_router import get_market_info, get_user_account
from backend.DataContract.data_contracts import GoldInfo, StockInfo
from backend.Database import FirebaseError

SESSION = {
    "uid": "user-123",
    "idToken": "test-id-token",
    "refreshToken": "test-refresh-token",
    "expiresIn": "3600",
    "account": {
        "Name": "User",
        "Email": "user@example.com",
        "PersonalCashflow": None,
    },
}

CASHFLOW = {
    "income": 100,
    "essential_spending": 20,
    "non_essential": 10,
    "repay": 5,
    "liquidity": 40,
    "invest": 25,
}


class DatabaseAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_app()
        self.accounts = AsyncMock()
        self.market = AsyncMock()
        self.app.dependency_overrides[get_user_account] = lambda: self.accounts
        self.app.dependency_overrides[get_market_info] = lambda: self.market
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url="http://test",
        )

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_password_reset_is_public_and_validates_email(self):
        response = await self.client.post("/api/auth/forgot-password", json={"email": " user@example.com "})
        self.assertEqual(response.status_code, 200)
        self.assertIn("message", response.json())
        self.accounts.send_password_reset_email.assert_awaited_once_with("user@example.com")
        for email in ("", "invalid", "a@@b.com", "a b@example.com"):
            with self.subTest(email=email):
                invalid = await self.client.post("/api/auth/forgot-password", json={"email": email})
                self.assertEqual(invalid.status_code, 422)

    async def test_password_reset_reports_rate_limit(self):
        self.accounts.send_password_reset_email.side_effect = FirebaseError("TOO_MANY_ATTEMPTS_TRY_LATER")
        response = await self.client.post("/api/auth/forgot-password", json={"email": "user@example.com"})
        self.assertEqual(response.status_code, 429)

    async def test_health(self):
        response = await self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    async def test_register_success_without_cashflow(self):
        self.accounts.register.return_value = SESSION
        response = await self.client.post(
            "/api/auth/register",
            json={"name": " User ", "email": " user@example.com ", "password": "password123"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), SESSION)
        self.accounts.register.assert_awaited_once_with(
            name="User",
            email="user@example.com",
            password="password123",
            personal_cashflow=None,
        )

    async def test_register_success_with_cashflow(self):
        session_with_cashflow = {
            **SESSION,
            "account": {**SESSION["account"], "PersonalCashflow": CASHFLOW},
        }
        self.accounts.register.return_value = session_with_cashflow
        response = await self.client.post(
            "/api/auth/register",
            json={
                "name": "User",
                "email": "user@example.com",
                "password": "password123",
                "personal_cashflow": CASHFLOW,
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["account"]["PersonalCashflow"], CASHFLOW)
        self.accounts.register.assert_awaited_once_with(
            name="User",
            email="user@example.com",
            password="password123",
            personal_cashflow=CASHFLOW,
        )

    async def test_register_rejects_invalid_payloads(self):
        invalid_payloads = [
            {"name": "   ", "email": "user@example.com", "password": "password123"},
            {
                "name": "User",
                "email": "user@example.com",
                "password": "password123",
                "personal_cashflow": {"income": 100},
            },
            {
                "name": "User",
                "email": "user@example.com",
                "password": "password123",
                "personal_cashflow": {**CASHFLOW, "invest": True},
            },
            {
                "name": "User",
                "email": "user@example.com",
                "password": "password123",
                "personal_cashflow": {**CASHFLOW, "repay": "5"},
            },
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = await self.client.post("/api/auth/register", json=payload)
                self.assertEqual(response.status_code, 422)
        self.accounts.register.assert_not_awaited()

    async def test_register_maps_firebase_errors(self):
        cases = [
            ("EMAIL_EXISTS", 409),
            ("WEAK_PASSWORD : Password should be at least 6 characters", 400),
            ("PERMISSION_DENIED", 403),
            ("Firebase request failed; check connectivity", 503),
        ]
        for message, expected_status in cases:
            with self.subTest(message=message):
                self.accounts.register.side_effect = FirebaseError(message)
                response = await self.client.post(
                    "/api/auth/register",
                    json={"name": "User", "email": "user@example.com", "password": "pw"},
                )
                self.assertEqual(response.status_code, expected_status)
                self.assertEqual(response.json()["detail"], message)

    async def test_login_success(self):
        self.accounts.login.return_value = SESSION
        response = await self.client.post(
            "/api/auth/login",
            json={"email": " user@example.com ", "password": "password123"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), SESSION)
        self.accounts.login.assert_awaited_once_with(
            email="user@example.com",
            password="password123",
        )

    async def test_login_maps_invalid_credentials(self):
        self.accounts.login.side_effect = FirebaseError("INVALID_LOGIN_CREDENTIALS")
        response = await self.client.post(
            "/api/auth/login",
            json={"email": "user@example.com", "password": "wrong"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"], "INVALID_LOGIN_CREDENTIALS")

    async def test_refresh_token_success_and_error(self):
        self.accounts.refresh_token.return_value = SESSION
        response = await self.client.post(
            "/api/auth/refresh",
            json={"refresh_token": " test-refresh-token "},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), SESSION)
        self.accounts.refresh_token.assert_awaited_once_with("test-refresh-token")

        self.accounts.refresh_token.side_effect = FirebaseError("INVALID_REFRESH_TOKEN")
        error_response = await self.client.post(
            "/api/auth/refresh",
            json={"refresh_token": "bad-token"},
        )
        self.assertEqual(error_response.status_code, 401)

    async def test_user_endpoints_require_bearer_token(self):
        for method, path, body in (
            ("GET", "/api/user/me", None),
            ("GET", "/api/user/cashflow", None),
            ("PUT", "/api/user/cashflow", CASHFLOW),
            ("PATCH", "/api/user/cashflow", {"income": 120}),
            ("DELETE", "/api/user/cashflow", None),
            ("PATCH", "/api/user/profile", {"name": "New Name"}),
        ):
            with self.subTest(method=method, path=path):
                response = await self.client.request(method, path, json=body)
                self.assertEqual(response.status_code, 401)

    async def test_get_current_user_success(self):
        expected = {"uid": SESSION["uid"], "account": SESSION["account"]}
        self.accounts.get_profile.return_value = expected
        response = await self.client.get(
            "/api/user/me",
            headers={"Authorization": "Bearer test-id-token"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), expected)
        self.accounts.get_profile.assert_awaited_once_with("test-id-token")

    async def test_upsert_and_clear_user_cashflow(self):
        updated = {
            "uid": SESSION["uid"],
            "account": {**SESSION["account"], "PersonalCashflow": CASHFLOW},
        }
        self.accounts.update_personal_cashflow.return_value = updated
        response = await self.client.put(
            "/api/user/cashflow",
            headers={"Authorization": "Bearer test-id-token"},
            json=CASHFLOW,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), updated)
        self.accounts.update_personal_cashflow.assert_awaited_once_with("test-id-token", CASHFLOW)

        cleared = {"uid": SESSION["uid"], "account": SESSION["account"]}
        self.accounts.update_personal_cashflow.return_value = cleared
        delete_response = await self.client.delete(
            "/api/user/cashflow",
            headers={"Authorization": "Bearer test-id-token"},
        )
        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.json(), cleared)
        self.accounts.update_personal_cashflow.assert_awaited_with("test-id-token", None)

    async def test_get_and_patch_user_cashflow(self):
        self.accounts.get_personal_cashflow.return_value = {
            "uid": SESSION["uid"],
            "personal_cashflow": CASHFLOW,
        }
        get_resp = await self.client.get(
            "/api/user/cashflow",
            headers={"Authorization": "Bearer test-id-token"},
        )
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(
            get_resp.json(),
            {"uid": SESSION["uid"], "personal_cashflow": CASHFLOW},
        )
        self.accounts.get_personal_cashflow.assert_awaited_once_with("test-id-token")

        updated_cf = {**CASHFLOW, "income": 200}
        updated_profile = {
            "uid": SESSION["uid"],
            "account": {**SESSION["account"], "PersonalCashflow": updated_cf},
        }
        self.accounts.patch_personal_cashflow.return_value = updated_profile
        patch_resp = await self.client.patch(
            "/api/user/cashflow",
            headers={"Authorization": "Bearer test-id-token"},
            json={"income": 200},
        )
        self.assertEqual(patch_resp.status_code, 200)
        self.assertEqual(patch_resp.json(), updated_profile)
        self.accounts.patch_personal_cashflow.assert_awaited_once_with(
            "test-id-token", {"income": 200}
        )

    async def test_cashflow_rejects_negative_and_empty_patch_payloads(self):
        bad_put = await self.client.put(
            "/api/user/cashflow",
            headers={"Authorization": "Bearer test-id-token"},
            json={**CASHFLOW, "income": -5},
        )
        self.assertEqual(bad_put.status_code, 422)

        for invalid_patch in ({}, {"income": None}, {"invest": -1}, {"unknown": 1}):
            with self.subTest(invalid_patch=invalid_patch):
                bad_patch = await self.client.patch(
                    "/api/user/cashflow",
                    headers={"Authorization": "Bearer test-id-token"},
                    json=invalid_patch,
                )
                self.assertEqual(bad_patch.status_code, 422)
        self.accounts.patch_personal_cashflow.assert_not_awaited()

    async def test_cashflow_maps_firestore_status_codes_accurately(self):
        for fb_message, expected_status in (
            ("PERMISSION_DENIED: Missing or insufficient permissions.", 403),
            ("UNAUTHENTICATED: Request had invalid authentication credentials.", 401),
            ("INVALID_ARGUMENT: Invalid field value", 400),
            ("NOT_FOUND: No document to update", 404),
        ):
            with self.subTest(fb_message=fb_message):
                self.accounts.update_personal_cashflow.side_effect = FirebaseError(fb_message)
                resp = await self.client.put(
                    "/api/user/cashflow",
                    headers={"Authorization": "Bearer test-id-token"},
                    json=CASHFLOW,
                )
                self.assertEqual(resp.status_code, expected_status)
                self.assertEqual(resp.json()["detail"], fb_message)

    async def test_patch_user_profile_variants_and_validation(self):
        updated_name = {
            "uid": SESSION["uid"],
            "account": {**SESSION["account"], "Name": "New Name"},
        }
        self.accounts.update_profile.return_value = updated_name
        response = await self.client.patch(
            "/api/user/profile",
            headers={"Authorization": "Bearer test-id-token"},
            json={"name": " New Name "},
        )
        self.assertEqual(response.status_code, 200)
        self.accounts.update_profile.assert_awaited_once_with("test-id-token", name="New Name")

        self.accounts.update_profile.reset_mock()
        self.accounts.update_profile.return_value = {"uid": SESSION["uid"], "account": SESSION["account"]}
        clear_cf = await self.client.patch(
            "/api/user/profile",
            headers={"Authorization": "Bearer test-id-token"},
            json={"personal_cashflow": None},
        )
        self.assertEqual(clear_cf.status_code, 200)
        self.accounts.update_profile.assert_awaited_once_with("test-id-token", personal_cashflow=None)

        for invalid in ({}, {"name": None}, {"name": "   "}):
            with self.subTest(invalid=invalid):
                bad = await self.client.patch(
                    "/api/user/profile",
                    headers={"Authorization": "Bearer test-id-token"},
                    json=invalid,
                )
                self.assertEqual(bad.status_code, 422)

    async def test_post_stock_info_inserts_or_returns_cache(self):
        self.market.get_stock_info.return_value = StockInfo(
            stock_name="FPT",
            stock_info="FPT stock summary",
            date=date(2026, 11, 24),
        )
        response = await self.client.post(
            "/api/market/stock",
            json={"stock_name": " fpt ", "exchange": " HOSE "},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "stock_name": "FPT",
                "stock_info": "FPT stock summary",
                "date": "2026-11-24",
            },
        )
        self.market.get_stock_info.assert_awaited_once_with("fpt", exchange="HOSE")

    async def test_get_stock_info_default_exchange(self):
        self.market.get_stock_info.return_value = StockInfo(
            stock_name="AAPL",
            stock_info="AAPL stock summary",
            date=date(2026, 11, 24),
        )
        response = await self.client.get("/api/market/stock/AAPL?exchange=NASDAQ")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["stock_name"], "AAPL")
        self.market.get_stock_info.assert_awaited_once_with("AAPL", exchange="NASDAQ")

    async def test_stock_info_invalid_symbol_returns_400(self):
        self.market.get_stock_info.side_effect = ValueError("Invalid stock symbol or exchange")
        response = await self.client.post(
            "/api/market/stock",
            json={"stock_name": "FPT/bad"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Invalid stock symbol or exchange")

    async def test_post_and_get_gold_info(self):
        self.market.get_gold_info.return_value = GoldInfo(gold_info="SJC gold price")
        for method in ("POST", "GET"):
            with self.subTest(method=method):
                response = await self.client.request(method, "/api/market/gold")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"gold_info": "SJC gold price"})
        self.assertEqual(self.market.get_gold_info.await_count, 2)

    async def test_gold_info_empty_search_returns_502(self):
        self.market.get_gold_info.side_effect = ValueError(
            "Search returned empty market information; nothing was saved"
        )
        response = await self.client.post("/api/market/gold")
        self.assertEqual(response.status_code, 502)

    async def test_gold_info_missing_adc_returns_502(self):
        self.market.get_gold_info.side_effect = FirebaseError(
            "Backend Google credentials unavailable; configure Application Default Credentials"
        )
        response = await self.client.post("/api/market/gold")
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()

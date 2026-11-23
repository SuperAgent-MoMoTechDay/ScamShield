import json
import unittest
from unittest.mock import patch

import httpx

from backend.DataContract.data_contracts import PersonalCashflow
from backend.Database import FirebaseError, UserAccount


AUTH = {
    "localId": "user-123",
    "email": "user@example.com",
    "idToken": "test-id-token",
    "refreshToken": "test-refresh-token",
    "expiresIn": "3600",
}
CASHFLOW = dict(income=100, essential_spending=20, non_essential=10, repay=5, liquidity=40, invest=25)


class UserAccountTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.requests = []
        self.responses = []

        def respond(request):
            self.requests.append(request)
            status, body = self.responses.pop(0)
            return httpx.Response(status, json=body)

        client = httpx.AsyncClient
        self.client_class = client
        transport = httpx.MockTransport(respond)
        self.patcher = patch(
            "backend.Database.user_account.httpx.AsyncClient",
            side_effect=lambda **kwargs: client(transport=transport, **kwargs),
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.accounts = UserAccount(api_key="test-key", project_id="test-project")

    async def test_register_null_cashflow(self):
        self.responses = [(200, AUTH), (200, {})]
        session = await self.accounts.register(" User ", " user@example.com ", "password123")
        self.assertEqual(session["account"], {
            "Name": "User", "Email": AUTH["email"], "PersonalCashflow": None,
        })
        self.assertEqual(self.requests[0].url.path, "/v1/accounts:signUp")
        profile = json.loads(self.requests[1].content)["fields"]
        self.assertEqual(profile["PersonalCashflow"], {"nullValue": None})
        self.assertNotIn("password", profile)
        self.assertEqual(self.requests[1].url.params["documentId"], AUTH["localId"])
        self.assertEqual(self.requests[1].headers["Authorization"], "Bearer test-id-token")

    async def test_register_cashflow_accepts_dataclass_and_json_object(self):
        for cashflow in (CASHFLOW, PersonalCashflow(**CASHFLOW)):
            with self.subTest(cashflow=cashflow):
                self.responses = [(200, AUTH), (200, {})]
                session = await self.accounts.register("User", AUTH["email"], "password123", cashflow)
                self.assertEqual(session["account"]["PersonalCashflow"], CASHFLOW)
                profile = json.loads(self.requests[-1].content)["fields"]
                self.assertEqual(profile["PersonalCashflow"]["mapValue"]["fields"], {
                    key: {"doubleValue": value} for key, value in CASHFLOW.items()
                })

    async def test_invalid_cashflow_is_rejected_before_signup(self):
        for cashflow in ({"income": 1}, {**CASHFLOW, "income": float("nan")},
                         {**CASHFLOW, "invest": True}, {**CASHFLOW, "repay": "5"}):
            with self.subTest(cashflow=cashflow):
                with self.assertRaises((TypeError, ValueError)):
                    await self.accounts.register("User", AUTH["email"], "password123", cashflow)
        self.assertEqual(self.requests, [])

    async def test_login_reads_existing_profile_and_preserves_tokens(self):
        self.responses = [(200, AUTH), (200, {"fields": {
            "Name": {"stringValue": "User"}, "Email": {"stringValue": AUTH["email"]},
            "PersonalCashflow": {"mapValue": {"fields": {
                key: {"integerValue": str(value)} for key, value in CASHFLOW.items()
            }}},
        }})]
        session = await self.accounts.login(AUTH["email"], "password123")
        self.assertEqual(session["account"]["PersonalCashflow"], CASHFLOW)
        self.assertEqual(session["idToken"], AUTH["idToken"])
        self.assertEqual(self.requests[0].url.path, "/v1/accounts:signInWithPassword")
        self.assertEqual(self.requests[1].method, "GET")
        self.assertTrue(self.requests[1].url.path.endswith("/UserAccount/user-123"))

    async def test_login_null_cashflow(self):
        self.responses = [(200, AUTH), (200, {"fields": {
            "Name": {"stringValue": "User"}, "Email": {"stringValue": AUTH["email"]},
            "PersonalCashflow": {"nullValue": None},
        }})]
        session = await self.accounts.login(AUTH["email"], "password123")
        self.assertIsNone(session["account"]["PersonalCashflow"])

    async def test_auth_errors_do_not_write_profiles(self):
        for action in ("register", "login"):
            error = "EMAIL_EXISTS" if action == "register" else "INVALID_LOGIN_CREDENTIALS"
            self.responses = [(400, {"error": {"message": error}})]
            args = ("User", AUTH["email"], "password123") if action == "register" else (AUTH["email"], "wrong")
            with self.assertRaisesRegex(FirebaseError, error):
                await getattr(self.accounts, action)(*args)
        self.assertEqual(len(self.requests), 2)

    async def test_blank_name_is_rejected_before_signup(self):
        with self.assertRaisesRegex(ValueError, "Name"):
            await self.accounts.register("   ", AUTH["email"], "password123")
        self.assertEqual(self.requests, [])

    async def test_network_errors_do_not_expose_api_key(self):
        with patch.object(self.client_class, "request", side_effect=httpx.ConnectError("secret-key-url")):
            with self.assertRaises(FirebaseError) as caught:
                await self.accounts.login(AUTH["email"], "password123")
        self.assertNotIn("secret-key-url", str(caught.exception))

    async def test_failed_profile_creation_rolls_back_new_auth_user(self):
        self.responses = [(200, AUTH), (403, {"error": {"message": "PERMISSION_DENIED"}}), (200, {})]
        with self.assertRaisesRegex(FirebaseError, "PERMISSION_DENIED"):
            await self.accounts.register("User", AUTH["email"], "password123")
        self.assertEqual(self.requests[-1].url.path, "/v1/accounts:delete")

    async def test_rollback_failure_reports_incomplete_registration(self):
        self.responses = [(200, AUTH), (403, {"error": {"message": "PERMISSION_DENIED"}}),
                          (400, {"error": {"message": "TOKEN_EXPIRED"}})]
        with self.assertRaisesRegex(FirebaseError, "Auth rollback failed"):
            await self.accounts.register("User", AUTH["email"], "password123")


if __name__ == "__main__":
    unittest.main()

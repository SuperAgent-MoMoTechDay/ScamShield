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

    async def test_password_reset_sends_vietnamese_firebase_email(self):
        self.responses = [(200, {"email": "user@example.com"})]
        await self.accounts.send_password_reset_email(" user@example.com ")
        request = self.requests[0]
        self.assertEqual(request.url.path, "/v1/accounts:sendOobCode")
        self.assertEqual(request.headers["X-Firebase-Locale"], "vi")
        self.assertEqual(json.loads(request.content), {"requestType": "PASSWORD_RESET", "email": "user@example.com"})

    async def test_password_reset_hides_unknown_email_but_preserves_delivery_errors(self):
        self.responses = [(400, {"error": {"message": "EMAIL_NOT_FOUND"}})]
        await self.accounts.send_password_reset_email("unknown@example.com")
        self.responses = [(400, {"error": {"message": "TOO_MANY_ATTEMPTS_TRY_LATER"}})]
        with self.assertRaises(FirebaseError):
            await self.accounts.send_password_reset_email("user@example.com")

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

    async def test_refresh_token_returns_new_session_and_profile(self):
        self.responses = [
            (200, {
                "user_id": AUTH["localId"],
                "id_token": "new-id-token",
                "refresh_token": "new-refresh-token",
                "expires_in": "3600",
            }),
            (200, {"fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"nullValue": None},
            }}),
        ]
        session = await self.accounts.refresh_token(" old-refresh-token ")
        self.assertEqual(session["uid"], AUTH["localId"])
        self.assertEqual(session["idToken"], "new-id-token")
        self.assertEqual(session["refreshToken"], "new-refresh-token")
        self.assertEqual(session["account"]["Email"], AUTH["email"])
        self.assertEqual(self.requests[0].url.host, "securetoken.googleapis.com")
        self.assertEqual(self.requests[1].headers["Authorization"], "Bearer new-id-token")

    async def test_refresh_token_rejects_blank_before_request(self):
        with self.assertRaisesRegex(ValueError, "Refresh token"):
            await self.accounts.refresh_token("   ")
        self.assertEqual(self.requests, [])

    async def test_get_profile_looks_up_uid_and_reads_document(self):
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (200, {"fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"mapValue": {"fields": {
                    key: {"doubleValue": value} for key, value in CASHFLOW.items()
                }}},
            }}),
        ]
        profile = await self.accounts.get_profile(" test-id-token ")
        self.assertEqual(profile["uid"], AUTH["localId"])
        self.assertEqual(profile["account"]["PersonalCashflow"], CASHFLOW)
        self.assertEqual(self.requests[0].url.path, "/v1/accounts:lookup")
        self.assertEqual(self.requests[1].method, "GET")
        self.assertTrue(self.requests[1].url.path.endswith("/UserAccount/user-123"))

    async def test_update_personal_cashflow_patches_only_cashflow_and_accepts_null(self):
        for cashflow, expected in (
            (PersonalCashflow(**CASHFLOW), {
                "mapValue": {"fields": {key: {"doubleValue": value} for key, value in CASHFLOW.items()}}
            }),
            (None, {"nullValue": None}),
        ):
            with self.subTest(cashflow=cashflow):
                self.requests.clear()
                self.responses = [
                    (200, {"users": [{"localId": AUTH["localId"]}]}),
                    (200, {"fields": {
                        "Name": {"stringValue": "User"},
                        "Email": {"stringValue": AUTH["email"]},
                        "PersonalCashflow": expected,
                    }}),
                ]
                profile = await self.accounts.update_personal_cashflow("test-id-token", cashflow)
                self.assertEqual(profile["uid"], AUTH["localId"])
                self.assertEqual(
                    profile["account"]["PersonalCashflow"],
                    CASHFLOW if cashflow is not None else None,
                )
                patch_req = self.requests[1]
                self.assertEqual(patch_req.method, "PATCH")
                self.assertEqual(patch_req.url.params.get_list("updateMask.fieldPaths"), ["PersonalCashflow"])
                self.assertEqual(patch_req.url.params["currentDocument.exists"], "true")
                self.assertEqual(json.loads(patch_req.content)["fields"], {"PersonalCashflow": expected})

    async def test_update_profile_patches_name_and_cashflow(self):
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (200, {"fields": {
                "Name": {"stringValue": "New Name"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"mapValue": {"fields": {
                    key: {"doubleValue": value} for key, value in CASHFLOW.items()
                }}},
            }}),
        ]
        profile = await self.accounts.update_profile(
            "test-id-token", name=" New Name ", personal_cashflow=CASHFLOW
        )
        self.assertEqual(profile["account"]["Name"], "New Name")
        patch_req = self.requests[1]
        self.assertEqual(
            patch_req.url.params.get_list("updateMask.fieldPaths"),
            ["Name", "PersonalCashflow"],
        )

    async def test_update_profile_rejects_invalid_inputs_before_request(self):
        with self.assertRaises(ValueError):
            await self.accounts.update_profile("test-id-token")
        with self.assertRaises(ValueError):
            await self.accounts.update_profile("test-id-token", name="   ")
        with self.assertRaises(ValueError):
            await self.accounts.update_personal_cashflow("   ", CASHFLOW)
        with self.assertRaises((TypeError, ValueError)):
            await self.accounts.update_personal_cashflow("test-id-token", {"income": 1})
        with self.assertRaises(ValueError):
            await self.accounts.update_personal_cashflow("test-id-token", {**CASHFLOW, "income": -10})
        self.assertEqual(self.requests, [])

    async def test_get_personal_cashflow_returns_uid_and_cashflow(self):
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (200, {"fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"mapValue": {"fields": {
                    key: {"doubleValue": value} for key, value in CASHFLOW.items()
                }}},
            }}),
        ]
        result = await self.accounts.get_personal_cashflow("test-id-token")
        self.assertEqual(result, {"uid": AUTH["localId"], "personal_cashflow": CASHFLOW})

    async def test_patch_personal_cashflow_merges_existing_fields(self):
        merged = {**CASHFLOW, "income": 150.0, "invest": 35.0}
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (200, {"updateTime": "2026-11-28T00:00:00Z", "fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"mapValue": {"fields": {
                    key: {"doubleValue": value} for key, value in CASHFLOW.items()
                }}},
            }}),
            (200, {"fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"mapValue": {"fields": {
                    key: {"doubleValue": value} for key, value in merged.items()
                }}},
            }}),
        ]
        profile = await self.accounts.patch_personal_cashflow(
            "test-id-token", {"income": 150, "invest": 35}
        )
        self.assertEqual(profile["account"]["PersonalCashflow"], merged)
        patch_req = self.requests[2]
        self.assertEqual(patch_req.method, "PATCH")
        self.assertEqual(
            patch_req.url.params.get_list("updateMask.fieldPaths"),
            ["PersonalCashflow"],
        )
        self.assertEqual(patch_req.url.params["currentDocument.updateTime"], "2026-11-28T00:00:00Z")
        self.assertEqual(
            json.loads(patch_req.content)["fields"]["PersonalCashflow"]["mapValue"]["fields"],
            {key: {"doubleValue": value} for key, value in merged.items()},
        )

    async def test_patch_personal_cashflow_requires_all_fields_when_uninitialized(self):
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (200, {"fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"nullValue": None},
            }}),
        ]
        with self.assertRaisesRegex(ValueError, "not initialized"):
            await self.accounts.patch_personal_cashflow("test-id-token", {"income": 150})
        self.assertEqual(len(self.requests), 2)

    async def test_patch_rejects_stale_profile_without_retrying_a_destructive_write(self):
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (200, {"updateTime": "2026-11-28T00:00:00Z", "fields": {
                "Name": {"stringValue": "User"},
                "Email": {"stringValue": AUTH["email"]},
                "PersonalCashflow": {"mapValue": {"fields": {
                    key: {"doubleValue": value} for key, value in CASHFLOW.items()
                }}},
            }}),
            (400, {"error": {"status": "FAILED_PRECONDITION", "message": "The profile changed"}}),
        ]
        with self.assertRaisesRegex(FirebaseError, "FAILED_PRECONDITION"):
            await self.accounts.patch_personal_cashflow("test-id-token", {"invest": 50})
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(self.requests[-1].url.params["currentDocument.updateTime"], "2026-11-28T00:00:00Z")

    async def test_patch_personal_cashflow_rejects_invalid_inputs_before_request(self):
        with self.assertRaises(ValueError):
            await self.accounts.patch_personal_cashflow("test-id-token", {})
        with self.assertRaises(ValueError):
            await self.accounts.patch_personal_cashflow("test-id-token", {"unknown": 10})
        with self.assertRaises(ValueError):
            await self.accounts.patch_personal_cashflow("test-id-token", {"income": -1})
        self.assertEqual(self.requests, [])

    async def test_firestore_error_preserves_canonical_status_code(self):
        self.responses = [
            (200, {"users": [{"localId": AUTH["localId"]}]}),
            (403, {"error": {
                "code": 403,
                "message": "Missing or insufficient permissions.",
                "status": "PERMISSION_DENIED",
            }}),
        ]
        with self.assertRaises(FirebaseError) as caught:
            await self.accounts.update_personal_cashflow("test-id-token", CASHFLOW)
        self.assertEqual(
            str(caught.exception),
            "PERMISSION_DENIED: Missing or insufficient permissions.",
        )


if __name__ == "__main__":
    unittest.main()

import copy
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx

from backend.APIs.app import create_app
from backend.APIs.database_router import get_user_account
from backend.APIs.venture_router import (
    clear_venture_memo_cache,
    get_optional_web_search,
    get_venture_intake_client_factory,
    get_venture_memo_generator_factory,
)
from backend.APIs.venture_schemas import VentureAnalysisResponse
from backend.Database import UserAccount, VentureConversations
from backend.VentureAdvisor import VentureDevilAdvocateMemoGenerator, VentureIntakeLLMClient


DOCUMENTS = "projects/test-project/databases/(default)/documents"
CONVERSATION_PATH = f"{DOCUMENTS}/UserAccount/user-123/VentureConversations/conversation-1"
TIMESTAMP = datetime(2026, 11, 29, 3, tzinfo=timezone.utc)
HEADERS = {"Authorization": "Bearer test-id-token"}
LOOKUP = (200, {"users": [{"localId": "user-123"}]})
CASHFLOW = {"income": 6000000, "essential_spending": 3000000, "non_essential": 500000,
            "repay": 0, "liquidity": 20000000, "invest": 10000000}
INPUT = {
    "idea_text": "Mở xe cà phê mang đi với vốn 10 triệu",
    "capital_vnd": 10000000, "weekly_hours": 15,
    "user_overrides": {"monthly_fixed_rent_vnd": 1000000},
    "personal_cashflow": None, "use_saved_cashflow": True,
    "include_web_signals": True, "enable_market_web_search": False,
    "include_ai_memo": False, "minimum_reserve_months": 2,
    "n_simulations": 2000, "seed": 17, "reasoning_effort": "low",
}
REPORT = {
    "verdict": "CAUTION_MICRO_TEST", "risk_score": 30,
    "ml_classification": {"archetype": "MICRO_OFFLINE_FNB", "scam_probability": 0.04},
    "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": ["Chi phí thuê chỗ"]},
    "market_intelligence": {
        "data_tier_used": "TIER_1",
        "resolved_parameters": {"monthly_fixed_rent_vnd": 1000000},
        "assumed_parameters": ["Giá bán lấy từ benchmark"],
    },
    "polymorphic_simulation": {"monte_carlo_summary": {"n_simulations": 2000, "prob_loss_pct": 36.2}},
    "opportunity_cost_comparison": [{"option": "part_time", "monthly_return_vnd": 2000000}],
    "cashflow_stress_test": {"minimum_reserve_months": 2, "available_capital_vnd": 10000000},
    "triggered_rules": [{"rule_id": "OTH-T01", "severity": "medium"}],
    "validation_playbook": {"is_enabled": True, "max_test_budget_vnd": 1500000},
    "ecosystem_links": {"recommended_contract_checker": "rental_contract"},
    "ai_memo": None,
}
CONVERSATION = {
    "title": "Kịch bản mở xe cà phê", "created_at": TIMESTAMP, "updated_at": TIMESTAMP,
    "last_message_preview": "", "latest_analysis_id": None, "active_analysis_id": None,
    "archived": False, "schema_version": 1,
}
ANALYSIS = {
    "source_message_id": "message-1", "request_id": "request-1", "parent_analysis_id": "analysis-previous",
    "status": "completed", "input_snapshot": INPUT, "cashflow_snapshot": CASHFLOW,
    "cashflow_source": "saved_profile", "created_at": TIMESTAMP, "completed_at": TIMESTAMP,
    "result": REPORT, "error": None, "memo_status": "not_requested", "memo_generated_at": None,
    "execution_meta": {"seed_used": 17, "benchmark_version": "test-v1", "pipeline_version": "test-v1"},
    "schema_version": 1,
}


def firestore_value(value):
    """Build Firestore REST fixtures from the test's expected application data."""
    if value is None:
        return {"nullValue": None}
    if isinstance(value, bool):
        return {"booleanValue": value}
    if isinstance(value, int):
        return {"integerValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if isinstance(value, datetime):
        return {"timestampValue": value.isoformat()}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, list):
        return {"arrayValue": {"values": [firestore_value(item) for item in value]}}
    return {"mapValue": {"fields": {key: firestore_value(item) for key, item in value.items()}}}


def firestore_document(path, fields):
    return {"name": path, "fields": {key: firestore_value(value) for key, value in fields.items()}}


class VentureHistoryAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.responses = []
        self.app = create_app()
        accounts = UserAccount(api_key="test-key", project_id="test-project")
        self.app.dependency_overrides[get_user_account] = lambda: accounts
        self.client_class = httpx.AsyncClient
        self.client = self.client_class(
            transport=httpx.ASGITransport(app=self.app), base_url="http://test",
        )

        def respond(request):
            self.requests.append(request)
            status, body = self.responses.pop(0)
            if request.method == "POST" and request.url.host == "firestore.googleapis.com" and status < 400:
                body = {
                    "name": f"{DOCUMENTS}/UserAccount/user-123/VentureConversations/"
                            f"{request.url.params['documentId']}",
                    **json.loads(request.content),
                }
            return httpx.Response(status, json=body)

        transport = httpx.MockTransport(respond)
        self.patcher = patch(
            "backend.Database.venture_conversations.httpx.AsyncClient",
            side_effect=lambda **kwargs: self.client_class(transport=transport, **kwargs),
        )
        self.patcher.start()

    async def asyncTearDown(self):
        self.patcher.stop()
        await self.client.aclose()
        self.assertEqual(self.responses, [], "Some expected Firebase requests were not made")

    async def read_analysis(self, fields):
        self.responses = [LOOKUP, (200, firestore_document(CONVERSATION_PATH, CONVERSATION)),
                          (200, firestore_document(f"{CONVERSATION_PATH}/Analyses/analysis-1", fields))]
        response = await self.client.get(
            "/api/market/other/conversations/conversation-1/analyses/analysis-1", headers=HEADERS,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response

    async def test_create_persists_metadata_with_verified_uid_and_default_or_trimmed_title(self):
        for payload, title in (({}, "Hội thoại tư vấn kinh doanh mới"), ({"title": "  Xe cà phê  "}, "Xe cà phê")):
            with self.subTest(payload=payload):
                self.responses = [LOOKUP, (200, {})]
                response = await self.client.post("/api/market/other/conversations", headers=HEADERS, json=payload)
                self.assertEqual(response.status_code, 201, response.text)
                body = response.json()
                self.assertEqual(body["title"], title)
                self.assertIsNone(body["active_analysis_id"])
                self.assertIsNone(body["latest_analysis_id"])
                lookup, create = self.requests[-2:]
                self.assertEqual(lookup.url.path, "/v1/accounts:lookup")
                self.assertEqual(json.loads(lookup.content), {"idToken": "test-id-token"})
                self.assertTrue(create.url.path.endswith("/UserAccount/user-123/VentureConversations"))
                self.assertEqual(create.headers["Authorization"], HEADERS["Authorization"])
                self.assertEqual(create.url.params["documentId"], body["id"])
                fields = json.loads(create.content)["fields"]
                self.assertEqual(set(fields), set(CONVERSATION))
                self.assertEqual(fields["created_at"], fields["updated_at"])
                self.assertEqual(fields["archived"], {"booleanValue": False})
                self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_conversation_pagination_forwards_returned_cursor_and_stable_order(self):
        self.responses = [LOOKUP, (200, {"documents": [firestore_document(CONVERSATION_PATH, CONVERSATION)],
                                        "nextPageToken": "page-2"})]
        response = await self.client.get("/api/market/other/conversations?limit=2", headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["items"][0]["id"], "conversation-1")
        token = response.json()["next_page_token"]
        self.assertEqual(token, "page-2")
        self.assertEqual(self.requests[-1].url.params["orderBy"], "updated_at desc, __name__ desc")
        self.responses = [LOOKUP, (200, {})]
        response = await self.client.get(
            "/api/market/other/conversations", headers=HEADERS, params={"limit": 2, "page_token": token},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"items": [], "next_page_token": None})
        self.assertEqual(dict(self.requests[-1].url.params), {
            "pageSize": "2", "pageToken": "page-2", "orderBy": "updated_at desc, __name__ desc",
        })

    async def test_messages_support_text_analysis_and_memo_links(self):
        for message_type in ("text", "analysis_result", "memo_result"):
            with self.subTest(message_type=message_type):
                message = {
                    "role": "assistant", "type": message_type, "content": "So sánh hai phương án",
                    "analysis_ids": ["analysis-previous", "analysis-1"], "reply_to_message_id": "user-message",
                    "request_id": "request-1", "status": "completed", "created_at": TIMESTAMP,
                }
                self.responses = [LOOKUP, (200, firestore_document(CONVERSATION_PATH, CONVERSATION)),
                                  (200, {"documents": [firestore_document(f"{CONVERSATION_PATH}/Messages/message-1", message)],
                                         "nextPageToken": "page-2"})]
                response = await self.client.get(
                    "/api/market/other/conversations/conversation-1/messages", headers=HEADERS,
                    params={"limit": 1, "page_token": "page-1"},
                )
                self.assertEqual(response.status_code, 200, response.text)
                item = response.json()["items"][0]
                self.assertEqual(item["type"], message_type)
                self.assertEqual(item["analysis_ids"], ["analysis-previous", "analysis-1"])
                self.assertEqual(item["reply_to_message_id"], "user-message")
                self.assertEqual(response.json()["next_page_token"], "page-2")
                self.assertEqual(dict(self.requests[-1].url.params), {
                    "pageSize": "1", "pageToken": "page-1", "orderBy": "created_at asc, __name__ asc",
                })
                self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_existing_conversation_with_no_messages_returns_empty_page(self):
        self.responses = [LOOKUP, (200, firestore_document(CONVERSATION_PATH, CONVERSATION)), (200, {})]
        response = await self.client.get("/api/market/other/conversations/conversation-1/messages", headers=HEADERS)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"items": [], "next_page_token": None})

    async def test_saved_scenario_restores_inputs_cashflow_report_and_execution_metadata(self):
        response = await self.read_analysis(ANALYSIS)
        data = response.json()
        self.assertEqual(data["id"], "analysis-1")
        self.assertEqual(data["parent_analysis_id"], "analysis-previous")
        self.assertEqual(data["input_snapshot"]["user_overrides"], {
            "unit_cost_vnd": None, "expected_price_vnd": None, "expected_monthly_units": None,
            "expected_daily_customers": None, "monthly_fixed_rent_vnd": 1000000,
            "sunk_equipment_capex_vnd": None, "promised_return_pct_per_month": None,
        })
        for key, value in INPUT.items():
            if key != "user_overrides":
                self.assertEqual(data["input_snapshot"][key], value)
        self.assertEqual(data["cashflow_snapshot"], CASHFLOW)
        self.assertEqual(data["cashflow_source"], "saved_profile")
        self.assertEqual(data["result"], REPORT)
        self.assertEqual(data["execution_meta"], ANALYSIS["execution_meta"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertTrue(self.requests[-1].url.path.endswith("/VentureConversations/conversation-1/Analyses/analysis-1"))

    async def test_all_cashflow_sources_preserve_snapshot_without_loading_current_profile(self):
        for source in ("request", "saved_profile", "none"):
            with self.subTest(source=source):
                analysis = copy.deepcopy(ANALYSIS)
                analysis["cashflow_source"] = source
                analysis["cashflow_snapshot"] = None if source == "none" else CASHFLOW
                response = await self.read_analysis(analysis)
                self.assertEqual(response.json()["cashflow_source"], source)
                self.assertEqual(response.json()["cashflow_snapshot"], analysis["cashflow_snapshot"])
                self.assertTrue(self.requests[-2].url.path.endswith("/VentureConversations/conversation-1"))

    async def test_scam_block_is_completed_with_no_simulation(self):
        analysis = copy.deepcopy(ANALYSIS)
        analysis["result"].update({
            "verdict": "SCAM_BLOCK", "risk_score": 100, "polymorphic_simulation": None,
            "opportunity_cost_comparison": [], "validation_playbook": {"is_enabled": False},
        })
        response = await self.read_analysis(analysis)
        self.assertEqual(response.json()["status"], "completed")
        self.assertEqual(response.json()["result"]["verdict"], "SCAM_BLOCK")
        self.assertIsNone(response.json()["result"]["polymorphic_simulation"])
        self.assertIsNone(response.json()["error"])

    async def test_memo_status_and_result_are_independent_of_analysis_completion(self):
        for status in ("not_requested", "processing", "completed", "failed"):
            with self.subTest(status=status):
                analysis = copy.deepcopy(ANALYSIS)
                analysis["memo_status"] = status
                if status == "completed":
                    analysis["memo_generated_at"] = TIMESTAMP
                    analysis["result"]["ai_memo"] = {
                        "headline": "Kiểm chứng lượng khách trước khi thuê chỗ",
                        "memo_source": "deterministic_fallback",
                    }
                response = await self.read_analysis(analysis)
                self.assertEqual(response.json()["status"], "completed")
                self.assertEqual(response.json()["memo_status"], status)
                self.assertEqual(response.json()["result"]["ai_memo"], analysis["result"]["ai_memo"])

    async def test_processing_and_failed_analyses_can_have_null_result(self):
        for status in ("processing", "failed"):
            with self.subTest(status=status):
                analysis = copy.deepcopy(ANALYSIS)
                analysis.update({"status": status, "result": None, "completed_at": None})
                if status == "failed":
                    analysis["error"] = {"code": "ANALYSIS_FAILED", "message": "Không thể phân tích ý tưởng"}
                response = await self.read_analysis(analysis)
                self.assertEqual(response.json()["status"], status)
                self.assertIsNone(response.json()["result"])
                self.assertEqual(response.json()["error"], analysis["error"])

    async def test_missing_conversation_is_scoped_to_authenticated_user(self):
        for suffix in ("messages", "analyses/analysis-1"):
            self.responses = [(200, {"users": [{"localId": "other-user"}]}),
                              (404, {"error": {"status": "NOT_FOUND"}})]
            response = await self.client.get(f"/api/market/other/conversations/conversation-1/{suffix}", headers=HEADERS)
            self.assertEqual(response.status_code, 404)
            self.assertTrue(self.requests[-1].url.path.endswith("/UserAccount/other-user/VentureConversations/conversation-1"))

    async def test_missing_analysis_returns_404(self):
        self.responses = [LOOKUP, (200, firestore_document(CONVERSATION_PATH, CONVERSATION)),
                          (404, {"error": {"status": "NOT_FOUND"}})]
        response = await self.client.get("/api/market/other/conversations/conversation-1/analyses/missing", headers=HEADERS)
        self.assertEqual(response.status_code, 404)

    async def test_all_four_endpoints_require_bearer_token(self):
        for method, path, kwargs in (
            ("POST", "conversations", {"json": {}}),
            ("GET", "conversations", {}),
            ("GET", "conversations/conversation-1/messages", {}),
            ("GET", "conversations/conversation-1/analyses/analysis-1", {}),
        ):
            response = await self.client.request(method, f"/api/market/other/{path}", **kwargs)
            self.assertEqual(response.status_code, 401)
        self.assertEqual(self.requests, [])

    async def test_invalid_and_expired_tokens_stop_before_firestore(self):
        for body in ({"error": {"message": "INVALID_ID_TOKEN"}}, {"error": {"message": "TOKEN_EXPIRED"}}, {"users": []}):
            self.responses = [(400 if "error" in body else 200, body)]
            response = await self.client.get("/api/market/other/conversations", headers=HEADERS)
            self.assertEqual(response.status_code, 401)
            self.assertEqual(self.requests[-1].url.host, "identitytoolkit.googleapis.com")

    async def test_invalid_title_ids_and_page_limits_fail_before_network(self):
        for payload in ({"title": " "}, {"title": "x" * 201}, {"title": None}, {"uid": "other-user"}):
            response = await self.client.post("/api/market/other/conversations", headers=HEADERS, json=payload)
            self.assertEqual(response.status_code, 422)
        for path in ("conversations", "conversations/conversation-1/messages"):
            for query in ("limit=0", "limit=101", "page_token=", "limit=abc"):
                response = await self.client.get(f"/api/market/other/{path}?{query}", headers=HEADERS)
                self.assertEqual(response.status_code, 422)
        for path in ("conversations/bad.id/messages", "conversations/conversation-1/analyses/bad.id"):
            response = await self.client.get(f"/api/market/other/{path}", headers=HEADERS)
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

    async def test_firebase_errors_and_failed_create_are_propagated(self):
        for code, status in (("PERMISSION_DENIED", 403), ("UNAVAILABLE", 503), ("INVALID_ARGUMENT", 400)):
            self.responses = [LOOKUP, (400, {"error": {"status": code}})]
            response = await self.client.get("/api/market/other/conversations", headers=HEADERS)
            self.assertEqual(response.status_code, status)
        self.responses = [LOOKUP, (403, {"error": {"status": "PERMISSION_DENIED"}})]
        response = await self.client.post("/api/market/other/conversations", headers=HEADERS, json={})
        self.assertEqual(response.status_code, 403)

    async def test_network_errors_do_not_expose_credentials(self):
        with patch.object(self.client_class, "request", side_effect=httpx.ConnectError("secret-token-in-url")):
            request = self.client.build_request("GET", "/api/market/other/conversations", headers=HEADERS)
            response = await self.client.send(request)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret-token-in-url", response.text)

    async def test_openapi_documents_history_auth_without_requiring_auth_for_benchmarks(self):
        paths = self.app.openapi()["paths"]
        for path, method in (
            ("/api/market/other/conversations", "post"),
            ("/api/market/other/conversations", "get"),
            ("/api/market/other/conversations/{conversation_id}/messages", "get"),
            ("/api/market/other/conversations/{conversation_id}/analyses/{analysis_id}", "get"),
        ):
            self.assertIn("HTTPBearer", paths[path][method]["security"][0])
        self.assertNotIn("security", paths["/api/market/other/benchmarks"]["get"])

    def _install_offline_venture_overrides(self):
        class _OfflineIntakeClient(VentureIntakeLLMClient):
            def __init__(self):
                super().__init__(openai_api_key="", deepseek_api_key="")

            async def call_llm_structured_intake(self, idea_text, capital_vnd, weekly_hours):
                return (
                    {
                        "predicted_label": "MICRO_OFFLINE_FNB",
                        "confidence": 0.94,
                        "scam_probability": 0.03,
                        "scam_scheme_type": "NONE",
                        "sub_category_id": "takeaway_coffee_tea_cart",
                        "is_partnership_or_rental": True,
                        "counterparty_name": None,
                        "extracted_financial_slots": {"monthly_fixed_rent_vnd": 1000000},
                        "forensic_analysis": {
                            "evidence_quotes": [],
                            "trap_mechanism_explanation": None,
                            "hidden_cost_warnings": ["Chi phí thuê chỗ và điện nước"],
                            "custom_field_checks": ["Đếm lượt người đi qua cổng trường 3 buổi sáng"],
                        },
                    },
                    "llm_primary_gpt",
                )

        self.app.dependency_overrides[get_optional_web_search] = lambda: None
        self.app.dependency_overrides[get_venture_intake_client_factory] = lambda: (
            lambda _: _OfflineIntakeClient()
        )
        self.app.dependency_overrides[get_venture_memo_generator_factory] = lambda: (
            lambda _: VentureDevilAdvocateMemoGenerator(openai_api_key="", deepseek_api_key="")
        )

    async def test_analyze_schedules_background_persistence_and_roundtrips_saved_analysis(self):
        self._install_offline_venture_overrides()
        self.responses = [
            LOOKUP,
            (200, {"name": f"{DOCUMENTS}/UserAccount/user-123"}),  # IAM GET user doc
            (200, {}),  # IAM POST VentureConversations
            (200, {}),  # IAM POST Messages (user)
            (200, {}),  # IAM POST Analyses
            (200, {}),  # IAM POST Messages (assistant)
            (200, {}),  # IAM PATCH VentureConversations metadata
        ]
        with patch(
            "backend.Database.venture_conversations.VentureConversations._iam_headers",
            new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
        ):
            response = await self.client.post(
                "/api/market/other/analyze",
                headers=HEADERS,
                json={
                    "idea_text": "Mở xe cà phê mang đi cổng trường với vốn 10 triệu",
                    "capital_vnd": 10_000_000,
                    "weekly_hours": 15,
                    "personal_cashflow": CASHFLOW,
                    "use_saved_cashflow": False,
                    "include_web_signals": False,
                    "seed": 17,
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        conv_id = response.headers.get("x-venture-conversation-id")
        analysis_id = response.headers.get("x-venture-analysis-id")
        self.assertTrue(conv_id)
        self.assertTrue(analysis_id)
        self.assertEqual(response.headers.get("cache-control"), "no-store")

        # Verify Firestore IAM write sequence & saved analysis schema round-trip
        paths = [req.url.path for req in self.requests]
        self.assertTrue(any(p.endswith("/UserAccount/user-123/VentureConversations") for p in paths))
        analysis_reqs = [
            req for req in self.requests
            if req.method == "POST" and req.url.path.endswith(f"/VentureConversations/{conv_id}/Analyses")
        ]
        self.assertEqual(len(analysis_reqs), 1)
        stored_doc = {
            "name": f"{DOCUMENTS}/UserAccount/user-123/VentureConversations/{conv_id}/Analyses/{analysis_id}",
            **json.loads(analysis_reqs[0].content),
        }
        decoded = VentureConversations._decode_document(stored_doc)
        validated = VentureAnalysisResponse.model_validate(decoded)
        self.assertEqual(validated.id, analysis_id)
        self.assertEqual(validated.status, "completed")
        self.assertEqual(validated.cashflow_source, "request")
        self.assertEqual(validated.cashflow_snapshot.model_dump(), CASHFLOW)
        self.assertEqual(validated.memo_status, "not_requested")
        self.assertEqual(validated.result.verdict, response.json()["verdict"])

        # Conversation metadata PATCH must occur last with both pointers set
        patch_req = self.requests[-1]
        self.assertEqual(patch_req.method, "PATCH")
        self.assertTrue(patch_req.url.path.endswith(f"/VentureConversations/{conv_id}"))
        patch_fields = json.loads(patch_req.content)["fields"]
        self.assertEqual(patch_fields["latest_analysis_id"], {"stringValue": analysis_id})
        self.assertEqual(patch_fields["active_analysis_id"], {"stringValue": analysis_id})

    async def test_analyze_appends_to_existing_conversation_and_preserves_parent_analysis_id(self):
        self._install_offline_venture_overrides()
        self.responses = [
            LOOKUP,
            (200, firestore_document(CONVERSATION_PATH, CONVERSATION)),  # IAM GET existing conversation
            (200, {}),  # IAM POST Messages (user)
            (200, {}),  # IAM POST Analyses
            (200, {}),  # IAM POST Messages (assistant)
            (200, {}),  # IAM PATCH VentureConversations
        ]
        with patch(
            "backend.Database.venture_conversations.VentureConversations._iam_headers",
            new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
        ):
            response = await self.client.post(
                "/api/market/other/analyze",
                headers=HEADERS,
                json={
                    "idea_text": "Thử tăng giá bán cà phê lên 22k với vốn 10 triệu",
                    "capital_vnd": 10_000_000,
                    "weekly_hours": 15,
                    "use_saved_cashflow": False,
                    "include_web_signals": False,
                    "conversation_id": "conversation-1",
                    "parent_analysis_id": "analysis-previous",
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers.get("x-venture-conversation-id"), "conversation-1")
        analysis_id = response.headers.get("x-venture-analysis-id")
        self.assertTrue(analysis_id)
        # Must NOT POST a new conversation document
        self.assertFalse(
            any(
                req.method == "POST" and req.url.path.endswith("/VentureConversations")
                for req in self.requests
            )
        )
        analysis_req = next(
            req for req in self.requests
            if req.method == "POST" and req.url.path.endswith("/VentureConversations/conversation-1/Analyses")
        )
        fields = json.loads(analysis_req.content)["fields"]
        self.assertEqual(fields["parent_analysis_id"], {"stringValue": "analysis-previous"})

    async def test_analyze_without_bearer_skips_persistence_and_rejects_invalid_conversation_id(self):
        self._install_offline_venture_overrides()
        bad = await self.client.post(
            "/api/market/other/analyze",
            headers=HEADERS,
            json={
                "idea_text": "Mở xe cà phê mang đi cổng trường với vốn 10 triệu",
                "capital_vnd": 10_000_000,
                "conversation_id": "bad.id",
            },
        )
        self.assertEqual(bad.status_code, 422)

        anon = await self.client.post(
            "/api/market/other/analyze",
            json={
                "idea_text": "Mở xe cà phê mang đi cổng trường với vốn 10 triệu",
                "capital_vnd": 10_000_000,
                "include_web_signals": False,
            },
        )
        self.assertEqual(anon.status_code, 200)
        self.assertIsNone(anon.headers.get("x-venture-conversation-id"))
        self.assertIsNone(anon.headers.get("x-venture-analysis-id"))
        self.assertEqual(self.requests, [])

    async def test_memo_persists_ai_memo_and_memo_result_message_to_saved_analysis(self):
        clear_venture_memo_cache()
        self._install_offline_venture_overrides()
        saved_analysis_doc = firestore_document(f"{CONVERSATION_PATH}/Analyses/analysis-1", ANALYSIS)
        self.responses = [
            LOOKUP,
            (200, saved_analysis_doc),  # IAM GET existing analysis
            (200, {}),  # IAM PATCH Analyses/analysis-1
            (200, {}),  # IAM POST Messages (memo_result)
            (200, {}),  # IAM PATCH VentureConversations/conversation-1
        ]
        with patch(
            "backend.Database.venture_conversations.VentureConversations._iam_headers",
            new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
        ):
            response = await self.client.post(
                "/api/market/other/memo",
                headers=HEADERS,
                json={
                    "analysis_result": REPORT,
                    "conversation_id": "conversation-1",
                    "analysis_id": "analysis-1",
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers.get("x-venture-conversation-id"), "conversation-1")
        self.assertEqual(response.headers.get("x-venture-analysis-id"), "analysis-1")
        memo_body = response.json()["ai_memo"]
        self.assertEqual(memo_body["memo_source"], "deterministic_fallback")

        patch_analysis_req = next(
            req for req in self.requests
            if req.method == "PATCH" and req.url.path.endswith("/Analyses/analysis-1")
        )
        patched_fields = json.loads(patch_analysis_req.content)["fields"]
        self.assertEqual(patched_fields["memo_status"], {"stringValue": "completed"})
        self.assertIn("timestampValue", patched_fields["memo_generated_at"])
        decoded_result = VentureConversations._decode_value(patched_fields["result"])
        self.assertEqual(decoded_result["ai_memo"], memo_body)

        memo_msg_req = next(
            req for req in self.requests
            if req.method == "POST" and req.url.path.endswith("/Messages")
        )
        msg_fields = json.loads(memo_msg_req.content)["fields"]
        self.assertEqual(msg_fields["type"], {"stringValue": "memo_result"})
        self.assertEqual(msg_fields["analysis_ids"], {"arrayValue": {"values": [{"stringValue": "analysis-1"}]}})

    async def test_analyze_still_returns_report_when_background_firebase_write_fails(self):
        from backend.Database import FirebaseError

        self._install_offline_venture_overrides()
        self.responses = [LOOKUP]
        with patch(
            "backend.Database.venture_conversations.VentureConversations._iam_headers",
            new=AsyncMock(side_effect=FirebaseError("ADC unavailable")),
        ):
            response = await self.client.post(
                "/api/market/other/analyze",
                headers=HEADERS,
                json={
                    "idea_text": "Mở xe cà phê mang đi cổng trường với vốn 10 triệu",
                    "capital_vnd": 10_000_000,
                    "weekly_hours": 15,
                    "use_saved_cashflow": False,
                    "include_web_signals": False,
                },
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("verdict", response.json())
        self.assertTrue(response.headers.get("x-venture-conversation-id"))
        self.assertTrue(response.headers.get("x-venture-analysis-id"))

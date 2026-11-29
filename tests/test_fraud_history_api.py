import copy
import json
import unittest
from unittest.mock import patch

import httpx

from backend.APIs.app import create_app
from backend.APIs.database_router import get_user_account
from backend.Database import UserAccount


DOCUMENTS = "projects/test-project/databases/(default)/documents"
CONVERSATION_PATH = f"{DOCUMENTS}/UserAccount/user-123/FraudConversations/conversation-1"
TIMESTAMP = "2026-11-29T03:00:00Z"
HEADERS = {"Authorization": "Bearer test-id-token"}
LOOKUP = (200, {"users": [{"localId": "user-123"}]})
CONVERSATION = {"name": CONVERSATION_PATH, "fields": {
    "title": {"stringValue": "Kiểm tra hợp đồng lao động"},
    "created_at": {"timestampValue": TIMESTAMP},
    "updated_at": {"timestampValue": TIMESTAMP},
    "last_message_preview": {"stringValue": ""},
    "latest_analysis_id": {"nullValue": None},
    "active_analysis_id": {"nullValue": None},
    "archived": {"booleanValue": False},
    "schema_version": {"integerValue": "1"},
}}
ANALYSIS = {"name": f"{CONVERSATION_PATH}/Analyses/analysis-1", "fields": {
    "source_message_id": {"stringValue": "message-1"},
    "request_id": {"stringValue": "request-1"},
    "operation": {"stringValue": "analyze_text"},
    "document_type": {"stringValue": "employment_contract"},
    "status": {"stringValue": "completed"},
    "include_web": {"booleanValue": False},
    "verification_origin": {"stringValue": "none"},
    "created_at": {"timestampValue": TIMESTAMP},
    "completed_at": {"timestampValue": TIMESTAMP},
    "schema_version": {"integerValue": "1"},
    "error": {"nullValue": None},
    "result": {"mapValue": {"fields": {
        "document": {"mapValue": {"fields": {
            "compensation": {"mapValue": {"fields": {
                "upfront_fee_vnd": {"integerValue": "2000000"},
                "base_salary_vnd": {"nullValue": None},
            }}},
            "risk_findings": {"arrayValue": {}},
        }}},
        "risk": {"mapValue": {"fields": {
            "pipeline_type": {"stringValue": "employment_contract"},
            "risk_score": {"integerValue": "45"},
            "verdict": {"stringValue": "HIGH"},
            "triggered_rules": {"arrayValue": {"values": [{"mapValue": {"fields": {
                "rule_id": {"stringValue": "EMP-R01"},
                "severity": {"stringValue": "high"},
            }}}]}},
        }}},
        "company_verification": {"nullValue": None},
        "verification_checklist": {"arrayValue": {"values": [{"stringValue": "Kiểm tra khoản phí trước khi nhận việc"}]}},
        "meta": {"mapValue": {"fields": {
            "model": {"stringValue": "test-model"},
            "latency_s": {"doubleValue": 0.42},
            "rule_config_hash": {"stringValue": "test-config-hash"},
        }}},
    }}},
}}


class FraudHistoryAPITests(unittest.IsolatedAsyncioTestCase):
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
                    "name": f"{DOCUMENTS}/UserAccount/user-123/FraudConversations/"
                            f"{request.url.params['documentId']}",
                    **json.loads(request.content),
                }
            return httpx.Response(status, json=body)

        transport = httpx.MockTransport(respond)
        self.patcher = patch(
            "backend.Database.fraud_conversations.httpx.AsyncClient",
            side_effect=lambda **kwargs: self.client_class(transport=transport, **kwargs),
        )
        self.patcher.start()

    async def asyncTearDown(self):
        self.patcher.stop()
        await self.client.aclose()
        self.assertEqual(self.responses, [], "Some expected Firebase requests were not made")

    async def read_analysis(self, document):
        self.responses = [LOOKUP, (200, CONVERSATION), (200, document)]
        response = await self.client.get(
            "/api/fraud/conversations/conversation-1/analyses/analysis-1", headers=HEADERS,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response

    async def test_create_uses_verified_uid_and_persists_initial_metadata(self):
        for payload, title in (({}, "Hội thoại kiểm tra gian lận mới"), ({"title": "  Kiểm tra hợp đồng  "}, "Kiểm tra hợp đồng")):
            with self.subTest(payload=payload):
                self.responses = [LOOKUP, (200, {})]
                response = await self.client.post("/api/fraud/conversations", headers=HEADERS, json=payload)
                self.assertEqual(response.status_code, 201, response.text)
                body = response.json()
                self.assertEqual(body["title"], title)
                self.assertIsNone(body["active_analysis_id"])
                self.assertIsNone(body["latest_analysis_id"])
                self.assertEqual(response.headers["cache-control"], "no-store")
                lookup, create = self.requests[-2:]
                self.assertEqual(lookup.url.path, "/v1/accounts:lookup")
                self.assertEqual(json.loads(lookup.content), {"idToken": "test-id-token"})
                self.assertTrue(create.url.path.endswith("/UserAccount/user-123/FraudConversations"))
                self.assertEqual(create.headers["Authorization"], HEADERS["Authorization"])
                self.assertEqual(create.url.params["documentId"], body["id"])
                fields = json.loads(create.content)["fields"]
                self.assertEqual(set(fields), set(CONVERSATION["fields"]))
                self.assertEqual(fields["created_at"], fields["updated_at"])
                self.assertEqual(fields["archived"], {"booleanValue": False})

    async def test_conversations_are_paginated_and_ordered_with_id_tiebreaker(self):
        self.responses = [LOOKUP, (200, {"documents": [CONVERSATION], "nextPageToken": "next-page"})]
        response = await self.client.get(
            "/api/fraud/conversations", headers=HEADERS, params={"limit": 2, "page_token": "previous-page"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["next_page_token"], "next-page")
        self.assertEqual(response.json()["items"][0]["id"], "conversation-1")
        self.assertEqual(response.json()["items"][0]["schema_version"], 1)
        self.assertEqual(dict(self.requests[-1].url.params), {
            "pageSize": "2", "pageToken": "previous-page", "orderBy": "updated_at desc, __name__ desc",
        })
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_empty_conversation_and_message_lists(self):
        for path, responses in (
            ("conversations", [LOOKUP, (200, {})]),
            ("conversations/conversation-1/messages", [LOOKUP, (200, CONVERSATION), (200, {})]),
        ):
            with self.subTest(path=path):
                self.responses = responses
                response = await self.client.get(f"/api/fraud/{path}", headers=HEADERS)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"items": [], "next_page_token": None})

    async def test_messages_support_chat_upload_and_structured_input(self):
        message_fields = {
            "role": {"stringValue": "user"},
            "content": {"stringValue": "Kiểm tra điều khoản thu phí"},
            "analysis_ids": {"arrayValue": {"values": [{"stringValue": "analysis-1"}]}},
            "created_at": {"timestampValue": TIMESTAMP},
            "status": {"stringValue": "completed"},
            "request_id": {"stringValue": "request-1"},
            "reply_to_message_id": {"nullValue": None},
            "attachments": {"arrayValue": {"values": [{"mapValue": {"fields": {
                "attachment_id": {"stringValue": "attachment-1"},
                "filename": {"stringValue": "hop-dong.pdf"},
                "content_type": {"stringValue": "application/pdf"},
                "size_bytes": {"integerValue": "12345"},
                "order": {"integerValue": "0"},
                "storage_path": {"nullValue": None},
            }}}]}},
        }
        for message_type in ("text", "document_upload", "structured_input", "analysis_result"):
            with self.subTest(message_type=message_type):
                message = {"name": f"{CONVERSATION_PATH}/Messages/message-1", "fields": {
                    **message_fields, "type": {"stringValue": message_type},
                }}
                self.responses = [LOOKUP, (200, CONVERSATION), (200, {"documents": [message], "nextPageToken": "page-2"})]
                response = await self.client.get(
                    "/api/fraud/conversations/conversation-1/messages", headers=HEADERS,
                    params={"limit": 1, "page_token": "page-1"},
                )
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()
                self.assertEqual(data["next_page_token"], "page-2")
                self.assertEqual(data["items"][0]["type"], message_type)
                self.assertEqual(data["items"][0]["analysis_ids"], ["analysis-1"])
                self.assertEqual(data["items"][0]["attachments"][0]["size_bytes"], 12345)
                self.assertEqual(self.requests[-1].url.params["orderBy"], "created_at asc, __name__ asc")
                self.assertEqual(self.requests[-1].url.params["pageToken"], "page-1")
                self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_saved_report_restores_document_risk_and_metadata(self):
        response = await self.read_analysis(ANALYSIS)
        body = response.json()
        self.assertEqual(body["id"], "analysis-1")
        self.assertEqual(body["operation"], "analyze_text")
        self.assertEqual(body["verification_origin"], "none")
        self.assertEqual(body["result"], {
            "document": {"compensation": {"upfront_fee_vnd": 2000000, "base_salary_vnd": None}, "risk_findings": []},
            "risk": {"pipeline_type": "employment_contract", "risk_score": 45, "verdict": "HIGH",
                     "triggered_rules": [{"rule_id": "EMP-R01", "severity": "high"}]},
            "company_verification": None,
            "verification_checklist": ["Kiểm tra khoản phí trước khi nhận việc"],
            "file_count": None,
            "meta": {"model": "test-model", "latency_s": 0.42, "rule_config_hash": "test-config-hash"},
        })
        self.assertTrue(self.requests[-1].url.path.endswith("/FraudConversations/conversation-1/Analyses/analysis-1"))
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_all_document_types_and_operation_modes_are_readable(self):
        cases = [
            ("employment_contract", "analyze_text"),
            ("investment_contract", "analyze_file"),
            ("rental_contract", "analyze_file"),
            ("real_estate", "evaluate"),
        ]
        for document_type, operation in cases:
            with self.subTest(document_type=document_type, operation=operation):
                analysis = copy.deepcopy(ANALYSIS)
                fields = analysis["fields"]
                fields["document_type"] = {"stringValue": document_type}
                fields["operation"] = {"stringValue": operation}
                fields["result"]["mapValue"]["fields"]["document"] = {"mapValue": {}}
                if operation == "analyze_file":
                    fields["result"]["mapValue"]["fields"]["file_count"] = {"integerValue": "2"}
                response = await self.read_analysis(analysis)
                self.assertEqual(response.json()["document_type"], document_type)
                self.assertEqual(response.json()["operation"], operation)
                self.assertEqual(response.json()["result"]["file_count"], 2 if operation == "analyze_file" else None)

    async def test_verification_origin_is_preserved(self):
        for origin in ("backend_lookup", "client_supplied", "none"):
            with self.subTest(origin=origin):
                analysis = copy.deepcopy(ANALYSIS)
                analysis["fields"]["verification_origin"] = {"stringValue": origin}
                analysis["fields"]["include_web"] = {"booleanValue": origin == "backend_lookup"}
                response = await self.read_analysis(analysis)
                self.assertEqual(response.json()["verification_origin"], origin)

    async def test_processing_and_failed_analyses_allow_missing_result(self):
        for status in ("processing", "failed"):
            with self.subTest(status=status):
                analysis = copy.deepcopy(ANALYSIS)
                analysis["fields"]["status"] = {"stringValue": status}
                analysis["fields"]["result"] = {"nullValue": None}
                analysis["fields"]["completed_at"] = {"nullValue": None}
                if status == "failed":
                    analysis["fields"]["error"] = {"mapValue": {"fields": {
                        "code": {"stringValue": "ANALYSIS_TIMEOUT"},
                        "message": {"stringValue": "Phân tích quá thời gian chờ"},
                    }}}
                response = await self.read_analysis(analysis)
                self.assertEqual(response.json()["status"], status)
                self.assertIsNone(response.json()["result"])
                if status == "failed":
                    self.assertEqual(response.json()["error"]["code"], "ANALYSIS_TIMEOUT")

    async def test_real_estate_evaluation_restores_coordinate_pairs(self):
        analysis = copy.deepcopy(ANALYSIS)
        analysis["fields"]["document_type"] = {"stringValue": "real_estate"}
        analysis["fields"]["operation"] = {"stringValue": "evaluate"}
        analysis["fields"]["result"]["mapValue"]["fields"]["document"] = {"mapValue": {"fields": {
            "property_info": {"mapValue": {"fields": {
                "coordinates_vn2000": {"arrayValue": {"values": [
                    {"mapValue": {"fields": {"x": {"doubleValue": 123.5}, "y": {"doubleValue": 456.5}}}},
                ]}},
            }}},
        }}}
        response = await self.read_analysis(analysis)
        self.assertEqual(response.json()["result"]["document"]["property_info"]["coordinates_vn2000"], [[123.5, 456.5]])

    async def test_missing_conversation_is_scoped_to_authenticated_user(self):
        for suffix in ("messages", "analyses/analysis-1"):
            with self.subTest(suffix=suffix):
                self.responses = [(200, {"users": [{"localId": "other-user"}]}),
                                  (404, {"error": {"status": "NOT_FOUND"}})]
                response = await self.client.get(f"/api/fraud/conversations/conversation-1/{suffix}", headers=HEADERS)
                self.assertEqual(response.status_code, 404)
                self.assertTrue(self.requests[-1].url.path.endswith("/UserAccount/other-user/FraudConversations/conversation-1"))

    async def test_missing_analysis_returns_404(self):
        self.responses = [LOOKUP, (200, CONVERSATION), (404, {"error": {"status": "NOT_FOUND"}})]
        response = await self.client.get("/api/fraud/conversations/conversation-1/analyses/missing", headers=HEADERS)
        self.assertEqual(response.status_code, 404)

    async def test_all_four_endpoints_require_bearer_token(self):
        for method, url, kwargs in (
            ("POST", "/api/fraud/conversations", {"json": {}}),
            ("GET", "/api/fraud/conversations", {}),
            ("GET", "/api/fraud/conversations/conversation-1/messages", {}),
            ("GET", "/api/fraud/conversations/conversation-1/analyses/analysis-1", {}),
        ):
            with self.subTest(url=url):
                response = await self.client.request(method, url, **kwargs)
                self.assertEqual(response.status_code, 401)
        self.assertEqual(self.requests, [])

    async def test_invalid_or_expired_tokens_stop_before_firestore_access(self):
        for body in ({"error": {"message": "INVALID_ID_TOKEN"}}, {"error": {"message": "TOKEN_EXPIRED"}}, {"users": []}):
            with self.subTest(body=body):
                self.responses = [(400 if "error" in body else 200, body)]
                response = await self.client.get("/api/fraud/conversations", headers=HEADERS)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(self.requests[-1].url.host, "identitytoolkit.googleapis.com")

    async def test_invalid_payload_ids_and_pagination_are_rejected_before_network(self):
        for payload in ({"title": " "}, {"title": "x" * 201}, {"title": None}, {"uid": "other-user"}):
            response = await self.client.post("/api/fraud/conversations", headers=HEADERS, json=payload)
            self.assertEqual(response.status_code, 422)
        for path in ("conversations", "conversations/conversation-1/messages"):
            for query in ("limit=0", "limit=101", "page_token=", "limit=abc"):
                response = await self.client.get(f"/api/fraud/{path}?{query}", headers=HEADERS)
                self.assertEqual(response.status_code, 422)
        for path in ("conversations/bad.id/messages", "conversations/conversation-1/analyses/bad.id"):
            response = await self.client.get(f"/api/fraud/{path}", headers=HEADERS)
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

    async def test_firebase_errors_and_failed_create_are_propagated(self):
        for code, status in (("PERMISSION_DENIED", 403), ("UNAVAILABLE", 503), ("INVALID_ARGUMENT", 400)):
            self.responses = [LOOKUP, (400, {"error": {"status": code}})]
            response = await self.client.get("/api/fraud/conversations", headers=HEADERS)
            self.assertEqual(response.status_code, status)
        self.responses = [LOOKUP, (403, {"error": {"status": "PERMISSION_DENIED"}})]
        response = await self.client.post("/api/fraud/conversations", headers=HEADERS, json={})
        self.assertEqual(response.status_code, 403)

    async def test_network_errors_do_not_expose_credentials(self):
        with patch.object(self.client_class, "request", side_effect=httpx.ConnectError("secret-token-in-url")):
            request = self.client.build_request("GET", "/api/fraud/conversations", headers=HEADERS)
            response = await self.client.send(request)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret-token-in-url", response.text)

    async def test_openapi_documents_four_history_endpoints_and_security(self):
        paths = self.app.openapi()["paths"]
        for path, method in (
            ("/api/fraud/conversations", "post"),
            ("/api/fraud/conversations", "get"),
            ("/api/fraud/conversations/{conversation_id}/messages", "get"),
            ("/api/fraud/conversations/{conversation_id}/analyses/{analysis_id}", "get"),
        ):
            self.assertIn("HTTPBearer", paths[path][method]["security"][0])

    async def test_evaluate_schedules_background_persistence_and_exposes_headers(self):
        from unittest.mock import AsyncMock

        self.responses = [
            LOOKUP,
            (200, {"name": f"{DOCUMENTS}/UserAccount/user-123"}),
            (200, {}),
            (200, {}),
            (200, {}),
            (200, {}),
            (200, {}),
        ]
        sample_doc = {
            "contract": {"contract_type": "Hợp đồng thử việc"},
            "parties": {"employer_name": "Công ty ABC", "employee_name": "Nguyễn A"},
            "compensation": {"base_salary_vnd": 8000000, "upfront_fee_vnd": 2000000},
            "risk_terms": {"retains_original_documents": True},
            "risk_findings": [],
            "missing_information": [],
        }
        with patch(
            "backend.Database.fraud_conversations.FraudConversations._iam_headers",
            new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
        ):
            response = await self.client.post(
                "/api/fraud/evaluate",
                headers=HEADERS,
                json={"document": sample_doc, "include_web": False},
            )
        self.assertEqual(response.status_code, 200, response.text)
        conv_id = response.headers.get("x-fraud-conversation-id")
        analysis_id = response.headers.get("x-fraud-analysis-id")
        self.assertTrue(conv_id)
        self.assertTrue(analysis_id)
        self.assertEqual(response.json()["pipeline_type"], "employment_contract")
        # Verify the IAM writes happened in background for the verified user
        paths = [req.url.path for req in self.requests]
        self.assertTrue(any(p.endswith(f"/UserAccount/user-123/FraudConversations") for p in paths))
        self.assertTrue(any(p.endswith(f"/FraudConversations/{conv_id}/Analyses") for p in paths))
        self.assertTrue(any(p.endswith(f"/FraudConversations/{conv_id}/Messages") for p in paths))

    async def test_analyze_file_rejects_invalid_conversation_id_before_processing(self):
        response = await self.client.post(
            "/api/fraud/contracts/analyze-file",
            headers=HEADERS,
            data={
                "contract_type": "investment_contract",
                "include_web": "false",
                "conversation_id": "bad.id",
            },
            files=[("files", ("doc.txt", b"Hop dong gop von", "text/plain"))],
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

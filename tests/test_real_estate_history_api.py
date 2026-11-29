import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
import pymupdf

from backend.APIs.app import create_app
from backend.APIs.database_router import get_user_account
from backend.Database import FirebaseError, RealEstateConversations, UserAccount


DOCUMENTS = "projects/test-project/databases/(default)/documents"
CONVERSATION_PATH = f"{DOCUMENTS}/UserAccount/user-123/RealEstateConversations/conversation-1"
TIMESTAMP = "2026-11-29T03:00:00Z"
HEADERS = {"Authorization": "Bearer test-id-token"}
LOOKUP = (200, {"users": [{"localId": "user-123"}]})
CONVERSATION_FIELDS = {
    "title": {"stringValue": "Hồ sơ đặt cọc"},
    "created_at": {"timestampValue": TIMESTAMP},
    "updated_at": {"timestampValue": TIMESTAMP},
    "last_message_preview": {"stringValue": ""},
    "latest_analysis_id": {"nullValue": None},
    "active_analysis_id": {"nullValue": None},
    "archived": {"booleanValue": False},
    "schema_version": {"integerValue": "1"},
}
CONVERSATION = {"name": CONVERSATION_PATH, "fields": CONVERSATION_FIELDS}


class RealEstateHistoryAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests = []
        self.responses = []
        app = create_app()
        accounts = UserAccount(api_key="test-key", project_id="test-project")
        app.dependency_overrides[get_user_account] = lambda: accounts
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test",
        )
        client_class = httpx.AsyncClient
        self.client_class = client_class

        def respond(request):
            self.requests.append(request)
            status, body = self.responses.pop(0)
            if request.method == "POST" and request.url.host == "firestore.googleapis.com":
                body = {
                    "name": f"{DOCUMENTS}/UserAccount/user-123/RealEstateConversations/"
                            f"{request.url.params['documentId']}",
                    **json.loads(request.content),
                }
            return httpx.Response(status, json=body)

        self.transport = httpx.MockTransport(respond)
        self.patcher = patch(
            "backend.Database.real_estate_conversations.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=self.transport, **kwargs),
        )
        self.patcher.start()

    async def asyncTearDown(self):
        self.patcher.stop()
        await self.client.aclose()
        self.assertEqual(self.responses, [], "Some expected Firebase requests were not made")

    async def test_create_persists_metadata_under_verified_uid(self):
        self.responses = [LOOKUP, (200, {})]
        response = await self.client.post(
            "/api/real-estate/conversations", headers=HEADERS,
            json={"title": "  Hồ sơ đặt cọc  "},
        )
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["title"], "Hồ sơ đặt cọc")
        self.assertIsNone(body["active_analysis_id"])
        self.assertIsNone(body["latest_analysis_id"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        lookup, create = self.requests
        self.assertEqual(lookup.url.path, "/v1/accounts:lookup")
        self.assertEqual(json.loads(lookup.content), {"idToken": "test-id-token"})
        self.assertTrue(create.url.path.endswith("/UserAccount/user-123/RealEstateConversations"))
        self.assertEqual(create.headers["Authorization"], HEADERS["Authorization"])
        self.assertEqual(create.url.params["documentId"], body["id"])
        fields = json.loads(create.content)["fields"]
        self.assertEqual(set(fields), set(CONVERSATION_FIELDS))
        self.assertEqual(fields["created_at"], fields["updated_at"])
        self.assertEqual(fields["archived"], {"booleanValue": False})
        self.assertEqual(fields["schema_version"], {"integerValue": "1"})

    async def test_create_with_default_title(self):
        self.responses = [LOOKUP, (200, {})]
        response = await self.client.post("/api/real-estate/conversations", headers=HEADERS, json={})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["title"], "Hội thoại bất động sản mới")

    async def test_list_conversations_forwards_pagination_and_stable_order(self):
        self.responses = [LOOKUP, (200, {"documents": [CONVERSATION], "nextPageToken": "next-page"})]
        response = await self.client.get(
            "/api/real-estate/conversations", headers=HEADERS,
            params={"limit": 2, "page_token": "previous-page"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["next_page_token"], "next-page")
        self.assertEqual(response.json()["items"][0]["id"], "conversation-1")
        self.assertEqual(response.json()["items"][0]["schema_version"], 1)
        params = self.requests[-1].url.params
        self.assertEqual(params["pageSize"], "2")
        self.assertEqual(params["pageToken"], "previous-page")
        self.assertEqual(params["orderBy"], "updated_at desc, __name__ desc")

    async def test_empty_conversation_list(self):
        self.responses = [LOOKUP, (200, {})]
        response = await self.client.get("/api/real-estate/conversations", headers=HEADERS)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"items": [], "next_page_token": None})

    async def test_messages_decode_chat_references_and_attachments(self):
        message = {
            "name": f"{CONVERSATION_PATH}/Messages/message-1",
            "fields": {
                "role": {"stringValue": "user"},
                "type": {"stringValue": "document_upload"},
                "content": {"nullValue": None},
                "created_at": {"timestampValue": TIMESTAMP},
                "status": {"stringValue": "completed"},
                "request_id": {"stringValue": "request-1"},
                "reply_to_message_id": {"nullValue": None},
                "analysis_ids": {"arrayValue": {"values": [{"stringValue": "analysis-1"}]}},
                "attachments": {"arrayValue": {"values": [{"mapValue": {"fields": {
                    "attachment_id": {"stringValue": "attachment-1"},
                    "filename": {"stringValue": "hop-dong.pdf"},
                    "content_type": {"stringValue": "application/pdf"},
                    "size_bytes": {"integerValue": "12345"},
                    "order": {"integerValue": "0"},
                    "storage_path": {"nullValue": None},
                }}}]}},
            },
        }
        self.responses = [LOOKUP, (200, CONVERSATION), (200, {"documents": [message], "nextPageToken": "page-2"})]
        response = await self.client.get(
            "/api/real-estate/conversations/conversation-1/messages", headers=HEADERS,
            params={"limit": 1, "page_token": "page-1"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["next_page_token"], "page-2")
        self.assertEqual(data["items"][0]["analysis_ids"], ["analysis-1"])
        self.assertEqual(data["items"][0]["attachments"][0]["size_bytes"], 12345)
        self.assertIsNone(data["items"][0]["content"])
        self.assertTrue(self.requests[1].url.path.endswith("/RealEstateConversations/conversation-1"))
        self.assertTrue(self.requests[2].url.path.endswith("/conversation-1/Messages"))
        self.assertEqual(self.requests[2].url.params["orderBy"], "created_at asc, __name__ asc")
        self.assertEqual(self.requests[2].url.params["pageToken"], "page-1")
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_existing_conversation_can_have_no_messages(self):
        self.responses = [LOOKUP, (200, CONVERSATION), (200, {})]
        response = await self.client.get(
            "/api/real-estate/conversations/conversation-1/messages", headers=HEADERS,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"items": [], "next_page_token": None})

    async def test_get_analysis_restores_report_and_coordinate_pairs(self):
        analysis = {
            "name": f"{CONVERSATION_PATH}/Analyses/analysis-1",
            "fields": {
                "source_message_id": {"stringValue": "message-1"},
                "request_id": {"stringValue": "request-1"},
                "status": {"stringValue": "completed"},
                "include_web": {"booleanValue": True},
                "created_at": {"timestampValue": TIMESTAMP},
                "completed_at": {"timestampValue": TIMESTAMP},
                "schema_version": {"integerValue": "1"},
                "error": {"nullValue": None},
                "result": {"mapValue": {"fields": {
                    "page_count": {"integerValue": "2"},
                    "document": {"mapValue": {"fields": {
                        "document_type": {"stringValue": "deposit_contract"},
                        "property_info": {"mapValue": {"fields": {
                            "coordinates_vn2000": {"arrayValue": {"values": [
                                {"mapValue": {"fields": {"x": {"doubleValue": 123.5}, "y": {"doubleValue": 456.5}}}},
                            ]}},
                        }}},
                    }}},
                    "risk": {"mapValue": {"fields": {
                        "risk_score": {"integerValue": "45"},
                        "verdict": {"stringValue": "HIGH"},
                    }}},
                    "planning": {"mapValue": {"fields": {
                        "status": {"stringValue": "unavailable"},
                        "sources": {"arrayValue": {}},
                    }}},
                    "verification_checklist": {"arrayValue": {"values": [{"stringValue": "Đối chiếu hồ sơ gốc"}]}},
                }}},
            },
        }
        self.responses = [LOOKUP, (200, CONVERSATION), (200, analysis)]
        response = await self.client.get(
            "/api/real-estate/conversations/conversation-1/analyses/analysis-1", headers=HEADERS,
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["id"], "analysis-1")
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["result"], {
            "page_count": 2,
            "document": {"document_type": "deposit_contract", "property_info": {"coordinates_vn2000": [[123.5, 456.5]]}},
            "risk": {"risk_score": 45, "verdict": "HIGH"},
            "planning": {"status": "unavailable", "sources": []},
            "verification_checklist": ["Đối chiếu hồ sơ gốc"],
        })
        self.assertTrue(self.requests[-1].url.path.endswith("/conversation-1/Analyses/analysis-1"))
        self.assertEqual(response.headers["cache-control"], "no-store")

    async def test_missing_or_other_users_conversation_returns_404_in_own_namespace(self):
        for suffix in ("messages", "analyses/analysis-1"):
            with self.subTest(suffix=suffix):
                self.responses = [
                    (200, {"users": [{"localId": "user-other"}]}),
                    (404, {"error": {"status": "NOT_FOUND", "message": "Conversation not found"}}),
                ]
                response = await self.client.get(
                    f"/api/real-estate/conversations/conversation-1/{suffix}", headers=HEADERS,
                )
                self.assertEqual(response.status_code, 404)
                self.assertTrue(self.requests[-1].url.path.endswith(
                    "/UserAccount/user-other/RealEstateConversations/conversation-1",
                ))

    async def test_missing_analysis_returns_404(self):
        self.responses = [LOOKUP, (200, CONVERSATION), (404, {"error": {"status": "NOT_FOUND"}})]
        response = await self.client.get(
            "/api/real-estate/conversations/conversation-1/analyses/missing", headers=HEADERS,
        )
        self.assertEqual(response.status_code, 404)

    async def test_all_four_endpoints_require_bearer_token(self):
        endpoints = [
            ("POST", "/api/real-estate/conversations", {"json": {}}),
            ("GET", "/api/real-estate/conversations", {}),
            ("GET", "/api/real-estate/conversations/conversation-1/messages", {}),
            ("GET", "/api/real-estate/conversations/conversation-1/analyses/analysis-1", {}),
        ]
        for method, url, kwargs in endpoints:
            with self.subTest(url=url):
                response = await self.client.request(method, url, **kwargs)
                self.assertEqual(response.status_code, 401)
        self.assertEqual(self.requests, [])

    async def test_invalid_token_is_rejected_before_firestore_access(self):
        self.responses = [(400, {"error": {"message": "INVALID_ID_TOKEN"}})]
        response = await self.client.get("/api/real-estate/conversations", headers=HEADERS)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(len(self.requests), 1)

    async def test_validation_rejects_invalid_titles_ids_and_page_sizes(self):
        for payload in ({"title": " "}, {"title": "x" * 201}, {"title": None}, {"uid": "another-user"}):
            with self.subTest(payload=payload):
                response = await self.client.post(
                    "/api/real-estate/conversations", headers=HEADERS, json=payload,
                )
                self.assertEqual(response.status_code, 422)
        for path in ("conversations", "conversations/conversation-1/messages"):
            for query in ("limit=0", "limit=101", "page_token=", "limit=abc"):
                with self.subTest(path=path, query=query):
                    response = await self.client.get(f"/api/real-estate/{path}?{query}", headers=HEADERS)
                    self.assertEqual(response.status_code, 422)
        for path in ("conversations/bad.id/messages", "conversations/conversation-1/analyses/bad.id"):
            response = await self.client.get(f"/api/real-estate/{path}", headers=HEADERS)
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

    async def test_firebase_errors_are_mapped(self):
        for code, expected_status in (("PERMISSION_DENIED", 403), ("UNAVAILABLE", 503), ("INVALID_ARGUMENT", 400)):
            with self.subTest(code=code):
                self.responses = [LOOKUP, (400, {"error": {"status": code}})]
                response = await self.client.get("/api/real-estate/conversations", headers=HEADERS)
                self.assertEqual(response.status_code, expected_status)

    async def test_network_error_does_not_expose_request_credentials(self):
        with patch.object(self.client_class, "request", side_effect=httpx.ConnectError("secret-token-in-url")):
            # Use the existing ASGI client's send path so only outbound request() fails.
            request = self.client.build_request("GET", "/api/real-estate/conversations", headers=HEADERS)
            response = await self.client.send(request)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret-token-in-url", response.text)

    @staticmethod
    def _sample_pdf_bytes() -> bytes:
        with pymupdf.open() as document:
            document.new_page().insert_text((40, 40), "Giấy chứng nhận quyền sử dụng đất")
            return document.tobytes()

    @staticmethod
    def _sample_analysis_report() -> dict:
        return {
            "document": {
                "document_type": "land_certificate",
                "property_info": {
                    "address": "123 Nguyễn Huệ, Quận 1, TP.HCM",
                    "parcel_number": "12",
                    "coordinates_vn2000": [[584123.5, 1192345.2], [584140.0, 1192350.0]],
                },
                "planning_reference": {
                    "project_name": "Khu dân cư A",
                    "decision_number": "123/QĐ-UBND",
                    "issue_date": "2025-01-15",
                },
            },
            "risk": {
                "risk_score": 25,
                "verdict": "MEDIUM",
                "triggered_rules": [{"rule_id": "RE-01", "severity": "MEDIUM"}],
                "verification_checklist": ["Đối chiếu bản gốc"],
            },
            "planning": {"status": "sources_found", "sources": []},
            "verification_checklist": ["Đối chiếu bản gốc"],
            "page_count": 1,
        }

    async def test_analyze_persists_new_conversation_messages_and_analysis_in_background(self):
        report = self._sample_analysis_report()
        self.responses = [
            LOOKUP,
            (200, {"name": f"{DOCUMENTS}/UserAccount/user-123", "fields": {}}),  # GET UserAccount/{uid}
            (200, {}),  # POST RealEstateConversations
            (200, {}),  # POST Messages (user)
            (200, {}),  # POST Analyses
            (200, {}),  # POST Messages (assistant)
            (200, {}),  # PATCH RealEstateConversations/{conv_id}
        ]
        with (
            patch("backend.APIs.real_estate_router.get_document_analyzer", return_value=object()),
            patch(
                "backend.APIs.real_estate_router.analyze_real_estate",
                new=AsyncMock(return_value=report),
            ),
            patch.object(
                RealEstateConversations,
                "_iam_headers",
                new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
            ),
        ):
            response = await self.client.post(
                "/api/real-estate/analyze",
                headers=HEADERS,
                files=[("files", ("so-do.pdf", self._sample_pdf_bytes(), "application/pdf"))],
                data={"include_web": "true"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), report)
        conv_id = response.headers.get("x-real-estate-conversation-id")
        analysis_id = response.headers.get("x-real-estate-analysis-id")
        self.assertTrue(conv_id)
        self.assertTrue(analysis_id)

        # Verify sequence of Firestore IAM writes scoped strictly under verified uid "user-123"
        self.assertEqual(len(self.requests), 7)
        self.assertTrue(self.requests[1].url.path.endswith("/UserAccount/user-123"))
        self.assertEqual(self.requests[2].method, "POST")
        self.assertEqual(self.requests[2].url.params["documentId"], conv_id)
        self.assertEqual(self.requests[2].headers["authorization"], "Bearer iam-token")

        # User document_upload message
        user_msg_payload = json.loads(self.requests[3].content)["fields"]
        self.assertTrue(self.requests[3].url.path.endswith(f"/{conv_id}/Messages"))
        self.assertEqual(user_msg_payload["role"]["stringValue"], "user")
        self.assertEqual(user_msg_payload["type"]["stringValue"], "document_upload")
        self.assertEqual(
            user_msg_payload["attachments"]["arrayValue"]["values"][0]["mapValue"]["fields"]["filename"]["stringValue"],
            "so-do.pdf",
        )

        # Completed analysis with VN2000 coordinates safely converted to map points
        analysis_payload = json.loads(self.requests[4].content)["fields"]
        self.assertTrue(self.requests[4].url.path.endswith(f"/{conv_id}/Analyses"))
        self.assertEqual(self.requests[4].url.params["documentId"], analysis_id)
        self.assertEqual(analysis_payload["status"]["stringValue"], "completed")
        coords_values = (
            analysis_payload["result"]["mapValue"]["fields"]["document"]["mapValue"]["fields"]
            ["property_info"]["mapValue"]["fields"]["coordinates_vn2000"]["arrayValue"]["values"]
        )
        self.assertEqual(coords_values[0]["mapValue"]["fields"]["x"]["doubleValue"], 584123.5)
        self.assertEqual(coords_values[0]["mapValue"]["fields"]["y"]["doubleValue"], 1192345.2)

        # Assistant analysis_result message references analysis_id
        assistant_msg_payload = json.loads(self.requests[5].content)["fields"]
        self.assertTrue(self.requests[5].url.path.endswith(f"/{conv_id}/Messages"))
        self.assertEqual(assistant_msg_payload["role"]["stringValue"], "assistant")
        self.assertEqual(assistant_msg_payload["type"]["stringValue"], "analysis_result")
        self.assertEqual(
            assistant_msg_payload["analysis_ids"]["arrayValue"]["values"][0]["stringValue"],
            analysis_id,
        )

        # Parent conversation metadata patched last with pointers
        self.assertEqual(self.requests[6].method, "PATCH")
        self.assertTrue(self.requests[6].url.path.endswith(f"/RealEstateConversations/{conv_id}"))
        patch_fields = json.loads(self.requests[6].content)["fields"]
        self.assertEqual(patch_fields["latest_analysis_id"]["stringValue"], analysis_id)
        self.assertEqual(patch_fields["active_analysis_id"]["stringValue"], analysis_id)

    async def test_analyze_appends_to_existing_conversation_without_recreating_it(self):
        report = self._sample_analysis_report()
        self.responses = [
            LOOKUP,
            (200, CONVERSATION),  # GET existing conversation under user-123
            (200, {}),  # POST Messages (user)
            (200, {}),  # POST Analyses
            (200, {}),  # POST Messages (assistant)
            (200, {}),  # PATCH RealEstateConversations/conversation-1
        ]
        with (
            patch("backend.APIs.real_estate_router.get_document_analyzer", return_value=object()),
            patch(
                "backend.APIs.real_estate_router.analyze_real_estate",
                new=AsyncMock(return_value=report),
            ),
            patch.object(
                RealEstateConversations,
                "_iam_headers",
                new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
            ),
        ):
            response = await self.client.post(
                "/api/real-estate/analyze",
                headers=HEADERS,
                files=[("files", ("so-do.pdf", self._sample_pdf_bytes(), "application/pdf"))],
                data={"include_web": "false", "conversation_id": "conversation-1"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("x-real-estate-conversation-id"), "conversation-1")
        self.assertEqual(len(self.requests), 6)
        self.assertEqual(self.requests[1].method, "GET")
        self.assertTrue(self.requests[1].url.path.endswith("/RealEstateConversations/conversation-1"))

    async def test_analyze_still_returns_report_when_background_firebase_write_fails(self):
        report = self._sample_analysis_report()
        self.responses = [LOOKUP]
        with (
            patch("backend.APIs.real_estate_router.get_document_analyzer", return_value=object()),
            patch(
                "backend.APIs.real_estate_router.analyze_real_estate",
                new=AsyncMock(return_value=report),
            ),
            patch.object(
                RealEstateConversations,
                "_iam_headers",
                new=AsyncMock(side_effect=FirebaseError("ADC unavailable")),
            ),
        ):
            response = await self.client.post(
                "/api/real-estate/analyze",
                headers=HEADERS,
                files=[("files", ("so-do.pdf", self._sample_pdf_bytes(), "application/pdf"))],
            )

        # UX must never degrade when Firebase persistence fails
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), report)

    async def test_analyze_without_auth_does_not_touch_firebase(self):
        report = self._sample_analysis_report()
        with (
            patch("backend.APIs.real_estate_router.get_document_analyzer", return_value=object()),
            patch(
                "backend.APIs.real_estate_router.analyze_real_estate",
                new=AsyncMock(return_value=report),
            ),
        ):
            response = await self.client.post(
                "/api/real-estate/analyze",
                files=[("files", ("so-do.pdf", self._sample_pdf_bytes(), "application/pdf"))],
            )

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.headers.get("x-real-estate-conversation-id"))
        self.assertEqual(self.requests, [])

    async def test_analyze_rejects_invalid_conversation_id(self):
        response = await self.client.post(
            "/api/real-estate/analyze",
            headers=HEADERS,
            files=[("files", ("so-do.pdf", self._sample_pdf_bytes(), "application/pdf"))],
            data={"conversation_id": "../bad.id"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.requests, [])

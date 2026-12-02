import json
import unittest
from typing import Any, AsyncIterator, List, Optional
from unittest.mock import AsyncMock, patch

import httpx
from langchain_core.callbacks.manager import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from backend.APIs.app import create_app
from backend.APIs.chatbot_router import get_chatbot_service
from backend.APIs.database_router import get_user_account
from backend.Database import ChatbotConversations, UserAccount
from backend.chatbot import (
    ChatbotService,
    MAX_HISTORY_MESSAGES,
    MODULE_CATALOG,
    MODULE_QA_PROMPT_FILES,
    build_history_messages,
    detect_module_intent,
    format_report_for_prompt,
    load_prompt_text,
    load_report_qa_system_prompt,
    normalize_report_context,
    trim_history_records,
)

DOCUMENTS = "projects/test-project/databases/(default)/documents"
USER_DOC = f"{DOCUMENTS}/UserAccount/user-123"
CHAT_CONV_PATH = f"{USER_DOC}/ChatbotConversations/chat-conv-1"
RE_ANALYSIS_PATH = f"{USER_DOC}/RealEstateConversations/re-conv-1/Analyses/re-ana-1"
TIMESTAMP = "2026-11-30T03:00:00Z"
HEADERS = {"Authorization": "Bearer test-id-token"}
LOOKUP = (200, {"users": [{"localId": "user-123"}]})


class FakeChatModel(BaseChatModel):
    """Deterministic LangChain BaseChatModel capturing exact prompt messages sent to the LLM."""

    reply_text: str = (
        "### Phân tích dựa trên báo cáo\n\n"
        "- Điểm rủi ro hiện tại là **78/100** (==Rủi ro cao==).\n"
        "- <u>Cần kiểm tra giấy chứng nhận quyền sử dụng đất bản gốc</u> trước khi đặt cọc.\n\n"
        "> [!WARNING] Không chuyển tiền cọc khi chưa xác minh tình trạng thế chấp."
    )
    captured_messages: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "fake-chatbot-model"

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.captured_messages.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply_text))])

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.captured_messages.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.reply_text))])


class StreamingFakeChatModel(FakeChatModel):
    """Fake LangChain model yielding multiple token chunks via `_astream`."""

    chunks: list[str] = ["### Tóm tắt\n\n", "- Rủi ro ", "**78/100**."]

    async def _astream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[AsyncCallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        self.captured_messages.append(list(messages))
        for piece in self.chunks:
            if run_manager:
                await run_manager.on_llm_new_token(piece)
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))


class ChatbotCoreTests(unittest.IsolatedAsyncioTestCase):
    def test_prompts_are_separated_files(self):
        qa_prompt = load_prompt_text("report_qa_system.md")
        router_prompt = load_prompt_text("module_router_system.md")
        general_prompt = load_prompt_text("general_assistant_system.md")
        self.assertIn("STRICT GROUNDING", qa_prompt)
        self.assertIn("<u>", qa_prompt)
        self.assertIn("real-estate", router_prompt)
        self.assertIn("ScamShield", general_prompt)

    def test_lightweight_module_router_detects_all_modules(self):
        cases = [
            ("Tôi chuẩn bị đặt cọc mua đất, muốn kiểm tra sổ đỏ và quy hoạch", "real-estate"),
            ("Hợp đồng thuê nhà này bắt đóng cọc 3 tháng và giữ CCCD có lừa đảo không?", "fraud"),
            ("Mình định mở xe cà phê mang đi với vốn 15 triệu đồng thì nên kiểm chứng thế nào?", "venture"),
            ("Tính giúp mình quỹ dự phòng 6 tháng và tỷ lệ trả nợ DTI theo dòng tiền cá nhân", "cashflow"),
            ("Đánh giá cổ phiếu VCB theo BCTC và VN50", "stock"),
            ("Phân tích rủi ro đầu tư vàng SJC hiện nay", "gold"),
        ]
        for query, expected_module in cases:
            result = detect_module_intent(query)
            self.assertTrue(result.matched, f"Expected match for: {query}")
            self.assertIsNotNone(result.primary)
            assert result.primary is not None
            self.assertEqual(result.primary.module, expected_module)
            self.assertIn("### Đề xuất phân hệ phù hợp:", result.reply_markdown)
            self.assertIn("<u>", result.reply_markdown)

    def test_sliding_window_memory_caps_at_10_messages(self):
        raw_history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"Message #{i}"}
            for i in range(16)
        ]
        trimmed = trim_history_records(raw_history)
        self.assertEqual(len(trimmed), MAX_HISTORY_MESSAGES)
        self.assertEqual(trimmed[0]["content"], "Message #6")
        self.assertEqual(trimmed[-1]["content"], "Message #15")

        lc_messages = build_history_messages(raw_history)
        self.assertEqual(len(lc_messages), 10)
        self.assertEqual(lc_messages[0].content, "Message #6")

    async def test_report_qa_chain_uses_grounded_context_and_10_message_window(self):
        fake_llm = FakeChatModel(captured_messages=[])
        service = ChatbotService(llm=fake_llm)
        sample_report = {
            "page_count": 3,
            "document": {
                "document_type": "deposit_contract",
                "property_info": {"address": "123 Lê Lợi, Quận 1, TP.HCM"},
            },
            "risk": {
                "verdict": "HIGH",
                "risk_score": 78,
                "triggered_rules": [{"rule_id": "RE-01", "title": "Chưa xác minh thế chấp"}],
            },
            "verification_checklist": ["Kiểm tra sổ đỏ bản gốc tại văn phòng đăng ký đất đai"],
        }
        ctx = normalize_report_context(module="real-estate", report=sample_report)
        formatted = format_report_for_prompt(ctx)
        self.assertIn("123 Lê Lợi, Quận 1, TP.HCM", formatted)
        self.assertIn("RE-01", formatted)

        long_history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"Turn {i}"}
            for i in range(14)
        ]
        reply = await service.chat(
            "Vì sao hồ sơ này bị đánh giá rủi ro cao?",
            history=long_history,
            report_context=ctx,
        )

        self.assertEqual(reply.intent, "report_qa")
        self.assertTrue(reply.used_llm)
        self.assertEqual(reply.history_window_used, 10)
        self.assertIn("78/100", reply.reply)

        # Verify exact messages sent into LangChain: 1 merged system msg + 10 history msgs + 1 human msg = 12
        self.assertEqual(len(fake_llm.captured_messages), 1)
        sent = fake_llm.captured_messages[0]
        self.assertEqual(len(sent), 12)
        self.assertIn("123 Lê Lợi, Quận 1, TP.HCM", str(sent[0].content))
        self.assertEqual(sent[1].content, "Turn 4")
        self.assertEqual(sent[10].content, "Turn 13")
        self.assertEqual(sent[11].content, "Vì sao hồ sơ này bị đánh giá rủi ro cao?")


class ChatbotApiTests(unittest.IsolatedAsyncioTestCase):
    def _build_app(self, fake_llm: FakeChatModel | None = None):
        app = create_app()
        accounts = UserAccount(project_id="test-project", api_key="test-api-key")
        app.dependency_overrides[get_user_account] = lambda: accounts
        service = ChatbotService(llm=fake_llm or FakeChatModel(captured_messages=[]))
        app.dependency_overrides[get_chatbot_service] = lambda: service
        return app

    async def test_detect_module_endpoint_without_auth(self):
        app = self._build_app()
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/chatbot/detect-module",
                json={"message": "Tôi muốn kiểm tra hợp đồng lao động có giữ CCCD không"},
            )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["intent"], "module_routing")
        self.assertFalse(data["used_llm"])
        self.assertEqual(data["suggested_modules"][0]["module"], "fraud")
        self.assertEqual(data["suggested_modules"][0]["route"], "/fraud-detection")

    async def test_chat_endpoint_returns_immediately_and_persists_in_background(self):
        fake_llm = FakeChatModel(captured_messages=[])
        app = self._build_app(fake_llm)
        mock_save = AsyncMock(
            return_value={
                "conversation_id": "conv-bg-1",
                "user_message_id": "u1",
                "assistant_message_id": "a1",
                "request_id": "r1",
            }
        )
        with patch.object(ChatbotConversations, "save_chat_turn", mock_save):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.post(
                    "/api/chatbot/chat",
                    headers=HEADERS,
                    json={
                        "message": "Giải thích rủi ro chính trong báo cáo này?",
                        "report_context": {
                            "module": "fraud",
                            "title": "Hợp đồng góp vốn ABC",
                            "report": {
                                "risk": {
                                    "verdict": "HIGH",
                                    "risk_score": 82,
                                    "triggered_rules": [{"rule_id": "FD-01"}],
                                }
                            },
                        },
                    },
                )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["intent"], "report_qa")
        self.assertTrue(data["persistence_scheduled"])
        self.assertIsNotNone(data["conversation_id"])
        self.assertEqual(
            resp.headers.get("X-Chatbot-Conversation-Id"), data["conversation_id"]
        )
        # Starlette runs BackgroundTasks right after sending the HTTP response
        mock_save.assert_awaited_once()
        kwargs = mock_save.await_args.kwargs
        self.assertEqual(kwargs["context_module"], "fraud")
        self.assertEqual(kwargs["context_title"], "Hợp đồng góp vốn ABC")

    async def test_import_report_from_firebase_real_estate(self):
        app = self._build_app()
        firestore_analysis_doc = {
            "name": RE_ANALYSIS_PATH,
            "fields": {
                "kind": {"stringValue": "full"},
                "status": {"stringValue": "completed"},
                "created_at": {"timestampValue": TIMESTAMP},
                "result": {
                    "mapValue": {
                        "fields": {
                            "page_count": {"integerValue": "2"},
                            "risk": {
                                "mapValue": {
                                    "fields": {
                                        "verdict": {"stringValue": "MEDIUM"},
                                        "risk_score": {"integerValue": "45"},
                                    }
                                }
                            },
                        }
                    }
                },
            },
        }

        async def mock_request(self_acc, client, method, url, **kwargs):
            if "accounts:lookup" in url:
                return LOOKUP[1]
            if url.endswith("/RealEstateConversations/re-conv-1"):
                return {
                    "name": f"{USER_DOC}/RealEstateConversations/re-conv-1",
                    "fields": {"title": {"stringValue": "Sổ đỏ Quận 7"}},
                }
            if url.endswith("/Analyses/re-ana-1"):
                return firestore_analysis_doc
            raise AssertionError(f"Unexpected URL: {method} {url}")

        with patch.object(UserAccount, "_request", mock_request):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.post(
                    "/api/chatbot/import-report",
                    headers=HEADERS,
                    json={
                        "module": "real-estate",
                        "conversation_id": "re-conv-1",
                        "analysis_id": "re-ana-1",
                        "title": "Sổ đỏ Quận 7",
                    },
                )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["report_meta"]["module"], "real-estate")
        self.assertEqual(data["report_meta"]["title"], "Sổ đỏ Quận 7")
        self.assertEqual(data["report_meta"]["verdict"], "MEDIUM")
        self.assertEqual(data["report_meta"]["risk_score"], 45.0)
        self.assertEqual(data["report_meta"]["source"], "firebase")
        self.assertEqual(data["report"]["page_count"], 2)

    async def test_list_conversations_and_messages_from_firebase(self):
        app = self._build_app()
        conv_doc = {
            "name": CHAT_CONV_PATH,
            "fields": {
                "title": {"stringValue": "Hỏi AI — Sổ đỏ Quận 7"},
                "created_at": {"timestampValue": TIMESTAMP},
                "updated_at": {"timestampValue": TIMESTAMP},
                "last_message_preview": {"stringValue": "Điểm rủi ro hiện tại..."},
                "context_module": {"stringValue": "real-estate"},
                "context_conversation_id": {"stringValue": "re-conv-1"},
                "context_analysis_id": {"stringValue": "re-ana-1"},
                "context_title": {"stringValue": "Sổ đỏ Quận 7"},
                "context_verdict": {"stringValue": "MEDIUM"},
                "context_risk_score": {"doubleValue": 45.0},
                "context_summary": {"stringValue": "Điểm rủi ro: 45/100"},
                "archived": {"booleanValue": False},
                "schema_version": {"integerValue": "1"},
            },
        }
        msg_doc = {
            "name": f"{CHAT_CONV_PATH}/Messages/msg-1",
            "fields": {
                "role": {"stringValue": "assistant"},
                "content": {"stringValue": "### Tóm tắt báo cáo\n- **Điểm rủi ro: 45/100**"},
                "intent": {"stringValue": "report_qa"},
                "suggested_modules": {"arrayValue": {"values": []}},
                "follow_up_questions": {
                    "arrayValue": {"values": [{"stringValue": "Cần kiểm tra gì thêm?"}]}
                },
                "reply_to_message_id": {"nullValue": None},
                "request_id": {"stringValue": "req-1"},
                "created_at": {"timestampValue": TIMESTAMP},
            },
        }

        async def mock_request(self_acc, client, method, url, **kwargs):
            if "accounts:lookup" in url:
                return LOOKUP[1]
            if url.endswith("/ChatbotConversations"):
                return {"documents": [conv_doc]}
            if url.endswith("/ChatbotConversations/chat-conv-1"):
                return conv_doc
            if url.endswith("/ChatbotConversations/chat-conv-1/Messages"):
                return {"documents": [msg_doc]}
            raise AssertionError(f"Unexpected URL: {method} {url}")

        with patch.object(UserAccount, "_request", mock_request):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                convs_resp = await client.get("/api/chatbot/conversations", headers=HEADERS)
                msgs_resp = await client.get(
                    "/api/chatbot/conversations/chat-conv-1/messages", headers=HEADERS
                )

        self.assertEqual(convs_resp.status_code, 200)
        self.assertEqual(len(convs_resp.json()["items"]), 1)
        self.assertEqual(convs_resp.json()["items"][0]["id"], "chat-conv-1")

        self.assertEqual(msgs_resp.status_code, 200)
        self.assertEqual(len(msgs_resp.json()["items"]), 1)
        self.assertEqual(msgs_resp.json()["items"][0]["role"], "assistant")
        self.assertEqual(msgs_resp.json()["items"][0]["intent"], "report_qa")

    async def test_chat_accepts_blank_optional_ids_and_long_titles(self):
        fake = FakeChatModel(
            reply_text="### Tóm tắt\n- Báo cáo hợp lệ.",
            captured_messages=[],
        )
        app = self._build_app(fake_llm=fake)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/chatbot/chat",
                json={
                    "message": "Tóm tắt rủi ro chính?",
                    "mode": "report_qa",
                    "conversation_id": "   ",
                    "conversation_title": "A" * 260,
                    "history": [],
                    "report_context": {
                        "module": "real-estate",
                        "title": "B" * 260,
                        "conversation_id": "",
                        "analysis_id": "  ",
                        "report": {"risk": {"verdict": "HIGH", "risk_score": 82}},
                    },
                    "persist_to_firebase": False,
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["intent"], "report_qa")
        self.assertEqual(len(fake.captured_messages), 1)
        # Ensure report_context is merged into a single SystemMessage (not split across 2 system messages)
        system_msgs = [
            m for m in fake.captured_messages[0] if getattr(m, "type", "") == "system"
        ]
        self.assertEqual(len(system_msgs), 1)
        self.assertIn("82", str(system_msgs[0].content))

    async def test_module_router_prompt_handles_json_braces_in_template(self):
        fake = FakeChatModel(
            reply_text='{"module": "fraud", "confidence": 0.88, "reason": "Hợp đồng có dấu hiệu bất thường", "reply_markdown": "Bạn nên dùng **Kiểm tra hợp đồng**."}',
            captured_messages=[],
        )
        service = ChatbotService(router_llm=fake)
        # Ambiguous phrase that bypasses keyword rules and hits LLM fallback
        reply = await service.detect_module(
            "Bên kia bắt chuyển khoản trước mới gửi giấy tờ xác nhận",
            allow_llm_fallback=True,
        )
        self.assertTrue(reply.used_llm)
        self.assertEqual(reply.intent, "module_routing")
        self.assertEqual(reply.suggested_modules[0].module, "fraud")

    async def test_stock_report_context_includes_personal_cashflow_and_starters(self):
        stock_report = {
            "symbol": "FPT",
            "company_name": "Công ty Cổ phần FPT",
            "suitability_status": "SUITABLE",
            "cashflow_checked": True,
            "personal_cashflow": {
                "income": 30_000_000,
                "essential_spending": 12_000_000,
                "non_essential": 4_000_000,
                "repay": 3_000_000,
                "liquidity": 140_000_000,
                "invest": 20_000_000,
            },
            "cashflow_context": {
                "mode": "saved",
                "intended_investment_vnd": 20_000_000,
                "minimum_reserve_months": 6,
                "income_drop_pct": 30,
                "expense_increase_pct": 10,
            },
            "fundamental_scorecard": {"overall_score": 86.1, "grade": "A"},
            "quant_metrics": {"quant_stability_score": 68.5},
            "pipeline_meta": {"timings_ms": {"total_ms": 4.2}},
        }
        ctx = normalize_report_context(module="stock", report=stock_report)
        self.assertEqual(ctx.verdict, "SUITABLE")
        self.assertEqual(ctx.verdict_label, "Phù hợp ví tiền")
        self.assertIsNone(ctx.risk_score)
        self.assertIn("Cơ bản: 86.1/100", ctx.summary)
        self.assertIn("Đã gắn dòng tiền cá nhân", ctx.summary)
        self.assertEqual(len(ctx.starter_questions), 3)
        self.assertIn("FPT", ctx.starter_questions[0])

        prompt_text = format_report_for_prompt(ctx)
        self.assertIn("Hồ sơ Dòng tiền cá nhân", prompt_text)
        self.assertIn("30.000.000 ₫", prompt_text)
        self.assertIn("140.000.000 ₫", prompt_text)
        self.assertNotIn("pipeline_meta", prompt_text)

    async def test_gold_report_context_includes_personal_cashflow_and_starters(self):
        gold_report = {
            "product": "sjc",
            "product_name": "Vàng miếng SJC",
            "suitability_status": "CAUTION",
            "cashflow_checked": True,
            "personal_cashflow": {
                "income": 35_000_000,
                "essential_spending": 12_000_000,
                "non_essential": 4_000_000,
                "repay": 2_000_000,
                "liquidity": 180_000_000,
                "invest": 40_000_000,
            },
            "cashflow_context": {
                "mode": "saved",
                "intended_investment_vnd": 40_000_000,
                "holding_horizon_sessions": 21,
                "minimum_reserve_months": 6,
                "income_drop_pct": 30,
                "expense_increase_pct": 10,
            },
            "order_reality": {"spread_pct": 2.85, "breakeven_gain_pct": 2.93},
            "quant": {
                "summary": {"probability_of_loss_after_spread": 0.582},
                "garch": {"forecasts": [{"step": i, "volatility": 0.01} for i in range(1, 22)]},
            },
            "gold_news": None,
        }
        ctx = normalize_report_context(module="gold", report=gold_report)
        self.assertEqual(ctx.verdict, "CAUTION")
        self.assertEqual(ctx.verdict_label, "Cần cân nhắc kỹ")
        self.assertIsNone(ctx.risk_score)
        self.assertIn("Chênh lệch mua–bán: 2.85%", ctx.summary)
        self.assertIn("Đã gắn dòng tiền cá nhân", ctx.summary)
        self.assertEqual(len(ctx.starter_questions), 3)
        self.assertIn("Vàng miếng SJC", ctx.starter_questions[0])

        prompt_text = format_report_for_prompt(ctx)
        self.assertIn("Hồ sơ Dòng tiền cá nhân", prompt_text)
        self.assertIn("35.000.000 ₫", prompt_text)
        self.assertIn("180.000.000 ₫", prompt_text)
        self.assertNotIn("gold_news", prompt_text)

    def test_load_report_qa_system_prompt_composes_base_and_module_playbooks(self):
        expected_markers = {
            "real-estate": "5 nhóm pháp lý cốt lõi",
            "fraud": "KIỂM TRA HỢP ĐỒNG",
            "venture": "SCAM_BLOCK",
            "stock": "lô chẵn 100 cổ phiếu",
            "gold": "chênh lệch mua–bán",
            "cashflow": "6 chỉ số cốt lõi",
        }
        self.assertEqual(set(MODULE_QA_PROMPT_FILES.keys()), set(expected_markers.keys()))

        base_only = load_report_qa_system_prompt("generic")
        self.assertIn("STRICT GROUNDING", base_only)

        for module_id, marker in expected_markers.items():
            composed = load_report_qa_system_prompt(module_id)
            self.assertIn("STRICT GROUNDING", composed)
            self.assertIn(marker, composed)
            self.assertGreater(len(composed), len(base_only))

    async def test_report_qa_injects_module_playbook_into_single_system_message(self):
        fake = FakeChatModel(
            reply_text="### Đánh giá vàng\n- Spread hiện ở mức **2.85%**.",
            captured_messages=[],
        )
        service = ChatbotService(llm=fake)
        ctx = normalize_report_context(
            module="gold",
            title="Vàng miếng SJC",
            report={
                "product_name": "Vàng miếng SJC",
                "suitability_status": "CAUTION",
                "order_reality": {"spread_pct": 2.85, "breakeven_gain_pct": 2.93},
            },
        )
        reply = await service.answer_about_report(
            "Chênh lệch mua bán là bao nhiêu?",
            report_context=ctx,
        )
        self.assertEqual(reply.intent, "report_qa")
        self.assertEqual(len(fake.captured_messages), 1)
        system_msgs = [
            m for m in fake.captured_messages[0] if getattr(m, "type", "") == "system"
        ]
        self.assertEqual(len(system_msgs), 1)
        sys_content = str(system_msgs[0].content)
        self.assertIn("STRICT GROUNDING", sys_content)
        self.assertIn("chênh lệch mua–bán", sys_content)
        self.assertIn("2.85", sys_content)

    async def test_chat_context_module_scopes_general_assistant_and_updates_market_routes(self):
        self.assertEqual(MODULE_CATALOG["stock"].route, "/stock")
        self.assertTrue(MODULE_CATALOG["stock"].available_in_ui)
        self.assertEqual(MODULE_CATALOG["gold"].route, "/gold")
        self.assertTrue(MODULE_CATALOG["gold"].available_in_ui)

        fake = FakeChatModel(
            reply_text="### 5 nhóm pháp lý BĐS\n- Chủ sở hữu, thế chấp, tranh chấp, quy hoạch, chuyển nhượng.",
            captured_messages=[],
        )
        app = self._build_app(fake_llm=fake)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/chatbot/chat",
                json={
                    "message": "5 nhóm pháp lý sổ đỏ gồm những gì?",
                    "mode": "auto",
                    "context_module": "real-estate",
                    "history": [],
                    "persist_to_firebase": False,
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["intent"], "general")
        self.assertTrue(data["used_llm"])
        self.assertEqual(len(fake.captured_messages), 1)
        sys_content = str(fake.captured_messages[0][0].content)
        self.assertIn("Thẩm định Bất động sản", sys_content)

    def test_context_formatter_prioritizes_verdict_and_checklist_before_truncation(self):
        big_report = {
            "appendix_notes": "X" * 20_000,
            "verdict": "HIGH_RISK_AVOID",
            "verification_checklist": ["Kiểm tra lại giấy phép kinh doanh"],
        }
        ctx = normalize_report_context(module="venture", report=big_report)
        self.assertEqual(ctx.verdict_label, "Rủi ro cao — không nên triển khai")
        prompt_text = format_report_for_prompt(ctx)
        self.assertIn("HIGH_RISK_AVOID", prompt_text)
        self.assertIn("Kiểm tra lại giấy phép kinh doanh", prompt_text)

    async def test_chat_stream_endpoint_emits_meta_deltas_done_and_persists(self):
        fake_llm = StreamingFakeChatModel(
            chunks=["### Kết quả\n\n", "- Điều khoản ", "**có rủi ro cao**."],
            captured_messages=[],
        )
        app = self._build_app(fake_llm)
        mock_save = AsyncMock(
            return_value={
                "conversation_id": "conv-stream-1",
                "user_message_id": "u1",
                "assistant_message_id": "a1",
                "request_id": "r1",
            }
        )
        with patch.object(ChatbotConversations, "save_chat_turn", mock_save):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.post(
                    "/api/chatbot/chat/stream",
                    headers=HEADERS,
                    json={
                        "message": "Giải thích rủi ro chính trong báo cáo này?",
                        "report_context": {
                            "module": "fraud",
                            "title": "Hợp đồng góp vốn XYZ",
                            "report": {
                                "risk": {
                                    "verdict": "HIGH",
                                    "risk_score": 85,
                                    "triggered_rules": [{"rule_id": "IC-R01"}],
                                }
                            },
                        },
                    },
                )

        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/event-stream", resp.headers.get("content-type", ""))
        self.assertIsNotNone(resp.headers.get("X-Chatbot-Conversation-Id"))

        events: list[tuple[str, dict[str, Any]]] = []
        for block in resp.text.strip().split("\n\n"):
            ev_name = "message"
            data_str = ""
            for line in block.splitlines():
                if line.startswith("event:"):
                    ev_name = line[6:].strip()
                elif line.startswith("data:"):
                    data_str += line[5:].strip()
            if data_str:
                events.append((ev_name, json.loads(data_str)))

        event_names = [name for name, _ in events]
        self.assertEqual(event_names[0], "meta")
        self.assertEqual(event_names[-1], "done")
        deltas = [payload["text"] for name, payload in events if name == "delta"]
        self.assertEqual(deltas, ["### Kết quả\n\n", "- Điều khoản ", "**có rủi ro cao**."])

        done_payload = events[-1][1]
        self.assertEqual(done_payload["reply"], "### Kết quả\n\n- Điều khoản **có rủi ro cao**.")
        self.assertEqual(done_payload["intent"], "report_qa")
        self.assertTrue(done_payload["persistence_scheduled"])
        self.assertEqual(
            done_payload["conversation_id"],
            resp.headers.get("X-Chatbot-Conversation-Id"),
        )
        mock_save.assert_awaited_once()

    async def test_chat_stream_skips_redundant_firestore_lookup_for_normal_ui_chat(self):
        fake_llm = StreamingFakeChatModel(
            chunks=["Xin chào, ", "tôi có thể hỗ trợ bạn."],
            captured_messages=[],
        )
        app = self._build_app(fake_llm)
        mock_get_conv = AsyncMock()
        mock_save = AsyncMock(return_value={})
        with (
            patch.object(ChatbotConversations, "get_conversation", mock_get_conv),
            patch.object(ChatbotConversations, "save_chat_turn", mock_save),
        ):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                resp = await client.post(
                    "/api/chatbot/chat/stream",
                    headers=HEADERS,
                    json={
                        "message": "Chào bạn, hôm nay mình cần lưu ý gì khi đầu tư?",
                        "mode": "auto",
                        "conversation_id": "existing-conv-1",
                        "history": [
                            {"role": "user", "content": "Xin chào"},
                            {"role": "assistant", "content": "Chào bạn!"},
                        ],
                        "persist_to_firebase": True,
                    },
                )

        self.assertEqual(resp.status_code, 200)
        # Should NOT issue a blocking Firestore get_conversation before streaming LLM reply
        mock_get_conv.assert_not_awaited()
        mock_save.assert_awaited_once()

    async def test_scamshield_chat_model_astream_parses_sse_and_falls_back(self):
        from backend.chatbot.llm import ScamShieldChatModel
        from langchain_core.messages import HumanMessage

        sse_body = (
            'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n'
            'data: {"choices":[{"delta":{"reasoning_content":"hidden"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"Xin "}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"chào!"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        seen_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            if "primary.example" in str(request.url):
                return httpx.Response(502, text="bad gateway")
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=sse_body,
            )

        mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        model = ScamShieldChatModel(
            api_key="pk-test",
            base_url="https://primary.example/v1",
            fallback_api_key="fb-test",
            fallback_url="https://fallback.example/v1/chat/completions",
        )
        try:
            with patch("backend.chatbot.llm._get_shared_async_client", return_value=mock_client):
                chunks = [
                    str(chunk.content)
                    async for chunk in model.astream([HumanMessage(content="Hi")])
                    if chunk.content
                ]
        finally:
            await mock_client.aclose()

        self.assertEqual(chunks, ["Xin ", "chào!"])
        self.assertEqual(len(seen_urls), 2)
        self.assertIn("primary.example", seen_urls[0])
        self.assertIn("fallback.example", seen_urls[1])


if __name__ == "__main__":
    unittest.main()

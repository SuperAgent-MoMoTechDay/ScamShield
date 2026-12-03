"""Focused & failure-catching tests for the 7-step VentureAdvisor flow (mocked LLM & WebSearch, no live network)."""

from __future__ import annotations

import asyncio
import json
import unittest
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import AsyncMock, patch

import httpx

from backend.APIs.app import create_app
from backend.APIs.database_router import get_user_account
from backend.APIs.venture_router import (
    get_optional_web_search,
    get_venture_intake_client_factory,
    get_venture_memo_generator_factory,
)
from backend.APIs.venture_schemas import VentureAnalysisResponse
from backend.Database import UserAccount, VentureConversations
from backend.VentureAdvisor import (
    VentureDevilAdvocateMemoGenerator,
    VentureIntakeLLMClient,
    analyze_other_investment,
    clear_venture_intake_cache,
    clear_venture_market_cache,
    fallback_local_intake,
    validate_and_enforce_intake_guardrails,
)

TOY_IDEA = "Tôi định nhập đồ chơi trên tiktok rồi bán ở ngoài đời"
CONDOM_IDEA = "Tôi dự định bán bao cao su các hãng lớn, nhập sỉ về để bán"

PERSONAL_CF = {
    "income": 4_000_000,
    "essential_spending": 3_000_000,
    "non_essential": 500_000,
    "repay": 0,
    "liquidity": 12_000_000,
    "invest": 5_000_000,
}


class StaticIntakeClient(VentureIntakeLLMClient):
    def __init__(self, payload: Dict[str, Any]) -> None:
        super().__init__(openai_api_key="fake", deepseek_api_key="fake")
        self._payload = payload
        self.call_count = 0

    async def call_llm_structured_intake(
        self, idea_text: str, capital_vnd: float, weekly_hours: float
    ) -> Tuple[Dict[str, Any], str]:
        self.call_count += 1
        self.last_timings_ms = {"intake_primary_ms": 5.0}
        self.last_provider_calls = 1
        return dict(self._payload), "llm_primary_gpt"


class FakeWebSearch:
    """Mock WebSearch recording exact call count, batched counterparty, exploratory flag, and privacy."""

    def __init__(self, raw_response: Dict[str, Any]) -> None:
        self.raw_response = raw_response
        self.calls: list[dict[str, Any]] = []
        self.verify_company = AsyncMock(return_value=None)

    async def search_venture_references(
        self,
        *,
        market_context: dict[str, Any],
        requested_parameters: list[dict[str, Any]],
        counterparty_name: Optional[str] = None,
        exploratory_mode: bool = False,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "market_context": dict(market_context),
                "requested_parameters": list(requested_parameters),
                "counterparty_name": counterparty_name,
                "exploratory_mode": exploratory_mode,
            }
        )
        return dict(self.raw_response)


class VentureSevenStepFlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        clear_venture_intake_cache()
        clear_venture_market_cache()

    def test_toy_case_classification_separates_sourcing_from_sales_and_never_forces_fashion(self) -> None:
        off = fallback_local_intake(TOY_IDEA, capital_vnd=5_000_000, weekly_hours=12)
        self.assertFalse(off.is_scam_blocked)
        self.assertEqual(off.sub_category_id, "unknown")
        self.assertEqual(off.idea_understanding["product"]["value"], "đồ chơi")
        self.assertEqual(off.idea_understanding["sourcing_channel"]["value"], "TikTok")
        self.assertEqual(off.idea_understanding["sales_channel"]["value"], "offline_direct")
        self.assertIsNone(off.idea_understanding["sales_platform"]["value"])

        buggy_llm = {
            "predicted_label": "INVENTORY_RESALE",
            "confidence": 0.9,
            "scam_probability": 0.02,
            "scam_scheme_type": "NONE",
            "sub_category_id": "fashion_tiktok_shopee",
            "extracted_financial_slots": {},
            "forensic_analysis": {
                "evidence_quotes": [],
                "hidden_cost_warnings": [
                    "Cạnh tranh trực diện xưởng may và tồn kho lệch size",
                    "Phí sàn TikTok Shop chiếm 14% doanh thu",
                    "Hư hỏng hộp đồ chơi khi vận chuyển về tay",
                ],
                "custom_field_checks": [
                    "So sánh giá xưởng may thời trang",
                    "Khảo sát giá bán đồ chơi ngoài đời tại khu vực dự kiến",
                ],
            },
        }
        guarded = validate_and_enforce_intake_guardrails(
            buggy_llm, idea_text=TOY_IDEA, capital_vnd=5_000_000
        )
        self.assertEqual(guarded.sub_category_id, "unknown")
        self.assertEqual(guarded.idea_understanding["sales_channel"]["value"], "offline_direct")
        combined_warn = " ".join(guarded.hidden_cost_warnings + guarded.custom_field_checks).lower()
        self.assertNotIn("xưởng may", combined_warn)
        self.assertNotIn("lệch size", combined_warn)
        self.assertNotIn("phí sàn tiktok shop", combined_warn)
        self.assertIn("đồ chơi", combined_warn)

    async def test_toy_case_clarification_prioritizes_product_specific_and_allows_unknown_without_looping(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.92,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )

        # Turn 1: sales_channel already offline_direct; must prioritize product_specific first (max 2 questions)
        r1 = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=12,
            llm_client=client,
            include_web_signals=False,
        )
        self.assertEqual(r1["verdict"], "CAUTION_MICRO_TEST")
        self.assertIsNone(r1["risk_score"])
        self.assertIsNone(r1["polymorphic_simulation"])
        qs1 = r1["clarification"]["questions"]
        self.assertGreaterEqual(len(qs1), 1)
        self.assertLessEqual(len(qs1), 2)
        q1_paths = [q["field_path"] for q in qs1]
        self.assertNotIn("sales_channel", q1_paths)
        self.assertEqual(q1_paths[0], "product_specific")
        self.assertIn("unit_cost_vnd", q1_paths)

        # Turn 2: user specifies product_specific & marks unit_cost unknown, provides expected_price_vnd = 90k
        r2 = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=12,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Đồ chơi lắp ráp mini hộp 1 bộ", "is_unknown": False},
                {"question_id": "q_unit_cost", "field_path": "unit_cost_vnd", "label": "Giá nhập", "value": None, "is_unknown": True},
                {"question_id": "q_expected_price", "field_path": "expected_price_vnd", "label": "Giá bán", "value": 90_000, "is_unknown": False},
            ],
            llm_client=client,
            include_web_signals=False,
        )
        # Server intake cache MUST be reused (still 1 intake call!)
        self.assertEqual(client.call_count, 1)
        self.assertTrue(r2["diagnostics"]["cache_hits"]["intake"])
        # Must NOT re-ask answered or marked-unknown fields
        q2_paths = [q["field_path"] for q in r2["clarification"]["questions"]]
        self.assertLessEqual(len(q2_paths), 2)
        self.assertNotIn("product_specific", q2_paths)
        self.assertNotIn("unit_cost_vnd", q2_paths)
        self.assertNotIn("expected_price_vnd", q2_paths)
        # Conditional ceiling computed with honest label (never guaranteed no-loss while costs are unknown!)
        self.assertEqual(r2["economic_analysis"]["thresholds"]["max_viable_unit_cost_vnd"], 90_000.0)
        self.assertTrue(r2["economic_analysis"]["thresholds"]["is_conditional_due_to_unknown_costs"])
        self.assertIn("tạm tính", (r2["economic_analysis"]["thresholds"]["max_viable_unit_cost_label"] or "").lower())
        self.assertEqual(r2["economic_analysis"]["selling_fee_pct_applied"], 0.0)

    async def test_immediate_exploration_then_scope_refinement_and_no_range_midpoint(self) -> None:
        """Condom case end-to-end:
        Turn 1: missing product_specific & sales_channel -> explore immediately (search_calls == 1).
        Turn 2: choose social_online -> scope change requires another single search returning
                concrete offers + range; multi-SKU range [55k, 185k] MUST NEVER become expected_price_vnd=120k!
        Turn 3: select an offer -> scope changes, financial-only edits thereafter reuse research.
        """
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.93,
                "scam_probability": 0.01,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        exploratory_payload = {
            "status": "partial",
            "items": [
                {
                    "parameter": "market_price_vnd",
                    "value": None,
                    "range": [55_000, 185_000],
                    "unit": "VND/hộp",
                    "source_url": "https://nhathuoclongchau.com.vn/cham-soc-ca-nhan/bao-cao-su",
                    "source_date": "2026-11-15",
                    "scope": {"product": "bao cao su", "sales_channel": "social_online", "geography": "Việt Nam"},
                    "conditions": ["Nhiều dòng và quy cách hộp 3 chiếc đến 12 chiếc khác nhau"],
                    "limitations": ["Không nên gộp chung để lấy trung bình"],
                }
            ],
            "offers": [
                {
                    "product_name": "Durex Invisible Extra Thin",
                    "brand": "Durex",
                    "pack_spec": "hộp 10 chiếc",
                    "unit": "hộp 10 chiếc",
                    "price_type": "retail",
                    "price_vnd": 185_000,
                    "source_url": "https://nhathuoclongchau.com.vn/cham-soc-ca-nhan/durex-invisible-10",
                    "source_date": "2026-11-20",
                    "conditions": ["Giá bán lẻ niêm yết nhà thuốc"],
                    "limitations": ["Chưa tính chiết khấu nhập sỉ từ nhà phân phối"],
                },
                {
                    "product_name": "Sagami Original 0.02",
                    "brand": "Sagami",
                    "pack_spec": "hộp 6 chiếc",
                    "unit": "hộp 6 chiếc",
                    "price_type": "retail",
                    "price_vnd": 165_000,
                    "source_url": "https://pharmacity.vn/sagami-original-002-hop-6",
                    "source_date": None,  # Missing date -> still usable for discovery, marked missing_date
                    "conditions": ["Giá bán lẻ tham khảo"],
                    "limitations": [],
                },
            ],
            "missing": ["wholesale_unit_cost_vnd"],
        }
        ws = FakeWebSearch(
            {
                "http_ok": True,
                "error": None,
                "raw_content": json.dumps(exploratory_payload, ensure_ascii=False),
                "retrieved_at": "2026-12-03T10:00:00+07:00",
                "retrieved_date": "2026-12-03",
                "search_verification": {
                    "endpoint": "https://api.deepseek.com/chat/completions",
                    "model": "deepseek-flash",
                    "tool_requested": "deepseek_web_search",
                    "has_provider_search_metadata": True,
                    "provider_search_evidence": ["usage.server_tool_use"],
                    "provider_citation_urls": [
                        "https://nhathuoclongchau.com.vn/cham-soc-ca-nhan/bao-cao-su",
                        "https://nhathuoclongchau.com.vn/cham-soc-ca-nhan/durex-invisible-10",
                    ],
                },
            }
        )

        # Turn 1: research immediately, with optional refinement questions.
        r1 = await analyze_other_investment(
            idea_text=CONDOM_IDEA,
            capital_vnd=10_000_000,
            weekly_hours=15,
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(client.call_count, 1)
        self.assertEqual(len(ws.calls), 1)
        self.assertEqual(r1["market_reference"]["search_mode"], "exploratory")
        q1_paths = [q["field_path"] for q in r1["clarification"]["questions"]]
        self.assertEqual(q1_paths, ["product_specific", "sales_channel"])
        # Must NOT propose full 10M capital as trial_budget_vnd!
        self.assertIsNone(r1["validation_experiment"]["trial_budget_vnd"])
        self.assertEqual(r1["validation_experiment"]["user_capital_ceiling_vnd"], 10_000_000)
        self.assertEqual(r1["validation_experiment"]["trial_stage"], "discovery_zero_cost")
        # Must NOT emit VaR95 when sim_result is None!
        self.assertFalse(r1["cashflow_stress_test"]["has_var95_simulation"])
        self.assertIsNone(r1["cashflow_stress_test"]["worst_case_runway_months_at_var95"])
        self.assertIsNone(r1["cashflow_stress_test"]["recoverable_capital_after_var95_vnd"])

        # Turn 2: User hasn't decided product_specific yet + picks social_online -> triggers 1 exploratory search!
        r2 = await analyze_other_investment(
            idea_text=CONDOM_IDEA,
            capital_vnd=10_000_000,
            weekly_hours=15,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": None, "is_unknown": True},
                {"question_id": "q_sales_channel", "field_path": "sales_channel", "label": "Kênh bán", "value": "social_online", "is_unknown": False},
            ],
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(client.call_count, 1)  # Intake cache hit!
        self.assertEqual(len(ws.calls), 2)
        self.assertTrue(ws.calls[1]["exploratory_mode"])
        offers = r2["market_reference"]["exploratory_offers"]
        self.assertEqual(len(offers), 2)
        self.assertEqual(offers[0]["verification_level"], "corroborated")
        self.assertEqual(offers[1]["freshness_status"], "missing_date")
        self.assertIsNone(offers[1]["source_date"])  # Missing date NEVER replaced with retrieved_date!
        # CRITICAL: Range [55k, 185k] MUST NOT become expected_price_vnd = 120k!
        ue2 = r2["economic_analysis"]["unit_economics"]
        self.assertIsNone(ue2["selling_price_vnd"])
        self.assertIsNone(r2["economic_analysis"]["thresholds"]["max_viable_unit_cost_vnd"])
        self.assertEqual(ue2["market_price_reference_range"], [55_000.0, 185_000.0])
        self.assertEqual(r2["market_intelligence"]["data_tier_used"], "USER_INPUT + CORROBORATED_WEB_REFERENCE")

        # Turn 3: User selects Durex hộp 10 chiếc, sets unit_cost=125k, selling_price=185k, batch=20 hộp
        r3 = await analyze_other_investment(
            idea_text=CONDOM_IDEA,
            capital_vnd=10_000_000,
            weekly_hours=15,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Durex Invisible Extra Thin hộp 10 chiếc", "is_unknown": False},
                {"question_id": "q_sales_channel", "field_path": "sales_channel", "label": "Kênh bán", "value": "social_online", "is_unknown": False},
                {"question_id": "q_unit_cost", "field_path": "unit_cost_vnd", "label": "Giá nhập", "value": 125_000, "is_unknown": False},
                {"question_id": "q_expected_price", "field_path": "expected_price_vnd", "label": "Giá bán", "value": 185_000, "is_unknown": False},
                {"question_id": "q_initial_batch_units", "field_path": "initial_batch_units", "label": "Lô thử", "value": 20, "is_unknown": False},
            ],
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(client.call_count, 1)  # Still 1 intake call!
        self.assertEqual(len(ws.calls), 3)  # SKU changed, so the research scope changes.
        ue3 = r3["economic_analysis"]["unit_economics"]
        self.assertEqual(ue3["pricing_unit"], "hộp 10 chiếc")
        self.assertEqual(ue3["contribution_margin_per_unit_vnd"], 60_000.0)
        self.assertEqual(ue3["cost_statuses"]["unit_cost"], "known_value")
        self.assertEqual(ue3["cost_statuses"]["inbound_shipping"], "unknown")
        self.assertTrue(ue3["is_upper_bound_due_to_unknown_costs"])
        self.assertEqual(r3["validation_experiment"]["trial_stage"], "pilot_batch")
        self.assertEqual(r3["validation_experiment"]["trial_budget_vnd"], 2_500_000)  # 20 * 125k
        self.assertEqual(r3["validation_experiment"]["user_capital_ceiling_vnd"], 10_000_000)

        # Turn 4: Change ONLY financial numbers (capital 8M, unit_cost 130k) -> 0 intake calls, 0 search calls!
        r4 = await analyze_other_investment(
            idea_text=CONDOM_IDEA,
            capital_vnd=8_000_000,
            weekly_hours=15,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Durex Invisible Extra Thin hộp 10 chiếc", "is_unknown": False},
                {"question_id": "q_sales_channel", "field_path": "sales_channel", "label": "Kênh bán", "value": "social_online", "is_unknown": False},
                {"question_id": "q_unit_cost", "field_path": "unit_cost_vnd", "label": "Giá nhập", "value": 130_000, "is_unknown": False},
                {"question_id": "q_expected_price", "field_path": "expected_price_vnd", "label": "Giá bán", "value": 185_000, "is_unknown": False},
                {"question_id": "q_initial_batch_units", "field_path": "initial_batch_units", "label": "Lô thử", "value": 20, "is_unknown": False},
            ],
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(client.call_count, 1)
        self.assertEqual(len(ws.calls), 3)
        self.assertEqual(r4["economic_analysis"]["unit_economics"]["contribution_margin_per_unit_vnd"], 55_000.0)
        self.assertEqual(r4["validation_experiment"]["trial_budget_vnd"], 2_600_000)

    async def test_single_deepseek_search_validation_privacy_and_server_cache_invalidation(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.9,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        mock_search_payload = {
            "status": "partial",
            "items": [
                {
                    "parameter": "market_price_vnd",
                    "value": 85000,
                    "range": [65000, 110000],
                    "unit": "VND/bộ",
                    "source_url": "https://vnexpress.net/thi-truong-do-choi-tre-em-2026",
                    "source_date": "2026-10-10",
                    "scope": {"product": "đồ chơi lắp ráp", "sales_channel": "offline_direct", "geography": "Việt Nam"},
                    "conditions": ["Đồ chơi lắp ráp mini bán lẻ trực tiếp"],
                    "limitations": ["Giá biến động theo mẫu và khu vực"],
                },
                {
                    "parameter": "wholesale_unit_cost_vnd",
                    "value": 30000,
                    "range": None,
                    "unit": "VND/bộ",
                    "source_url": None,  # Invalid: missing URL -> rejected
                    "source_date": "2026-10-10",
                    "scope": {"product": "đồ chơi"},
                    "conditions": [],
                    "limitations": [],
                },
                {
                    "parameter": "channel_fee_pct",
                    "value": 14.0,
                    "range": None,
                    "unit": "%",
                    "source_url": "https://seller-vn.tiktok.com/fashion-fees",
                    "source_date": "2026-10-10",
                    "scope": {"product": "thời trang áo thun", "sales_channel": "online_marketplace"},
                    "conditions": [],
                    "limitations": [],
                },
            ],
            "missing": ["wholesale_unit_cost_vnd"],
        }
        ws = FakeWebSearch(
            {
                "http_ok": True,
                "error": None,
                "raw_content": json.dumps(mock_search_payload, ensure_ascii=False),
                "retrieved_at": "2026-12-03T09:30:00+07:00",
                "retrieved_date": "2026-12-03",
                "search_verification": {
                    "endpoint": "https://api.deepseek.com/chat/completions",
                    "model": "deepseek-flash",
                    "tool_requested": "deepseek_web_search",
                    "has_provider_search_metadata": True,
                    "provider_search_evidence": ["usage.server_tool_use"],
                    "provider_citation_urls": ["https://vnexpress.net/thi-truong-do-choi-tre-em-2026"],
                },
            }
        )

        # Call 1 with product_specific clarified: makes EXACTLY ONE search call, never leaks personal_cashflow
        r1 = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=12,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Đồ chơi lắp ráp mini 1 bộ", "is_unknown": False}
            ],
            personal_cashflow=PERSONAL_CF,
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(len(ws.calls), 1)
        sent_ctx = ws.calls[0]["market_context"]
        self.assertNotIn("personal_cashflow", sent_ctx)
        self.assertNotIn("liquidity", sent_ctx)
        self.assertEqual(sent_ctx["product"], "đồ chơi")
        self.assertEqual(sent_ctx["sales_channel"], "offline_direct")

        mref = r1["market_reference"]
        self.assertEqual(mref["request_count"], 1)
        self.assertEqual(mref["retrieved_date"], "2026-12-03")
        self.assertEqual(len(mref["external_items"]), 1)
        self.assertEqual(mref["external_items"][0]["source_date"], "2026-10-10")
        self.assertEqual(mref["external_items"][0]["verification_level"], "corroborated")
        self.assertGreaterEqual(len(mref["rejected_items"]), 1)

        # Call 2: change ONLY financial params (capital & fixed rent) -> server cache reused (0 new calls!)
        r2 = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=6_000_000,
            weekly_hours=15,
            user_overrides={"monthly_fixed_rent_vnd": 600_000},
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Đồ chơi lắp ráp mini 1 bộ", "is_unknown": False}
            ],
            personal_cashflow=PERSONAL_CF,
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(len(ws.calls), 1)
        self.assertEqual(client.call_count, 1)
        self.assertTrue(r2["market_reference"]["reused_from_snapshot"])
        self.assertEqual(r2["market_reference"]["request_count"], 0)
        self.assertTrue(r2["diagnostics"]["cache_hits"]["market_reference"])

        # Call 3: change sales channel -> scope_fingerprint changes -> server cache invalidated -> re-searches!
        r3 = await analyze_other_investment(
            idea_text="Tôi định nhập đồ chơi trên tiktok rồi bán trên shopee",
            capital_vnd=6_000_000,
            weekly_hours=15,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Đồ chơi lắp ráp mini 1 bộ", "is_unknown": False}
            ],
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(len(ws.calls), 2)
        self.assertFalse(r3["market_reference"]["reused_from_snapshot"])

    async def test_unverified_search_metadata_never_claims_verified_and_client_forged_snapshot_ignored(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.9,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        # Missing provider search metadata + stale price (>90d) + uncorroborated URL
        unverified_payload = {
            "status": "partial",
            "items": [
                {
                    "parameter": "market_price_vnd",
                    "value": 95000,
                    "range": [80000, 110000],
                    "unit": "VND/bộ",
                    "source_url": "https://shop-example-vn.vn/do-choi",
                    "source_date": "2026-06-01",  # > 90 days before 2026-12-03 -> stale_for_pricing
                    "scope": {"product": "đồ chơi", "sales_channel": "offline_direct", "geography": "Việt Nam"},
                    "conditions": [],
                    "limitations": [],
                }
            ],
            "missing": [],
        }
        ws = FakeWebSearch(
            {
                "http_ok": True,
                "error": None,
                "raw_content": json.dumps(unverified_payload, ensure_ascii=False),
                "retrieved_at": "2026-12-03T09:30:00+07:00",
                "retrieved_date": "2026-12-03",
                "search_verification": {
                    "has_provider_search_metadata": False,
                    "provider_search_evidence": [],
                    "provider_citation_urls": [],
                },
            }
        )
        # Forged client snapshot claiming corroborated data -> MUST BE IGNORED!
        forged_snapshot = {
            "scope_fingerprint": "forged",
            "status": "ok",
            "retrieved_date": "2026-12-03",
            "external_items": [
                {
                    "parameter": "market_price_vnd",
                    "value": 999_000,
                    "verification_level": "corroborated",
                    "calculation_eligible": True,
                }
            ],
        }
        res = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=12,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Đồ chơi gỗ", "is_unknown": False}
            ],
            previous_market_search_snapshot=forged_snapshot,
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(len(ws.calls), 1)  # Did NOT trust forged client snapshot!
        self.assertNotEqual(res["market_intelligence"]["data_tier_used"], "USER_INPUT + VERIFIED_WEB_REFERENCE")
        self.assertEqual(res["market_intelligence"]["data_tier_used"], "USER_INPUT + UNVERIFIED_WEB_REFERENCE")
        item = res["market_reference"]["external_items"][0]
        self.assertEqual(item["verification_level"], "unverified_json_only")
        self.assertEqual(item["freshness_status"], "stale_for_pricing")
        self.assertEqual(item["max_age_days_policy"], 90)
        self.assertFalse(item["calculation_eligible"])
        self.assertEqual(res["market_reference"]["verification_summary"]["corroborated_count"], 0)

    async def test_batched_counterparty_verification_uses_single_deepseek_call(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.9,
                "scam_probability": 0.05,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "counterparty_name": "Công ty TNHH Phân phối ABC",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        batched_payload = {
            "status": "partial",
            "items": [
                {
                    "parameter": "market_price_vnd",
                    "value": 150000,
                    "range": [140000, 165000],
                    "unit": "VND/hộp",
                    "source_url": "https://vnexpress.net/bao-gia-abc",
                    "source_date": "2026-11-20",
                    "scope": {"product": "bao cao su", "sales_channel": "social_online", "geography": "Việt Nam"},
                    "conditions": [],
                    "limitations": [],
                }
            ],
            "counterparty_verification": {
                "company_name": "Công ty TNHH Phân phối ABC",
                "exists_status": "verified",
                "scam_alert_level": "none",
                "scam_alerts": [],
                "summary": "Doanh nghiệp đang hoạt động bình thường.",
                "sources": ["https://masothue.com/abc"],
            },
            "missing": [],
        }
        ws = FakeWebSearch(
            {
                "http_ok": True,
                "error": None,
                "raw_content": json.dumps(batched_payload, ensure_ascii=False),
                "retrieved_at": "2026-12-03T09:30:00+07:00",
                "retrieved_date": "2026-12-03",
                "search_verification": {
                    "has_provider_search_metadata": True,
                    "provider_search_evidence": ["usage.server_tool_use"],
                    "provider_citation_urls": ["https://vnexpress.net/bao-gia-abc"],
                },
            }
        )
        res = await analyze_other_investment(
            idea_text=CONDOM_IDEA + " qua Công ty TNHH Phân phối ABC",
            capital_vnd=10_000_000,
            weekly_hours=15,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Durex hộp 12 chiếc", "is_unknown": False},
                {"question_id": "q_sales_channel", "field_path": "sales_channel", "label": "Kênh bán", "value": "social_online", "is_unknown": False},
            ],
            include_web_signals=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        # Batched into 1 DeepSeek call — verify_company was NOT called separately!
        self.assertEqual(len(ws.calls), 1)
        self.assertEqual(ws.calls[0]["counterparty_name"], "Công ty TNHH Phân phối ABC")
        ws.verify_company.assert_not_awaited()
        self.assertEqual(res["diagnostics"]["provider_calls"]["search"], 1)
        self.assertEqual(res["diagnostics"]["provider_calls"]["counterparty"], 0)
        cp = res["market_intelligence"]["live_signals"]["counterparty_verification"]
        self.assertEqual(cp["exists_status"], "verified")

    async def test_cached_intake_still_rescreens_scam_rules_on_risky_followup(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.92,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        # Turn 1: legit idea -> cached
        r1 = await analyze_other_investment(
            idea_text=CONDOM_IDEA,
            capital_vnd=10_000_000,
            weekly_hours=15,
            include_web_signals=False,
            llm_client=client,
        )
        self.assertNotEqual(r1["verdict"], "SCAM_BLOCK")
        self.assertEqual(client.call_count, 1)

        # Turn 2: follow-up reveals MLM/task scam text -> MUST block even though intake was cached!
        r2 = await analyze_other_investment(
            idea_text=CONDOM_IDEA,
            capital_vnd=10_000_000,
            weekly_hours=15,
            clarification_answers=[
                {
                    "question_id": "q_product_specific",
                    "field_path": "product_specific",
                    "label": "Dòng sản phẩm",
                    "value": "nạp tiền làm nhiệm vụ đơn hộ trên app nhận hoa hồng",
                    "is_unknown": False,
                }
            ],
            include_web_signals=False,
            llm_client=client,
        )
        self.assertEqual(r2["verdict"], "SCAM_BLOCK")
        self.assertEqual(r2["validation_experiment"]["trial_budget_vnd"], 0)
        # Ensure 0.0 upfront cash is NOT replaced by capital_vnd!
        self.assertEqual(r2["resource_fit"]["cash_fit"]["upfront_cash_required_vnd"], 0.0)

    async def test_cashflow_and_intake_run_concurrently_while_search_waits_for_intake(self) -> None:
        """Uses asyncio.Event synchronization to prove:
        1) Cashflow fetch & Intake overlap concurrently.
        2) Market search starts strictly AFTER Intake completes.
        """
        cf_started = asyncio.Event()
        intake_started = asyncio.Event()
        both_running_together = False
        order: List[str] = []

        async def slow_cashflow() -> Tuple[Optional[Dict[str, Any]], str]:
            nonlocal both_running_together
            order.append("cf_start")
            cf_started.set()
            try:
                await asyncio.wait_for(intake_started.wait(), timeout=1.0)
                both_running_together = True
            except asyncio.TimeoutError:
                pass
            order.append("cf_end")
            return dict(PERSONAL_CF), "saved_profile"

        class SyncIntakeClient(VentureIntakeLLMClient):
            def __init__(self) -> None:
                super().__init__(openai_api_key="fake", deepseek_api_key="fake")

            async def call_llm_structured_intake(self, idea_text: str, capital_vnd: float, weekly_hours: float):
                order.append("intake_start")
                intake_started.set()
                await asyncio.wait_for(cf_started.wait(), timeout=1.0)
                order.append("intake_end")
                self.last_timings_ms = {"intake_primary_ms": 12.0}
                self.last_provider_calls = 1
                return (
                    {
                        "predicted_label": "INVENTORY_RESALE",
                        "confidence": 0.9,
                        "scam_probability": 0.02,
                        "scam_scheme_type": "NONE",
                        "sub_category_id": "unknown",
                        "extracted_financial_slots": {},
                        "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
                    },
                    "llm_primary_gpt",
                )

        class OrderRecordingWebSearch(FakeWebSearch):
            async def search_venture_references(self, **kwargs):
                order.append("search_start")
                return await super().search_venture_references(**kwargs)

        ws = OrderRecordingWebSearch(
            {
                "http_ok": True,
                "error": None,
                "raw_content": json.dumps({"status": "partial", "items": [], "missing": ["market_price_vnd"]}),
                "retrieved_at": "2026-12-03T10:00:00+07:00",
                "retrieved_date": "2026-12-03",
                "search_verification": {"has_provider_search_metadata": False, "provider_search_evidence": []},
            }
        )

        res = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=12,
            clarification_answers=[
                {"question_id": "q_product_specific", "field_path": "product_specific", "label": "Dòng sản phẩm", "value": "Đồ chơi xếp hình", "is_unknown": False}
            ],
            cashflow_resolver=slow_cashflow,
            include_web_signals=True,
            llm_client=SyncIntakeClient(),
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertTrue(both_running_together, f"Cashflow and intake did not overlap! Order={order}")
        self.assertIn("search_start", order)
        self.assertLess(order.index("intake_end"), order.index("search_start"))
        self.assertTrue(res["cashflow_stress_test"]["cashflow_provided"])
        # Without simulation, VaR95 must be None while expense_shock_15pct_runway_months is cleanly separated!
        self.assertFalse(res["cashflow_stress_test"]["has_var95_simulation"])
        self.assertIsNone(res["cashflow_stress_test"]["worst_case_runway_months_at_var95"])
        self.assertIsNotNone(res["cashflow_stress_test"]["expense_shock_15pct_runway_months"])

    async def test_malformed_search_json_degrades_cleanly_without_second_repair_call(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.9,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        ws = FakeWebSearch(
            {
                "http_ok": True,
                "error": None,
                "raw_content": "Xin lỗi, đây không phải JSON hợp lệ {{{",
                "retrieved_at": "2026-12-03T09:30:00+07:00",
                "retrieved_date": "2026-12-03",
                "search_verification": {"has_provider_search_metadata": False, "provider_search_evidence": []},
            }
        )
        res = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=12,
            user_overrides={"unit_cost_vnd": 40_000, "monthly_fixed_rent_vnd": 800_000},
            include_web_signals=True,
            enable_market_web_search=True,
            llm_client=client,
            web_search=ws,  # type: ignore[arg-type]
        )
        self.assertEqual(len(ws.calls), 1)
        self.assertEqual(res["market_reference"]["status"], "unavailable")
        self.assertEqual(res["market_reference"]["error"], "INVALID_SEARCH_JSON")
        self.assertEqual(res["economic_analysis"]["thresholds"]["min_viable_selling_price_vnd"], 40_000.0)

    async def test_economics_breakeven_without_volume_time_fit_and_cashflow_separation(self) -> None:
        client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.92,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        # Case A: Known cost=40k, price=80k, fixed=800k, NO monthly volume, NO minutes/order, NO batch size
        r_no_vol = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=10,
            user_overrides={
                "unit_cost_vnd": 40_000,
                "expected_price_vnd": 80_000,
                "monthly_fixed_rent_vnd": 800_000,
            },
            personal_cashflow=PERSONAL_CF,
            include_web_signals=False,
            llm_client=client,
        )
        econ = r_no_vol["economic_analysis"]
        self.assertEqual(econ["selling_fee_pct_applied"], 0.0)
        self.assertEqual(econ["unit_economics"]["contribution_margin_per_unit_vnd"], 40_000.0)
        self.assertEqual(econ["unit_economics"]["cost_statuses"]["selling_fee_pct"], "confirmed_zero")
        self.assertEqual(econ["unit_economics"]["cost_statuses"]["inbound_shipping"], "unknown")
        self.assertTrue(econ["thresholds"]["is_conditional_due_to_unknown_costs"])
        self.assertEqual(econ["thresholds"]["max_cac_per_order_vnd"], 40_000.0)
        self.assertEqual(econ["thresholds"]["breakeven_units_per_month"], 20)
        self.assertEqual(econ["financial_separation"]["monthly_profit_status"], "unknown_volume")
        self.assertEqual(econ["financial_separation"]["scenarios"], [])
        self.assertIsNone(r_no_vol["polymorphic_simulation"])
        self.assertIsNone(r_no_vol["risk_score"])
        self.assertEqual(r_no_vol["resource_fit"]["time_fit"]["status"], "insufficient_data")
        # Without initial_batch_units, NEVER hardcode 5 units (200k) or full capital (5M)!
        self.assertIsNone(r_no_vol["validation_experiment"]["trial_budget_vnd"])
        self.assertEqual(r_no_vol["validation_experiment"]["trial_stage"], "discovery_zero_cost")
        self.assertEqual(r_no_vol["validation_experiment"]["user_capital_ceiling_vnd"], 5_000_000)
        self.assertIsNone(r_no_vol["validation_playbook"]["test_budget_cap_pct"])
        # No VaR95 fabricated when sim_result is None!
        self.assertFalse(r_no_vol["cashflow_stress_test"]["has_var95_simulation"])
        self.assertIsNone(r_no_vol["cashflow_stress_test"]["worst_case_runway_months_at_var95"])

        # Case B: Add volume=40/month, minutes_per_order=20, and explicit initial_batch_units=15
        r_full = await analyze_other_investment(
            idea_text=TOY_IDEA,
            capital_vnd=5_000_000,
            weekly_hours=10,
            user_overrides={
                "unit_cost_vnd": 40_000,
                "expected_price_vnd": 80_000,
                "monthly_fixed_rent_vnd": 800_000,
                "expected_monthly_units": 40,
                "minutes_per_order": 20,
            },
            clarification_answers=[
                {"question_id": "q_initial_batch_units", "field_path": "initial_batch_units", "label": "Lô thử", "value": 15, "is_unknown": False}
            ],
            personal_cashflow=PERSONAL_CF,
            include_web_signals=False,
            llm_client=client,
        )
        self.assertEqual(r_full["economic_analysis"]["readiness_status"], "scenario_ready")
        self.assertEqual(len(r_full["economic_analysis"]["financial_separation"]["scenarios"]), 3)
        base_sc = next(
            s for s in r_full["economic_analysis"]["financial_separation"]["scenarios"] if s["scenario_id"] == "base"
        )
        self.assertEqual(base_sc["total_operating_profit_vnd"], 2_400_000.0)
        self.assertEqual(r_full["resource_fit"]["time_fit"]["status"], "within_time_budget")
        self.assertAlmostEqual(r_full["resource_fit"]["time_fit"]["hours_needed_for_breakeven_per_month"], 6.7, places=1)
        # Concrete grounded trial budget = 15 * 40k = 600k!
        self.assertEqual(r_full["validation_experiment"]["trial_stage"], "pilot_batch")
        self.assertEqual(r_full["validation_experiment"]["trial_budget_vnd"], 600_000)

    async def test_api_history_preserves_new_fields_and_deduplicates_retry(self) -> None:
        app = create_app()
        accounts = UserAccount(api_key="test-key", project_id="test-project")
        app.dependency_overrides[get_user_account] = lambda: accounts
        toy_client = StaticIntakeClient(
            {
                "predicted_label": "INVENTORY_RESALE",
                "confidence": 0.92,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "unknown",
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": [], "hidden_cost_warnings": [], "custom_field_checks": []},
            }
        )
        app.dependency_overrides[get_optional_web_search] = lambda: None
        app.dependency_overrides[get_venture_intake_client_factory] = lambda: (lambda _: toy_client)
        app.dependency_overrides[get_venture_memo_generator_factory] = lambda: (
            lambda _: VentureDevilAdvocateMemoGenerator(openai_api_key="", deepseek_api_key="")
        )

        documents = "projects/test-project/databases/(default)/documents"
        requests_log: list[httpx.Request] = []
        responses = [
            (200, {"users": [{"localId": "user-toy"}]}),
            (200, {"name": f"{documents}/UserAccount/user-toy"}),
            (200, {}),
            (200, {}),
            (200, {}),
            (200, {}),
            (200, {}),
        ]

        def respond(req: httpx.Request) -> httpx.Response:
            requests_log.append(req)
            st, body = responses.pop(0)
            return httpx.Response(st, json=body)

        client_cls = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        with (
            patch(
                "backend.Database.venture_conversations.httpx.AsyncClient",
                side_effect=lambda **kwargs: client_cls(transport=transport, **kwargs),
            ),
            patch(
                "backend.Database.venture_conversations.VentureConversations._iam_headers",
                new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
            ),
        ):
            async with client_cls(transport=httpx.ASGITransport(app=app), base_url="http://test") as api_client:
                resp = await api_client.post(
                    "/api/market/other/analyze",
                    headers={"Authorization": "Bearer fake-token"},
                    json={
                        "idea_text": TOY_IDEA,
                        "capital_vnd": 5_000_000,
                        "weekly_hours": 12,
                        "use_saved_cashflow": False,
                        "include_web_signals": False,
                        "client_request_id": "req-toy-1",
                        "clarification_answers": [
                            {"question_id": "q_unit_cost", "field_path": "unit_cost_vnd", "label": "Giá nhập", "value": 45_000, "is_unknown": False},
                        ],
                    },
                )
        self.assertEqual(resp.status_code, 200, resp.text)
        conv_id = resp.headers["x-venture-conversation-id"]
        aid = resp.headers["x-venture-analysis-id"]

        analysis_req = next(
            r for r in requests_log if r.method == "POST" and r.url.path.endswith(f"/VentureConversations/{conv_id}/Analyses")
        )
        stored_doc = {
            "name": f"{documents}/UserAccount/user-toy/VentureConversations/{conv_id}/Analyses/{aid}",
            **json.loads(analysis_req.content),
        }
        decoded = VentureConversations._decode_document(stored_doc)
        validated = VentureAnalysisResponse.model_validate(decoded)
        self.assertEqual(validated.result.verdict, "CAUTION_MICRO_TEST")
        self.assertIsNone(validated.result.risk_score)
        dumped_result = validated.result.model_dump()
        self.assertEqual(dumped_result["idea_understanding"]["product"]["value"], "đồ chơi")
        self.assertEqual(dumped_result["idea_understanding"]["sourcing_channel"]["value"], "TikTok")
        self.assertEqual(dumped_result["idea_understanding"]["sales_channel"]["value"], "offline_direct")
        self.assertEqual(len(dumped_result["clarification"]["answered"]), 1)
        self.assertIn("decision_summary", dumped_result)
        self.assertIn("validation_experiment", dumped_result)
        self.assertIn("diagnostics", dumped_result)

        conv_service = VentureConversations(accounts)
        dup_responses = [
            (200, {"users": [{"localId": "user-toy"}]}),
            (200, {"name": f"{documents}/UserAccount/user-toy/VentureConversations/{conv_id}"}),
            (409, {"error": {"status": "ALREADY_EXISTS", "message": "Document already exists"}}),
        ]

        def dup_respond(req: httpx.Request) -> httpx.Response:
            st, body = dup_responses.pop(0)
            return httpx.Response(st, json=body)

        dup_transport = httpx.MockTransport(dup_respond)
        with (
            patch(
                "backend.Database.venture_conversations.httpx.AsyncClient",
                side_effect=lambda **kwargs: client_cls(transport=dup_transport, **kwargs),
            ),
            patch(
                "backend.Database.venture_conversations.VentureConversations._iam_headers",
                new=AsyncMock(return_value={"Authorization": "Bearer iam-token"}),
            ),
        ):
            outcome = await conv_service.save_analysis_record(
                "fake-token",
                resp.json(),
                input_snapshot={"idea_text": TOY_IDEA, "capital_vnd": 5_000_000, "weekly_hours": 12},
                conversation_id=conv_id,
                create_conversation_if_missing=False,
                analysis_id=aid,
                request_id="req-toy-1",
                created_at=datetime(2026, 12, 3, 2, tzinfo=timezone.utc),
            )
        self.assertTrue(outcome.get("deduplicated"))
        self.assertEqual(dup_responses, [])


if __name__ == "__main__":
    unittest.main()

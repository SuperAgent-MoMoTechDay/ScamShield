"""One-click report acceptance: provider transports are fixtures, never live services."""
import asyncio
import json
import math
import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import FastAPI

from backend.APIs import venture_router as router_module
from backend.APIs.venture_router import (
    venture_router, get_optional_user_account, get_optional_web_search,
    get_venture_intake_client_factory, get_venture_memo_generator_factory,
)
from backend.APIs.venture_schemas import VentureReportResponse
from backend.Database import VentureConversations
from backend.VentureAdvisor import (
    analyze_other_investment, clear_venture_intake_cache, clear_venture_market_cache,
    fallback_local_intake, VentureIntakeLLMClient,
)
from backend.VentureAdvisor.seven_step_engine import normalize_research_content
from backend.web_search import WebSearch
from tests.test_venture_seven_step import StaticIntakeClient, FakeWebSearch, PERSONAL_CF

BROAD = "Tôi dự định bán các đồ handmade, đan len, lắp ráp..."
MADE = "Tôi tự làm móc khóa handmade bán trên Shopee, nguyên liệu 20k, hao hụt 20%, giá bán 100k, làm 30 phút, đóng gói 5 phút, tiền công 60k/giờ"
URL = "https://example.org/handmade-source"
TODAY = date.today().isoformat()


def intake_client():
    return StaticIntakeClient({"predicted_label": "INVENTORY_RESALE", "scam_scheme_type": "NONE", "sub_category_id": "unknown", "extracted_financial_slots": {}})


def research(evidenced=True):
    return FakeWebSearch({
        "http_ok": True, "retrieved_date": TODAY,
        "raw_content": json.dumps({"items": [], "offers": [],
            "market_overview": [{"topic": "Khách mua quà", "text": "Listing có lựa chọn cá nhân hóa; nhu cầu cần thử thêm.", "source_ids": ["s1"], "is_inference": False}],
            "sources": [{"source_id": "s1", "title": "Fixture nguồn", "url": URL, "source_date": None}],
            "cost_items": [{"label": "Len mẫu", "value": 20000, "unit": "VND/cuộn", "source_id": "s1", "scope": {"product": "len 50g"}}],
            "missing": ["wholesale_unit_cost_vnd"], "limitations": ["Fixture: không phải thị trường thật"],
        }),
        "search_verification": {"has_provider_search_metadata": evidenced, "provider_citation_urls": [URL] if evidenced else []},
    })


class OneClickTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        clear_venture_intake_cache()
        clear_venture_market_cache()

    async def test_broad_handmade_immediately_researches_two_conditional_options(self):
        client, web = intake_client(), research()
        report = await analyze_other_investment(idea_text=BROAD, capital_vnd=3_000_000, weekly_hours=10, llm_client=client, web_search=web)
        self.assertEqual((client.call_count, len(web.calls)), (1, 1))
        self.assertTrue(web.calls[0]["exploratory_mode"])
        self.assertIsNone(report["idea_understanding"]["production_mode"]["value"])
        self.assertIsNone(report["idea_understanding"]["monetization_model"]["value"])
        self.assertEqual(report["readiness_status"], "exploratory_ready")
        self.assertNotEqual(report["verdict"], "INSUFFICIENT_DATA")
        self.assertEqual(len(report["market_reference"]["options"]), 2)
        self.assertEqual(report["market_reference"]["options"][0]["fulfillment_mode"], "preorder")
        self.assertIsNone(report["economic_analysis"]["unit_economics"]["contribution_margin_per_unit_vnd"])
        self.assertIn("Làm mẫu", report["validation_experiment"]["experiment_name"])
        self.assertNotIn("xin báo giá sỉ", " ".join(report["validation_experiment"]["steps"]).lower())
        self.assertIsNone(report["resource_fit"]["cash_fit"]["upfront_cash_required_vnd"])
        self.assertEqual(report["diagnostics"]["provider_calls"]["total"], 2)

    async def test_handmade_cash_labor_fees_capacity_and_financial_only_cache(self):
        client, web = intake_client(), research()
        inputs = dict(expected_monthly_units=100, monthly_fixed_rent_vnd=100000,
            sunk_equipment_capex_vnd=100000, deposit_vnd=0, initial_batch_units=10,
            packaging_cost_per_unit_vnd=3000, inbound_shipping_per_unit_vnd=0,
            outbound_shipping_per_unit_vnd=5000, selling_fee_pct=10,
            marketing_cost_per_unit_vnd=2000, return_rate_pct=0, payout_delay_days=7)
        kwargs = dict(idea_text=MADE, capital_vnd=3_000_000, weekly_hours=10,
            llm_client=client, web_search=web, personal_cashflow=PERSONAL_CF)
        report = await analyze_other_investment(**kwargs, user_overrides=inputs)
        econ = report["economic_analysis"]
        self.assertEqual(econ["production_mode"], "self_produced")
        self.assertEqual(econ["production"]["production_minutes_per_unit"], 30)
        self.assertEqual(econ["production"]["handling_minutes_per_order"], 5)
        self.assertEqual(econ["unit_economics"]["unit_cost_vnd"], 25000)
        self.assertEqual(econ["production"]["cash_contribution_per_unit_vnd"], 55000)
        self.assertEqual(econ["production"]["owner_labor_per_unit_vnd"], 35000)
        self.assertEqual(econ["production"]["contribution_after_owner_labor_vnd"], 20000)
        self.assertEqual(econ["production"]["monthly_capacity_units"], 74)
        self.assertEqual(econ["production"]["breakeven_after_owner_labor_units"], 5)
        self.assertTrue(any("5 sản phẩm/tháng" in condition and "sau tính công" in condition for condition in report["decision_summary"]["viability_conditions"]))
        self.assertEqual(econ["financial_separation"]["upfront_cash_required_vnd"], 380000)
        self.assertFalse(econ["unit_economics"]["is_upper_bound_due_to_unknown_costs"])
        self.assertEqual(len(econ["financial_separation"]["scenarios"]), 3)
        for scenario in econ["financial_separation"]["scenarios"]:
            self.assertLessEqual(scenario["total_units_sold"], 74 * 3)
            self.assertIsNone(scenario["probability"])
            self.assertIsNotNone(scenario["profit_after_owner_labor_vnd"])
        self.assertIsNone(report["polymorphic_simulation"])
        changed = await analyze_other_investment(**kwargs, user_overrides={**inputs, "material_cost_per_unit_vnd": 24000})
        self.assertEqual((client.call_count, len(web.calls)), (1, 1))
        self.assertEqual(changed["diagnostics"]["provider_calls"]["total"], 0)
        self.assertEqual(changed["economic_analysis"]["production"]["cash_contribution_per_unit_vnd"], 50000)
        self.assertTrue(changed["diagnostics"]["cache_hits"]["market_reference"])
        no_payout = await analyze_other_investment(**kwargs, user_overrides={k: v for k, v in inputs.items() if k != "payout_delay_days"})
        partial = no_payout["economic_analysis"]
        self.assertEqual(partial["financial_separation"]["monthly_profit_status"], "missing_scenario_inputs")
        self.assertIn("đối soát", partial["financial_separation"]["monthly_profit_note"])
        price_shock = next(s for s in partial["sensitivity"] if s["driver_key"] == "expected_price_vnd")
        self.assertEqual(price_shock["shocked_value_vnd"], 46000)

    async def test_scope_mode_change_invalidates_research_but_reuses_intake(self):
        client, web = intake_client(), research()
        kwargs = dict(idea_text=BROAD, capital_vnd=3_000_000, llm_client=client, web_search=web)
        await analyze_other_investment(**kwargs)
        made = await analyze_other_investment(**kwargs, clarification_answers=[
            {"field_path": "production_mode", "value": "self_produced"},
            {"field_path": "fulfillment_mode", "value": "preorder"},
        ])
        self.assertEqual((client.call_count, len(web.calls)), (1, 2))
        self.assertEqual(made["economic_analysis"]["production_mode"], "self_produced")
        self.assertEqual(made["idea_understanding"]["fulfillment_mode"]["value"], "preorder")
        self.assertIn("đặt trước", made["idea_understanding"]["monetization_model"]["value"])

    async def test_search_failure_still_has_market_formulas_and_experiment(self):
        client = intake_client()
        web = FakeWebSearch({"http_ok": False, "error": "fixture failure"})
        kwargs = dict(idea_text=BROAD, capital_vnd=3000000, llm_client=client, web_search=web)
        first = await analyze_other_investment(**kwargs)
        self.assertEqual(first["market_reference"]["status"], "unavailable")
        self.assertGreater(len(first["market_reference"]["market_overview"]), 0)
        self.assertTrue(all(p["is_inference"] for p in first["market_reference"]["market_overview"]))
        self.assertIsNone(first["economic_analysis"]["unit_economics"]["selling_price_vnd"])
        self.assertTrue(first["validation_experiment"]["hypothesis"])
        await analyze_other_investment(**kwargs, user_overrides={"expected_price_vnd": 100000})
        self.assertEqual(len(web.calls), 1)  # short negative cache, no retry storm on numeric edits

    async def test_no_search_evidence_stays_unavailable_and_claim_is_inference(self):
        report = await analyze_other_investment(idea_text=BROAD, capital_vnd=3000000, llm_client=intake_client(), web_search=research(False))
        market = report["market_reference"]
        self.assertEqual(market["status"], "unavailable")
        self.assertTrue(market["market_overview"][0]["is_inference"])
        self.assertEqual(market["sources"][0]["verification_level"], "unverified_json_only")
        self.assertIsNone(market["sources"][0]["source_date"])
        self.assertEqual(market["sources"][0]["retrieved_date"], TODAY)

    async def test_offline_toy_has_no_fashion_or_marketplace_fee(self):
        report = await analyze_other_investment(idea_text="Nhập đồ chơi trên TikTok rồi bán offline ngoài đời", capital_vnd=3000000, llm_client=intake_client(), include_web_signals=False)
        self.assertEqual(report["ml_classification"]["sub_category_id"], "unknown")
        self.assertEqual(report["economic_analysis"]["selling_fee_pct_applied"], 0)
        self.assertEqual(report["idea_understanding"]["sales_channel"]["value"], "offline_direct")

    async def test_progress_events_are_real_ordered_and_cache_aware(self):
        client, web, events = intake_client(), research(), []
        kwargs = dict(idea_text=BROAD, capital_vnd=3000000, llm_client=client, web_search=web, request_id="first", progress_callback=events.append)
        await analyze_other_investment(**kwargs)
        self.assertEqual([e["step"] for e in events if e["state"] == "completed"], ["intake", "research", "economics", "report"])
        self.assertTrue(all(e["request_id"] == "first" for e in events))
        events.clear()
        await analyze_other_investment(**{**kwargs, "request_id": "second"})
        completed = [e for e in events if e["state"] == "completed"]
        self.assertTrue(completed[0]["cache_hit"])
        self.assertTrue(completed[1]["cache_hit"])

    async def test_roundtrip_storage_and_old_schema_defaults(self):
        report = await analyze_other_investment(idea_text=BROAD, capital_vnd=3000000, llm_client=intake_client(), web_search=research())
        stored = VentureConversations._normalize_report_for_storage(report)
        model = VentureReportResponse.model_validate(stored)
        self.assertEqual(model.model_dump()["market_reference"], report["market_reference"])
        self.assertEqual(model.model_dump()["economic_analysis"], report["economic_analysis"])
        old = {key: value for key, value in report.items() if key not in {"economic_analysis", "market_reference", "idea_understanding", "schema_version"}}
        self.assertEqual(VentureReportResponse.model_validate(old).verdict, report["verdict"])

    async def test_one_http_search_and_no_json_repair(self):
        requests = []
        def respond(req):
            requests.append(json.loads(req.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "invalid fixture JSON"}}]})
        original = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        with patch("backend.web_search.httpx.AsyncClient", side_effect=lambda **kw: original(transport=transport, **kw)):
            result = await WebSearch(api_key="fixture-key").search_venture_references(market_context={"product": "handmade"}, requested_parameters=[], exploratory_mode=True)
        self.assertEqual(len(requests), 1)
        self.assertFalse(result["search_verification"]["has_provider_search_metadata"])
        prompt = requests[0]["messages"][0]["content"]
        self.assertIn("market_overview", prompt)
        self.assertIn("cost_items", prompt)
        self.assertNotIn("liquidity", prompt)

    async def test_primary_failure_counts_fallback_attempt_and_reuses_cache(self):
        client = VentureIntakeLLMClient(openai_api_key="fixture", deepseek_api_key="fixture")
        async def post(**kwargs):
            if kwargs["url"] == client.primary_api_url:
                raise httpx.TimeoutException("fixture primary timeout")
            return {"predicted_label": "INVENTORY_RESALE", "sub_category_id": "unknown"}
        with patch.object(client, "_post_chat_json", side_effect=post):
            report = await analyze_other_investment(idea_text=BROAD, capital_vnd=3000000, llm_client=client, include_web_signals=False)
        calls = report["diagnostics"]["provider_calls"]
        self.assertEqual((calls["intake_primary"], calls["intake_fallback"], calls["total"]), (1, 1, 2))

    async def test_preorders_are_distinct_from_production_and_not_unlimited_credit(self):
        intake = fallback_local_intake("Tôi tự làm móc khóa handmade, làm theo đơn, bán offline", 100000, 10)
        self.assertEqual(intake.idea_understanding["production_mode"]["value"], "self_produced")
        self.assertEqual(intake.idea_understanding["fulfillment_mode"]["value"], "preorder")
        from backend.VentureAdvisor.v2.engine import _run_cashflow_horizon
        result = _run_cashflow_horizon(scenario_id="base", label="fixture", horizon_months=1, capital_vnd=0,
            upfront_capex_vnd=0, monthly_fixed_cost_vnd=0, monthly_demand_units=10,
            selling_price_vnd=100000, landed_unit_cost_vnd=50000, variable_selling_cost_vnd=0,
            return_defect_drag_vnd=0, fulfillment_mode="preorder", payment_terms="supplier_prepaid",
            payout_delay_days=0, explicit_initial_batch_units=None, liquidation_recovery_pct=None, assumptions=[])
        self.assertEqual(result.total_units_sold, 0)

    async def test_partial_upfront_never_claims_reserve_is_confirmed(self):
        report = await analyze_other_investment(idea_text=BROAD, capital_vnd=3000000,
            llm_client=intake_client(), include_web_signals=False, personal_cashflow=PERSONAL_CF,
            user_overrides={"sunk_equipment_capex_vnd": 100000})
        cash = report["resource_fit"]["cash_fit"]
        self.assertEqual(cash["status"], "upfront_partial")
        self.assertTrue(cash["upfront_is_lower_bound"])
        self.assertEqual(cash["upfront_cash_required_vnd"], 100000)
        self.assertEqual(report["cashflow_stress_test"]["comparison_basis"], "capital_ceiling_scenario")

    async def test_market_fee_requires_current_matching_category_program_and_platform(self):
        from backend.VentureAdvisor.seven_step_engine import _validate_external_search_item
        understanding = {"product": {"value": "móc khóa"}, "sales_channel": {"value": "online_marketplace"}, "sales_platform": {"value": "shopee"}}
        item = {"parameter": "channel_fee_pct", "value": 12, "unit": "%", "source_url": URL,
                "source_date": TODAY, "scope": {"product": "móc khóa", "sales_channel": "online_marketplace", "platform": "shopee"}}
        kwargs = dict(requested_param_names={"channel_fee_pct"}, understanding=understanding, today=date.today(), provider_search_evidenced=True, provider_citation_urls=[URL])
        accepted, _ = _validate_external_search_item(item, **kwargs)
        self.assertFalse(accepted["calculation_eligible"])
        scoped = {**item, "scope": {**item["scope"], "category": "phụ kiện", "program": "standard", "fee_basis": "mandatory_total"}}
        accepted, _ = _validate_external_search_item(scoped, **kwargs)
        self.assertTrue(accepted["calculation_eligible"])
        accepted, _ = _validate_external_search_item({**scoped, "source_date": "2020-01-01"}, **kwargs)
        self.assertFalse(accepted["calculation_eligible"])

    async def test_malformed_research_extensions_and_chatbot_core_survive(self):
        malformed = normalize_research_content({"sources": {}, "options": True, "market_overview": False}, provider_evidenced=False, citations=[], retrieved_date=TODAY, today=date.today())
        self.assertEqual(malformed["market_overview"], [])
        report = await analyze_other_investment(idea_text=BROAD, capital_vnd=3000000, llm_client=intake_client(), web_search=research())
        from backend.chatbot.context_formatter import normalize_report_context, format_report_for_prompt
        prompt = format_report_for_prompt(normalize_report_context(module="venture", report=report))
        for field in ("market_reference", "economic_analysis", "production", "validation_experiment", "hypothesis"):
            self.assertIn(field, prompt)


class StreamAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        clear_venture_intake_cache()
        clear_venture_market_cache()
        self.intake = intake_client()
        self.app = FastAPI()
        self.app.include_router(venture_router)
        self.app.dependency_overrides[get_optional_user_account] = lambda: None
        self.app.dependency_overrides[get_optional_web_search] = lambda: None
        self.app.dependency_overrides[get_venture_intake_client_factory] = lambda: (lambda _: self.intake)
        self.app.dependency_overrides[get_venture_memo_generator_factory] = lambda: (lambda _: None)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://fixture")
        self.payload = {"idea_text": BROAD, "capital_vnd": 3000000, "use_saved_cashflow": False, "include_web_signals": False, "client_request_id": "stream-1"}

    async def asyncTearDown(self):
        await self.client.aclose()

    async def test_stream_and_json_share_one_analysis_and_request_id(self):
        response = await self.client.post("/api/market/other/analyze", json=self.payload, headers={"Accept": "text/event-stream"})
        self.assertEqual(response.status_code, 200)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertEqual(events[-1]["type"], "result")
        self.assertTrue(all(e["request_id"] == "stream-1" for e in events))
        self.assertEqual(self.intake.call_count, 1)
        self.assertEqual(events[-1]["report"]["diagnostics"]["request_id"], "stream-1")
        self.assertIn({"step": "research", "state": "skipped"}, [{k: e[k] for k in ("step", "state")} for e in events if e["type"] == "progress"])
        ordinary = await self.client.post("/api/market/other/analyze", json=self.payload)
        self.assertEqual(ordinary.status_code, 200)
        self.assertEqual(ordinary.json()["schema_version"], 3)
        self.assertEqual(self.intake.call_count, 1)

    async def test_stream_timeout_and_error_have_no_result(self):
        async def slow(*args, **kwargs):
            await asyncio.sleep(1)
        with patch.object(router_module, "_execute_venture_analysis", side_effect=slow), patch.object(router_module, "VENTURE_REQUEST_TIMEOUT_S", 0.01):
            response = await self.client.post("/api/market/other/analyze", json=self.payload, headers={"Accept": "text/event-stream"})
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
        self.assertEqual(events[-1]["type"], "error")
        self.assertEqual(events[-1]["status"], 504)
        self.assertFalse(any(e["type"] == "result" for e in events))

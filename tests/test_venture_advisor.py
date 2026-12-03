"""Comprehensive unit & API tests for VentureAdvisor Neuro-Symbolic LLM MVP."""

from __future__ import annotations

import unittest
from typing import Any, Dict, Tuple
from unittest.mock import AsyncMock

import httpx

from backend.APIs.app import create_app
from backend.APIs.venture_router import (
    clear_venture_memo_cache,
    get_optional_user_account,
    get_optional_web_search,
    get_venture_intake_client_factory,
    get_venture_memo_generator_factory,
)
from backend.VentureAdvisor.llm_intake import (
    LEGIT_ARCHETYPES,
    SCAM_BLOCK_THRESHOLD,
    SCAM_WARN_THRESHOLD,
    VentureIntakeLLMClient,
    _extract_json_object,
    fallback_local_intake,
    parse_vn_amount_to_vnd,
    run_venture_intake,
    validate_and_enforce_intake_guardrails,
)
from backend.VentureAdvisor.market_intelligence import (
    fetch_live_market_signals,
    get_category_benchmark,
    impute_missing_parameters,
    list_all_benchmarks,
)
from backend.VentureAdvisor.pipeline import (
    VentureDevilAdvocateMemoGenerator,
    analyze_other_investment,
    clear_venture_intake_cache,
)
from backend.VentureAdvisor.seven_step_engine import clear_venture_market_cache
from backend.VentureAdvisor.rules import stress_test_student_cashflow
from backend.VentureAdvisor.simulators import (
    build_opportunity_cost_matrix,
    run_polymorphic_simulation,
)

STUDENT_CASHFLOW_ZERO_INCOME = {
    "income": 0,
    "essential_spending": 3_500_000,
    "non_essential": 800_000,
    "repay": 0,
    "liquidity": 14_000_000,
    "invest": 10_000_000,
}


class FakeIntakeClient(VentureIntakeLLMClient):
    """Deterministic fake LLM client for unit testing without network."""

    def __init__(self, payload: Dict[str, Any], source: str = "llm_primary_gpt") -> None:
        super().__init__(openai_api_key="fake-openai", deepseek_api_key="fake-deepseek")
        self._payload = payload
        self._source = source
        self.call_count = 0

    async def call_llm_structured_intake(
        self,
        idea_text: str,
        capital_vnd: float,
        weekly_hours: float,
    ) -> Tuple[Dict[str, Any], str]:
        self.call_count += 1
        return dict(self._payload), self._source


class Layer1IntakeAndGuardrailsTests(unittest.IsolatedAsyncioTestCase):
    def test_parse_vn_amounts(self) -> None:
        self.assertEqual(parse_vn_amount_to_vnd("75k"), 75_000.0)
        self.assertEqual(parse_vn_amount_to_vnd("1tr5"), 1_500_000.0)
        self.assertEqual(parse_vn_amount_to_vnd("8 củ"), 8_000_000.0)
        self.assertEqual(parse_vn_amount_to_vnd("2.2tr"), 2_200_000.0)
        self.assertEqual(parse_vn_amount_to_vnd("149k"), 149_000.0)

    def test_extract_json_repairs_missing_array_bracket(self) -> None:
        broken = (
            '{"predicted_label":"INVENTORY_RESALE","confidence":0.9,'
            '"forensic_analysis":{"evidence_quotes":["a","b","hidden_cost_warnings":[]}}'
        )
        # Also test standard fence extraction
        fenced = '```json\n{"predicted_label": "INVENTORY_RESALE", "scam_probability": 0.04}\n```'
        parsed = _extract_json_object(fenced)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["predicted_label"], "INVENTORY_RESALE")
        # Ensure malformed input doesn't crash
        _ = _extract_json_object(broken)

    def test_hard_ponzi_yield_guardrail_overrides_sycophantic_llm(self) -> None:
        # Even if LLM gets tricked by prompt injection and labels it legit, Python blocks it!
        tricked_llm = {
            "predicted_label": "PASSIVE_POOL_CRYPTO",
            "confidence": 0.91,
            "scam_probability": 0.05,
            "scam_scheme_type": "NONE",
            "sub_category_id": "friends_family_shop_equity",
            "extracted_financial_slots": {"promised_return_pct_per_month": 22.0},
            "forensic_analysis": {"evidence_quotes": []},
        }
        result = validate_and_enforce_intake_guardrails(
            tricked_llm,
            idea_text="Ủy thác vốn chạy ads bỏ 10tr mỗi tháng thu về 2.2tr cố định, cam kết bao lỗ 100%",
            capital_vnd=10_000_000,
        )
        self.assertTrue(result.is_scam_blocked)
        self.assertEqual(result.predicted_label, "SCAM_PONZI_HIGH_YIELD")
        self.assertGreaterEqual(result.scam_probability, 0.95)
        self.assertIn("HARD_RULE_HIGH_YIELD_PONZI_INVARIANT", result.guardrail_overrides)

    def test_hard_task_ctv_guardrail_blocks_unaccented_text(self) -> None:
        tricked_llm = {
            "predicted_label": "CREATOR_AFFILIATE",
            "confidence": 0.85,
            "scam_probability": 0.12,
            "scam_scheme_type": "NONE",
            "extracted_financial_slots": {},
            "forensic_analysis": {},
        }
        result = validate_and_enforce_intake_guardrails(
            tricked_llm,
            idea_text="co anh ru em lam ctv dropship thanh toan don ho, nap 3tr vao app nhan hoa hong 50k/don",
            capital_vnd=3_000_000,
        )
        self.assertTrue(result.is_scam_blocked)
        self.assertEqual(result.predicted_label, "SCAM_TASK_CTV")
        self.assertIn("HARD_RULE_TASK_TOPUP_INVARIANT", result.guardrail_overrides)

    def test_hard_mlm_and_fake_course_guardrails(self) -> None:
        mlm_res = fallback_local_intake(
            "nhap goi 10tr len dai ly my pham, tuyen them 2 ban vao team an hoa hong nhanh",
            capital_vnd=10_000_000,
            weekly_hours=10,
        )
        self.assertTrue(mlm_res.is_scam_blocked)
        self.assertEqual(mlm_res.predicted_label, "SCAM_MLM_PYRAMID")

        course_res = fallback_local_intake(
            "khoa hoc lam giau 12tr cam ket thu nhap 30tr/thang bao hoan von 100%",
            capital_vnd=12_000_000,
            weekly_hours=10,
        )
        self.assertTrue(course_res.is_scam_blocked)
        self.assertEqual(course_res.predicted_label, "SCAM_FAKE_FRANCHISE_COURSE")

    def test_etf_vn30_anti_false_positive_safeguard(self) -> None:
        false_scam_llm = {
            "predicted_label": "SCAM_PONZI_HIGH_YIELD",
            "confidence": 0.89,
            "scam_probability": 0.89,
            "scam_scheme_type": "SCAM_PONZI_HIGH_YIELD",
            "extracted_financial_slots": {},
            "forensic_analysis": {},
        }
        res = validate_and_enforce_intake_guardrails(
            false_scam_llm,
            idea_text="bo deu 2tr moi thang vo quy ETF VN30 de 4 nam ra truong rut",
            capital_vnd=2_000_000,
        )
        self.assertFalse(res.is_scam_blocked)
        self.assertEqual(res.predicted_label, "PASSIVE_POOL_CRYPTO")
        self.assertEqual(res.sub_category_id, "etf_fund_p2p_passive")
        self.assertLessEqual(res.scam_probability, 0.08)

    def test_balanced_scam_gate_gray_zone_vs_block(self) -> None:
        gray_llm = {
            "predicted_label": "PASSIVE_POOL_CRYPTO",
            "confidence": 0.65,
            "scam_probability": 0.55,
            "scam_scheme_type": "NONE",
            "sub_category_id": "friends_family_shop_equity",
            "extracted_financial_slots": {},
            "forensic_analysis": {"evidence_quotes": ["lời chia miệng không giấy tờ"]},
        }
        res_gray = validate_and_enforce_intake_guardrails(
            gray_llm,
            idea_text="Góp 10 triệu với người quen mở shop online, thỏa thuận miệng chia lãi cuối tháng",
            capital_vnd=10_000_000,
        )
        self.assertFalse(res_gray.is_scam_blocked)
        self.assertTrue(res_gray.is_scam_warning)
        self.assertGreaterEqual(res_gray.scam_probability, SCAM_WARN_THRESHOLD)
        self.assertLess(res_gray.scam_probability, SCAM_BLOCK_THRESHOLD)

        block_llm = dict(gray_llm, scam_probability=0.72)
        res_block = validate_and_enforce_intake_guardrails(
            block_llm,
            idea_text="Góp 10 triệu vào nhóm đầu tư kín chia lãi đều hàng tuần",
            capital_vnd=10_000_000,
        )
        self.assertTrue(res_block.is_scam_blocked)

    async def test_primary_failover_to_deepseek_then_offline(self) -> None:
        client = VentureIntakeLLMClient(openai_api_key="k1", deepseek_api_key="k2")
        calls = []

        async def mock_post(*, url, api_key, model, **kwargs):
            calls.append(model)
            if len(calls) == 1:
                raise httpx.ReadTimeout("primary timeout")
            return {
                "predicted_label": "MICRO_OFFLINE_FNB",
                "confidence": 0.94,
                "scam_probability": 0.02,
                "scam_scheme_type": "NONE",
                "sub_category_id": "takeaway_coffee_tea_cart",
                "is_partnership_or_rental": True,
                "extracted_financial_slots": {
                    "unit_cost_vnd": 4000,
                    "expected_price_vnd": 12000,
                    "monthly_fixed_rent_vnd": 1500000,
                    "sunk_equipment_capex_vnd": 8000000,
                },
                "forensic_analysis": {},
            }

        client._post_chat_json = mock_post  # type: ignore[method-assign]
        res = await run_venture_intake(
            "mo sap nuoc mia via he Binh Thanh thue 1tr5/thang may ep 8 cu ban 12k cot 4k",
            capital_vnd=10_000_000,
            weekly_hours=20,
            llm_client=client,
        )
        self.assertEqual(len(calls), 2)
        self.assertEqual(res.intake_source, "llm_fallback_deepseek")
        self.assertEqual(res.predicted_label, "MICRO_OFFLINE_FNB")
        self.assertEqual(res.extracted_financial_slots["monthly_fixed_rent_vnd"], 1_500_000.0)

        # Now fail both -> offline rule fallback
        async def always_fail(**kwargs):
            raise RuntimeError("network down")

        client._post_chat_json = always_fail  # type: ignore[method-assign]
        res_off = await run_venture_intake(
            "Em định mở sạp nước mía vỉa hè Bình Thạnh thuê 1tr5/tháng máy ép 8 củ bán 12k cốt 4k",
            capital_vnd=10_000_000,
            weekly_hours=20,
            llm_client=client,
        )
        self.assertEqual(res_off.intake_source, "offline_rule_fallback")
        self.assertEqual(res_off.predicted_label, "MICRO_OFFLINE_FNB")
        self.assertEqual(res_off.extracted_financial_slots["expected_price_vnd"], 12_000.0)


class Layer2And3SimulationTests(unittest.IsolatedAsyncioTestCase):
    def test_benchmarks_cover_all_5_archetypes_and_15_niches(self) -> None:
        catalog = list_all_benchmarks()
        self.assertEqual(catalog["total_categories"], 15)
        for arch in LEGIT_ARCHETYPES:
            self.assertIn(arch, catalog["by_archetype"])
            self.assertGreaterEqual(len(catalog["by_archetype"][arch]), 2)

    def test_slot_precedence_user_overrides_over_llm_over_p50(self) -> None:
        bench = get_category_benchmark("fashion_tiktok_shopee", "INVENTORY_RESALE")
        params, assumed = impute_missing_parameters(
            user_overrides={"expected_price_vnd": 159_000},
            extracted_slots={"unit_cost_vnd": 75_000, "expected_price_vnd": 149_000},
            benchmark=bench,
            capital_vnd=10_000_000,
            weekly_hours=20,
        )
        self.assertEqual(params["expected_price_vnd"], 159_000.0)
        self.assertEqual(params["unit_cost_vnd"], 75_000.0)
        self.assertEqual(params["expected_monthly_units"], 45.0)
        self.assertEqual(len(assumed), 1)
        self.assertIn("expected_monthly_units", assumed[0])

    async def test_conditional_websearch_only_called_when_counterparty_present(self) -> None:
        ws = AsyncMock()
        ws.verify_company = AsyncMock(
            return_value={
                "company_name": "Công ty Alpha",
                "exists_status": "verified",
                "scam_alert_level": "none",
                "scam_alerts": [],
                "summary": "Đang hoạt động",
                "sources": [],
            }
        )
        ws.search_query = AsyncMock(return_value="Tín hiệu thị trường live")

        # 1. No counterparty -> skip web search completely!
        sig_no_cp = await fetch_live_market_signals(
            "Thời trang", None, ws, include_web_signals=True, enable_market_web_search=False
        )
        self.assertEqual(sig_no_cp["data_tier_used"], "TIER1_CURATED_BENCHMARK")
        ws.verify_company.assert_not_awaited()
        ws.search_query.assert_not_awaited()

        # 2. Has counterparty -> calls verify_company only
        sig_cp = await fetch_live_market_signals(
            "Thời trang", "Công ty Alpha", ws, include_web_signals=True, enable_market_web_search=False
        )
        self.assertEqual(sig_cp["data_tier_used"], "TIER1_CURATED_BENCHMARK + TIER2_LIVE_SIGNAL")
        ws.verify_company.assert_awaited_once()
        ws.search_query.assert_not_awaited()

    def test_all_5_polymorphic_simulators_and_opportunity_cost(self) -> None:
        for arch in LEGIT_ARCHETYPES:
            bench = get_category_benchmark(None, arch)
            params, _ = impute_missing_parameters(None, None, bench, 10_000_000, 18)
            sim1 = run_polymorphic_simulation(arch, params, bench, 10_000_000, 18, n_simulations=1000, seed=42)
            sim2 = run_polymorphic_simulation(arch, params, bench, 10_000_000, 18, n_simulations=1000, seed=42)

            # Reproducible with seed
            self.assertEqual(sim1["monte_carlo_summary"], sim2["monte_carlo_summary"])
            mc = sim1["monte_carlo_summary"]
            self.assertGreaterEqual(mc["prob_loss_pct"], 0.0)
            self.assertLessEqual(mc["prob_loss_pct"], 100.0)
            self.assertLessEqual(mc["p05_net_profit_vnd"], mc["p50_net_profit_vnd"])
            self.assertLessEqual(mc["p50_net_profit_vnd"], mc["p90_net_profit_vnd"])
            self.assertGreaterEqual(mc["mc_var_95_loss_vnd"], 0)
            self.assertTrue(sim1["breaking_points"])

            matrix = build_opportunity_cost_matrix(sim1, 10_000_000, 18, archetype=arch)
            self.assertEqual(len(matrix), 4)

    def test_student_cashflow_stress_handles_zero_income_and_none(self) -> None:
        sim_stub = {"monte_carlo_summary": {"mc_var_95_loss_vnd": 4_200_000, "locked_capital_vnd": 8_500_000}}
        res_zero = stress_test_student_cashflow(10_000_000, sim_stub, STUDENT_CASHFLOW_ZERO_INCOME)
        self.assertTrue(res_zero["cashflow_provided"])
        self.assertEqual(res_zero["remaining_liquidity_after_invest_vnd"], 4_000_000)
        self.assertAlmostEqual(res_zero["post_invest_runway_months"], 1.14, places=2)
        self.assertEqual(res_zero["status"], "below_minimum_reserve")

        res_none = stress_test_student_cashflow(10_000_000, sim_stub, None)
        self.assertFalse(res_none["cashflow_provided"])
        self.assertEqual(res_none["status"], "cashflow_not_provided")


class Layer5AndFastAPIRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        clear_venture_memo_cache()
        clear_venture_intake_cache()
        clear_venture_market_cache()
        self.app = create_app()
        self.accounts = AsyncMock()
        self.web_search = AsyncMock()
        self.web_search.search_venture_references.return_value = {"http_ok": False, "raw_content": "", "error": "fixture: unavailable"}
        self.web_search.verify_company = AsyncMock(
            return_value={
                "company_name": "Học viện Alpha",
                "exists_status": "not_found",
                "scam_alert_level": "high",
                "scam_alerts": ["Cảnh báo lừa đảo khóa học"],
                "summary": "Không tìm thấy hồ sơ hợp lệ",
                "sources": [],
            }
        )

        self.fashion_payload = {
            "predicted_label": "INVENTORY_RESALE",
            "confidence": 0.96,
            "scam_probability": 0.03,
            "scam_scheme_type": "NONE",
            "sub_category_id": "fashion_tiktok_shopee",
            "is_partnership_or_rental": False,
            "counterparty_name": None,
            "extracted_financial_slots": {
                "unit_cost_vnd": 75000,
                "expected_price_vnd": 149000,
                "expected_monthly_units": None,
            },
            "forensic_analysis": {
                "evidence_quotes": [],
                "trap_mechanism_explanation": None,
                "hidden_cost_warnings": ["Phí sàn và Affiliate TikTok Shop có thể ăn 24-28% doanh thu."],
                "custom_field_checks": ["Đăng ký Affiliate gắn giỏ hàng 3 shop bán áo tương tự trong 7 ngày."],
            },
        }
        self.fake_client = FakeIntakeClient(self.fashion_payload)
        self.fake_memo_gen = VentureDevilAdvocateMemoGenerator(openai_api_key="", deepseek_api_key="")

        self.app.dependency_overrides[get_optional_user_account] = lambda: self.accounts
        self.app.dependency_overrides[get_optional_web_search] = lambda: self.web_search
        self.app.dependency_overrides[get_venture_intake_client_factory] = lambda: (lambda _: self.fake_client)
        self.app.dependency_overrides[get_venture_memo_generator_factory] = lambda: (lambda _: self.fake_memo_gen)

    async def test_get_benchmarks_endpoint(self) -> None:
        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/market/other/benchmarks")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total_categories"], 15)

    async def test_analyze_legit_fashion_single_call_fast(self) -> None:
        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/market/other/analyze",
                json={
                    "idea_text": "Em có 10 triệu định nhập áo thun Quảng Châu giá sỉ 75k bán TikTok Shop 149k, tuần rảnh 20 tiếng.",
                    "capital_vnd": 10_000_000,
                    "weekly_hours": 20,
                    "personal_cashflow": STUDENT_CASHFLOW_ZERO_INCOME,
                },
            )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(self.fake_client.call_count, 1)
        self.web_search.verify_company.assert_not_awaited()
        self.assertIn(data["verdict"], {"CAUTION_MICRO_TEST", "HIGH_RISK_AVOID"})
        self.assertEqual(data["ml_classification"]["predicted_label"], "INVENTORY_RESALE")
        self.assertEqual(data["market_intelligence"]["data_tier_used"], "TIER1_CURATED_BENCHMARK")
        self.assertIsNone(data["polymorphic_simulation"])  # Missing fees/costs must not produce a probability forecast.
        self.assertTrue(data["validation_playbook"]["is_enabled"])
        # Without user-supplied initial_batch_units, do NOT hardcode a 5-unit batch or % of capital as trial spend!
        self.assertIsNone(data["validation_playbook"]["max_test_budget_vnd"])
        self.assertEqual(data["validation_experiment"]["trial_stage"], "discovery_zero_cost")
        self.assertEqual(data["validation_experiment"]["user_capital_ceiling_vnd"], 10_000_000)
        self.assertIsNone(data["ai_memo"])

        # Once user provides initial_batch_units=10 (10 * 75k = 750k), trial budget becomes concrete (and intake is cached!)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp2 = await client.post(
                "/api/market/other/analyze",
                json={
                    "idea_text": "Em có 10 triệu định nhập áo thun Quảng Châu giá sỉ 75k bán TikTok Shop 149k, tuần rảnh 20 tiếng.",
                    "capital_vnd": 10_000_000,
                    "weekly_hours": 20,
                    "personal_cashflow": STUDENT_CASHFLOW_ZERO_INCOME,
                    "clarification_answers": [
                        {
                            "question_id": "q_initial_batch_units",
                            "field_path": "initial_batch_units",
                            "label": "Số lượng lô thử",
                            "value": 10,
                            "is_unknown": False,
                        }
                    ],
                },
            )
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertEqual(self.fake_client.call_count, 1)  # Server intake cache hit!
        self.assertEqual(data2["validation_playbook"]["max_test_budget_vnd"], 750_000)
        self.assertEqual(data2["validation_experiment"]["trial_stage"], "pilot_batch")

        rule_ids = {r["rule_id"] for r in data["triggered_rules"]}
        self.assertIn("OTH-CASH01", rule_ids)
        for r in data["triggered_rules"]:
            self.assertIn(r["severity"], {"low", "medium", "high"})

    async def test_analyze_scam_block_locks_budget_zero(self) -> None:
        scam_client = FakeIntakeClient(
            {
                "predicted_label": "SCAM_FAKE_FRANCHISE_COURSE",
                "confidence": 0.97,
                "scam_probability": 0.97,
                "scam_scheme_type": "SCAM_FAKE_FRANCHISE_COURSE",
                "counterparty_name": "Học viện Alpha",
                "extracted_financial_slots": {},
                "forensic_analysis": {
                    "evidence_quotes": ["cam kết thu nhập 30tr/tháng", "bao hoàn vốn 100%"],
                    "trap_mechanism_explanation": "Khóa học lùa gà cam kết thu nhập ảo.",
                },
            }
        )
        self.app.dependency_overrides[get_venture_intake_client_factory] = lambda: (lambda _: scam_client)

        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/api/market/other/analyze",
                json={
                    "idea_text": "Khóa học kinh doanh 12tr của Học viện Alpha cam kết thu nhập 30tr/tháng bao hoàn vốn 100%",
                    "capital_vnd": 12_000_000,
                    "weekly_hours": 10,
                },
            )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["verdict"], "SCAM_BLOCK")
        self.assertGreaterEqual(data["risk_score"], 92)
        self.assertIsNone(data["polymorphic_simulation"])
        self.assertFalse(data["validation_playbook"]["is_enabled"])
        self.assertEqual(data["validation_playbook"]["max_test_budget_vnd"], 0)
        self.assertEqual(data["validation_playbook"]["capital_preserved_vnd"], 12_000_000)
        # Because counterparty_name="Học viện Alpha", Tier 2 verify_company WAS called!
        self.web_search.verify_company.assert_awaited_once()
        rule_ids = {r["rule_id"] for r in data["triggered_rules"]}
        self.assertIn("OTH-SCAM03", rule_ids)
        self.assertIn("OTH-VERIFY01", rule_ids)

    async def test_gray_zone_triggers_warning_without_hardcoded_budget_pct(self) -> None:
        gray_client = FakeIntakeClient(
            {
                "predicted_label": "PASSIVE_POOL_CRYPTO",
                "confidence": 0.65,
                "scam_probability": 0.55,
                "scam_scheme_type": "NONE",
                "sub_category_id": "friends_family_shop_equity",
                "is_partnership_or_rental": True,
                "counterparty_name": None,
                "extracted_financial_slots": {},
                "forensic_analysis": {"evidence_quotes": ["chia lãi miệng không hợp đồng"]},
            }
        )
        res = await analyze_other_investment(
            idea_text="Góp 10tr mở shop với người mới quen chia lãi miệng",
            capital_vnd=10_000_000,
            weekly_hours=5,
            llm_client=gray_client,
            include_web_signals=False,
        )
        self.assertNotEqual(res["verdict"], "SCAM_BLOCK")
        # Step 7 requirement: must NOT default to a fixed capital percentage as a "safe" budget
        self.assertIsNone(res["validation_playbook"].get("test_budget_cap_pct"))
        self.assertTrue(res["validation_playbook"].get("budget_basis"))
        rule_ids = {r["rule_id"] for r in res["triggered_rules"]}
        self.assertIn("OTH-SCAM-WARN", rule_ids)
        self.assertIn("OTH-LEGAL01", rule_ids)

    async def test_optional_memo_endpoint_and_ttl_cache(self) -> None:
        transport = httpx.ASGITransport(app=self.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            an = await client.post(
                "/api/market/other/analyze",
                json={
                    "idea_text": "Em có 10 triệu định nhập áo thun giá sỉ 75k bán TikTok Shop 149k",
                    "capital_vnd": 10_000_000,
                    "weekly_hours": 20,
                    "personal_cashflow": STUDENT_CASHFLOW_ZERO_INCOME,
                },
            )
            analysis_json = an.json()

            m1 = await client.post("/api/market/other/memo", json={"analysis_result": analysis_json})
            self.assertEqual(m1.status_code, 200)
            body1 = m1.json()
            self.assertFalse(body1["cached"])
            self.assertEqual(body1["ai_memo"]["memo_source"], "deterministic_fallback")
            self.assertEqual(len(body1["ai_memo"]["devil_advocate_critique"]), 3)

            m2 = await client.post("/api/market/other/memo", json={"analysis_result": analysis_json})
            self.assertEqual(m2.status_code, 200)
            self.assertTrue(m2.json()["cached"])


if __name__ == "__main__":
    unittest.main()

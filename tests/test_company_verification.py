import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from backend.FraudDetection import (
    evaluate_document,
    evaluate_document_with_web_search,
    extract_company_entity,
)
from backend.document_extractor.pipeline.employment_contract_pipeline import (
    EmploymentContractPipeline,
)
from backend.document_extractor.pipeline.investment_contract_pipeline import (
    InvestmentContractPipeline,
)
from backend.document_extractor.pipeline.rental_contract_pipeline import (
    RentalContractPipeline,
)
from backend.web_search import WebSearch


class WebSearchVerifyCompanyTests(unittest.IsolatedAsyncioTestCase):
    async def test_blank_input_skips_http_call(self):
        ws = WebSearch(api_key="test-key")
        with patch("backend.web_search.httpx.AsyncClient") as client_cls:
            result = await ws.verify_company(company_name="   ", tax_id=None)

        client_cls.assert_not_called()
        self.assertEqual(result["exists_status"], "unknown")
        self.assertEqual(result["scam_alert_level"], "none")
        self.assertIsNone(result["company_name"])
        self.assertIsNone(result["tax_id"])

    async def test_parses_fenced_json_response(self):
        payload_json = {
            "exists_status": "verified",
            "tax_id_matches_name": True,
            "company_status": "Đang hoạt động",
            "scam_alert_level": "high",
            "scam_alerts": ["Bộ Công an cảnh báo huy động vốn trái phép năm 2026."],
            "summary": "Doanh nghiệp có MST thật nhưng có cảnh báo lừa đảo từ cơ quan chức năng.",
            "sources": ["https://bocongan.gov.vn/canh-bao-mau"],
        }
        response_body = {
            "choices": [
                {
                    "message": {
                        "content": f"```json\n{json.dumps(payload_json, ensure_ascii=False)}\n```"
                    }
                }
            ],
            "usage": {"total_tokens": 250},
        }
        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(200, json=response_body)

        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        with patch(
            "backend.web_search.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        ):
            ws = WebSearch(api_key="test-key")
            result = await ws.verify_company(
                company_name="Công ty CP Đầu Tư ABC",
                tax_id="0101234567",
            )

        self.assertEqual(len(requests), 1)
        sent = json.loads(requests[0].content)
        self.assertEqual(sent["tools"], [{"type": "deepseek_web_search"}])
        self.assertIn("0101234567", sent["messages"][0]["content"])
        self.assertEqual(result["exists_status"], "verified")
        self.assertTrue(result["tax_id_matches_name"])
        self.assertEqual(result["scam_alert_level"], "high")
        self.assertEqual(len(result["scam_alerts"]), 1)
        self.assertEqual(result["sources"], ["https://bocongan.gov.vn/canh-bao-mau"])

    async def test_non_json_response_degrades_gracefully(self):
        response_body = {
            "choices": [{"message": {"content": "Không tìm thấy dữ liệu rõ ràng trên web."}}],
        }
        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=response_body))
        with patch(
            "backend.web_search.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        ):
            ws = WebSearch(api_key="test-key")
            result = await ws.verify_company(company_name="Công ty X", tax_id="0109999999")

        self.assertEqual(result["exists_status"], "unknown")
        self.assertEqual(result["scam_alert_level"], "none")
        self.assertIn("Không tìm thấy dữ liệu rõ ràng", result["summary"])


class ExternalVerificationRulesTests(unittest.IsolatedAsyncioTestCase):
    def _clean_investment_doc(self):
        return {
            "contract": {
                "contract_type": "Hợp đồng góp vốn vào doanh nghiệp",
                "signed_date": "2026-11-23",
                "maturity_date": None,
            },
            "parties": {
                "investor_name": "Nguyễn Văn A",
                "counterparty_name": "Công ty TNHH Thiết Bị An Hòa",
                "counterparty_tax_id": "0101234567",
                "payment_recipient_name": "Công ty TNHH Thiết Bị An Hòa",
            },
            "investment": {
                "amount_vnd": 600000000,
                "purpose": "Mở rộng sản xuất",
                "investment_asset": "20% vốn điều lệ",
                "duration": "Không kỳ hạn",
            },
            "returns": {
                "return_type": "profit_sharing",
                "annual_return_rate": None,
                "guaranteed_return": False,
                "payout_schedule": "Hàng năm",
            },
            "risk_terms": {
                "principal_guaranteed": False,
                "capital_return_conditions": "Khi giải thể",
                "early_withdrawal_conditions": "Chuyển nhượng sau 24 tháng",
                "collateral": "Không có tài sản bảo đảm.",
                "loss_sharing_terms": "Trong phạm vi vốn góp",
                "penalties": "Bồi thường thực tế",
            },
            "risk_findings": [],
            "missing_information": [],
        }

    def test_extract_company_entity_across_all_4_types(self):
        self.assertEqual(
            extract_company_entity(self._clean_investment_doc(), "investment_contract"),
            ("Công ty TNHH Thiết Bị An Hòa", "0101234567"),
        )
        self.assertEqual(
            extract_company_entity(
                {"parties": {"employer_name": "Công ty CP Sao Khuê", "employer_tax_id": "0102223334"}},
                "employment_contract",
            ),
            ("Công ty CP Sao Khuê", "0102223334"),
        )
        # Individual landlord is skipped, corporate recipient is extracted
        self.assertEqual(
            extract_company_entity(
                {
                    "parties_and_property": {
                        "landlord_name": "Ông Phạm Mẫu Hùng",
                        "payment_recipient_name": "Ông Phạm Mẫu Hùng",
                    }
                },
                "rental_contract",
            ),
            (None, None),
        )
        self.assertEqual(
            extract_company_entity(
                {
                    "parties_and_property": {
                        "landlord_name": "Bà Ngô Mẫu Hạnh",
                        "payment_recipient_name": "Công ty TNHH Quản Lý Nhà Trọ Xanh",
                    }
                },
                "rental_contract",
            ),
            ("Công ty TNHH Quản Lý Nhà Trọ Xanh", None),
        )
        # Real estate individual homeowner skipped; corporate project owner extracted
        self.assertEqual(
            extract_company_entity(
                {"document_type": "land_certificate", "legal_info": {"owner_name": "Nguyễn Văn A"}},
                "real_estate",
            ),
            (None, None),
        )
        self.assertEqual(
            extract_company_entity(
                {
                    "document_type": "project_document",
                    "legal_info": {"owner_name": "Tập đoàn BĐS Minh Phát"},
                },
                "real_estate",
            ),
            ("Tập đoàn BĐS Minh Phát", None),
        )

    def test_clean_contract_with_high_scam_alert_becomes_critical(self):
        doc = self._clean_investment_doc()
        verification = {
            "company_name": "Công ty TNHH Thiết Bị An Hòa",
            "tax_id": "0101234567",
            "exists_status": "verified",
            "tax_id_matches_name": True,
            "company_status": "Đang hoạt động",
            "scam_alert_level": "high",
            "scam_alerts": ["Cảnh báo lừa đảo huy động vốn trên báo chí."],
            "summary": "Có cảnh báo lừa đảo.",
            "sources": ["https://example.com/scam-alert"],
        }
        result = evaluate_document(doc, company_verification=verification)
        self.assertEqual([r["rule_id"] for r in result["triggered_rules"]], ["EXT-S01"])
        self.assertEqual(result["verdict"], "CRITICAL")
        self.assertGreaterEqual(result["risk_score"], 80)
        self.assertEqual(result["company_verification"], verification)

    def test_tax_id_mismatch_and_inactive_escalate_to_high(self):
        doc = self._clean_investment_doc()
        mismatch_res = evaluate_document(
            doc,
            company_verification={
                "company_name": "Công ty TNHH Thiết Bị An Hòa",
                "tax_id": "0101234567",
                "exists_status": "mismatch",
                "tax_id_matches_name": False,
                "scam_alert_level": "none",
                "scam_alerts": [],
                "summary": "MST thuộc về công ty khác.",
                "sources": [],
            },
        )
        self.assertEqual([r["rule_id"] for r in mismatch_res["triggered_rules"]], ["EXT-E01"])
        self.assertEqual(mismatch_res["verdict"], "HIGH")
        self.assertEqual(mismatch_res["risk_score"], 40)

        inactive_res = evaluate_document(
            doc,
            company_verification={
                "company_name": "Công ty TNHH Thiết Bị An Hòa",
                "tax_id": "0101234567",
                "exists_status": "inactive",
                "company_status": "Đã giải thể",
                "scam_alert_level": "none",
                "scam_alerts": [],
                "summary": "Doanh nghiệp đã giải thể.",
                "sources": [],
            },
        )
        self.assertEqual([r["rule_id"] for r in inactive_res["triggered_rules"]], ["EXT-E02"])
        self.assertEqual(inactive_res["verdict"], "HIGH")
        self.assertEqual(inactive_res["risk_score"], 40)

    def test_warning_scam_alert_and_not_found_rules(self):
        doc = self._clean_investment_doc()
        warning_res = evaluate_document(
            doc,
            company_verification={
                "company_name": "Công ty TNHH Thiết Bị An Hòa",
                "tax_id": "0101234567",
                "exists_status": "verified",
                "scam_alert_level": "warning",
                "scam_alerts": ["Nhiều phản ánh chậm trả tiền."],
                "summary": "Có phản ánh tiêu cực.",
                "sources": [],
            },
        )
        self.assertEqual([r["rule_id"] for r in warning_res["triggered_rules"]], ["EXT-S02"])
        self.assertEqual(warning_res["verdict"], "HIGH")

        not_found_res = evaluate_document(
            doc,
            company_verification={
                "company_name": "Công ty TNHH Thiết Bị An Hòa",
                "tax_id": "0101234567",
                "exists_status": "not_found",
                "scam_alert_level": "none",
                "scam_alerts": [],
                "summary": "Không thấy trên cổng thông tin.",
                "sources": [],
            },
        )
        self.assertEqual([r["rule_id"] for r in not_found_res["triggered_rules"]], ["EXT-E03"])
        self.assertEqual(not_found_res["risk_score"], 12)

    async def test_evaluate_document_with_web_search_and_fail_open(self):
        doc = self._clean_investment_doc()
        mock_ws = MagicMock()
        mock_ws.verify_company = AsyncMock(side_effect=RuntimeError("network timeout"))

        result = await evaluate_document_with_web_search(doc, web_search=mock_ws, fail_open=True)
        mock_ws.verify_company.assert_awaited_once_with(
            company_name="Công ty TNHH Thiết Bị An Hòa", tax_id="0101234567"
        )
        self.assertEqual(result["verdict"], "SAFE")
        self.assertEqual(result["company_verification"]["exists_status"], "unknown")
        self.assertIn("network timeout", result["company_verification"]["error"])


class PipelineGate2IntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_investment_pipeline_runs_web_search_verification(self):
        llm_summary = {
            "contract": {
                "contract_type": "Hợp đồng góp vốn vào doanh nghiệp",
                "signed_date": "2026-11-23",
                "maturity_date": None,
            },
            "parties": {
                "investor_name": "Nguyễn Văn A",
                "counterparty_name": "Công ty CP Đầu Tư Ma",
                "counterparty_tax_id": "0108888888",
                "payment_recipient_name": "Công ty CP Đầu Tư Ma",
            },
            "investment": {
                "amount_vnd": 500000000,
                "purpose": "Góp vốn kinh doanh",
                "investment_asset": "10% cổ phần",
                "duration": "Không kỳ hạn",
            },
            "returns": {
                "return_type": "profit_sharing",
                "annual_return_rate": None,
                "guaranteed_return": False,
                "payout_schedule": "Hàng năm",
            },
            "risk_terms": {
                "principal_guaranteed": False,
                "capital_return_conditions": "Khi giải thể",
                "early_withdrawal_conditions": "Chuyển nhượng",
                "collateral": "Không có tài sản bảo đảm.",
                "loss_sharing_terms": "Trong phạm vi vốn góp",
                "penalties": "Theo luật",
            },
            "risk_findings": [],
            "missing_information": [],
        }
        body = {
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(llm_summary)}}],
            "model": "test-model",
        }
        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=body))

        mock_ws = MagicMock()
        mock_ws.verify_company = AsyncMock(
            return_value={
                "company_name": "Công ty CP Đầu Tư Ma",
                "tax_id": "0108888888",
                "exists_status": "verified",
                "tax_id_matches_name": True,
                "company_status": "Đang hoạt động",
                "scam_alert_level": "high",
                "scam_alerts": ["Cơ quan công an cảnh báo lừa đảo."],
                "summary": "Có cảnh báo lừa đảo.",
                "sources": ["https://example.com/alert"],
            }
        )

        with patch(
            "backend.document_extractor.pipeline.investment_contract_pipeline.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        ):
            pipeline = InvestmentContractPipeline(
                api_key="test-key", verify_company=True, web_search=mock_ws
            )
            details = await pipeline.analyze_with_details("Nội dung hợp đồng góp vốn")

        mock_ws.verify_company.assert_awaited_once_with(
            company_name="Công ty CP Đầu Tư Ma", tax_id="0108888888"
        )
        self.assertEqual(details["fraud_evaluation"]["verdict"], "CRITICAL")
        self.assertIn(
            "EXT-S01",
            [r["rule_id"] for r in details["fraud_evaluation"]["triggered_rules"]],
        )

    async def test_employment_pipeline_detects_inactive_employer(self):
        llm_summary = {
            "contract": {
                "contract_type": "Hợp đồng lao động",
                "signed_date": "2026-11-23",
                "start_date": "2026-12-01",
                "end_date": "2027-12-01",
                "probation_days": 60,
            },
            "parties": {
                "employer_name": "Công ty TNHH Đã Giải Thể",
                "employer_tax_id": "0107777777",
                "employee_name": "Nguyễn Văn B",
                "job_title": "Nhân viên",
                "work_location": "Hà Nội",
            },
            "compensation": {
                "base_salary_vnd": 10000000,
                "probation_salary_pct": 85.0,
                "payment_schedule": "Ngày 05",
                "kpi_or_commission_terms": None,
                "upfront_fee_vnd": 0,
                "upfront_fee_purpose": None,
            },
            "risk_terms": {
                "retains_original_documents": False,
                "training_repayment_clause": None,
                "early_termination_penalty": None,
                "notice_period_days": 30,
                "non_compete_terms": None,
            },
            "risk_findings": [],
            "missing_information": [],
        }
        body = {
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(llm_summary)}}],
            "model": "test-model",
        }
        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=body))

        mock_ws = MagicMock()
        mock_ws.verify_company = AsyncMock(
            return_value={
                "company_name": "Công ty TNHH Đã Giải Thể",
                "tax_id": "0107777777",
                "exists_status": "inactive",
                "tax_id_matches_name": True,
                "company_status": "Ngừng hoạt động nhưng chưa hoàn thành thủ tục đóng MST",
                "scam_alert_level": "none",
                "scam_alerts": [],
                "summary": "Doanh nghiệp đã ngừng hoạt động.",
                "sources": ["https://masothue.com/0107777777"],
            }
        )

        with patch(
            "backend.document_extractor.pipeline.employment_contract_pipeline.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        ):
            pipeline = EmploymentContractPipeline(
                api_key="test-key", verify_company=True, web_search=mock_ws
            )
            details = await pipeline.analyze_with_details("Hợp đồng lao động")

        mock_ws.verify_company.assert_awaited_once_with(
            company_name="Công ty TNHH Đã Giải Thể", tax_id="0107777777"
        )
        self.assertEqual(details["fraud_evaluation"]["verdict"], "HIGH")
        self.assertEqual(
            [r["rule_id"] for r in details["fraud_evaluation"]["triggered_rules"]],
            ["EXT-E02"],
        )

    async def test_rental_pipeline_skips_individual_landlord(self):
        llm_summary = {
            "contract": {
                "contract_type": "Hợp đồng thuê phòng trọ",
                "signed_date": "2026-11-23",
                "start_date": "2026-12-01",
                "end_date": "2027-12-01",
                "duration_months": 12,
            },
            "parties_and_property": {
                "landlord_name": "Ông Phạm Mẫu Hùng",
                "tenant_name": "Lê Mẫu Tuấn",
                "payment_recipient_name": "Ông Phạm Mẫu Hùng",
                "property_address": "Cầu Giấy, Hà Nội",
                "room_or_unit_code": "P301",
                "area_m2": 24.0,
                "landlord_ownership_proof": "GCN số 123",
            },
            "financials": {
                "monthly_rent_vnd": 3800000,
                "deposit_vnd": 3800000,
                "payment_cycle_months": 1,
                "electricity_rate_vnd_per_kwh": 3500,
                "water_rate_vnd": 25000,
                "water_pricing_unit": "per_m3",
                "other_service_fees": None,
                "rent_increase_terms": None,
            },
            "risk_terms": {
                "deposit_return_conditions": "Hoàn cọc trong 7 ngày",
                "early_termination_penalty": None,
                "notice_period_days": 30,
                "unilateral_eviction_terms": None,
                "repair_responsibility": None,
                "sublease_allowed": False,
            },
            "risk_findings": [],
            "missing_information": [],
        }
        body = {
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(llm_summary)}}],
            "model": "test-model",
        }
        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=body))

        mock_ws = MagicMock()
        mock_ws.verify_company = AsyncMock()

        with patch(
            "backend.document_extractor.pipeline.rental_contract_pipeline.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        ):
            pipeline = RentalContractPipeline(
                api_key="test-key", verify_company=True, web_search=mock_ws
            )
            details = await pipeline.analyze_with_details("Hợp đồng thuê phòng trọ")

        mock_ws.verify_company.assert_not_awaited()
        self.assertIsNone(details["company_verification"])
        self.assertEqual(details["fraud_evaluation"]["verdict"], "SAFE")


if __name__ == "__main__":
    unittest.main()

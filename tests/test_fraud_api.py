import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pymupdf
from docx import Document
from fastapi.testclient import TestClient

from backend.APIs.app import create_app


def _sample_pdf(pages: int = 1, text: str = "Hợp đồng hợp tác đầu tư cam kết lãi suất 30%/năm") -> bytes:
    with pymupdf.open() as doc:
        for i in range(pages):
            doc.new_page().insert_text((40, 40), f"{text} - Trang {i + 1}")
        return doc.tobytes()


def _sample_docx(text: str = "Hợp đồng lao động thu phí đồng phục 3.000.000 VNĐ") -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _sample_png() -> bytes:
    with pymupdf.open(stream=_sample_pdf(1), filetype="pdf") as doc:
        return doc[0].get_pixmap().tobytes("png")


INVESTMENT_SUMMARY = {
    "contract": {"contract_type": "Hợp đồng góp vốn", "signed_date": "2026-11-20", "maturity_date": None},
    "parties": {
        "investor_name": "Nguyễn Văn A",
        "counterparty_name": "Công ty TNHH Đầu tư Siêu Lợi",
        "counterparty_tax_id": "0109999999",
        "payment_recipient_name": "Trần Văn X",
    },
    "investment": {"amount_vnd": 200_000_000, "purpose": "Kinh doanh", "investment_asset": None, "duration": "12 tháng"},
    "returns": {"return_type": "fixed", "annual_return_rate": 48.0, "guaranteed_return": True, "payout_schedule": "Hàng tháng"},
    "risk_terms": {
        "principal_guaranteed": True,
        "capital_return_conditions": None,
        "early_withdrawal_conditions": None,
        "collateral": None,
        "loss_sharing_terms": None,
        "penalties": None,
    },
    "risk_findings": [],
    "missing_information": ["risk_terms.collateral"],
}

EMPLOYMENT_SUMMARY = {
    "contract": {"contract_type": "Hợp đồng thử việc", "signed_date": "2026-11-20", "start_date": "2026-12-01", "end_date": None, "probation_days": 90},
    "parties": {
        "employer_name": "Công ty TNHH Tuyển dụng Nhanh",
        "employer_tax_id": "0108888888",
        "employee_name": "Lê Thị B",
        "job_title": "CTV bán hàng",
        "work_location": "Hà Nội",
    },
    "compensation": {
        "base_salary_vnd": 8_000_000,
        "probation_salary_pct": 70.0,
        "payment_schedule": "Hàng tháng",
        "kpi_or_commission_terms": None,
        "upfront_fee_vnd": 2_000_000,
        "upfront_fee_purpose": "Phí đồng phục và mở tài khoản",
    },
    "risk_terms": {
        "retains_original_documents": True,
        "training_repayment_clause": None,
        "early_termination_penalty": None,
        "notice_period_days": 30,
        "non_compete_terms": None,
    },
    "risk_findings": [],
    "missing_information": [],
}

RENTAL_SUMMARY = {
    "contract": {"contract_type": "Hợp đồng thuê phòng trọ", "signed_date": "2026-11-20", "start_date": "2026-12-01", "end_date": "2027-12-01", "duration_months": 12},
    "parties_and_property": {
        "landlord_name": "Nguyễn Văn C",
        "tenant_name": "Phạm Văn D",
        "payment_recipient_name": "Lê Văn Khác",
        "property_address": "Cầu Giấy, Hà Nội",
        "room_or_unit_code": "P302",
        "area_m2": 20.0,
        "landlord_ownership_proof": None,
    },
    "financials": {
        "monthly_rent_vnd": 3_500_000,
        "deposit_vnd": 14_000_000,
        "payment_cycle_months": 1,
        "electricity_rate_vnd_per_kwh": 5_500,
        "water_rate_vnd": 150_000,
        "water_pricing_unit": "per_person",
        "other_service_fees": None,
        "rent_increase_terms": None,
    },
    "risk_terms": {
        "deposit_return_conditions": None,
        "early_termination_penalty": None,
        "notice_period_days": 30,
        "unilateral_eviction_terms": None,
        "repair_responsibility": None,
        "sublease_allowed": False,
    },
    "risk_findings": [],
    "missing_information": [],
}


class FraudApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)

    def test_analyze_text_investment_without_web_computes_rules(self):
        mock_pipeline = AsyncMock()
        mock_pipeline.analyze_with_details.return_value = {
            "summary": INVESTMENT_SUMMARY,
            "latency_s": 0.42,
            "model": "test-model",
        }

        with patch("backend.APIs.fraud_router.get_contract_pipeline", return_value=mock_pipeline) as factory:
            response = self.client.post(
                "/api/fraud/contracts/analyze-text",
                json={
                    "contract_type": "investment_contract",
                    "contract_text": "Hợp đồng góp vốn cam kết lãi 48%/năm, bảo toàn gốc 100%.",
                    "include_web": False,
                },
            )

        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        factory.assert_called_once_with("investment_contract")
        mock_pipeline.analyze_with_details.assert_awaited_once()
        data = response.json()
        self.assertEqual(data["contract_type"], "investment_contract")
        self.assertIsNone(data["company_verification"])
        self.assertEqual(data["risk"]["pipeline_type"], "investment_contract")
        self.assertGreater(data["risk"]["risk_score"], 0)
        self.assertTrue(data["risk"]["triggered_rules"])
        self.assertTrue(data["verification_checklist"])

    def test_analyze_text_employment_with_web_sanitizes_verification_error(self):
        mock_pipeline = AsyncMock()
        mock_pipeline.analyze_with_details.return_value = {
            "summary": EMPLOYMENT_SUMMARY,
            "latency_s": 0.5,
            "model": "test-model",
            "company_verification": {
                "company_name": "Công ty TNHH Tuyển dụng Nhanh",
                "tax_id": "0108888888",
                "exists_status": "unknown",
                "error": "secret internal trace",
            },
            "company_verification_latency_s": 0.2,
        }

        with patch("backend.APIs.fraud_router.get_contract_pipeline", return_value=mock_pipeline):
            response = self.client.post(
                "/api/fraud/contracts/analyze-text",
                json={
                    "contract_type": "employment_contract",
                    "contract_text": "Hợp đồng thử việc thu phí đồng phục 2 triệu, giữ CCCD bản gốc.",
                    "include_web": True,
                },
            )

        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertNotIn("error", data["company_verification"])
        self.assertEqual(data["company_verification"]["exists_status"], "unknown")
        self.assertEqual(data["risk"]["pipeline_type"], "employment_contract")
        self.assertGreater(data["risk"]["risk_score"], 0)

    def test_analyze_file_supports_txt_pdf_docx_and_multi_page_images(self):
        mock_pipeline = AsyncMock()
        mock_pipeline.analyze_with_details.return_value = {
            "summary": RENTAL_SUMMARY,
            "latency_s": 0.3,
            "model": "test-model",
        }

        with patch("backend.APIs.fraud_router.get_contract_pipeline", return_value=mock_pipeline):
            txt_resp = self.client.post(
                "/api/fraud/contracts/analyze-file",
                data={"contract_type": "rental_contract", "include_web": "false"},
                files=[("files", ("rental.txt", "Hợp đồng thuê phòng trọ cọc 4 tháng".encode("utf-8"), "text/plain"))],
            )
            self.assertEqual(txt_resp.status_code, 200, txt_resp.text)
            self.assertEqual(txt_resp.json()["file_count"], 1)
            self.assertEqual(txt_resp.json()["risk"]["pipeline_type"], "rental_contract")

            docx_resp = self.client.post(
                "/api/fraud/contracts/analyze-file",
                data={"contract_type": "rental_contract", "include_web": "false"},
                files=[("files", ("rental.docx", _sample_docx("Hợp đồng thuê trọ P302"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))],
            )
            self.assertEqual(docx_resp.status_code, 200, docx_resp.text)

            pdf_resp = self.client.post(
                "/api/fraud/contracts/analyze-file",
                data={"contract_type": "rental_contract", "include_web": "false"},
                files=[("files", ("rental.pdf", _sample_pdf(2, "Hợp đồng thuê trọ P302"), "application/pdf"))],
            )
            self.assertEqual(pdf_resp.status_code, 200, pdf_resp.text)

        with (
            patch("backend.APIs.fraud_router.get_contract_pipeline", return_value=mock_pipeline),
            patch(
                "backend.APIs.fraud_router.extract_contract_file_text",
                new_callable=AsyncMock,
                side_effect=["Trang 1 hợp đồng thuê", "Trang 2 điều khoản đặt cọc"],
            ) as mock_extract,
        ):
            img_resp = self.client.post(
                "/api/fraud/contracts/analyze-file",
                data={"contract_type": "rental_contract", "include_web": "false"},
                files=[
                    ("files", ("p1.png", _sample_png(), "image/png")),
                    ("files", ("p2.png", _sample_png(), "image/png")),
                ],
            )
        self.assertEqual(img_resp.status_code, 200, img_resp.text)
        self.assertEqual(img_resp.json()["file_count"], 2)
        self.assertEqual(mock_extract.await_count, 2)
        sent_text = mock_pipeline.analyze_with_details.await_args.args[0]
        self.assertIn("Trang 1 hợp đồng thuê", sent_text)
        self.assertIn("Trang 2 điều khoản đặt cọc", sent_text)
        # Ensure temp files are cleaned up
        for call in mock_extract.await_args_list:
            self.assertFalse(Path(call.args[0]).exists())

    def test_analyze_file_validation_and_error_handling(self):
        # Unsupported binary format -> 422
        resp = self.client.post(
            "/api/fraud/contracts/analyze-file",
            data={"contract_type": "investment_contract", "include_web": "false"},
            files=[("files", ("malware.exe", b"MZ\x90\x00\x03\x00", "application/octet-stream"))],
        )
        self.assertEqual(resp.status_code, 422)

        # Empty file -> 422
        resp = self.client.post(
            "/api/fraud/contracts/analyze-file",
            data={"contract_type": "investment_contract", "include_web": "false"},
            files=[("files", ("empty.txt", b"", "text/plain"))],
        )
        self.assertEqual(resp.status_code, 422)

        # Too many PDF pages (> 20) -> 422
        resp = self.client.post(
            "/api/fraud/contracts/analyze-file",
            data={"contract_type": "investment_contract", "include_web": "false"},
            files=[("files", ("huge.pdf", _sample_pdf(21), "application/pdf"))],
        )
        self.assertEqual(resp.status_code, 422)

        # Missing API key -> 503
        with patch("backend.APIs.fraud_router.get_contract_pipeline", side_effect=ValueError("Missing OPENAI_API_KEY")):
            resp = self.client.post(
                "/api/fraud/contracts/analyze-text",
                json={"contract_type": "investment_contract", "contract_text": "Hợp đồng đầu tư"},
            )
        self.assertEqual(resp.status_code, 503)

        # Upstream timeout -> 504
        timeout_pipeline = AsyncMock()
        timeout_pipeline.analyze_with_details.side_effect = httpx.ReadTimeout("timeout")
        with patch("backend.APIs.fraud_router.get_contract_pipeline", return_value=timeout_pipeline):
            resp = self.client.post(
                "/api/fraud/contracts/analyze-text",
                json={"contract_type": "investment_contract", "contract_text": "Hợp đồng đầu tư"},
            )
        self.assertEqual(resp.status_code, 504)

    def test_evaluate_endpoint_auto_detect_and_web_verification(self):
        # Auto-detect investment_contract offline
        resp = self.client.post(
            "/api/fraud/evaluate",
            json={"document": INVESTMENT_SUMMARY, "include_web": False},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.headers["cache-control"], "no-store")
        result = resp.json()
        self.assertEqual(result["pipeline_type"], "investment_contract")
        self.assertGreater(result["risk_score"], 0)

        # Explicit document_type + Gate 2 company verification triggering EXT-S01
        fake_verification = {
            "company_name": "Công ty TNHH Đầu tư Siêu Lợi",
            "tax_id": "0109999999",
            "exists_status": "mismatch",
            "tax_id_matches_name": False,
            "company_status": None,
            "scam_alert_level": "high",
            "scam_alerts": ["Cảnh báo lừa đảo huy động vốn từ cơ quan công an"],
            "summary": "MST không khớp và có cảnh báo lừa đảo.",
            "sources": ["https://example.gov.vn/canh-bao"],
        }
        with patch(
            "backend.APIs.fraud_router.verify_summary_company",
            new_callable=AsyncMock,
            return_value=fake_verification,
        ) as mock_verify:
            resp = self.client.post(
                "/api/fraud/evaluate",
                json={
                    "document": INVESTMENT_SUMMARY,
                    "document_type": "investment_contract",
                    "include_web": True,
                },
            )
        self.assertEqual(resp.status_code, 200, resp.text)
        mock_verify.assert_awaited_once_with(INVESTMENT_SUMMARY, "investment_contract")
        data = resp.json()
        rule_ids = {r["rule_id"] for r in data["triggered_rules"]}
        self.assertIn("EXT-E01", rule_ids)
        self.assertIn("EXT-S01", rule_ids)
        self.assertEqual(data["verdict"], "CRITICAL")

        # Unrecognizable document without document_type -> 422
        resp = self.client.post(
            "/api/fraud/evaluate",
            json={"document": {"foo": "bar"}},
        )
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

from backend.document_extractor.pipeline.employment_contract_pipeline import (
    EmploymentContractPipeline,
)
from backend.document_extractor.pipeline.investment_contract_pipeline import (
    InvestmentContractPipeline,
)
from backend.document_extractor.pipeline.real_estate_pipeline_llm import (
    RealEstatePipelineLLM,
    compute_missing_information as re_compute_missing,
)
from backend.document_extractor.pipeline.real_estate_pipeline_local import RealEstatePipeline
from backend.document_extractor.pipeline.rental_contract_pipeline import (
    RentalContractPipeline,
)


class RealEstatePipelineBugfixTests(unittest.IsolatedAsyncioTestCase):
    def test_land_certificate_excludes_investment_info_from_missing(self):
        summary = {
            "document_type": "land_certificate",
            "property_info": {
                "property_type": "Đất ở",
                "address": "Hà Nội",
                "parcel_number": "10",
                "map_sheet_number": "02",
                "area_m2": 100.0,
                "residential_area_m2": 100.0,
                "land_use_type": "ONT",
                "land_use_expiry": "Lâu dài",
                "coordinates_vn2000": [[1.0, 2.0]],
            },
            "legal_info": {
                "owner_name": "Nguyễn Văn A",
                "ownership_type": "Sử dụng riêng",
                "ownership_verified": "verified",
                "mortgage_status": "verified",
                "dispute_status": "verified",
                "planning_status": "verified",
                "transfer_eligibility": "verified",
            },
            "investment_info": {
                "asking_price_vnd": None,
                "deposit_vnd": None,
                "payment_deadline": None,
                "notarization_deadline": None,
                "penalty_terms": None,
            },
        }
        self.assertEqual(re_compute_missing(summary), [])

        summary["document_type"] = "deposit_contract"
        missing_deposit = re_compute_missing(summary)
        self.assertIn("investment_info.asking_price_vnd", missing_deposit)
        self.assertIn("investment_info.deposit_vnd", missing_deposit)

    async def test_llm_pipeline_preserves_other_document_type(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "sample.png"
            img_path.write_bytes(b"\x89PNG\r\n\x1a\n")

            body = {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "document_type": "other",
                                    "property_info": {"address": "Quận 2"},
                                    "legal_info": {},
                                    "investment_info": {},
                                    "risk_findings": [],
                                }
                            )
                        },
                    }
                ]
            }

            def respond(_request):
                return httpx.Response(200, json=body)

            client_class = httpx.AsyncClient
            transport = httpx.MockTransport(respond)
            with patch(
                "backend.document_extractor.pipeline.real_estate_pipeline_llm.httpx.AsyncClient",
                side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
            ):
                pipeline = RealEstatePipelineLLM(api_key="test-key", max_image_size=None)
                result = await pipeline.analyze([img_path])

            self.assertEqual(result["document_type"], "other")
            self.assertIn("investment_info.asking_price_vnd", result["missing_information"])

    async def test_llm_pipeline_falls_back_only_on_invalid_document_type(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "sample.png"
            img_path.write_bytes(b"\x89PNG\r\n\x1a\n")

            body = {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "content": json.dumps(
                                {
                                    "document_type": "unknown_garbage",
                                    "property_info": {},
                                    "legal_info": {},
                                    "investment_info": {},
                                    "risk_findings": [],
                                }
                            )
                        },
                    }
                ]
            }

            def respond(_request):
                return httpx.Response(200, json=body)

            client_class = httpx.AsyncClient
            transport = httpx.MockTransport(respond)
            with patch(
                "backend.document_extractor.pipeline.real_estate_pipeline_llm.httpx.AsyncClient",
                side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
            ):
                pipeline = RealEstatePipelineLLM(api_key="test-key", max_image_size=None)
                result = await pipeline.analyze([img_path])

            self.assertEqual(result["document_type"], "land_certificate")
            self.assertFalse(
                any(m.startswith("investment_info.") for m in result["missing_information"])
            )

    async def test_local_pipeline_normalizes_and_computes_missing_information(self):
        fake_ocr = MagicMock()
        fake_ocr.extract = AsyncMock(return_value="Giấy chứng nhận quyền sử dụng đất")
        fake_summarizer = MagicMock()
        fake_summarizer.summarize_real_estate = AsyncMock(
            return_value={
                "document_type": "land_certificate",
                "property_info": {"parcel_number": "12"},
                "legal_info": {"owner_name": "Nguyễn Văn A"},
                "investment_info": {},
                "risk_findings": [],
            }
        )
        pipeline = RealEstatePipeline(ocr=fake_ocr, summarizer=fake_summarizer)
        result = await pipeline.analyze(["page1.png"])

        self.assertEqual(result["document_type"], "land_certificate")
        self.assertEqual(result["legal_info"]["mortgage_status"], "not_checked")
        self.assertFalse(
            any(m.startswith("investment_info.") for m in result["missing_information"])
        )
        self.assertIn("property_info.area_m2", result["missing_information"])


class InvestmentContractOCRFallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_analyze_file_image_uses_ocr_llm_when_key_present(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "contract.png"
            img_path.write_bytes(b"fake-image")

            pipeline = InvestmentContractPipeline(api_key="test-key")
            pipeline.analyze = AsyncMock(return_value={"ok": True})

            mock_ocr_llm = MagicMock()
            mock_ocr_llm.extract = AsyncMock(return_value="Hợp đồng vay vốn 500 triệu")

            with (
                patch.dict(os.environ, {"OPENAI_API_KEY": "ocr-key"}),
                patch(
                    "backend.document_extractor.pipeline._ocr_fallback.OCRLLM",
                    return_value=mock_ocr_llm,
                ) as ocr_llm_cls,
            ):
                result = await pipeline.analyze_file(img_path)

            self.assertEqual(result, {"ok": True})
            ocr_llm_cls.assert_called_once()
            mock_ocr_llm.extract.assert_awaited_once_with(img_path)
            pipeline.analyze.assert_awaited_once_with("Hợp đồng vay vốn 500 triệu")

    async def test_analyze_file_image_uses_legacy_ocr_key(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "contract.jpg"
            img_path.write_bytes(b"fake-image")
            with (
                patch.dict(os.environ, {"OCR_API_KEY": "legacy-key"}, clear=True),
                patch("backend.document_extractor.pipeline._ocr_fallback.OCRLLM") as ocr_cls,
            ):
                ocr_cls.return_value.extract = AsyncMock(return_value="Nội dung hợp đồng")
                pipeline = InvestmentContractPipeline()
                pipeline.analyze = AsyncMock()
                await pipeline.analyze_file(img_path)

            self.assertEqual(pipeline.api_key, "legacy-key")
            self.assertEqual(ocr_cls.call_args.kwargs["api_key"], "legacy-key")
            pipeline.analyze.assert_awaited_once_with("Nội dung hợp đồng")

    async def test_analyze_file_image_falls_back_to_local_ocr_without_key(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "contract.jpg"
            img_path.write_bytes(b"fake-image")

            pipeline = InvestmentContractPipeline(api_key="test-key")
            pipeline.analyze = AsyncMock(return_value={"ok": True})

            mock_local_ocr = MagicMock()
            mock_local_ocr.extract = AsyncMock(return_value="Nội dung từ LocalOCR")

            env_without_ocr = {
                k: v for k, v in os.environ.items()
                if k not in {"OPENAI_API_KEY", "OCR_API_KEY"}
            }
            with (
                patch.dict(os.environ, env_without_ocr, clear=True),
                patch(
                    "backend.document_extractor.ocr_local.LocalOCR",
                    return_value=mock_local_ocr,
                ) as local_ocr_cls,
            ):
                result = await pipeline.analyze_file(img_path)
                await pipeline.analyze_file(img_path)

            self.assertEqual(result, {"ok": True})
            local_ocr_cls.assert_called_once()
            self.assertEqual(mock_local_ocr.extract.await_count, 2)
            pipeline.analyze.assert_awaited_with("Nội dung từ LocalOCR")

    async def test_analyze_file_scanned_pdf_falls_back_to_local_ocr(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            pdf_path = Path(tmp_dir) / "scanned.pdf"
            pdf_path.write_bytes(b"%PDF-1.4")

            pipeline = InvestmentContractPipeline(api_key="test-key")
            pipeline.analyze = AsyncMock(return_value={"ok": True})

            mock_extractor = MagicMock()
            mock_extractor.extract.return_value = ""
            mock_local_ocr = MagicMock()
            mock_local_ocr.extract = AsyncMock(return_value="Nội dung PDF scan")

            env_without_ocr = {
                k: v for k, v in os.environ.items()
                if k not in {"OPENAI_API_KEY", "OCR_API_KEY"}
            }
            with (
                patch.dict(os.environ, env_without_ocr, clear=True),
                patch(
                    "backend.document_extractor.pipeline._ocr_fallback.TextExtractor",
                    return_value=mock_extractor,
                ) as mock_extractor_cls,
                patch(
                    "backend.document_extractor.ocr_local.LocalOCR",
                    return_value=mock_local_ocr,
                ),
            ):
                mock_extractor_cls.SUPPORTED_EXTENSIONS = {".pdf", ".docx"}
                result = await pipeline.analyze_file(pdf_path)

            self.assertEqual(result, {"ok": True})
            mock_local_ocr.extract.assert_awaited_once_with(pdf_path)
            pipeline.analyze.assert_awaited_once_with("Nội dung PDF scan")

    async def test_analyze_file_scanned_pdf_uses_ocr_llm_when_key_present(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            pdf_path = Path(tmp_dir) / "scanned.pdf"
            pdf_path.write_bytes(b"%PDF-1.4")
            fake_page_1 = Path(tmp_dir) / "page_001.png"
            fake_page_2 = Path(tmp_dir) / "page_002.png"

            pipeline = InvestmentContractPipeline(api_key="test-key")
            pipeline.analyze = AsyncMock(return_value={"ok": True})

            mock_extractor = MagicMock()
            mock_extractor.extract.return_value = "   "
            mock_ocr_llm = MagicMock()
            mock_ocr_llm.extract = AsyncMock(side_effect=["Trang 1", "Trang 2"])

            with (
                patch.dict(os.environ, {"OPENAI_API_KEY": "ocr-key"}),
                patch(
                    "backend.document_extractor.pipeline._ocr_fallback.TextExtractor",
                    return_value=mock_extractor,
                ) as mock_extractor_cls,
                patch(
                    "backend.document_extractor.pipeline._ocr_fallback._render_pdf_pages_to_dir",
                    return_value=[fake_page_1, fake_page_2],
                ),
                patch(
                    "backend.document_extractor.pipeline._ocr_fallback.OCRLLM",
                    return_value=mock_ocr_llm,
                ),
            ):
                mock_extractor_cls.SUPPORTED_EXTENSIONS = {".pdf", ".docx"}
                result = await pipeline.analyze_file(pdf_path)

            self.assertEqual(result, {"ok": True})
            self.assertEqual(mock_ocr_llm.extract.await_count, 2)
            pipeline.analyze.assert_awaited_once_with("Trang 1\n\nTrang 2")


class EmploymentContractPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payload_content = {
            "contract": {
                "contract_type": "Hợp đồng lao động",
                "signed_date": "2026-11-23",
                "start_date": "2026-12-01",
                "end_date": "2027-12-01",
                "probation_days": 60,
            },
            "parties": {
                "employer_name": "Công ty TNHH ABC",
                "employer_tax_id": "0101234567",
                "employee_name": "Nguyễn Văn A",
                "job_title": "Lập trình viên",
                "work_location": "Hà Nội",
            },
            "compensation": {
                "base_salary_vnd": 15000000,
                "probation_salary_pct": 85.0,
                "payment_schedule": "Ngày 05 hàng tháng",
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
        self.body = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps(self.payload_content)},
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            "model": "test-model",
        }
        self.status = 200
        self.requests = []

        def respond(request):
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body)

        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        patcher = patch(
            "backend.document_extractor.pipeline.employment_contract_pipeline.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.pipeline = EmploymentContractPipeline(api_key="test-key")

    async def test_analyze_sends_prompt_and_normalizes_json(self):
        text = "Hợp đồng lao động giữa Công ty TNHH ABC và Nguyễn Văn A, lương 15 triệu/tháng."
        details = await self.pipeline.analyze_with_details(text)
        summary = details["summary"]

        self.assertEqual(summary["parties"]["employer_name"], "Công ty TNHH ABC")
        self.assertEqual(summary["compensation"]["base_salary_vnd"], 15000000)
        self.assertIn("compensation.kpi_or_commission_terms", summary["missing_information"])
        self.assertNotIn("compensation.upfront_fee_purpose", summary["missing_information"])
        self.assertNotIn("risk_terms.training_repayment_clause", summary["missing_information"])
        self.assertNotIn("risk_terms.non_compete_terms", summary["missing_information"])
        self.assertNotIn("compensation.base_salary_vnd", summary["missing_information"])
        self.assertEqual(details["model"], "test-model")

        request = self.requests[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.headers["Authorization"], "Bearer test-key")
        sent = json.loads(request.content)
        self.assertEqual(sent["response_format"], {"type": "json_object"})
        self.assertEqual(sent["messages"][0]["content"], self.pipeline.prompt)
        self.assertEqual(sent["messages"][1]["content"], text)

    async def test_empty_text_skips_http_call(self):
        summary = await self.pipeline.analyze("   ")
        self.assertEqual(self.requests, [])
        self.assertIsNone(summary["compensation"]["base_salary_vnd"])
        self.assertIn("parties.employer_name", summary["missing_information"])

    async def test_http_error(self):
        self.status = 401
        self.body = {"error": {"message": "Unauthorized"}}
        with self.assertRaises(httpx.HTTPStatusError):
            await self.pipeline.analyze("Hợp đồng lao động")

    async def test_truncated_response(self):
        self.body["choices"][0]["finish_reason"] = "length"
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            await self.pipeline.analyze("Hợp đồng lao động")

    async def test_non_object_json(self):
        self.body["choices"][0]["message"]["content"] = "[]"
        with self.assertRaisesRegex(ValueError, "JSON object"):
            await self.pipeline.analyze("Hợp đồng lao động")

    async def test_analyze_file_text(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            txt_path = Path(tmp_dir) / "employment.txt"
            txt_path.write_text("Hợp đồng lao động mẫu", encoding="utf-8")
            summary = await self.pipeline.analyze_file(txt_path)
            self.assertEqual(summary["contract"]["contract_type"], "Hợp đồng lao động")


class RentalContractPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payload_content = {
            "contract": {
                "contract_type": "Hợp đồng thuê phòng trọ",
                "signed_date": "2026-11-23",
                "start_date": "2026-12-01",
                "end_date": "2027-12-01",
                "duration_months": 12,
            },
            "parties_and_property": {
                "landlord_name": "Trần Văn C",
                "tenant_name": "Lê Thị D",
                "payment_recipient_name": "Trần Văn C",
                "property_address": "Cầu Giấy, Hà Nội",
                "room_or_unit_code": "P201",
                "area_m2": 22.0,
                "landlord_ownership_proof": None,
            },
            "financials": {
                "monthly_rent_vnd": 3500000,
                "deposit_vnd": 3500000,
                "payment_cycle_months": 1,
                "electricity_rate_vnd_per_kwh": 3800,
                "water_rate_vnd": 100000,
                "water_pricing_unit": "invalid_unit",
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
            "risk_findings": [
                {
                    "severity": "invalid_sev",
                    "description": "Chưa kèm giấy chứng nhận quyền sở hữu nhà.",
                    "evidence": None,
                    "requires_verification": True,
                }
            ],
            "missing_information": [],
        }
        self.body = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps(self.payload_content)},
                }
            ],
            "usage": {"prompt_tokens": 110, "completion_tokens": 60},
            "model": "test-model",
        }
        self.status = 200
        self.requests = []

        def respond(request):
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body)

        client_class = httpx.AsyncClient
        transport = httpx.MockTransport(respond)
        patcher = patch(
            "backend.document_extractor.pipeline.rental_contract_pipeline.httpx.AsyncClient",
            side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.pipeline = RentalContractPipeline(api_key="test-key")

    async def test_analyze_sends_prompt_and_normalizes_water_unit_and_severity(self):
        text = "Hợp đồng thuê phòng trọ P201 giá 3,5 triệu/tháng."
        summary = await self.pipeline.analyze(text)

        self.assertEqual(summary["financials"]["monthly_rent_vnd"], 3500000)
        self.assertEqual(summary["financials"]["water_pricing_unit"], "unknown")
        self.assertIn("financials.water_pricing_unit", summary["missing_information"])
        self.assertNotIn("risk_terms.unilateral_eviction_terms", summary["missing_information"])
        self.assertEqual(summary["risk_findings"][0]["severity"], "medium")

        request = self.requests[0]
        sent = json.loads(request.content)
        self.assertEqual(sent["messages"][0]["content"], self.pipeline.prompt)
        self.assertEqual(sent["messages"][1]["content"], text)

    async def test_empty_text_skips_http_call(self):
        summary = await self.pipeline.analyze("")
        self.assertEqual(self.requests, [])
        self.assertEqual(summary["financials"]["water_pricing_unit"], "unknown")
        self.assertIn("parties_and_property.landlord_name", summary["missing_information"])

    async def test_http_error(self):
        self.status = 500
        self.body = {"error": {"message": "Internal error"}}
        with self.assertRaises(httpx.HTTPStatusError):
            await self.pipeline.analyze("Hợp đồng thuê phòng")

    async def test_truncated_response(self):
        self.body["choices"][0]["finish_reason"] = "length"
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            await self.pipeline.analyze("Hợp đồng thuê phòng")

    async def test_non_object_json(self):
        self.body["choices"][0]["message"]["content"] = "[]"
        with self.assertRaisesRegex(ValueError, "JSON object"):
            await self.pipeline.analyze("Hợp đồng thuê phòng")

    async def test_analyze_file_image_uses_ocr_fallback(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "rental.png"
            img_path.write_bytes(b"fake-image")

            mock_ocr_llm = MagicMock()
            mock_ocr_llm.extract = AsyncMock(return_value="Hợp đồng thuê phòng P201")

            with (
                patch.dict(os.environ, {"OPENAI_API_KEY": "ocr-key"}),
                patch(
                    "backend.document_extractor.pipeline._ocr_fallback.OCRLLM",
                    return_value=mock_ocr_llm,
                ),
            ):
                summary = await self.pipeline.analyze_file(img_path)

            self.assertEqual(summary["parties_and_property"]["room_or_unit_code"], "P201")
            mock_ocr_llm.extract.assert_awaited_once_with(img_path)

    async def test_analyze_images_with_details_uses_one_shot_vision(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            img_path = Path(tmp_dir) / "rental.png"
            img_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-image")

            captured_requests = []

            def respond(request: httpx.Request) -> httpx.Response:
                captured_requests.append(request)
                return httpx.Response(200, json=self.body)

            transport = httpx.MockTransport(respond)
            client_class = httpx.AsyncClient
            with patch(
                "backend.document_extractor.pipeline._contract_vision.httpx.AsyncClient",
                side_effect=lambda **kwargs: client_class(transport=transport, **kwargs),
            ):
                details = await self.pipeline.analyze_images_with_details(
                    [img_path], verify_company=False
                )

            self.assertEqual(len(captured_requests), 1)
            sent = json.loads(captured_requests[0].content.decode("utf-8"))
            self.assertEqual(sent["model"], "gpt-6.2-sol")
            self.assertEqual(sent["reasoning_effort"], "none")
            self.assertEqual(details["summary"]["parties_and_property"]["room_or_unit_code"], "P201")


if __name__ == "__main__":
    unittest.main()

import unittest
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pymupdf
import httpx
from fastapi.testclient import TestClient

from backend.APIs.app import create_app
from backend.document_extractor.pipeline.real_estate_pipeline_llm import normalize_real_estate_summary
from backend.real_estate.search import RealEstateSearchError
from backend.real_estate.verification import PlanningClaim, VerifiedPlanningSource, verify_planning_sources


REFERENCE = {"decision_number": "123/QĐ-UBND", "issue_date": "2025-01-15", "project_name": "Khu dân cư A"}
SOURCE = {"title": "Hồ sơ quy hoạch", "url": "https://example.gov.vn/123", "snippet": "Quyết định 123"}


def sample_pdf(pages=2):
    with pymupdf.open() as document:
        for index in range(pages):
            document.new_page().insert_text((40, 40), f"Test page {index + 1}")
        return document.tobytes()


class RealEstateApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.image_paths = []
        self.analyzer = AsyncMock()
        self.analyzer.analyze.side_effect = self._analyze
        self.raw_summary = {
            "document_type": "deposit_contract",
            "property_info": {"address": "Phường A", "parcel_number": "17"},
            "legal_info": {"owner_name": "Tên không đưa vào truy vấn", "planning_status": "verified"},
            "investment_info": {"asking_price_vnd": 100_000_000, "deposit_vnd": 40_000_000},
            "planning_reference": REFERENCE,
        }

    async def _analyze(self, images):
        self.image_paths = images
        self.assertTrue(all(Path(path).read_bytes().startswith(b"\x89PNG") for path in images))
        return normalize_real_estate_summary(self.raw_summary)

    def post(self, data=None, content=None):
        with patch("backend.APIs.real_estate_router.get_document_analyzer", return_value=self.analyzer):
            return self.client.post(
                "/api/real-estate/analyze",
                files=[("files", ("two-pages.pdf", sample_pdf() if content is None else content, "application/pdf"))],
                data=data,
            )

    def test_pdf_risk_and_planning_reference_are_connected(self):
        async def verify(search, claim):
            self.assertEqual(claim.decision_number, REFERENCE["decision_number"])
            return [VerifiedPlanningSource(SOURCE["url"], claim)]

        with (
            patch("backend.real_estate.analysis.search_real_estate", new_callable=AsyncMock,
                  return_value={"query": "", "results": [SOURCE]}) as search,
            patch("backend.real_estate.analysis.verify_planning_sources", side_effect=verify),
        ):
            response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        result = response.json()
        self.assertEqual(result["page_count"], 2)
        self.assertEqual(result["planning"]["status"], "decision_reference_matched")
        self.assertTrue(result["planning"]["sources"][0]["decision_reference_matched"])
        self.assertEqual(result["document"]["legal_info"]["planning_status"], "not_checked")
        self.assertTrue(result["verification_checklist"])
        self.assertGreater(result["risk"]["risk_score"], 0)
        query = search.await_args.args[0]
        self.assertIn("số thửa: 17", query)
        self.assertNotIn(self.raw_summary["legal_info"]["owner_name"], query)
        self.assertTrue(all(not path.exists() for path in self.image_paths))

    def test_search_failure_still_returns_document_and_risk(self):
        with patch("backend.real_estate.analysis.search_real_estate", side_effect=RealEstateSearchError):
            response = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["planning"]["status"], "unavailable")
        self.assertEqual(response.json()["document"]["document_type"], "deposit_contract")

    def test_web_opt_out_and_unsupported_file(self):
        with patch("backend.real_estate.analysis.search_real_estate") as search:
            response = self.post(data={"include_web": "false"})
        search.assert_not_called()
        self.assertEqual(response.json()["planning"]["status"], "disabled")
        self.assertEqual(self.post(content=b"plain text").status_code, 422)
        self.assertEqual(self.post(content=sample_pdf(13)).status_code, 422)

    def test_search_without_document_claim_keeps_references_unverified(self):
        self.raw_summary.pop("planning_reference")
        with (
            patch("backend.real_estate.analysis.search_real_estate", new_callable=AsyncMock,
                  return_value={"query": "", "results": [SOURCE]}),
            patch("backend.real_estate.analysis.verify_planning_sources") as verify,
        ):
            response = self.post()
        verify.assert_not_called()
        self.assertEqual(response.json()["planning"]["status"], "sources_found")
        self.assertFalse(response.json()["planning"]["sources"][0]["decision_reference_matched"])

    def test_png_file_is_accepted(self):
        with pymupdf.open(stream=sample_pdf(1), filetype="pdf") as document:
            png = document[0].get_pixmap().tobytes("png")
        with patch("backend.APIs.real_estate_router.get_document_analyzer", return_value=self.analyzer):
            response = self.client.post(
                "/api/real-estate/analyze",
                files=[("files", ("certificate.png", png, "image/png"))],
                data={"include_web": "false"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["page_count"], 1)


class OfficialPlanningSourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_checks_text_in_an_official_pdf(self):
        with pymupdf.open() as document:
            document.new_page().insert_text((40, 40), "123/QD-UBND - Du an A - 15/01/2025")
            pdf = document.tobytes()
        transport = httpx.MockTransport(lambda _: httpx.Response(
            200, content=pdf, headers={"Content-Type": "application/pdf"},
        ))
        search = {"query": "Du an A", "results": [SOURCE]}
        claim = PlanningClaim("123/QD-UBND", date(2025, 1, 15), "Du an A")
        self.assertEqual(await verify_planning_sources(search, claim, transport=transport), [
            VerifiedPlanningSource(SOURCE["url"], claim),
        ])

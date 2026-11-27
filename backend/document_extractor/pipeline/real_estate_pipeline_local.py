import asyncio
from collections.abc import Sequence
from pathlib import Path
import time
from typing import Any

from backend.FraudDetection.rules.engine import evaluate_real_estate
from backend.document_extractor.ocr_local import LocalOCR
from backend.document_extractor.pipeline._company_verification import verify_summary_company
from backend.document_extractor.pipeline.real_estate_pipeline_llm import (
    normalize_real_estate_summary,
)
from backend.document_extractor.summarize import RealEstateSummarizer


class RealEstatePipeline:
    def __init__(
        self,
        ocr: LocalOCR | None = None,
        summarizer: RealEstateSummarizer | None = None,
        default_document_type: str = "land_certificate",
        verify_company: bool = False,
        web_search: Any = None,
    ) -> None:
        self.ocr = ocr or LocalOCR()
        self.summarizer = summarizer or RealEstateSummarizer()
        self.default_document_type = default_document_type
        self.verify_company = verify_company
        self.web_search = web_search

    async def extract_combined_text(self, image_paths: Sequence[str | Path]) -> str:
        paths = [Path(p) for p in image_paths]
        if not paths:
            raise ValueError("image_paths must not be empty")

        texts = await asyncio.gather(*(self.ocr.extract(path) for path in paths))

        sections: list[str] = []
        for idx, (path, text) in enumerate(zip(paths, texts), start=1):
            body = text.strip() or "(Không trích xuất được văn bản)"
            sections.append(f"=== Trang {idx} ({path.name}) ===\n{body}")
        return "\n\n".join(sections)

    async def analyze_with_details(
        self,
        image_paths: Sequence[str | Path],
        *,
        verify_company: bool | None = None,
    ) -> dict[str, Any]:
        should_verify = self.verify_company if verify_company is None else verify_company
        total_start = time.perf_counter()

        ocr_start = time.perf_counter()
        combined_text = await self.extract_combined_text(image_paths)
        ocr_latency_s = time.perf_counter() - ocr_start

        summarize_start = time.perf_counter()
        raw_summary = await self.summarizer.summarize_real_estate(combined_text)
        summary = normalize_real_estate_summary(
            raw_summary, default_document_type=self.default_document_type
        )
        summarize_latency_s = time.perf_counter() - summarize_start

        company_verification: dict[str, Any] | None = None
        verify_latency_s: float | None = None
        fraud_evaluation: dict[str, Any] | None = None
        if should_verify:
            verify_start = time.perf_counter()
            company_verification = await verify_summary_company(
                summary, "real_estate", web_search=self.web_search
            )
            verify_latency_s = time.perf_counter() - verify_start
            fraud_evaluation = evaluate_real_estate(
                summary, company_verification=company_verification
            )

        total_latency_s = time.perf_counter() - total_start
        details: dict[str, Any] = {
            "combined_text": combined_text,
            "summary": summary,
            "ocr_latency_s": ocr_latency_s,
            "summarize_latency_s": summarize_latency_s,
            "total_latency_s": total_latency_s,
        }
        if should_verify:
            details["company_verification"] = company_verification
            details["company_verification_latency_s"] = verify_latency_s
            details["fraud_evaluation"] = fraud_evaluation
        return details

    async def analyze(self, image_paths: Sequence[str | Path]) -> dict[str, Any]:
        details = await self.analyze_with_details(image_paths, verify_company=False)
        return details["summary"]

import asyncio
from collections.abc import Sequence
from pathlib import Path
import time
from typing import Any

from backend.document_extractor.ocr_local import LocalOCR
from backend.document_extractor.summarize import RealEstateSummarizer


class RealEstatePipeline:
    def __init__(
        self,
        ocr: LocalOCR | None = None,
        summarizer: RealEstateSummarizer | None = None,
    ) -> None:
        self.ocr = ocr or LocalOCR()
        self.summarizer = summarizer or RealEstateSummarizer()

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

    async def analyze_with_details(self, image_paths: Sequence[str | Path]) -> dict[str, Any]:
        total_start = time.perf_counter()

        ocr_start = time.perf_counter()
        combined_text = await self.extract_combined_text(image_paths)
        ocr_latency_s = time.perf_counter() - ocr_start

        summarize_start = time.perf_counter()
        summary = await self.summarizer.summarize_real_estate(combined_text)
        summarize_latency_s = time.perf_counter() - summarize_start

        total_latency_s = time.perf_counter() - total_start
        return {
            "combined_text": combined_text,
            "summary": summary,
            "ocr_latency_s": ocr_latency_s,
            "summarize_latency_s": summarize_latency_s,
            "total_latency_s": total_latency_s,
        }

    async def analyze(self, image_paths: Sequence[str | Path]) -> dict[str, Any]:
        details = await self.analyze_with_details(image_paths)
        return details["summary"]

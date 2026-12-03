import asyncio
from pathlib import Path
import tempfile

from typing import Any

import pymupdf

from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCRLLM, get_ocr_api_key
from backend.document_extractor.text_extractor import TextExtractor

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
}

_local_ocr_instance: Any = None
_local_ocr_cls: Any = None


def _get_local_ocr() -> Any:
    global _local_ocr_instance, _local_ocr_cls
    from backend.document_extractor.ocr_local import LocalOCR

    if _local_ocr_instance is None or _local_ocr_cls is not LocalOCR:
        _local_ocr_cls = LocalOCR
        _local_ocr_instance = LocalOCR()
    return _local_ocr_instance


def _render_pdf_pages_to_dir(pdf_path: Path, output_dir: Path, dpi: int = 200) -> list[Path]:
    page_paths: list[Path] = []
    with pymupdf.open(pdf_path) as doc:
        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            out_path = output_dir / f"page_{idx:03d}.png"
            pix.save(str(out_path))
            page_paths.append(out_path)
    return page_paths


async def _ocr_pdf_with_llm(pdf_path: Path, ocr_llm: OCRLLM, dpi: int = 200) -> str:
    with tempfile.TemporaryDirectory() as tmp_dir:
        page_paths = await asyncio.to_thread(
            _render_pdf_pages_to_dir, pdf_path, Path(tmp_dir), dpi
        )
        if not page_paths:
            return ""
        page_texts = await asyncio.gather(*(ocr_llm.extract(p) for p in page_paths))
    return "\n\n".join(t.strip() for t in page_texts if t and t.strip())


async def _ocr_file(
    path: Path,
    *,
    ocr_api_key: str | None = None,
    ocr_model: str = "gpt-6.2-sol",
    ocr_base_url: str = OCR_API_BASE_URL,
    timeout: float = 180.0,
    ocr_reasoning_effort: str | None = None,
) -> str:
    effective_ocr_key = ocr_api_key or get_ocr_api_key()
    if effective_ocr_key:
        ocr_llm = OCRLLM(
            api_key=effective_ocr_key,
            model=ocr_model,
            base_url=ocr_base_url,
            timeout=timeout,
            reasoning_effort=ocr_reasoning_effort,
        )
        if path.suffix.lower() == ".pdf":
            return await _ocr_pdf_with_llm(path, ocr_llm)
        return await ocr_llm.extract(path)

    local_ocr = _get_local_ocr()
    return await local_ocr.extract(path)


async def extract_contract_file_text(
    file_path: str | Path,
    *,
    ocr_api_key: str | None = None,
    ocr_model: str = "gpt-6.2-sol",
    ocr_base_url: str = OCR_API_BASE_URL,
    timeout: float = 180.0,
    ocr_reasoning_effort: str | None = None,
) -> str:
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    ext = path.suffix.lower()
    if ext in IMAGE_EXTENSIONS:
        return await _ocr_file(
            path,
            ocr_api_key=ocr_api_key,
            ocr_model=ocr_model,
            ocr_base_url=ocr_base_url,
            timeout=timeout,
            ocr_reasoning_effort=ocr_reasoning_effort,
        )

    if ext in TextExtractor.SUPPORTED_EXTENSIONS:
        extractor = TextExtractor()
        text = await asyncio.to_thread(extractor.extract, path)
        if ext == ".pdf" and not text.strip():
            return await _ocr_file(
                path,
                ocr_api_key=ocr_api_key,
                ocr_model=ocr_model,
                ocr_base_url=ocr_base_url,
                timeout=timeout,
                ocr_reasoning_effort=ocr_reasoning_effort,
            )
        return text

    return await asyncio.to_thread(path.read_text, encoding="utf-8")

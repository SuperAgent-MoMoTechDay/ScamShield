"""FastAPI router for document & contract Fraud Detection pipelines.

Endpoints:
    1. `POST /api/fraud/contracts/analyze-file` — Upload PDF/DOCX/TXT/MD/Image -> OCR/Text -> LLM Extraction -> Company Verification -> Fraud Rules
    2. `POST /api/fraud/contracts/analyze-text` — Analyze raw contract text -> LLM Extraction -> Company Verification -> Fraud Rules
    3. `POST /api/fraud/evaluate`               — Deterministic rule evaluation (+ optional Gate 2 web verification) on extracted document JSON
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Callable

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from backend.FraudDetection.rules.engine import (
    detect_pipeline_type,
    evaluate_employment_contract,
    evaluate_investment_contract,
    evaluate_real_estate,
    evaluate_rental_contract,
)
from backend.document_extractor.pipeline._company_verification import verify_summary_company
from backend.document_extractor.pipeline._ocr_fallback import extract_contract_file_text
from backend.document_extractor.pipeline.employment_contract_pipeline import EmploymentContractPipeline
from backend.document_extractor.pipeline.investment_contract_pipeline import InvestmentContractPipeline
from backend.document_extractor.pipeline.rental_contract_pipeline import RentalContractPipeline

from .schemas import (
    FraudContractTextRequest,
    FraudContractType,
    FraudDocumentType,
    FraudEvaluateRequest,
)

fraud_router = APIRouter(prefix="/api/fraud", tags=["Fraud Detection"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_FILES = 12
MAX_PAGES = 20

_EVALUATORS: dict[FraudDocumentType, Callable[..., dict[str, Any]]] = {
    "real_estate": evaluate_real_estate,
    "investment_contract": evaluate_investment_contract,
    "employment_contract": evaluate_employment_contract,
    "rental_contract": evaluate_rental_contract,
}

_PIPELINE_CLASSES: dict[FraudContractType, type[Any]] = {
    "investment_contract": InvestmentContractPipeline,
    "employment_contract": EmploymentContractPipeline,
    "rental_contract": RentalContractPipeline,
}


def get_contract_pipeline(contract_type: FraudContractType) -> Any:
    pipeline_cls = _PIPELINE_CLASSES[contract_type]
    return pipeline_cls(timeout=90.0)


def _sanitize_company_verification(verification: dict[str, Any] | None) -> dict[str, Any] | None:
    if verification and verification.get("error"):
        return {
            "company_name": verification.get("company_name"),
            "tax_id": verification.get("tax_id"),
            "exists_status": "unknown",
            "tax_id_matches_name": None,
            "company_status": None,
            "scam_alert_level": "none",
            "scam_alerts": [],
            "summary": "Dịch vụ tra cứu doanh nghiệp hiện không khả dụng.",
            "sources": [],
        }
    return verification


def _prepare_contract_files(
    uploads: list[tuple[str, bytes]],
    directory: Path,
) -> list[Path]:
    import pymupdf
    from docx import Document

    paths: list[Path] = []
    total_pages = 0

    for idx, (filename, content) in enumerate(uploads, start=1):
        ext = Path(filename or "").suffix.lower()

        if content.startswith(b"%PDF-"):
            with pymupdf.open(stream=content, filetype="pdf") as doc:
                if doc.needs_pass or not doc.page_count:
                    raise ValueError("PDF phải có trang và không được khóa bằng mật khẩu.")
                total_pages += doc.page_count
                if total_pages > MAX_PAGES:
                    raise ValueError(f"Hồ sơ tối đa {MAX_PAGES} trang.")
            path = directory / f"file-{idx}.pdf"
            path.write_bytes(content)
            paths.append(path)
            continue

        if ext == ".docx" and content.startswith(b"PK\x03\x04"):
            try:
                Document(BytesIO(content))
            except Exception as exc:
                raise ValueError("Tệp DOCX bị hỏng hoặc không đọc được.") from exc
            total_pages += 1
            if total_pages > MAX_PAGES:
                raise ValueError(f"Hồ sơ tối đa {MAX_PAGES} trang.")
            path = directory / f"file-{idx}.docx"
            path.write_bytes(content)
            paths.append(path)
            continue

        image_ext: str | None = None
        if content.startswith(b"\x89PNG\r\n\x1a\n"):
            image_ext = "png"
        elif content.startswith(b"\xff\xd8\xff"):
            image_ext = "jpg"
        elif len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            image_ext = "webp"

        if image_ext is not None:
            total_pages += 1
            if total_pages > MAX_PAGES:
                raise ValueError(f"Hồ sơ tối đa {MAX_PAGES} trang.")
            with pymupdf.open(stream=content, filetype=image_ext) as image:
                if image.page_count != 1:
                    raise ValueError("Mỗi ảnh phải chứa một trang.")
                rect = image[0].rect
                if max(rect.width, rect.height) > 12_000 or rect.width * rect.height > 32_000_000:
                    raise ValueError("Kích thước ảnh quá lớn. Hãy giảm độ phân giải rồi tải lại.")
            path = directory / f"file-{idx}.{image_ext}"
            path.write_bytes(content)
            paths.append(path)
            continue

        if ext in {".txt", ".md"}:
            if b"\x00" in content:
                raise ValueError("Tệp văn bản không hợp lệ.")
            try:
                content.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("Tệp văn bản phải được mã hóa UTF-8.") from exc
            total_pages += 1
            if total_pages > MAX_PAGES:
                raise ValueError(f"Hồ sơ tối đa {MAX_PAGES} trang.")
            path = directory / f"file-{idx}{ext}"
            path.write_bytes(content)
            paths.append(path)
            continue

        raise ValueError("Chỉ hỗ trợ PDF, DOCX, TXT, MD, PNG, JPEG và WEBP.")

    return paths


async def _analyze_contract_text_internal(
    *,
    contract_type: FraudContractType,
    contract_text: str,
    include_web: bool,
) -> dict[str, Any]:
    try:
        pipeline = get_contract_pipeline(contract_type)
    except ValueError as exc:
        raise HTTPException(503, "Máy chủ chưa cấu hình dịch vụ phân tích hợp đồng.") from exc

    try:
        details = await pipeline.analyze_with_details(contract_text, verify_company=include_web)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Dịch vụ phân tích hợp đồng phản hồi quá chậm.") from exc
    except (httpx.HTTPError, RuntimeError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise HTTPException(
            502, "Dịch vụ không thể phân tích hợp đồng này. Hãy thử lại hoặc tải bản rõ hơn."
        ) from exc

    summary = details["summary"]
    evaluator = _EVALUATORS[contract_type]

    if include_web:
        company_verification = _sanitize_company_verification(details.get("company_verification"))
        raw_company = details.get("company_verification")
        if raw_company and raw_company.get("error"):
            risk = evaluator(summary, company_verification=company_verification)
        else:
            risk = details.get("fraud_evaluation") or evaluator(
                summary, company_verification=company_verification
            )
    else:
        company_verification = None
        risk = evaluator(summary)

    return {
        "contract_type": contract_type,
        "document": summary,
        "risk": risk,
        "company_verification": company_verification,
        "verification_checklist": list(risk.get("verification_checklist") or []),
        "meta": {
            "include_web": include_web,
            "model": details.get("model"),
            "latency_s": details.get("latency_s"),
            "company_verification_latency_s": details.get("company_verification_latency_s"),
        },
    }


@fraud_router.post("/contracts/analyze-file")
async def analyze_contract_files(
    response: Response,
    contract_type: Annotated[
        FraudContractType,
        Form(description="Loại hợp đồng: investment_contract | employment_contract | rental_contract"),
    ],
    files: Annotated[
        list[UploadFile],
        File(description="Tệp hợp đồng PDF, DOCX, TXT, MD, PNG, JPEG hoặc WEBP theo thứ tự trang"),
    ],
    include_web: Annotated[bool, Form()] = True,
) -> dict[str, Any]:
    """Chạy full pipeline Fraud Detection từ file hợp đồng tải lên."""
    if not files or len(files) > MAX_FILES:
        raise HTTPException(422, f"Gửi từ 1 đến {MAX_FILES} tệp.")

    uploads: list[tuple[str, bytes]] = []
    remaining = MAX_UPLOAD_BYTES
    for file in files:
        content = await file.read(remaining + 1)
        if len(content) > remaining:
            raise HTTPException(413, "Tổng dung lượng hồ sơ tối đa 20 MB.")
        if not content:
            raise HTTPException(422, "Hồ sơ có tệp rỗng.")
        uploads.append((file.filename or "", content))
        remaining -= len(content)

    with TemporaryDirectory(prefix="scamsheild-fraud-") as folder:
        try:
            saved_paths = await asyncio.to_thread(_prepare_contract_files, uploads, Path(folder))
        except (ValueError, RuntimeError) as exc:
            message = str(exc) if type(exc) is ValueError else "Tệp bị hỏng hoặc không đọc được."
            raise HTTPException(422, message) from exc

        try:
            extracted_parts: list[str] = []
            for path in saved_paths:
                part = await extract_contract_file_text(path, timeout=90.0)
                if part and part.strip():
                    extracted_parts.append(part.strip())
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "Dịch vụ đọc OCR phản hồi quá chậm.") from exc
        except (httpx.HTTPError, RuntimeError, ValueError, OSError) as exc:
            raise HTTPException(
                502, "Không thể trích xuất nội dung từ tệp đã tải lên. Hãy thử bản rõ hơn."
            ) from exc

    contract_text = "\n\n".join(extracted_parts).strip()
    if not contract_text:
        raise HTTPException(422, "Không trích xuất được nội dung văn bản từ hồ sơ đã tải lên.")

    result = await _analyze_contract_text_internal(
        contract_type=contract_type,
        contract_text=contract_text,
        include_web=include_web,
    )
    result["file_count"] = len(files)
    response.headers["Cache-Control"] = "no-store"
    return result


@fraud_router.post("/contracts/analyze-text")
async def analyze_contract_text(
    payload: FraudContractTextRequest,
    response: Response,
) -> dict[str, Any]:
    """Chạy full pipeline Fraud Detection từ nội dung văn bản hợp đồng."""
    result = await _analyze_contract_text_internal(
        contract_type=payload.contract_type,
        contract_text=payload.contract_text,
        include_web=payload.include_web,
    )
    response.headers["Cache-Control"] = "no-store"
    return result


@fraud_router.post("/evaluate")
async def evaluate_fraud_document(
    payload: FraudEvaluateRequest,
    response: Response,
) -> dict[str, Any]:
    """Đánh giá bộ luật gian lận trực tiếp từ JSON tài liệu đã trích xuất (hỗ trợ cả 4 loại tài liệu)."""
    if payload.document_type is not None:
        doc_type: FraudDocumentType = payload.document_type
    else:
        try:
            doc_type = detect_pipeline_type(payload.document)  # type: ignore[assignment]
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    company_verification = payload.company_verification
    if payload.include_web:
        raw_verification = await verify_summary_company(payload.document, doc_type)
        company_verification = _sanitize_company_verification(raw_verification)

    evaluator = _EVALUATORS[doc_type]
    risk = evaluator(payload.document, company_verification=company_verification)
    response.headers["Cache-Control"] = "no-store"
    return risk

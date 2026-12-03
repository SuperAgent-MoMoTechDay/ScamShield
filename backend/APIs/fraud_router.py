"""FastAPI router for document & contract Fraud Detection pipelines.

Endpoints:
    1. `POST /api/fraud/contracts/analyze-file` — Upload PDF/DOCX/TXT/MD/Image -> OCR/Text -> LLM Extraction -> Company Verification -> Fraud Rules
    2. `POST /api/fraud/contracts/analyze-text` — Analyze raw contract text -> LLM Extraction -> Company Verification -> Fraud Rules
    3. `POST /api/fraud/evaluate`               — Deterministic rule evaluation (+ optional Gate 2 web verification) on extracted document JSON

Conversation history: create/list conversations, list messages, and read saved analyses.
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Any, Callable
from uuid import uuid4

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Path as PathParam,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.security import HTTPAuthorizationCredentials

from backend.Database import FirebaseError, FraudConversations, UserAccount
from backend.FraudDetection.rules.engine import (
    detect_pipeline_type,
    evaluate_employment_contract,
    evaluate_investment_contract,
    evaluate_real_estate,
    evaluate_rental_contract,
)
from backend.document_extractor.pipeline._company_verification import verify_summary_company
from backend.document_extractor.pipeline._ocr_fallback import (
    IMAGE_EXTENSIONS,
    _render_pdf_pages_to_dir,
    extract_contract_file_text,
)
from backend.document_extractor.pipeline.employment_contract_pipeline import EmploymentContractPipeline
from backend.document_extractor.pipeline.investment_contract_pipeline import InvestmentContractPipeline
from backend.document_extractor.pipeline.rental_contract_pipeline import RentalContractPipeline
from backend.document_extractor.text_extractor import TextExtractor

from .database_router import (
    _bearer_scheme,
    _firebase_http_exception,
    get_bearer_token,
    get_user_account,
)
from .fraud_schemas import (
    CreateFraudConversationRequest,
    FraudAnalysisResponse,
    FraudConversationListResponse,
    FraudConversationResponse,
    FraudMessageListResponse,
)
from .schemas import (
    FraudContractTextRequest,
    FraudContractType,
    FraudDocumentType,
    FraudEvaluateRequest,
)

logger = logging.getLogger(__name__)

fraud_router = APIRouter(prefix="/api/fraud", tags=["Fraud Detection"])

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_FILES = 12
MAX_PAGES = 20
_DOCUMENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

HistoryDocumentId = Annotated[str, PathParam(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
HistoryLimit = Annotated[int, Query(ge=1, le=100)]
HistoryPageToken = Annotated[str | None, Query(min_length=1, max_length=8192)]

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

_DOC_TYPE_LABELS: dict[str, str] = {
    "investment_contract": "hợp đồng đầu tư",
    "employment_contract": "hợp đồng lao động",
    "rental_contract": "hợp đồng thuê nhà",
    "real_estate": "hồ sơ bất động sản",
}


def get_fraud_conversations(
    response: Response,
    accounts: UserAccount = Depends(get_user_account),
) -> FraudConversations:
    response.headers["Cache-Control"] = "no-store"
    return FraudConversations(accounts)


def _resolve_optional_history(request: Request) -> FraudConversations | None:
    provider = request.app.dependency_overrides.get(get_user_account, get_user_account)
    try:
        accounts = provider()
    except (HTTPException, ValueError):
        return None
    return FraudConversations(accounts)


async def _persist_fraud_analysis_background(
    history: FraudConversations,
    *,
    id_token: str,
    report: dict[str, Any],
    operation: str,
    document_type: str,
    include_web: bool,
    verification_origin: str,
    user_message_type: str,
    user_content: str,
    attachments: list[dict[str, Any]] | None,
    conversation_id: str,
    create_conversation_if_missing: bool,
    conversation_title: str | None,
    analysis_id: str,
    request_id: str,
    created_at: datetime,
) -> None:
    try:
        await history.save_analysis_record(
            id_token,
            report,
            operation=operation,
            document_type=document_type,
            include_web=include_web,
            verification_origin=verification_origin,
            user_message_type=user_message_type,
            user_content=user_content,
            attachments=attachments,
            conversation_id=conversation_id,
            create_conversation_if_missing=create_conversation_if_missing,
            conversation_title=conversation_title,
            analysis_id=analysis_id,
            request_id=request_id,
            created_at=created_at,
        )
    except (FirebaseError, ValueError) as exc:
        logger.warning(
            "Background fraud history persistence failed (conversation=%s, analysis=%s): %s",
            conversation_id,
            analysis_id,
            exc,
        )
    except Exception:
        logger.exception(
            "Unexpected error during background fraud history persistence (conversation=%s, analysis=%s)",
            conversation_id,
            analysis_id,
        )


def _schedule_background_persistence(
    *,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials | None,
    report: dict[str, Any],
    operation: str,
    document_type: str,
    include_web: bool,
    verification_origin: str,
    user_message_type: str,
    user_content: str,
    attachments: list[dict[str, Any]] | None,
    conversation_id: str | None,
    conversation_title: str | None,
    started_at: datetime,
) -> None:
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        return
    history = _resolve_optional_history(request)
    if history is None:
        return

    target_conversation_id = conversation_id or uuid4().hex
    analysis_id = uuid4().hex
    request_id = uuid4().hex
    response.headers["X-Fraud-Conversation-Id"] = target_conversation_id
    response.headers["X-Fraud-Analysis-Id"] = analysis_id

    background_tasks.add_task(
        _persist_fraud_analysis_background,
        history,
        id_token=credentials.credentials.strip(),
        report=report,
        operation=operation,
        document_type=document_type,
        include_web=include_web,
        verification_origin=verification_origin,
        user_message_type=user_message_type,
        user_content=user_content,
        attachments=attachments,
        conversation_id=target_conversation_id,
        create_conversation_if_missing=conversation_id is None,
        conversation_title=conversation_title,
        analysis_id=analysis_id,
        request_id=request_id,
        created_at=started_at,
    )


@fraud_router.post("/conversations", response_model=FraudConversationResponse, status_code=201)
async def create_fraud_conversation(
    payload: CreateFraudConversationRequest,
    id_token: str = Depends(get_bearer_token),
    history: FraudConversations = Depends(get_fraud_conversations),
) -> dict:
    try:
        return await history.create_conversation(id_token, payload.title)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@fraud_router.get("/conversations", response_model=FraudConversationListResponse)
async def list_fraud_conversations(
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: FraudConversations = Depends(get_fraud_conversations),
) -> dict:
    try:
        return await history.list_conversations(id_token, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@fraud_router.get(
    "/conversations/{conversation_id}/messages", response_model=FraudMessageListResponse,
)
async def list_fraud_messages(
    conversation_id: HistoryDocumentId,
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: FraudConversations = Depends(get_fraud_conversations),
) -> dict:
    try:
        return await history.list_messages(id_token, conversation_id, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@fraud_router.get(
    "/conversations/{conversation_id}/analyses/{analysis_id}", response_model=FraudAnalysisResponse,
)
async def get_fraud_analysis(
    conversation_id: HistoryDocumentId,
    analysis_id: HistoryDocumentId,
    id_token: str = Depends(get_bearer_token),
    history: FraudConversations = Depends(get_fraud_conversations),
) -> dict:
    try:
        return await history.get_analysis(id_token, conversation_id, analysis_id)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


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


def _build_contract_analysis_response(
    *,
    contract_type: FraudContractType,
    details: dict[str, Any],
    include_web: bool,
) -> dict[str, Any]:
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


async def _run_contract_pipeline(
    *,
    contract_type: FraudContractType,
    include_web: bool,
    invoke: Callable[[Any], Any],
) -> dict[str, Any]:
    try:
        pipeline = get_contract_pipeline(contract_type)
    except ValueError as exc:
        raise HTTPException(503, "Máy chủ chưa cấu hình dịch vụ phân tích hợp đồng.") from exc

    try:
        details = await invoke(pipeline)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Dịch vụ phân tích hợp đồng phản hồi quá chậm.") from exc
    except (httpx.HTTPError, RuntimeError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise HTTPException(
            502, "Dịch vụ không thể phân tích hợp đồng này. Hãy thử lại hoặc tải bản rõ hơn."
        ) from exc

    return _build_contract_analysis_response(
        contract_type=contract_type,
        details=details,
        include_web=include_web,
    )


async def _analyze_contract_text_internal(
    *,
    contract_type: FraudContractType,
    contract_text: str,
    include_web: bool,
) -> dict[str, Any]:
    return await _run_contract_pipeline(
        contract_type=contract_type,
        include_web=include_web,
        invoke=lambda pipeline: pipeline.analyze_with_details(
            contract_text, verify_company=include_web
        ),
    )


async def _analyze_contract_images_internal(
    *,
    contract_type: FraudContractType,
    image_paths: list[Path],
    include_web: bool,
) -> dict[str, Any]:
    return await _run_contract_pipeline(
        contract_type=contract_type,
        include_web=include_web,
        invoke=lambda pipeline: pipeline.analyze_images_with_details(
            image_paths, verify_company=include_web
        ),
    )


async def _collect_scanned_pdf_pages(
    saved_paths: list[Path],
    output_dir: Path,
) -> list[Path] | None:
    """Return all page images when every uploaded file is an image or a scanned PDF without text."""
    if not saved_paths:
        return None
    if all(p.suffix.lower() in IMAGE_EXTENSIONS for p in saved_paths):
        return saved_paths
    if not all(p.suffix.lower() in {".pdf", *IMAGE_EXTENSIONS} for p in saved_paths):
        return None

    extractor = TextExtractor()
    vision_pages: list[Path] = []
    for idx, path in enumerate(saved_paths, start=1):
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            vision_pages.append(path)
            continue
        text = await asyncio.to_thread(extractor.extract, path)
        if text and text.strip():
            return None
        page_dir = output_dir / f"pdf-pages-{idx}"
        page_dir.mkdir(parents=True, exist_ok=True)
        pages = await asyncio.to_thread(_render_pdf_pages_to_dir, path, page_dir, 150)
        vision_pages.extend(pages)
    return vision_pages or None


@fraud_router.post("/contracts/analyze-file")
async def analyze_contract_files(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    contract_type: Annotated[
        FraudContractType,
        Form(description="Loại hợp đồng: investment_contract | employment_contract | rental_contract"),
    ],
    files: Annotated[
        list[UploadFile],
        File(description="Tệp hợp đồng PDF, DOCX, TXT, MD, PNG, JPEG hoặc WEBP theo thứ tự trang"),
    ],
    include_web: Annotated[bool, Form()] = True,
    conversation_id: Annotated[str | None, Form()] = None,
    conversation_title: Annotated[str | None, Form()] = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict[str, Any]:
    """Chạy full pipeline Fraud Detection từ file hợp đồng tải lên."""
    if not files or len(files) > MAX_FILES:
        raise HTTPException(422, f"Gửi từ 1 đến {MAX_FILES} tệp.")

    clean_conversation_id = conversation_id.strip() if conversation_id else None
    if clean_conversation_id and not _DOCUMENT_ID_PATTERN.fullmatch(clean_conversation_id):
        raise HTTPException(422, "Mã hội thoại không hợp lệ.")

    uploads: list[tuple[str, bytes]] = []
    attachments_meta: list[dict[str, Any]] = []
    remaining = MAX_UPLOAD_BYTES
    for index, file in enumerate(files):
        content = await file.read(remaining + 1)
        if len(content) > remaining:
            raise HTTPException(413, "Tổng dung lượng hồ sơ tối đa 20 MB.")
        if not content:
            raise HTTPException(422, "Hồ sơ có tệp rỗng.")
        uploads.append((file.filename or "", content))
        attachments_meta.append({
            "filename": (file.filename or f"file-{index + 1}").strip()[:255],
            "content_type": file.content_type or "application/octet-stream",
            "size_bytes": len(content),
            "order": index,
        })
        remaining -= len(content)

    started_at = datetime.now(timezone.utc)
    with TemporaryDirectory(prefix="scamsheild-fraud-") as folder:
        try:
            saved_paths = await asyncio.to_thread(_prepare_contract_files, uploads, Path(folder))
        except (ValueError, RuntimeError) as exc:
            message = str(exc) if type(exc) is ValueError else "Tệp bị hỏng hoặc không đọc được."
            raise HTTPException(422, message) from exc

        vision_pages = await _collect_scanned_pdf_pages(saved_paths, Path(folder))
        if vision_pages is not None:
            result = await _analyze_contract_images_internal(
                contract_type=contract_type,
                image_paths=vision_pages,
                include_web=include_web,
            )
        else:
            try:
                extracted_parts: list[str] = []
                for path in saved_paths:
                    part = await extract_contract_file_text(
                        path, timeout=90.0, ocr_reasoning_effort="low",
                    )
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

    # Schedule non-blocking Firebase persistence strictly AFTER the response is returned to the client.
    doc_label = _DOC_TYPE_LABELS.get(contract_type, "hợp đồng")
    web_note = "có tra cứu pháp nhân" if include_web else "không tra cứu web"
    _schedule_background_persistence(
        request=request,
        response=response,
        background_tasks=background_tasks,
        credentials=credentials,
        report=result,
        operation="analyze_file",
        document_type=contract_type,
        include_web=include_web,
        verification_origin="backend_lookup" if include_web else "none",
        user_message_type="document_upload",
        user_content=f"Tải lên {len(files)} tệp {doc_label} để rà soát gian lận ({web_note}).",
        attachments=attachments_meta,
        conversation_id=clean_conversation_id,
        conversation_title=conversation_title,
        started_at=started_at,
    )
    return result


@fraud_router.post("/contracts/analyze-text")
async def analyze_contract_text(
    payload: FraudContractTextRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict[str, Any]:
    """Chạy full pipeline Fraud Detection từ nội dung văn bản hợp đồng."""
    started_at = datetime.now(timezone.utc)
    result = await _analyze_contract_text_internal(
        contract_type=payload.contract_type,
        contract_text=payload.contract_text,
        include_web=payload.include_web,
    )
    response.headers["Cache-Control"] = "no-store"

    doc_label = _DOC_TYPE_LABELS.get(payload.contract_type, "hợp đồng")
    snippet = " ".join(payload.contract_text.split())[:180]
    _schedule_background_persistence(
        request=request,
        response=response,
        background_tasks=background_tasks,
        credentials=credentials,
        report=result,
        operation="analyze_text",
        document_type=payload.contract_type,
        include_web=payload.include_web,
        verification_origin="backend_lookup" if payload.include_web else "none",
        user_message_type="text",
        user_content=f"Kiểm tra nội dung {doc_label}: {snippet}",
        attachments=[],
        conversation_id=payload.conversation_id,
        conversation_title=payload.conversation_title,
        started_at=started_at,
    )
    return result


@fraud_router.post("/evaluate")
async def evaluate_fraud_document(
    payload: FraudEvaluateRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict[str, Any]:
    """Đánh giá bộ luật gian lận trực tiếp từ JSON tài liệu đã trích xuất (hỗ trợ cả 4 loại tài liệu)."""
    started_at = datetime.now(timezone.utc)
    if payload.document_type is not None:
        doc_type: FraudDocumentType = payload.document_type
    else:
        try:
            doc_type = detect_pipeline_type(payload.document)  # type: ignore[assignment]
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    company_verification = payload.company_verification
    verification_origin = "none"
    if payload.include_web:
        raw_verification = await verify_summary_company(payload.document, doc_type)
        company_verification = _sanitize_company_verification(raw_verification)
        verification_origin = "backend_lookup"
    elif payload.company_verification is not None:
        verification_origin = "client_supplied"

    evaluator = _EVALUATORS[doc_type]
    risk = evaluator(payload.document, company_verification=company_verification)
    response.headers["Cache-Control"] = "no-store"

    doc_label = _DOC_TYPE_LABELS.get(doc_type, "tài liệu")
    storage_report = {
        "document": payload.document,
        "risk": risk,
        "company_verification": company_verification,
        "verification_checklist": list(risk.get("verification_checklist") or []),
        "file_count": None,
        "meta": {"include_web": payload.include_web, "operation": "evaluate"},
    }
    _schedule_background_persistence(
        request=request,
        response=response,
        background_tasks=background_tasks,
        credentials=credentials,
        report=storage_report,
        operation="evaluate",
        document_type=doc_type,
        include_web=payload.include_web,
        verification_origin=verification_origin,
        user_message_type="structured_input",
        user_content=f"Đánh giá bộ luật gian lận từ dữ liệu JSON ({doc_label}).",
        attachments=[],
        conversation_id=payload.conversation_id,
        conversation_title=payload.conversation_title,
        started_at=started_at,
    )
    return risk

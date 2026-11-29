"""Real-estate document analysis and user-scoped conversation history."""

import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated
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

from backend.Database import FirebaseError, RealEstateConversations, UserAccount
from backend.real_estate.analysis import analyze_real_estate

from .database_router import (
    _bearer_scheme,
    _firebase_http_exception,
    get_bearer_token,
    get_user_account,
)
from .real_estate_schemas import (
    CreateRealEstateConversationRequest,
    RealEstateAnalysisResponse,
    RealEstateConversationListResponse,
    RealEstateConversationResponse,
    RealEstateMessageListResponse,
)

logger = logging.getLogger(__name__)

real_estate_router = APIRouter(prefix="/api/real-estate", tags=["Real Estate"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_PAGES = 12
MAX_RENDER_EDGE = 1600
_DOCUMENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

HistoryDocumentId = Annotated[str, PathParam(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
HistoryLimit = Annotated[int, Query(ge=1, le=100)]
HistoryPageToken = Annotated[str | None, Query(min_length=1, max_length=8192)]


def get_real_estate_conversations(
    response: Response,
    accounts: UserAccount = Depends(get_user_account),
) -> RealEstateConversations:
    response.headers["Cache-Control"] = "no-store"
    return RealEstateConversations(accounts)


def _resolve_optional_history(request: Request) -> RealEstateConversations | None:
    provider = request.app.dependency_overrides.get(get_user_account, get_user_account)
    try:
        accounts = provider()
    except (HTTPException, ValueError):
        return None
    return RealEstateConversations(accounts)


async def _persist_analysis_background(
    history: RealEstateConversations,
    *,
    id_token: str,
    report: dict,
    attachments: list[dict],
    include_web: bool,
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
            attachments=attachments,
            include_web=include_web,
            conversation_id=conversation_id,
            create_conversation_if_missing=create_conversation_if_missing,
            conversation_title=conversation_title,
            analysis_id=analysis_id,
            request_id=request_id,
            created_at=created_at,
        )
    except (FirebaseError, ValueError) as exc:
        logger.warning(
            "Background real-estate history persistence failed (conversation=%s, analysis=%s): %s",
            conversation_id,
            analysis_id,
            exc,
        )
    except Exception:
        logger.exception(
            "Unexpected error during background real-estate history persistence (conversation=%s, analysis=%s)",
            conversation_id,
            analysis_id,
        )


@real_estate_router.post(
    "/conversations", response_model=RealEstateConversationResponse, status_code=201,
)
async def create_real_estate_conversation(
    payload: CreateRealEstateConversationRequest,
    id_token: str = Depends(get_bearer_token),
    history: RealEstateConversations = Depends(get_real_estate_conversations),
) -> dict:
    try:
        return await history.create_conversation(id_token, payload.title)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@real_estate_router.get("/conversations", response_model=RealEstateConversationListResponse)
async def list_real_estate_conversations(
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: RealEstateConversations = Depends(get_real_estate_conversations),
) -> dict:
    try:
        return await history.list_conversations(id_token, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@real_estate_router.get(
    "/conversations/{conversation_id}/messages", response_model=RealEstateMessageListResponse,
)
async def list_real_estate_messages(
    conversation_id: HistoryDocumentId,
    limit: HistoryLimit = 20,
    page_token: HistoryPageToken = None,
    id_token: str = Depends(get_bearer_token),
    history: RealEstateConversations = Depends(get_real_estate_conversations),
) -> dict:
    try:
        return await history.list_messages(id_token, conversation_id, limit=limit, page_token=page_token)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


@real_estate_router.get(
    "/conversations/{conversation_id}/analyses/{analysis_id}", response_model=RealEstateAnalysisResponse,
)
async def get_real_estate_analysis(
    conversation_id: HistoryDocumentId,
    analysis_id: HistoryDocumentId,
    id_token: str = Depends(get_bearer_token),
    history: RealEstateConversations = Depends(get_real_estate_conversations),
) -> dict:
    try:
        return await history.get_analysis(id_token, conversation_id, analysis_id)
    except FirebaseError as exc:
        raise _firebase_http_exception(exc) from None


def get_document_analyzer():
    from backend.document_extractor.pipeline.real_estate_pipeline_llm import RealEstatePipelineLLM

    return RealEstatePipelineLLM(timeout=90)


def _prepare_pages(uploads: list[bytes], directory: Path) -> list[Path]:
    import pymupdf

    paths: list[Path] = []
    for content in uploads:
        if content.startswith(b"%PDF-"):
            with pymupdf.open(stream=content, filetype="pdf") as doc:
                if doc.needs_pass or not doc.page_count:
                    raise ValueError("PDF phải có trang và không được khóa bằng mật khẩu.")
                if len(paths) + doc.page_count > MAX_PAGES:
                    raise ValueError(f"Hồ sơ tối đa {MAX_PAGES} trang.")
                for page in doc:
                    scale = min(2.0, MAX_RENDER_EDGE / max(1, page.rect.width, page.rect.height))
                    path = directory / f"page-{len(paths) + 1}.png"
                    page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).save(path)
                    paths.append(path)
            continue
        if len(paths) >= MAX_PAGES:
            raise ValueError(f"Hồ sơ tối đa {MAX_PAGES} trang.")
        if content.startswith(b"\x89PNG\r\n\x1a\n"):
            extension = "png"
        elif content.startswith(b"\xff\xd8\xff"):
            extension = "jpg"
        else:
            raise ValueError("Chỉ hỗ trợ PDF, PNG và JPEG.")
        with pymupdf.open(stream=content, filetype=extension) as image:
            if image.page_count != 1:
                raise ValueError("Mỗi ảnh phải chứa một trang.")
            rect = image[0].rect
            if max(rect.width, rect.height) > 12_000 or rect.width * rect.height > 32_000_000:
                raise ValueError("Kích thước ảnh quá lớn. Hãy giảm độ phân giải rồi tải lại.")
        path = directory / f"page-{len(paths) + 1}.{extension}"
        path.write_bytes(content)
        paths.append(path)
    return paths


@real_estate_router.post("/analyze")
async def analyze_property_documents(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    files: Annotated[list[UploadFile], File(description="PDF, PNG hoặc JPEG theo thứ tự trang")],
    include_web: Annotated[bool, Form()] = True,
    conversation_id: Annotated[str | None, Form()] = None,
    conversation_title: Annotated[str | None, Form()] = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict:
    if not files or len(files) > MAX_PAGES:
        raise HTTPException(422, f"Gửi từ 1 đến {MAX_PAGES} tệp.")

    clean_conversation_id = conversation_id.strip() if conversation_id else None
    if clean_conversation_id and not _DOCUMENT_ID_PATTERN.fullmatch(clean_conversation_id):
        raise HTTPException(422, "Mã hội thoại không hợp lệ.")

    uploads = []
    attachments_meta: list[dict] = []
    remaining = MAX_UPLOAD_BYTES
    for index, file in enumerate(files):
        content = await file.read(remaining + 1)
        if len(content) > remaining:
            raise HTTPException(413, "Tổng dung lượng hồ sơ tối đa 20 MB.")
        if not content:
            raise HTTPException(422, "Hồ sơ có tệp rỗng.")
        uploads.append(content)
        attachments_meta.append({
            "filename": (file.filename or f"page-{index + 1}").strip()[:255],
            "content_type": file.content_type or "application/octet-stream",
            "size_bytes": len(content),
            "order": index,
        })
        remaining -= len(content)

    started_at = datetime.now(timezone.utc)
    with TemporaryDirectory(prefix="scamsheild-bds-") as folder:
        try:
            images = await asyncio.to_thread(_prepare_pages, uploads, Path(folder))
        except (ValueError, RuntimeError) as exc:
            message = str(exc) if type(exc) is ValueError else "Tệp bị hỏng hoặc không đọc được."
            raise HTTPException(422, message) from exc
        try:
            analyzer = get_document_analyzer()
        except ValueError as exc:
            raise HTTPException(503, "Máy chủ chưa cấu hình dịch vụ đọc hồ sơ.") from exc
        try:
            output = await analyze_real_estate(images, analyzer=analyzer, include_web=include_web)
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "Dịch vụ đọc hồ sơ phản hồi quá chậm.") from exc
        except (httpx.HTTPError, RuntimeError, ValueError, TypeError, KeyError, IndexError) as exc:
            raise HTTPException(502, "Dịch vụ không thể đọc hồ sơ này. Hãy thử lại hoặc tải bản rõ hơn.") from exc

    response.headers["Cache-Control"] = "no-store"

    # Schedule non-blocking Firebase persistence strictly AFTER the response is returned to the client.
    if (
        credentials is not None
        and credentials.scheme.lower() == "bearer"
        and credentials.credentials.strip()
    ):
        history = _resolve_optional_history(request)
        if history is not None:
            target_conversation_id = clean_conversation_id or uuid4().hex
            analysis_id = uuid4().hex
            request_id = uuid4().hex
            response.headers["X-Real-Estate-Conversation-Id"] = target_conversation_id
            response.headers["X-Real-Estate-Analysis-Id"] = analysis_id
            background_tasks.add_task(
                _persist_analysis_background,
                history,
                id_token=credentials.credentials.strip(),
                report=output,
                attachments=attachments_meta,
                include_web=include_web,
                conversation_id=target_conversation_id,
                create_conversation_if_missing=clean_conversation_id is None,
                conversation_title=conversation_title,
                analysis_id=analysis_id,
                request_id=request_id,
                created_at=started_at,
            )

    return output

"""Upload documents for the real estate due-diligence module."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from backend.real_estate.analysis import analyze_real_estate


real_estate_router = APIRouter(prefix="/api/real-estate", tags=["Real Estate"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_PAGES = 12
MAX_RENDER_EDGE = 1600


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
    response: Response,
    files: Annotated[list[UploadFile], File(description="PDF, PNG hoặc JPEG theo thứ tự trang")],
    include_web: Annotated[bool, Form()] = True,
) -> dict:
    if not files or len(files) > MAX_PAGES:
        raise HTTPException(422, f"Gửi từ 1 đến {MAX_PAGES} tệp.")
    uploads = []
    remaining = MAX_UPLOAD_BYTES
    for file in files:
        content = await file.read(remaining + 1)
        if len(content) > remaining:
            raise HTTPException(413, "Tổng dung lượng hồ sơ tối đa 20 MB.")
        if not content:
            raise HTTPException(422, "Hồ sơ có tệp rỗng.")
        uploads.append(content)
        remaining -= len(content)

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
    return output

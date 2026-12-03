"""Shared 1-shot Vision-to-JSON helpers for contract Fraud Detection pipelines."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Callable, Sequence
import json
import mimetypes
from pathlib import Path
import time
from typing import Any

import httpx

from backend.document_extractor.pipeline._company_verification import verify_summary_company

CONTRACT_VISION_MODEL = "gpt-6.2-sol"
CONTRACT_VISION_REASONING_EFFORT = "none"
CONTRACT_VISION_ADDENDUM = (
    "\n\nĐầu vào là các ảnh chụp hợp đồng theo đúng thứ tự trang (Trang 1, Trang 2, ...). "
    "Hãy đọc kỹ toàn bộ nội dung chữ in lẫn chữ viết tay trên ảnh để trích xuất "
    "và đánh giá rủi ro thành JSON theo đúng cấu trúc yêu cầu."
)


def encode_contract_image_sync(
    path: Path,
    max_image_size: int | None = 1600,
    jpeg_quality: int = 85,
) -> tuple[str, str]:
    """Read an image file and optionally downscale oversized images for faster vision inference."""
    raw_bytes = path.read_bytes()
    if max_image_size is not None:
        try:
            import cv2
            import numpy as np

            buf = np.frombuffer(raw_bytes, dtype=np.uint8)
            image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
            if image is not None:
                height, width = image.shape[:2]
                longest = max(height, width)
                if longest > max_image_size or len(raw_bytes) > 1_200_000:
                    if longest > max_image_size:
                        scale = max_image_size / longest
                        image = cv2.resize(
                            image,
                            (int(round(width * scale)), int(round(height * scale))),
                            interpolation=cv2.INTER_AREA,
                        )
                    ok, encoded = cv2.imencode(
                        ".jpg",
                        image,
                        [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality],
                    )
                    if ok:
                        return "image/jpeg", base64.b64encode(encoded.tobytes()).decode("ascii")
        except ImportError:
            pass

    content_type = mimetypes.guess_type(path.name)[0] or "image/png"
    return content_type, base64.b64encode(raw_bytes).decode("ascii")


async def extract_contract_json_from_images(
    image_paths: Sequence[str | Path],
    *,
    api_key: str,
    api_url: str,
    system_prompt: str,
    model: str = CONTRACT_VISION_MODEL,
    timeout: float = 120.0,
    reasoning_effort: str | None = CONTRACT_VISION_REASONING_EFFORT,
    max_image_size: int | None = 1600,
    jpeg_quality: int = 85,
    error_label: str = "Contract",
) -> tuple[dict[str, Any], float, Any, str]:
    """Send contract page images directly to a Vision LLM and return `(parsed_json, latency_s, usage, model)`."""
    paths = [Path(p) for p in image_paths]
    if not paths:
        raise ValueError("image_paths must not be empty")
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"Image not found: {path}")

    encoded_images = await asyncio.gather(
        *(
            asyncio.to_thread(encode_contract_image_sync, path, max_image_size, jpeg_quality)
            for path in paths
        )
    )

    user_content: list[dict[str, Any]] = []
    for idx, (path, (content_type, image_b64)) in enumerate(zip(paths, encoded_images), start=1):
        user_content.append({"type": "text", "text": f"Trang {idx} ({path.name}):"})
        user_content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{content_type};base64,{image_b64}"},
            }
        )

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt.strip() + CONTRACT_VISION_ADDENDUM},
            {"role": "user", "content": user_content},
        ],
        "response_format": {"type": "json_object"},
    }
    if reasoning_effort is not None:
        payload["reasoning_effort"] = reasoning_effort

    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            api_url,
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
    latency_s = time.perf_counter() - start

    if "error" in data:
        err = data["error"]
        message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise RuntimeError(f"{error_label} vision analysis failed: {message}")

    choice = data["choices"][0]
    if choice.get("finish_reason") != "stop":
        raise RuntimeError(
            f"Model returned incomplete {error_label.lower()} vision analysis "
            f"(finish_reason={choice.get('finish_reason')})"
        )

    parsed = json.loads(choice["message"]["content"])
    if not isinstance(parsed, dict):
        raise ValueError(f"{error_label} vision analysis must be a JSON object")

    return parsed, latency_s, data.get("usage"), data.get("model", model)


async def finalize_contract_details(
    summary: dict[str, Any],
    *,
    pipeline_type: str,
    evaluator: Callable[..., dict[str, Any]],
    latency_s: float,
    usage: Any,
    model: str,
    should_verify: bool,
    web_search: Any = None,
) -> dict[str, Any]:
    """Attach optional company verification and deterministic fraud evaluation to normalized summary."""
    details: dict[str, Any] = {
        "summary": summary,
        "latency_s": latency_s,
        "usage": usage,
        "model": model,
    }
    if should_verify:
        verify_start = time.perf_counter()
        company_verification = await verify_summary_company(
            summary, pipeline_type, web_search=web_search
        )
        details["company_verification"] = company_verification
        details["company_verification_latency_s"] = time.perf_counter() - verify_start
        details["fraud_evaluation"] = evaluator(
            summary, company_verification=company_verification
        )
    return details

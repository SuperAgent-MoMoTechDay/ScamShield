import asyncio
import base64
from collections.abc import Sequence
from datetime import date
import json
import mimetypes
import os
from pathlib import Path
import time
from typing import Any

import cv2
from dotenv import load_dotenv
import httpx
import numpy as np

from backend.FraudDetection.rules.engine import evaluate_real_estate
from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.pipeline._company_verification import verify_summary_company

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "real_estate_prompt.md"

_VALID_DOC_TYPES = {
    "land_certificate",
    "deposit_contract",
    "sale_contract",
    "project_document",
    "other",
}

_SCHEMA_SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "property_info",
        (
            "property_type",
            "address",
            "parcel_number",
            "map_sheet_number",
            "area_m2",
            "residential_area_m2",
            "land_use_type",
            "land_use_expiry",
            "coordinates_vn2000",
        ),
    ),
    (
        "legal_info",
        (
            "owner_name",
            "ownership_type",
            "ownership_verified",
            "mortgage_status",
            "dispute_status",
            "planning_status",
            "transfer_eligibility",
        ),
    ),
    (
        "investment_info",
        (
            "asking_price_vnd",
            "deposit_vnd",
            "payment_deadline",
            "notarization_deadline",
            "penalty_terms",
        ),
    ),
)

_MULTIMODAL_ADDENDUM = (
    "\n- Đầu vào là các ảnh chụp tài liệu theo đúng thứ tự trang (Trang 1, Trang 2, ...). "
    "Trả \"missing_information\": [] vì hệ thống sẽ tự tổng hợp trường này."
)


_VALID_CHECK_STATUSES = {"not_checked", "verified", "warning", "unknown"}
_VALID_SEVERITIES = {"low", "medium", "high"}
_LEGAL_STATUS_FIELDS = {
    "ownership_verified",
    "mortgage_status",
    "dispute_status",
    "planning_status",
    "transfer_eligibility",
}


def compute_missing_information(summary: dict[str, Any]) -> list[str]:
    doc_type = summary.get("document_type")
    missing: list[str] = []
    for section_name, field_names in _SCHEMA_SECTIONS:
        if doc_type == "land_certificate" and section_name == "investment_info":
            continue
        section = summary.get(section_name)
        if not isinstance(section, dict):
            missing.extend(f"{section_name}.{field}" for field in field_names)
            continue
        for field in field_names:
            value = section.get(field)
            if value is None:
                missing.append(f"{section_name}.{field}")
            elif field == "coordinates_vn2000":
                if not value:
                    missing.append(f"{section_name}.{field}")
            elif isinstance(value, str) and value in {"not_checked", "unknown"}:
                missing.append(f"{section_name}.{field}")
    return missing


def normalize_real_estate_summary(
    raw: dict[str, Any],
    default_document_type: str = "land_certificate",
) -> dict[str, Any]:
    doc_type = raw.get("document_type")
    if doc_type not in _VALID_DOC_TYPES:
        doc_type = default_document_type

    normalized: dict[str, Any] = {"document_type": doc_type}
    for section_name, field_names in _SCHEMA_SECTIONS:
        raw_section = raw.get(section_name)
        section_dict = raw_section if isinstance(raw_section, dict) else {}
        section_out: dict[str, Any] = {}
        for field in field_names:
            value = section_dict.get(field)
            if field == "coordinates_vn2000":
                section_out[field] = value if isinstance(value, list) else []
            elif section_name == "legal_info" and field in _LEGAL_STATUS_FIELDS:
                section_out[field] = (
                    value if value in _VALID_CHECK_STATUSES else "not_checked"
                )
            else:
                section_out[field] = value
        normalized[section_name] = section_out

    findings: list[dict[str, Any]] = []
    raw_findings = raw.get("risk_findings")
    if isinstance(raw_findings, list):
        for item in raw_findings:
            if not isinstance(item, dict):
                continue
            severity = item.get("severity")
            if severity not in _VALID_SEVERITIES:
                severity = "medium"
            description = str(item.get("description") or "").strip()
            if not description:
                continue
            evidence_text = item.get("evidence_text")
            findings.append(
                {
                    "category": str(item.get("category") or "").strip() or "Khác",
                    "severity": severity,
                    "description": description,
                    "evidence_text": (
                        str(evidence_text).strip() if evidence_text is not None else None
                    ),
                    "source_page": item.get("source_page"),
                    "requires_verification": bool(item.get("requires_verification", True)),
                }
            )

    normalized["risk_findings"] = findings
    normalized["missing_information"] = compute_missing_information(normalized)
    reference = raw.get("planning_reference")
    fields = ("decision_number", "issue_date", "project_name")
    if isinstance(reference, dict) and all(
        isinstance(reference.get(key), str) and 0 < len(reference[key].strip()) <= 200
        for key in fields
    ):
        try:
            issue_date = date.fromisoformat(reference["issue_date"].strip()).isoformat()
        except ValueError:
            pass
        else:
            normalized["planning_reference"] = {
                "decision_number": reference["decision_number"].strip(),
                "issue_date": issue_date,
                "project_name": reference["project_name"].strip(),
            }
    return normalized


def _encode_image_sync(
    path: Path,
    max_image_size: int | None,
    jpeg_quality: int,
) -> tuple[str, str, int]:
    raw_bytes = path.read_bytes()
    if max_image_size is not None:
        buf = np.frombuffer(raw_bytes, dtype=np.uint8)
        image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if image is not None:
            height, width = image.shape[:2]
            longest = max(height, width)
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
                jpeg_bytes = encoded.tobytes()
                return (
                    "image/jpeg",
                    base64.b64encode(jpeg_bytes).decode("ascii"),
                    len(jpeg_bytes),
                )

    content_type = mimetypes.guess_type(path.name)[0] or "image/png"
    return content_type, base64.b64encode(raw_bytes).decode("ascii"), len(raw_bytes)


class RealEstatePipelineLLM:
    """Single-pass multimodal pipeline: images -> compressed JPEG -> 1 Vision LLM call -> JSON."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = OCR_DEFAULT_MODEL,
        base_url: str = OCR_API_BASE_URL,
        timeout: float = 180.0,
        max_image_size: int | None = 1280,
        jpeg_quality: int = 82,
        reasoning_effort: str | None = None,
        default_document_type: str = "land_certificate",
        verify_company: bool = False,
        web_search: Any = None,
    ) -> None:
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("Missing OPENAI_API_KEY in .env")
        self.model = model
        self.api_url = f"{base_url.rstrip('/')}/chat/completions"
        self.timeout = timeout
        self.max_image_size = max_image_size
        self.jpeg_quality = jpeg_quality
        self.reasoning_effort = reasoning_effort
        self.default_document_type = default_document_type
        self.verify_company = verify_company
        self.web_search = web_search
        self.prompt = _PROMPT_PATH.read_text(encoding="utf-8").strip() + _MULTIMODAL_ADDENDUM

    async def analyze_with_details(
        self,
        image_paths: Sequence[str | Path],
        *,
        verify_company: bool | None = None,
    ) -> dict[str, Any]:
        should_verify = self.verify_company if verify_company is None else verify_company
        paths = [Path(p) for p in image_paths]
        if not paths:
            raise ValueError("image_paths must not be empty")
        for path in paths:
            if not path.is_file():
                raise FileNotFoundError(f"Image not found: {path}")

        total_start = time.perf_counter()

        prep_start = time.perf_counter()
        encoded_images = await asyncio.gather(
            *(
                asyncio.to_thread(
                    _encode_image_sync, path, self.max_image_size, self.jpeg_quality
                )
                for path in paths
            )
        )
        preprocess_latency_s = time.perf_counter() - prep_start

        user_content: list[dict[str, Any]] = []
        total_bytes = 0
        for idx, (path, (content_type, image_b64, size_bytes)) in enumerate(
            zip(paths, encoded_images), start=1
        ):
            total_bytes += size_bytes
            user_content.append({"type": "text", "text": f"Trang {idx} ({path.name}):"})
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{content_type};base64,{image_b64}"},
                }
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.prompt},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
        }
        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort

        llm_start = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        llm_latency_s = time.perf_counter() - llm_start

        if "error" in data:
            err = data["error"]
            message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"Multimodal analysis failed: {message}")

        choice = data["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise RuntimeError(
                f"Multimodal model returned incomplete summary (finish_reason={choice.get('finish_reason')})"
            )

        raw_summary = json.loads(choice["message"]["content"])
        if not isinstance(raw_summary, dict):
            raise ValueError("Multimodal summary must be a JSON object")

        summary = normalize_real_estate_summary(
            raw_summary, default_document_type=self.default_document_type
        )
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
            "summary": summary,
            "preprocess_latency_s": preprocess_latency_s,
            "llm_latency_s": llm_latency_s,
            "total_latency_s": total_latency_s,
            "payload_kb": total_bytes / 1024.0,
            "usage": data.get("usage"),
            "model": data.get("model", self.model),
        }
        if should_verify:
            details["company_verification"] = company_verification
            details["company_verification_latency_s"] = verify_latency_s
            details["fraud_evaluation"] = fraud_evaluation
        return details

    async def analyze(self, image_paths: Sequence[str | Path]) -> dict[str, Any]:
        details = await self.analyze_with_details(image_paths, verify_company=False)
        return details["summary"]

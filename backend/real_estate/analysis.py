"""Combine document analysis, fraud rules and corroboration of planning references."""

import asyncio
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from backend.FraudDetection.rules.engine import evaluate_real_estate
from backend.document_extractor.pipeline._company_verification import verify_summary_company
from backend.document_extractor.pipeline.real_estate_pipeline_llm import compute_missing_information

from .ocr_query import build_real_estate_query
from .search import RealEstateSearchError, search_real_estate
from .verification import PlanningClaim, verify_planning_sources


class DocumentAnalyzer(Protocol):
    async def analyze(self, image_paths: Sequence[str | Path]) -> dict[str, Any]: ...


async def _check_planning(summary: dict[str, Any], include_web: bool) -> dict[str, Any]:
    result: dict[str, Any] = {"status": "disabled", "sources": []}
    if not include_web:
        return result
    query = build_real_estate_query(summary)
    if query is None:
        return {**result, "status": "missing_location"}
    try:
        search = await search_real_estate(query)
    except (RealEstateSearchError, ValueError):
        return {**result, "status": "unavailable"}
    search["results"] = search["results"][:4]
    if not search["results"]:
        return {**result, "status": "no_sources"}

    reference = summary.get("planning_reference")
    verified_urls: set[str] = set()
    if reference:
        claim = PlanningClaim(
            reference["decision_number"], date.fromisoformat(reference["issue_date"]), reference["project_name"],
        )
        verified_urls = {source.url for source in await verify_planning_sources(search, claim)}
    return {
        "status": "decision_reference_matched" if verified_urls else "sources_found",
        "sources": [
            {**source, "decision_reference_matched": source["url"] in verified_urls}
            for source in search["results"]
        ],
    }


async def analyze_real_estate(
    images: Sequence[Path], *, analyzer: DocumentAnalyzer, include_web: bool = True,
) -> dict[str, Any]:
    summary = await analyzer.analyze(images)
    # Document extraction alone cannot attest to the current status of a property.
    for field in ("ownership_verified", "mortgage_status", "dispute_status", "planning_status", "transfer_eligibility"):
        if summary["legal_info"].get(field) == "verified":
            summary["legal_info"][field] = "not_checked"
    summary["missing_information"] = compute_missing_information(summary)
    if include_web:
        company, planning = await asyncio.gather(
            verify_summary_company(summary, "real_estate"), _check_planning(summary, include_web=True),
        )
    else:
        company = None
        planning = await _check_planning(summary, include_web=False)
    if company and company.get("error"):
        company = {
            "company_name": company.get("company_name"),
            "exists_status": "unknown",
            "summary": "Dịch vụ tra cứu doanh nghiệp hiện không khả dụng.",
            "sources": [],
        }
    risk = evaluate_real_estate(summary, company_verification=company)
    checklist = list(dict.fromkeys([
        *risk["verification_checklist"],
        "Đối chiếu giấy chứng nhận, chủ sử dụng và giấy ủy quyền (nếu có).",
        "Yêu cầu cơ quan có thẩm quyền xác nhận quy hoạch của đúng thửa đất.",
        "Kiểm tra tình trạng thế chấp, tranh chấp và điều kiện chuyển nhượng trước khi đặt cọc.",
    ]))
    return {
        "document": summary,
        "risk": risk,
        "planning": planning,
        "verification_checklist": checklist,
        "page_count": len(images),
    }

from typing import Any

from backend.FraudDetection.rules.external_verification_rules import extract_company_entity
from backend.web_search import WebSearch


async def verify_summary_company(
    summary: dict[str, Any],
    pipeline_type: str,
    *,
    web_search: WebSearch | None = None,
    fail_open: bool = True,
) -> dict[str, Any] | None:
    """Run WebSearch.verify_company() on the corporate entity extracted from a document summary."""
    company_name, tax_id = extract_company_entity(summary, pipeline_type)
    if not company_name and not tax_id:
        return None

    try:
        ws = web_search or WebSearch()
        return await ws.verify_company(company_name=company_name, tax_id=tax_id)
    except Exception as exc:
        if not fail_open:
            raise
        return {
            "company_name": company_name,
            "tax_id": tax_id,
            "exists_status": "unknown",
            "tax_id_matches_name": None,
            "company_status": None,
            "scam_alert_level": "none",
            "scam_alerts": [],
            "summary": f"Không thể tra cứu web để xác minh doanh nghiệp ({exc}).",
            "sources": [],
            "error": str(exc),
        }

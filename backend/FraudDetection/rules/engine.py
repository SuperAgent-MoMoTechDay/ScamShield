from datetime import date
from typing import Any

from .common import TriggeredRule, load_rule_config, normalize_text, to_dict
from .employment_contract_rules import run_employment_contract_rules
from .external_verification_rules import (
    extract_company_entity,
    run_external_verification_rules,
)
from .investment_contract_rules import run_investment_contract_rules
from .real_estate_rules import run_real_estate_rules
from .rental_contract_rules import run_rental_contract_rules


def _is_overlapping_finding(
    finding: dict[str, Any],
    triggered_rule_ids: set[str],
    dedup_topics: dict[str, list[str]],
) -> bool:
    blob = normalize_text(
        f"{finding.get('category', '')} {finding.get('description', '')} "
        f"{finding.get('evidence', '')} {finding.get('evidence_text', '')}"
    )
    if not blob:
        return False
    for rule_id in triggered_rule_ids:
        keywords = dedup_topics.get(rule_id) or []
        if any(normalize_text(kw) in blob for kw in keywords):
            return True
    return False


def _score_and_format(
    pipeline_type: str,
    triggered_rules: list[TriggeredRule],
    raw_findings: Any,
    config: dict[str, Any],
    company_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    scoring_cfg = config["scoring"]
    weights: dict[str, int] = scoring_cfg["severity_weights"]
    dedup_topics: dict[str, list[str]] = config.get("dedup_topics", {})

    all_triggered = list(triggered_rules)
    if company_verification is not None:
        all_triggered.extend(run_external_verification_rules(company_verification))

    triggered_ids = {r.rule_id for r in all_triggered}
    score = sum(weights.get(r.severity.lower(), 0) for r in all_triggered)

    processed_findings: list[dict[str, Any]] = []
    checklist: list[str] = []

    for rule in all_triggered:
        if rule.verification_item and rule.verification_item not in checklist:
            checklist.append(rule.verification_item)

    if isinstance(raw_findings, list):
        for item in raw_findings:
            if not isinstance(item, dict):
                continue
            severity = str(item.get("severity") or "medium").lower()
            overlaps = _is_overlapping_finding(item, triggered_ids, dedup_topics)
            if not overlaps:
                score += weights.get(severity, 0)

            finding_copy = dict(item)
            finding_copy["counted_in_score"] = not overlaps
            processed_findings.append(finding_copy)

            if item.get("requires_verification") and not overlaps:
                desc = str(item.get("description") or "").strip()
                if desc:
                    item_text = f"Xác minh thực tế: {desc}"
                    if item_text not in checklist:
                        checklist.append(item_text)

    # Hard overrides
    core_conflict_ids = set(scoring_cfg["core_conflict_rule_ids"])
    critical_override_ids = set(scoring_cfg.get("critical_override_rule_ids", []))
    direct_red_flag_ids = set(scoring_cfg.get("direct_red_flag_rule_ids", []))
    core_conflict_highs = sum(
        1 for r in all_triggered if r.rule_id in core_conflict_ids and r.severity == "high"
    )
    has_critical_rule = any(
        r.severity == "critical" or r.rule_id in critical_override_ids
        for r in all_triggered
    )
    has_direct_red_flag = any(r.rule_id in direct_red_flag_ids for r in all_triggered)
    if has_critical_rule or core_conflict_highs >= int(
        scoring_cfg["core_conflict_high_count_override"]
    ):
        score = max(score, int(scoring_cfg["critical_override_min_score"]))
    elif has_direct_red_flag:
        score = max(score, int(scoring_cfg.get("high_override_min_score", 40)))

    final_score = min(int(scoring_cfg["max_score"]), score)

    thresholds: dict[str, int] = scoring_cfg["verdict_thresholds"]
    if final_score >= thresholds["CRITICAL"]:
        verdict = "CRITICAL"
    elif final_score >= thresholds["HIGH"]:
        verdict = "HIGH"
    elif final_score >= thresholds["MEDIUM"]:
        verdict = "MEDIUM"
    else:
        verdict = "SAFE"

    result: dict[str, Any] = {
        "pipeline_type": pipeline_type,
        "risk_score": final_score,
        "verdict": verdict,
        "triggered_rules": [r.to_dict() for r in all_triggered],
        "llm_risk_findings": processed_findings,
        "verification_checklist": checklist,
    }
    if company_verification is not None:
        result["company_verification"] = company_verification
    return result


def evaluate_real_estate(
    analysis: Any,
    config: dict[str, Any] | None = None,
    reference_date: date | None = None,
    company_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or load_rule_config()
    data = to_dict(analysis)
    triggered = run_real_estate_rules(data, config=cfg, reference_date=reference_date)
    return _score_and_format(
        "real_estate",
        triggered,
        data.get("risk_findings"),
        cfg,
        company_verification=company_verification,
    )


def evaluate_investment_contract(
    analysis: Any,
    config: dict[str, Any] | None = None,
    *,
    allow_sample_ids: bool = False,
    company_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or load_rule_config()
    data = to_dict(analysis)
    triggered = run_investment_contract_rules(
        data, config=cfg, allow_sample_ids=allow_sample_ids
    )
    return _score_and_format(
        "investment_contract",
        triggered,
        data.get("risk_findings"),
        cfg,
        company_verification=company_verification,
    )


def evaluate_employment_contract(
    analysis: Any,
    config: dict[str, Any] | None = None,
    company_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or load_rule_config()
    data = to_dict(analysis)
    triggered = run_employment_contract_rules(data, config=cfg)
    return _score_and_format(
        "employment_contract",
        triggered,
        data.get("risk_findings"),
        cfg,
        company_verification=company_verification,
    )


def evaluate_rental_contract(
    analysis: Any,
    config: dict[str, Any] | None = None,
    company_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or load_rule_config()
    data = to_dict(analysis)
    triggered = run_rental_contract_rules(data, config=cfg)
    return _score_and_format(
        "rental_contract",
        triggered,
        data.get("risk_findings"),
        cfg,
        company_verification=company_verification,
    )


def detect_pipeline_type(analysis: Any) -> str:
    data = to_dict(analysis)
    if "property_info" in data or "document_type" in data:
        return "real_estate"
    parties = data.get("parties")
    if "compensation" in data or (
        isinstance(parties, dict)
        and ("employer_name" in parties or "employee_name" in parties)
    ):
        return "employment_contract"
    if "parties_and_property" in data or "financials" in data:
        return "rental_contract"
    if "investment" in data or "returns" in data or "contract" in data or "parties" in data:
        return "investment_contract"
    raise ValueError(
        "Cannot detect document JSON format "
        "(expected real_estate, investment_contract, employment_contract, or rental_contract)"
    )


def evaluate_document(
    analysis: Any,
    config: dict[str, Any] | None = None,
    *,
    reference_date: date | None = None,
    allow_sample_ids: bool = False,
    company_verification: dict[str, Any] | None = None,
) -> dict[str, Any]:
    pipeline_type = detect_pipeline_type(analysis)
    if pipeline_type == "real_estate":
        return evaluate_real_estate(
            analysis,
            config=config,
            reference_date=reference_date,
            company_verification=company_verification,
        )
    if pipeline_type == "employment_contract":
        return evaluate_employment_contract(
            analysis,
            config=config,
            company_verification=company_verification,
        )
    if pipeline_type == "rental_contract":
        return evaluate_rental_contract(
            analysis,
            config=config,
            company_verification=company_verification,
        )
    return evaluate_investment_contract(
        analysis,
        config=config,
        allow_sample_ids=allow_sample_ids,
        company_verification=company_verification,
    )


async def evaluate_document_with_web_search(
    analysis: Any,
    config: dict[str, Any] | None = None,
    *,
    reference_date: date | None = None,
    allow_sample_ids: bool = False,
    web_search: Any = None,
    fail_open: bool = True,
) -> dict[str, Any]:
    """Evaluate document rules and run Gate 2 external company/tax ID verification via WebSearch."""
    pipeline_type = detect_pipeline_type(analysis)
    company_name, tax_id = extract_company_entity(analysis, pipeline_type)

    verification: dict[str, Any] | None = None
    if company_name or tax_id:
        try:
            if web_search is None:
                from backend.web_search import WebSearch

                web_search = WebSearch()
            verification = await web_search.verify_company(
                company_name=company_name, tax_id=tax_id
            )
        except Exception as exc:
            if not fail_open:
                raise
            verification = {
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

    return evaluate_document(
        analysis,
        config=config,
        reference_date=reference_date,
        allow_sample_ids=allow_sample_ids,
        company_verification=verification,
    )

from collections.abc import Sequence
import json
import os
from pathlib import Path
import time
from typing import Any

from dotenv import load_dotenv
import httpx

from backend.FraudDetection.rules.engine import evaluate_employment_contract
from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL, get_ocr_api_key
from backend.document_extractor.pipeline._company_verification import verify_summary_company
from backend.document_extractor.pipeline._contract_vision import (
    CONTRACT_VISION_MODEL,
    CONTRACT_VISION_REASONING_EFFORT,
    extract_contract_json_from_images,
    finalize_contract_details,
)
from backend.document_extractor.pipeline._ocr_fallback import extract_contract_file_text

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "employment_contract_prompt.md"

_VALID_SEVERITIES = {"low", "medium", "high"}

_SCHEMA_SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "contract",
        ("contract_type", "signed_date", "start_date", "end_date", "probation_days"),
    ),
    (
        "parties",
        (
            "employer_name",
            "employer_tax_id",
            "employee_name",
            "job_title",
            "work_location",
        ),
    ),
    (
        "compensation",
        (
            "base_salary_vnd",
            "probation_salary_pct",
            "payment_schedule",
            "kpi_or_commission_terms",
            "upfront_fee_vnd",
            "upfront_fee_purpose",
        ),
    ),
    (
        "risk_terms",
        (
            "retains_original_documents",
            "training_repayment_clause",
            "early_termination_penalty",
            "notice_period_days",
            "non_compete_terms",
        ),
    ),
)


_OPTIONAL_MISSING_FIELDS = {
    ("risk_terms", "training_repayment_clause"),
    ("risk_terms", "non_compete_terms"),
}


def compute_missing_information(summary: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    comp = summary.get("compensation")
    upfront_fee = comp.get("upfront_fee_vnd") if isinstance(comp, dict) else None
    has_positive_upfront_fee = (
        isinstance(upfront_fee, (int, float))
        and not isinstance(upfront_fee, bool)
        and upfront_fee > 0
    )

    for section_name, field_names in _SCHEMA_SECTIONS:
        section = summary.get(section_name)
        if not isinstance(section, dict):
            for field in field_names:
                if (section_name, field) in _OPTIONAL_MISSING_FIELDS:
                    continue
                if (
                    section_name == "compensation"
                    and field == "upfront_fee_purpose"
                    and not has_positive_upfront_fee
                ):
                    continue
                missing.append(f"{section_name}.{field}")
            continue
        for field in field_names:
            if (section_name, field) in _OPTIONAL_MISSING_FIELDS:
                continue
            if (
                section_name == "compensation"
                and field == "upfront_fee_purpose"
                and not has_positive_upfront_fee
            ):
                continue
            if section.get(field) is None:
                missing.append(f"{section_name}.{field}")
    return missing


def _normalize_summary(raw: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for section_name, field_names in _SCHEMA_SECTIONS:
        raw_section = raw.get(section_name)
        section_dict = raw_section if isinstance(raw_section, dict) else {}
        normalized[section_name] = {field: section_dict.get(field) for field in field_names}

    # Accept legacy casing if an external LLM output uses probation_Days
    raw_contract = raw.get("contract")
    if (
        normalized["contract"]["probation_days"] is None
        and isinstance(raw_contract, dict)
        and raw_contract.get("probation_Days") is not None
    ):
        normalized["contract"]["probation_days"] = raw_contract.get("probation_Days")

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
            evidence = item.get("evidence")
            findings.append(
                {
                    "severity": severity,
                    "description": description,
                    "evidence": str(evidence).strip() if evidence is not None else None,
                    "requires_verification": bool(item.get("requires_verification", False)),
                }
            )

    normalized["risk_findings"] = findings
    normalized["missing_information"] = compute_missing_information(normalized)
    return normalized


class EmploymentContractPipeline:
    """Analyze employment/freelance/internship contract text into EmploymentContractAnalysis JSON."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = OCR_DEFAULT_MODEL,
        base_url: str = OCR_API_BASE_URL,
        timeout: float = 120.0,
        reasoning_effort: str | None = None,
        prompt_path: str | Path | None = None,
        verify_company: bool = False,
        web_search: Any = None,
    ) -> None:
        self.api_key = api_key or get_ocr_api_key() or os.getenv("LLM_API_KEY")
        if not self.api_key:
            raise ValueError("Missing OPENAI_API_KEY (or LLM_API_KEY) in .env")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_url = f"{self.base_url}/chat/completions"
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self.verify_company = verify_company
        self.web_search = web_search
        self.prompt = Path(prompt_path or _PROMPT_PATH).read_text(encoding="utf-8").strip()

    async def analyze_with_details(
        self,
        contract_text: str,
        *,
        verify_company: bool | None = None,
    ) -> dict[str, Any]:
        should_verify = self.verify_company if verify_company is None else verify_company
        text = contract_text.strip()
        if not text:
            summary = _normalize_summary({})
            details: dict[str, Any] = {
                "summary": summary,
                "latency_s": 0.0,
                "usage": None,
                "model": self.model,
            }
            if should_verify:
                details["company_verification"] = None
                details["company_verification_latency_s"] = 0.0
                details["fraud_evaluation"] = evaluate_employment_contract(summary)
            return details

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self.prompt},
                {"role": "user", "content": text},
            ],
            "response_format": {"type": "json_object"},
        }
        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort

        start = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        latency_s = time.perf_counter() - start

        if "error" in data:
            err = data["error"]
            message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"Employment contract analysis failed: {message}")

        choice = data["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise RuntimeError(
                f"Model returned incomplete employment contract analysis (finish_reason={choice.get('finish_reason')})"
            )

        parsed = json.loads(choice["message"]["content"])
        if not isinstance(parsed, dict):
            raise ValueError("Employment contract analysis must be a JSON object")

        summary = _normalize_summary(parsed)
        details = {
            "summary": summary,
            "latency_s": latency_s,
            "usage": data.get("usage"),
            "model": data.get("model", self.model),
        }
        if should_verify:
            verify_start = time.perf_counter()
            company_verification = await verify_summary_company(
                summary, "employment_contract", web_search=self.web_search
            )
            details["company_verification"] = company_verification
            details["company_verification_latency_s"] = time.perf_counter() - verify_start
            details["fraud_evaluation"] = evaluate_employment_contract(
                summary, company_verification=company_verification
            )
        return details

    async def analyze(self, contract_text: str) -> dict[str, Any]:
        details = await self.analyze_with_details(contract_text, verify_company=False)
        return details["summary"]

    async def analyze_images_with_details(
        self,
        image_paths: Sequence[str | Path],
        *,
        verify_company: bool | None = None,
        vision_model: str | None = None,
        vision_reasoning_effort: str | None = None,
    ) -> dict[str, Any]:
        """Run 1-shot Vision-to-JSON extraction directly on contract page images."""
        should_verify = self.verify_company if verify_company is None else verify_company
        resolved_model = vision_model or (
            CONTRACT_VISION_MODEL if self.model == OCR_DEFAULT_MODEL else self.model
        )
        resolved_effort = (
            vision_reasoning_effort
            if vision_reasoning_effort is not None
            else (self.reasoning_effort if self.reasoning_effort is not None else CONTRACT_VISION_REASONING_EFFORT)
        )
        parsed, latency_s, usage, actual_model = await extract_contract_json_from_images(
            image_paths,
            api_key=self.api_key,
            api_url=self.api_url,
            system_prompt=self.prompt,
            model=resolved_model,
            timeout=self.timeout,
            reasoning_effort=resolved_effort,
            error_label="Employment contract",
        )
        summary = _normalize_summary(parsed)
        return await finalize_contract_details(
            summary,
            pipeline_type="employment_contract",
            evaluator=evaluate_employment_contract,
            latency_s=latency_s,
            usage=usage,
            model=actual_model,
            should_verify=should_verify,
            web_search=self.web_search,
        )

    async def analyze_file_with_details(
        self,
        file_path: str | Path,
        *,
        verify_company: bool | None = None,
    ) -> dict[str, Any]:
        text = await extract_contract_file_text(
            file_path,
            ocr_model=self.model,
            ocr_base_url=self.base_url,
            timeout=self.timeout,
        )
        return await self.analyze_with_details(text, verify_company=verify_company)

    async def analyze_file(self, file_path: str | Path) -> dict[str, Any]:
        text = await extract_contract_file_text(
            file_path,
            ocr_model=self.model,
            ocr_base_url=self.base_url,
            timeout=self.timeout,
        )
        return await self.analyze(text)

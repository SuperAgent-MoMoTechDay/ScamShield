import asyncio
import json
import os
from pathlib import Path
import time
from typing import Any

from dotenv import load_dotenv
import httpx

from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.text_extractor import TextExtractor

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

_PROMPT_PATH = Path(__file__).resolve().parents[1] / "investment_contract_prompt.md"

_VALID_RETURN_TYPES = {"fixed", "profit_sharing", "variable", "unknown"}
_VALID_SEVERITIES = {"low", "medium", "high"}

_SCHEMA_SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("contract", ("contract_type", "signed_date", "maturity_date")),
    (
        "parties",
        (
            "investor_name",
            "counterparty_name",
            "counterparty_tax_id",
            "payment_recipient_name",
        ),
    ),
    ("investment", ("amount_vnd", "purpose", "investment_asset", "duration")),
    (
        "returns",
        (
            "return_type",
            "annual_return_rate",
            "guaranteed_return",
            "payout_schedule",
        ),
    ),
    (
        "risk_terms",
        (
            "principal_guaranteed",
            "capital_return_conditions",
            "early_withdrawal_conditions",
            "collateral",
            "loss_sharing_terms",
            "penalties",
        ),
    ),
)


def compute_missing_information(summary: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    for section_name, field_names in _SCHEMA_SECTIONS:
        section = summary.get(section_name)
        if not isinstance(section, dict):
            missing.extend(f"{section_name}.{field}" for field in field_names)
            continue
        for field in field_names:
            value = section.get(field)
            if value is None:
                missing.append(f"{section_name}.{field}")
            elif section_name == "returns" and field == "return_type" and value == "unknown":
                missing.append("returns.return_type")
    return missing


def _normalize_summary(raw: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for section_name, field_names in _SCHEMA_SECTIONS:
        raw_section = raw.get(section_name)
        section_dict = raw_section if isinstance(raw_section, dict) else {}
        normalized[section_name] = {field: section_dict.get(field) for field in field_names}

    if normalized["returns"]["return_type"] not in _VALID_RETURN_TYPES:
        normalized["returns"]["return_type"] = "unknown"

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


class InvestmentContractPipeline:
    """Analyze non-real-estate investment/financial contract text into InvestmentContractAnalysis JSON."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = OCR_DEFAULT_MODEL,
        base_url: str = OCR_API_BASE_URL,
        timeout: float = 120.0,
        reasoning_effort: str | None = None,
        prompt_path: str | Path | None = None,
    ) -> None:
        self.api_key = api_key or os.getenv("OCR_API_KEY") or os.getenv("LLM_API_KEY")
        if not self.api_key:
            raise ValueError("Missing OCR_API_KEY (or LLM_API_KEY) in .env")
        self.model = model
        self.api_url = f"{base_url.rstrip('/')}/chat/completions"
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self.prompt = Path(prompt_path or _PROMPT_PATH).read_text(encoding="utf-8").strip()

    async def analyze_with_details(self, contract_text: str) -> dict[str, Any]:
        text = contract_text.strip()
        if not text:
            return {
                "summary": _normalize_summary({}),
                "latency_s": 0.0,
                "usage": None,
                "model": self.model,
            }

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
            raise RuntimeError(f"Contract analysis failed: {message}")

        choice = data["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise RuntimeError(
                f"Model returned incomplete contract analysis (finish_reason={choice.get('finish_reason')})"
            )

        parsed = json.loads(choice["message"]["content"])
        if not isinstance(parsed, dict):
            raise ValueError("Contract analysis must be a JSON object")

        return {
            "summary": _normalize_summary(parsed),
            "latency_s": latency_s,
            "usage": data.get("usage"),
            "model": data.get("model", self.model),
        }

    async def analyze(self, contract_text: str) -> dict[str, Any]:
        details = await self.analyze_with_details(contract_text)
        return details["summary"]

    async def analyze_file(self, file_path: str | Path) -> dict[str, Any]:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        ext = path.suffix.lower()
        if ext in TextExtractor.SUPPORTED_EXTENSIONS:
            extractor = TextExtractor()
            text = await asyncio.to_thread(extractor.extract, path)
        else:
            text = await asyncio.to_thread(path.read_text, encoding="utf-8")

        return await self.analyze(text)

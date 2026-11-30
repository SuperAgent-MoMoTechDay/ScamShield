"""Formats imported module reports into concise, grounded context for LangChain Q&A."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Literal

ReportModuleType = Literal[
    "real-estate",
    "fraud",
    "venture",
    "stock",
    "gold",
    "cashflow",
    "generic",
]

MAX_CONTEXT_CHARS = 14_000

_MODULE_LABELS: dict[str, str] = {
    "real-estate": "Thẩm định Bất động sản",
    "fraud": "Kiểm tra hợp đồng & cảnh báo lừa đảo",
    "venture": "Tư vấn khởi nghiệp & Ý tưởng đầu tư",
    "stock": "Phân tích Cổ phiếu VN50",
    "gold": "Phân tích định lượng Vàng",
    "cashflow": "Hồ sơ Dòng tiền cá nhân",
    "generic": "Báo cáo ScamShield",
}

_VERDICT_LABELS: dict[str, str] = {
    "SAFE": "Mức rủi ro thấp",
    "MEDIUM": "Cần kiểm tra bổ sung",
    "HIGH": "Rủi ro cao",
    "CRITICAL": "Rủi ro nghiêm trọng",
    "SCAM_BLOCK": "Cảnh báo bẫy tài chính / lừa đảo",
    "NO_GO": "Không nên triển khai ngay",
    "CAUTION": "Cần kiểm chứng thêm",
    "GO_WITH_GUARDRAILS": "Khả thi nếu kiểm soát rủi ro",
}


@dataclass
class ImportedReportContext:
    """Normalized representation of a report imported into Chatbot Q&A."""

    module: ReportModuleType
    title: str
    report: dict[str, Any]
    conversation_id: str | None = None
    analysis_id: str | None = None
    verdict: str | None = None
    verdict_label: str | None = None
    risk_score: float | None = None
    summary: str = ""
    source: Literal["firebase", "inline"] = "inline"
    starter_questions: list[str] = field(default_factory=list)

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "module": self.module,
            "module_label": _MODULE_LABELS.get(self.module, "Báo cáo ScamShield"),
            "title": self.title,
            "conversation_id": self.conversation_id,
            "analysis_id": self.analysis_id,
            "verdict": self.verdict,
            "verdict_label": self.verdict_label,
            "risk_score": self.risk_score,
            "summary": self.summary,
            "source": self.source,
            "starter_questions": list(self.starter_questions),
        }


def _sanitize_report_for_prompt(report: dict[str, Any]) -> dict[str, Any]:
    """Remove bulky noise fields (e.g., long coordinate arrays or raw series) to keep prompts clean."""
    cleaned = copy.deepcopy(report)

    # Trim huge VN2000 coordinate arrays if present
    doc = cleaned.get("document")
    if isinstance(doc, dict):
        prop = doc.get("property_info")
        if isinstance(prop, dict) and isinstance(prop.get("coordinates_vn2000"), list):
            coords = prop["coordinates_vn2000"]
            if len(coords) > 8:
                prop["coordinates_vn2000"] = coords[:8] + [f"... ({len(coords) - 8} điểm nữa)"]

    # Trim large price/simulation raw arrays if any
    for noisy_key in ("raw_simulations", "price_series", "ohlcv", "returns_series"):
        if noisy_key in cleaned and isinstance(cleaned[noisy_key], list) and len(cleaned[noisy_key]) > 20:
            cleaned[noisy_key] = f"[đã rút gọn {len(cleaned[noisy_key])} điểm dữ liệu]"

    return cleaned


def _extract_verdict_and_score(
    module: str, report: dict[str, Any]
) -> tuple[str | None, str | None, float | None]:
    verdict: str | None = None
    score: float | None = None

    if module in ("real-estate", "fraud"):
        risk = report.get("risk") if isinstance(report.get("risk"), dict) else {}
        raw_verdict = risk.get("verdict")
        verdict = str(raw_verdict) if raw_verdict is not None else None
        raw_score = risk.get("risk_score")
        if isinstance(raw_score, (int, float)):
            score = float(raw_score)
    elif module == "venture":
        raw_verdict = report.get("verdict")
        verdict = str(raw_verdict) if raw_verdict is not None else None
        raw_score = report.get("risk_score")
        if isinstance(raw_score, (int, float)):
            score = float(raw_score)
    else:
        risk = report.get("risk") if isinstance(report.get("risk"), dict) else {}
        raw_verdict = report.get("verdict") or risk.get("verdict") or report.get("suitability_status")
        verdict = str(raw_verdict) if raw_verdict is not None else None
        raw_score = report.get("risk_score") if "risk_score" in report else risk.get("risk_score")
        if isinstance(raw_score, (int, float)):
            score = float(raw_score)

    verdict_label = _VERDICT_LABELS.get(verdict, verdict) if verdict else None
    return verdict, verdict_label, score


def _build_default_title(module: str, report: dict[str, Any]) -> str:
    if module == "real-estate":
        doc = report.get("document") if isinstance(report.get("document"), dict) else {}
        prop = doc.get("property_info") if isinstance(doc.get("property_info"), dict) else {}
        address = str(prop.get("address") or "").strip()
        if address:
            return f"Thẩm định BĐS — {address}"[:160]
        return "Báo cáo Thẩm định Bất động sản"

    if module == "fraud":
        doc = report.get("document") if isinstance(report.get("document"), dict) else {}
        parties = doc.get("parties") if isinstance(doc.get("parties"), dict) else {}
        parties_prop = (
            doc.get("parties_and_property")
            if isinstance(doc.get("parties_and_property"), dict)
            else {}
        )
        subject = (
            str(parties.get("counterparty_name") or "").strip()
            or str(parties.get("employer_name") or "").strip()
            or str(parties_prop.get("property_address") or "").strip()
        )
        if subject:
            return f"Kiểm tra hợp đồng — {subject}"[:160]
        return "Báo cáo Kiểm tra hợp đồng"

    if module == "venture":
        ml = report.get("ml_classification") if isinstance(report.get("ml_classification"), dict) else {}
        sub = str(ml.get("sub_category_label") or ml.get("archetype_label") or "").strip()
        if sub:
            return f"Tư vấn khởi nghiệp — {sub}"[:160]
        return "Báo cáo Tư vấn khởi nghiệp"

    return _MODULE_LABELS.get(module, "Báo cáo ScamShield")


def _build_short_summary(
    module: str,
    verdict_label: str | None,
    risk_score: float | None,
    report: dict[str, Any],
) -> str:
    parts: list[str] = []
    if verdict_label:
        parts.append(f"Kết luận: {verdict_label}")
    if risk_score is not None:
        parts.append(f"Điểm rủi ro: {round(risk_score)}/100")

    if module in ("real-estate", "fraud"):
        risk = report.get("risk") if isinstance(report.get("risk"), dict) else {}
        rules = risk.get("triggered_rules") or []
        checklist = report.get("verification_checklist") or []
        parts.append(f"{len(rules)} quy tắc kích hoạt")
        if checklist:
            parts.append(f"{len(checklist)} mục cần xác minh")
    elif module == "venture":
        rules = report.get("triggered_rules") or []
        parts.append(f"{len(rules)} cảnh báo rủi ro")

    return " · ".join(parts) if parts else _MODULE_LABELS.get(module, "Đã nhập ngữ cảnh báo cáo")


def build_starter_questions(module: str, report: dict[str, Any]) -> list[str]:
    """Generate helpful report-specific starter questions for the UI."""
    if module == "real-estate":
        return [
            "Giải thích chi tiết các rủi ro pháp lý nghiêm trọng nhất trong hồ sơ BĐS này?",
            "Tôi cần xác minh những giấy tờ nào trước khi đặt cọc?",
            "Thông tin nào đang bị thiếu hoặc chưa rõ trong hồ sơ này?",
        ]
    if module == "fraud":
        return [
            "Những điều khoản nào trong hợp đồng này có dấu hiệu bất lợi hoặc rủi ro cao?",
            "Kết quả kiểm tra pháp nhân / doanh nghiệp trong báo cáo nói lên điều gì?",
            "Tôi nên yêu cầu sửa đổi hoặc xác minh những điểm nào trước khi ký?",
        ]
    if module == "venture":
        if str(report.get("verdict") or "") == "SCAM_BLOCK":
            return [
                "Vì sao mô hình này bị cảnh báo là dấu hiệu lừa đảo (SCAM_BLOCK)?",
                "Những dấu hiệu bẫy tài chính cụ thể nào được phát hiện trong ý tưởng này?",
            ]
        return [
            "Giải thích kết quả mô phỏng Monte Carlo và điểm hòa vốn của phương án này?",
            "Các rủi ro lớn nhất khiến phương án dễ thua lỗ là gì?",
            "Tôi nên kiểm chứng phương án này với ngân sách thử nhỏ như thế nào?",
        ]
    return [
        "Tóm tắt các điểm rủi ro quan trọng nhất trong báo cáo này?",
        "Những hành động cụ thể nào tôi nên kiểm tra trước khi ra quyết định?",
    ]


def normalize_report_context(
    *,
    module: str,
    report: dict[str, Any],
    title: str | None = None,
    conversation_id: str | None = None,
    analysis_id: str | None = None,
    source: Literal["firebase", "inline"] = "inline",
) -> ImportedReportContext:
    normalized_module: ReportModuleType = (
        module if module in _MODULE_LABELS else "generic"  # type: ignore[assignment]
    )
    verdict, verdict_label, risk_score = _extract_verdict_and_score(normalized_module, report)
    resolved_title = (title or "").strip() or _build_default_title(normalized_module, report)
    summary = _build_short_summary(normalized_module, verdict_label, risk_score, report)
    starters = build_starter_questions(normalized_module, report)
    return ImportedReportContext(
        module=normalized_module,
        title=resolved_title,
        report=report,
        conversation_id=conversation_id,
        analysis_id=analysis_id,
        verdict=verdict,
        verdict_label=verdict_label,
        risk_score=risk_score,
        summary=summary,
        source=source,
        starter_questions=starters,
    )


def format_report_for_prompt(context: ImportedReportContext) -> str:
    """Serialize an ImportedReportContext into structured text for the LangChain system prompt."""
    module_label = _MODULE_LABELS.get(context.module, "Báo cáo ScamShield")
    header_lines = [
        f"- **Phân hệ nguồn**: {module_label} (`{context.module}`)",
        f"- **Tiêu đề hồ sơ**: {context.title}",
    ]
    if context.verdict:
        header_lines.append(
            f"- **Kết luận tổng quan**: {context.verdict_label or context.verdict} (`{context.verdict}`)"
        )
    if context.risk_score is not None:
        header_lines.append(f"- **Điểm rủi ro**: {round(context.risk_score)}/100")

    sanitized = _sanitize_report_for_prompt(context.report)
    serialized = json.dumps(sanitized, ensure_ascii=False, indent=2)
    if len(serialized) > MAX_CONTEXT_CHARS:
        serialized = (
            serialized[:MAX_CONTEXT_CHARS]
            + "\n... [Nội dung JSON chi tiết đã được rút gọn để vừa cửa sổ ngữ cảnh]"
        )

    return (
        "\n".join(header_lines)
        + "\n\n#### Dữ liệu chi tiết từ báo cáo (JSON):\n```json\n"
        + serialized
        + "\n```"
    )

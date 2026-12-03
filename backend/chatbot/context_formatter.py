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

MAX_CONTEXT_CHARS = 8_500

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
    "HIGH_RISK_AVOID": "Rủi ro cao — không nên triển khai",
    "CAUTION_MICRO_TEST": "Cần thận trọng — chỉ nên thử nhỏ",
    "VIABLE_WITH_GUARDRAILS": "Khả thi nếu kiểm soát rủi ro",
    "INSUFFICIENT_DATA": "Cần thêm thông tin đầu vào",
    "NO_GO": "Không nên triển khai ngay",
    "CAUTION": "Cần kiểm chứng thêm",
    "GO_WITH_GUARDRAILS": "Khả thi nếu kiểm soát rủi ro",
}

_STOCK_VERDICT_LABELS: dict[str, str] = {
    "SUITABLE": "Phù hợp ví tiền",
    "CAUTION": "Cần cân nhắc kỹ",
    "NOT_SUITABLE": "Chưa phù hợp lúc này",
    "BLOCKED": "Không nên mua lúc này",
}


def _fmt_vnd(value: Any) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "—"
    return f"{int(round(value)):,} ₫".replace(",", ".")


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


_PRIORITY_REPORT_KEYS: tuple[str, ...] = (
    # Verdict & risk summary first so truncation at MAX_CONTEXT_CHARS never drops conclusions
    "verdict",
    "risk_score",
    "suitability_status",
    "cashflow_checked",
    "risk",
    "triggered_rules",
    "verification_checklist",
    "actionable_steps",
    # Financial / cashflow fit & sizing
    "cashflow_fit",
    "sizing_recommendation",
    "order_reality",
    "stress_test_vnd",
    "cash_stress",
    "stock_risk_flags",
    "gold_risk_flags",
    "cashflow_risk_flags",
    # Module core outputs
    "ml_classification",
    "forensic_analysis",
    "monte_carlo",
    "fundamental_scorecard",
    "quant_metrics",
    "quant",
    "company_verification",
    "planning_check",
    "document",
)


def _prioritize_report_keys(cleaned: dict[str, Any]) -> dict[str, Any]:
    """Place high-signal fields first so truncation preserves verdicts, risks, and checklists."""
    ordered: dict[str, Any] = {}
    for key in _PRIORITY_REPORT_KEYS:
        if key in cleaned:
            ordered[key] = cleaned[key]
    for key, value in cleaned.items():
        if key not in ordered:
            ordered[key] = value
    return ordered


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
    for noisy_key in ("raw_simulations", "price_series", "ohlcv", "returns_series", "chart_series"):
        if noisy_key in cleaned and isinstance(cleaned[noisy_key], list) and len(cleaned[noisy_key]) > 20:
            cleaned[noisy_key] = f"[đã rút gọn {len(cleaned[noisy_key])} điểm dữ liệu]"

    cleaned.pop("pipeline_meta", None)
    if cleaned.get("ai_memo") is None:
        cleaned.pop("ai_memo", None)
    if cleaned.get("stock_news") is None:
        cleaned.pop("stock_news", None)
    if cleaned.get("gold_news") is None:
        cleaned.pop("gold_news", None)

    quant_block = cleaned.get("quant")
    if isinstance(quant_block, dict):
        garch = quant_block.get("garch")
        if isinstance(garch, dict) and isinstance(garch.get("forecasts"), list) and len(garch["forecasts"]) > 10:
            forecasts = garch["forecasts"]
            garch["forecasts"] = forecasts[:3] + [f"... ({len(forecasts) - 5} phiên giữa)"] + forecasts[-2:]

    return _prioritize_report_keys(cleaned)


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
    elif module in ("stock", "gold"):
        cf_fit = report.get("cashflow_fit") if isinstance(report.get("cashflow_fit"), dict) else {}
        raw_verdict = report.get("suitability_status") or cf_fit.get("suitability_status") or report.get("verdict")
        verdict = str(raw_verdict) if raw_verdict is not None else None
        verdict_label = _STOCK_VERDICT_LABELS.get(verdict, verdict) if verdict else None
        return verdict, verdict_label, None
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
        understanding = report.get("idea_understanding") if isinstance(report.get("idea_understanding"), dict) else {}
        prod = str((understanding.get("product") or {}).get("value") or "").strip() if isinstance(understanding.get("product"), dict) else ""
        ml = report.get("ml_classification") if isinstance(report.get("ml_classification"), dict) else {}
        sub_id = str(ml.get("sub_category_id") or "").strip().lower()
        sub = "" if sub_id == "unknown" else str(ml.get("sub_category_label") or ml.get("archetype_label") or "").strip()
        if prod and not sub:
            return f"Tư vấn khởi nghiệp — {prod}"[:160]
        if sub:
            return f"Tư vấn khởi nghiệp — {sub}"[:160]
        return "Báo cáo Tư vấn khởi nghiệp"

    if module == "stock":
        symbol = str(report.get("symbol") or "").strip().upper()
        company = str(report.get("company_name") or "").strip()
        if symbol and company:
            return f"Phân tích cổ phiếu {symbol} ({company})"[:160]
        if symbol:
            return f"Phân tích cổ phiếu {symbol}"[:160]
        return "Báo cáo Phân tích Cổ phiếu VN50"

    if module == "gold":
        product_name = str(report.get("product_name") or "").strip()
        if product_name:
            return f"Phân tích vàng — {product_name}"[:160]
        return "Báo cáo Phân tích định lượng Vàng"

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
    elif module == "stock":
        sc = report.get("fundamental_scorecard") if isinstance(report.get("fundamental_scorecard"), dict) else {}
        qm = report.get("quant_metrics") if isinstance(report.get("quant_metrics"), dict) else {}
        overall = sc.get("overall_score")
        stability = qm.get("quant_stability_score")
        if isinstance(overall, (int, float)):
            parts.append(f"Cơ bản: {overall:.1f}/100")
        if isinstance(stability, (int, float)):
            parts.append(f"Độ êm giá: {stability:.1f}/100")
        if isinstance(report.get("personal_cashflow"), dict):
            parts.append("Đã gắn dòng tiền cá nhân")
    elif module == "gold":
        order = report.get("order_reality") if isinstance(report.get("order_reality"), dict) else {}
        quant = report.get("quant") if isinstance(report.get("quant"), dict) else {}
        summary = quant.get("summary") if isinstance(quant.get("summary"), dict) else {}
        spread_pct = order.get("spread_pct")
        if isinstance(spread_pct, (int, float)):
            parts.append(f"Chênh lệch mua–bán: {spread_pct:.2f}%")
        prob_loss = summary.get("probability_of_loss_after_spread")
        if isinstance(prob_loss, (int, float)):
            parts.append(f"Xác suất lỗ sau chênh lệch: {prob_loss * 100:.1f}%")
        if isinstance(report.get("personal_cashflow"), dict):
            parts.append("Đã gắn dòng tiền cá nhân")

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
        if not report.get("polymorphic_simulation"):
            return [
                "Cần đạt điều kiện gì để phương án này khả thi và giả định nào ảnh hưởng lớn nhất?",
                "Giải thích cách tính lãi đóng góp, ngưỡng hòa vốn và các dữ liệu còn thiếu trong báo cáo?",
                "Tôi nên chạy phép thử nhỏ như thế nào và ghi nhận chỉ số gì trước khi bỏ thêm vốn?",
            ]
        return [
            "Giải thích kết quả ước tính và điểm hòa vốn của phương án này?",
            "Các rủi ro lớn nhất và giả định ảnh hưởng mạnh nhất là gì?",
            "Tôi nên kiểm chứng phương án này bằng phép thử nhỏ như thế nào?",
        ]
    if module == "stock":
        symbol = str(report.get("symbol") or "mã này").strip().upper()
        has_cf = isinstance(report.get("personal_cashflow"), dict) or bool(report.get("cashflow_checked"))
        if has_cf:
            return [
                f"Với dòng tiền cá nhân hiện tại của tôi, mức tiền dự định mua {symbol} có an toàn không và nên chia đợt thế nào?",
                f"Tóm tắt dễ hiểu các điểm mạnh, điểm yếu và rủi ro giá đáng chú ý nhất của {symbol}?",
                f"Nếu gặp tháng xấu nhất và thu nhập giảm cùng lúc thì quỹ dự phòng của tôi bị ảnh hưởng ra sao?",
            ]
        return [
            f"Tóm tắt dễ hiểu các điểm mạnh, điểm yếu và rủi ro giá đáng chú ý nhất của {symbol}?",
            f"Giải thích ý nghĩa dự phóng 1 tháng tới và các chỉ số tài chính chính của {symbol}?",
            f"Với mức tiền dự định mua {symbol}, tôi cần lưu ý những rủi ro nào trước khi đặt lệnh?",
        ]
    if module == "gold":
        product_name = str(report.get("product_name") or "loại vàng này").strip()
        has_cf = isinstance(report.get("personal_cashflow"), dict) or bool(report.get("cashflow_checked"))
        if has_cf:
            return [
                f"Với dòng tiền cá nhân hiện tại, tôi có nên mua {product_name} với mức tiền này không và nên mua khoảng bao nhiêu chỉ/lượng?",
                f"Chênh lệch mua–bán hiện tại của {product_name} có đang quá rộng không, giá cần tăng bao nhiêu để hòa vốn?",
                f"Nếu giá vàng giảm theo kịch bản xấu nhất hoặc tôi cần tiền đột xuất thì quỹ dự phòng bị ảnh hưởng thế nào?",
            ]
        return [
            f"Chênh lệch mua–bán hôm nay của {product_name} có đang giãn rộng bất thường không?",
            f"Giải thích dễ hiểu xác suất lỗ sau chênh lệch và kịch bản cú sốc kép lịch sử của {product_name}?",
            f"Tôi nên nắm giữ {product_name} bao lâu để hạn chế bị chênh lệch mua–bán ăn mòn lợi nhuận?",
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

    cashflow_section = ""
    raw_cf = context.report.get("personal_cashflow")
    raw_cf_ctx = context.report.get("cashflow_context")
    if isinstance(raw_cf, dict) and raw_cf:
        cf_lines = [
            f"- Thu nhập / tháng: **{_fmt_vnd(raw_cf.get('income'))}**",
            f"- Chi tiêu thiết yếu / tháng: **{_fmt_vnd(raw_cf.get('essential_spending'))}**",
            f"- Chi tiêu linh hoạt / tháng: **{_fmt_vnd(raw_cf.get('non_essential'))}**",
            f"- Trả nợ / tháng: **{_fmt_vnd(raw_cf.get('repay'))}**",
            f"- Thanh khoản sẵn có: **{_fmt_vnd(raw_cf.get('liquidity'))}**",
            f"- Số tiền dự định giải ngân: **{_fmt_vnd(raw_cf.get('invest'))}**",
        ]
        if isinstance(raw_cf_ctx, dict):
            min_months = raw_cf_ctx.get("minimum_reserve_months")
            inc_drop = raw_cf_ctx.get("income_drop_pct")
            exp_inc = raw_cf_ctx.get("expense_increase_pct")
            if min_months is not None:
                cf_lines.append(
                    f"- Giả định kiểm thử: dự phòng tối thiểu **{min_months} tháng**, "
                    f"thu nhập giảm **{inc_drop}%**, chi tiêu tăng **{exp_inc}%**"
                )
        cashflow_section = "\n\n#### Hồ sơ Dòng tiền cá nhân (Personal Cashflow) đang áp dụng:\n" + "\n".join(cf_lines)
    elif isinstance(raw_cf_ctx, dict) and raw_cf_ctx.get("intended_investment_vnd") is not None:
        cashflow_section = (
            "\n\n#### Bối cảnh giải ngân hiện tại:\n"
            f"- Số tiền dự định mua: **{_fmt_vnd(raw_cf_ctx.get('intended_investment_vnd'))}** "
            "(chưa gắn hồ sơ dòng tiền cá nhân 6 chỉ số)"
        )

    sanitized = _sanitize_report_for_prompt(context.report)
    if context.module == "venture":
        # Include all three new core sections before bulky legacy simulations/traces.
        market = sanitized.get("market_reference") or {}
        economics = sanitized.get("economic_analysis") or {}
        decision = sanitized.get("decision_summary") or {}
        experiment = sanitized.get("validation_experiment") or {}
        compact = {
            "verdict": sanitized.get("verdict"),
            "readiness_status": sanitized.get("readiness_status"),
            "decision_summary": {key: decision.get(key) for key in ("current_actionable_decision", "viability_conditions")},
            "market_reference": {"status": market.get("status"), "market_overview": (market.get("market_overview") or [])[:2], "options": (market.get("options") or [])[:3]},
            "economic_analysis": {"production": economics.get("production"), "unit_economics": economics.get("unit_economics"), "cost_lines": [{key: line.get(key) for key in ("label", "value", "status")} for line in (economics.get("cost_lines") or [])]},
            "validation_experiment": {key: experiment.get(key) for key in ("hypothesis", "steps", "duration_days", "budget_basis", "evaluation_criteria")},
            "market_sources": (market.get("sources") or [])[:3],
        }
        sanitized = {**compact, **{key: value for key, value in sanitized.items() if key not in compact}}
    serialized = json.dumps(sanitized, ensure_ascii=False, indent=None if context.module == "venture" else 2)
    if len(serialized) > MAX_CONTEXT_CHARS:
        serialized = (
            serialized[:MAX_CONTEXT_CHARS]
            + "\n... [Nội dung JSON chi tiết đã được rút gọn để vừa cửa sổ ngữ cảnh]"
        )

    return (
        "\n".join(header_lines)
        + cashflow_section
        + "\n\n#### Dữ liệu chi tiết từ báo cáo (JSON):\n```json\n"
        + serialized
        + "\n```"
    )

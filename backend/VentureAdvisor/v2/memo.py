"""Grounded V2 Memo Generator with strict Python verification and deterministic template fallback.

Guarantees (Section 8):
- Python computes all numbers and evidence; LLM only phrases existing report facts.
- Understands `needs_clarification`, `unit_economics_only`, `scenario_ready`, `out_of_scope`, and `scam_alert_status`.
- Explicitly separates confirmed inputs from assumptions and missing data.
- Rejects unverified LLM numbers, leaked Monte Carlo/P05/P50/P90 jargon, or wrong-industry leaks (e.g. xưởng may/thời trang)
  and falls back deterministically.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import httpx
from dotenv import load_dotenv

from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.summarize import DEEPSEEK_API_URL, DEEPSEEK_MODEL

from ..llm_intake import _clean_str_list, _clean_text, _extract_json_object, parse_vn_amount_to_vnd, strip_vn_accents
from .schemas import VentureV2Memo, VentureV2Report

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

logger = logging.getLogger("backend.VentureAdvisor.v2.memo")

V2_MEMO_DISCLAIMER_VI = (
    "Nhận xét chỉ tổng hợp từ dữ liệu bạn đã cung cấp, tham chiếu có nguồn và phép tính tất định trong báo cáo V2; "
    "không phải cam kết lợi nhuận hay tư vấn pháp lý."
)

V2_MEMO_SYSTEM_PROMPT = """Bạn là trợ lý diễn giải báo cáo Venture Advisor V2 của ScamShield bằng tiếng Việt dễ hiểu.

QUY TẮC BẮT BUỘC:
1. CHỈ sử dụng các con số, trạng thái và bằng chứng có sẵn trong JSON báo cáo đầu vào. TUYỆT ĐỐI KHÔNG tự tạo số liệu, giả định hay kết luận ngoài báo cáo.
2. Phân biệt rõ: thông tin người dùng đã xác nhận/nêu, dữ liệu tham chiếu có nguồn, giả định kịch bản và thông tin còn thiếu (`Chưa biết`).
3. Tôn trọng tuyệt đối `readiness_status`:
   - `needs_clarification`: nhấn mạnh chưa đủ dữ liệu để tính tài chính, nêu ngắn gọn cần bổ sung gì trước.
   - `unit_economics_only`: chỉ nói về kinh tế từng đơn (và hòa vốn nếu có), KHÔNG khẳng định lợi nhuận tháng.
   - `out_of_scope`: giải thích phương án nằm ngoài phạm vi bán lẻ V2, không ép số liệu ngành khác.
   - `scenario_ready`: tóm tắt kinh tế từng đơn, hòa vốn, dòng tiền theo kỳ và 3 kịch bản (bán chậm / cơ sở / bán tốt).
4. Nếu `scam_alert_status == "blocked"`, chỉ tập trung vào bằng chứng cảnh báo và bước tự bảo vệ; ngân sách thử nghiệm = 0 ₫.
5. TUYỆT ĐỐI KHÔNG dùng các cụm: Monte Carlo, P05, P50, P90, VaR, CVaR, xác suất lỗ, điểm rủi ro tổng hợp, xưởng may, thời trang (trừ khi sản phẩm thật sự là thời trang).

Trả về DUY NHẤT 1 JSON object hợp lệ:
{
  "headline": "1 câu tóm tắt ngắn tối đa 28 từ",
  "key_findings": ["ý 1", "ý 2", "ý 3"],
  "confirmed_vs_assumed_note": "1-2 câu nêu rõ phần nào đã xác nhận và phần nào là giả định/tham chiếu",
  "missing_data_note": "1 câu nêu dữ liệu còn thiếu (hoặc null nếu đã đủ)",
  "next_verification_steps": ["bước 1", "bước 2", "bước 3"],
  "cashflow_note": "1-2 câu về dòng tiền / quỹ dự phòng sinh hoạt (hoặc null)"
}"""

_BANNED_V2_JARGON_RE = re.compile(
    r"\b(?:monte\s*carlo|p05|p50|p90|cvar|var\s*95|xac\s*suat\s*lo|diem\s*rui\s*ro)\b",
    re.IGNORECASE,
)

_WRONG_INDUSTRY_TERMS = (
    "xuong may",
    "thoi trang pho thong",
    "lech size",
    "fashion_tiktok_shopee",
)


def _fmt_vnd(amount: Optional[float]) -> str:
    if amount is None:
        return "chưa xác định"
    return f"{int(round(amount)):,}".replace(",", ".") + " ₫"


def _collect_allowed_numbers(obj: Any, bucket: Set[float]) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        bucket.add(float(obj))
        bucket.add(float(round(obj)))
        bucket.add(abs(float(obj)))
        bucket.add(abs(float(round(obj))))
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _collect_allowed_numbers(v, bucket)
    elif isinstance(obj, list):
        for item in obj:
            _collect_allowed_numbers(item, bucket)


def _extract_mentioned_numbers(text: str) -> List[float]:
    found: List[float] = []
    ascii_t = strip_vn_accents(text)
    # Parse VN currency expressions (e.g., "45k", "5tr", "45.000 d", "1.500.000 vnd")
    for m in re.finditer(r"(?<!\w)(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k|nghin|ngan))\b", ascii_t):
        val = parse_vn_amount_to_vnd(m.group(1))
        if val is not None:
            found.append(val)
    # Parse formatted thousands numbers (e.g., "45.000", "1.500.000")
    for m in re.finditer(r"(?<!\w)(\d{1,3}(?:\.\d{3})+)(?!\w)", ascii_t):
        try:
            found.append(float(m.group(1).replace(".", "")))
        except ValueError:
            pass
    # Parse percentages
    for m in re.finditer(r"(?<!\w)(\d+(?:[.,]\d+)?)\s*%", ascii_t):
        try:
            found.append(float(m.group(1).replace(",", ".")))
        except ValueError:
            pass
    return found


def verify_v2_memo_grounding(
    raw_memo: Dict[str, Any],
    report: VentureV2Report,
) -> tuple[bool, str]:
    """Verify LLM-generated V2 memo does not leak banned jargon, wrong industry, or ungrounded numbers."""
    parts: List[str] = []
    for key in ("headline", "confirmed_vs_assumed_note", "missing_data_note", "cashflow_note"):
        val = raw_memo.get(key)
        if isinstance(val, str):
            parts.append(val)
    for key in ("key_findings", "next_verification_steps"):
        val = raw_memo.get(key)
        if isinstance(val, list):
            parts.extend(str(x) for x in val if isinstance(x, str))

    combined = " ".join(parts)
    if not combined.strip():
        return False, "empty_memo"

    ascii_combined = strip_vn_accents(combined)
    if _BANNED_V2_JARGON_RE.search(ascii_combined):
        return False, "leaked_v1_montecarlo_jargon"

    idea_ascii = strip_vn_accents(
        f"{report.profile.idea_text} {report.profile.product.category.value or ''} {report.profile.product.specific_item.value or ''}"
    )
    for term in _WRONG_INDUSTRY_TERMS:
        if term in ascii_combined and term not in idea_ascii:
            return False, f"leaked_wrong_industry_term:{term}"

    # Verify mentioned currency/percentage numbers appear in report JSON (or small structural constants 0, 1, 2, 3, 100)
    allowed: Set[float] = {0.0, 1.0, 2.0, 3.0, 100.0}
    _collect_allowed_numbers(report.model_dump(exclude={"ai_memo"}), allowed)
    # Also allow rounded percentages/thousands derived from allowed values
    expanded_allowed = set(allowed)
    for val in list(allowed):
        expanded_allowed.add(round(val, 1))
        expanded_allowed.add(round(val))

    for num in _extract_mentioned_numbers(combined):
        matched = any(
            abs(num - ref) <= max(1.0, abs(ref) * 0.015)
            for ref in expanded_allowed
        )
        if not matched:
            return False, f"ungrounded_number:{num}"

    return True, "ok"


def build_deterministic_v2_memo(
    report: VentureV2Report,
    *,
    verification_status: str = "verified_against_report",
) -> VentureV2Memo:
    """100% deterministic, strictly grounded V2 memo built directly from Python report facts."""
    p = report.profile
    prod = p.product.specific_item.value or p.product.category.value or "phương án bán lẻ"

    if report.scam_alert_status == "blocked":
        return VentureV2Memo(
            headline=f"Cảnh báo dấu hiệu lừa đảo: {report.scam_screening.scheme_label}",
            key_findings=[
                report.scam_screening.trap_mechanism_explanation or report.scam_screening.scheme_label,
                (
                    "Bằng chứng từ mô tả gốc: " + "; ".join(f'"{q}"' for q in report.scam_screening.evidence_quotes[:2])
                    if report.scam_screening.evidence_quotes
                    else "Phát hiện quy tắc chặn tự động dấu hiệu bẫy tài chính."
                ),
                "Ngân sách thử nghiệm bị khóa về 0 ₫; hệ thống không dựng kịch bản lợi nhuận cho mô hình này.",
            ],
            confirmed_vs_assumed_note="Cảnh báo được kích hoạt trực tiếp từ câu mô tả gốc của bạn bằng quy tắc sàng lọc Python.",
            missing_data_note=None,
            next_verification_steps=report.scam_screening.protection_steps[:3],
            cashflow_note="Bảo toàn 100% vốn hiện có, tuyệt đối không chuyển tiền cọc hoặc nạp tiền mở khóa.",
            disclaimer=V2_MEMO_DISCLAIMER_VI,
            memo_source="deterministic_template",
            verification_status=verification_status,  # type: ignore[arg-type]
        )

    if report.readiness_status == "out_of_scope":
        reason = report.out_of_scope_info.reason if report.out_of_scope_info else report.readiness_summary
        guidance = report.out_of_scope_info.guidance if report.out_of_scope_info else "Chọn đúng phân hệ hoặc luồng cũ V1 nếu phù hợp."
        return VentureV2Memo(
            headline="Phương án hiện nằm ngoài phạm vi bán lẻ V2",
            key_findings=[
                reason,
                "Hệ thống không âm thầm fallback sang ngành thời trang hay tạo số ước tính thiếu căn cứ.",
                guidance,
            ],
            confirmed_vs_assumed_note="Phân loại phạm vi dựa trực tiếp trên mô tả bạn cung cấp; chưa chạy bất kỳ giả định tài chính nào.",
            missing_data_note="Cần chọn đúng loại mô hình nếu bạn thực sự bán lẻ hàng hóa vật lý.",
            next_verification_steps=[item.action for item in report.verification_checklist[:3]],
            cashflow_note=None,
            disclaimer=V2_MEMO_DISCLAIMER_VI,
            memo_source="deterministic_template",
            verification_status=verification_status,  # type: ignore[arg-type]
        )

    if report.readiness_status == "needs_clarification":
        missing_str = "; ".join(report.missing_for_unit_economics[:3]) or "giá nhập, giá bán và kênh bán"
        return VentureV2Memo(
            headline=f"Cần bổ sung dữ liệu nền trước khi tính tài chính cho '{prod}'",
            key_findings=[
                report.readiness_summary,
                f"Các dữ liệu cốt lõi còn thiếu: {missing_str}.",
                "Mọi mục bạn chưa nêu được giữ ở trạng thái 'Chưa biết', không quy đổi về 0 ₫ hay dùng benchmark ngành khác.",
            ],
            confirmed_vs_assumed_note=(
                f"Đã ghi nhận sản phẩm '{p.product.category.value or 'chưa rõ'}', "
                f"nguồn nhập '{p.sourcing.source_channel.value or 'chưa rõ'}', "
                f"kênh bán '{p.sales_channel.primary_channel.value or 'chưa rõ'}'."
            ),
            missing_data_note=f"Còn thiếu để tính từng đơn: {missing_str}.",
            next_verification_steps=[item.action for item in report.verification_checklist[:3]]
            or [q.prompt for q in report.clarification_questions[:3]],
            cashflow_note="Chưa có căn cứ dòng tiền vì chưa đủ số liệu đầu vào cơ bản.",
            disclaimer=V2_MEMO_DISCLAIMER_VI,
            memo_source="deterministic_template",
            verification_status=verification_status,  # type: ignore[arg-type]
        )

    ue = report.unit_economics
    be = report.breakeven
    if report.readiness_status == "unit_economics_only" and ue is not None:
        missing_scen = "; ".join(report.missing_for_scenarios[:3])
        findings = [
            f"Lãi đóng góp tạm tính: {_fmt_vnd(ue.contribution_margin_per_unit_vnd)}/đơn ({ue.contribution_margin_pct:.1f}% giá bán {_fmt_vnd(ue.selling_price_vnd)}).",
            (
                be.note
                if be is not None
                else "Chưa tính được ngưỡng hòa vốn tháng do thiếu chi phí cố định."
            ),
            f"Chưa khẳng định lợi nhuận tháng vì còn thiếu: {missing_scen}.",
        ]
        return VentureV2Memo(
            headline=f"Đủ tính từng đơn cho '{prod}': lãi đóng góp {_fmt_vnd(ue.contribution_margin_per_unit_vnd)}/đơn",
            key_findings=findings,
            confirmed_vs_assumed_note=(
                "Kết quả từng đơn dựa trên giá nhập, giá bán và kênh bán bạn xác nhận"
                + (
                    "; lưu ý còn khoản chi phí biến đổi chưa biết nên mức lãi trên là trần tạm tính."
                    if ue.is_upper_bound_due_to_unknown_costs
                    else "."
                )
            ),
            missing_data_note=f"Còn thiếu để dựng kịch bản và dòng tiền: {missing_scen}.",
            next_verification_steps=[item.action for item in report.verification_checklist[:3]],
            cashflow_note=(
                report.trial_budget.note if report.trial_budget is not None else None
            ),
            disclaimer=V2_MEMO_DISCLAIMER_VI,
            memo_source="deterministic_template",
            verification_status=verification_status,  # type: ignore[arg-type]
        )

    # scenario_ready
    base_scen = next((s for s in report.scenarios if s.scenario_id == "base"), None)
    slow_scen = next((s for s in report.scenarios if s.scenario_id == "slow"), None)
    findings = []
    if ue is not None:
        findings.append(
            f"Lãi đóng góp mỗi đơn: {_fmt_vnd(ue.contribution_margin_per_unit_vnd)}/đơn trên giá bán {_fmt_vnd(ue.selling_price_vnd)} (giá vốn đưa về {_fmt_vnd(ue.landed_unit_cost_vnd)})."
        )
    if base_scen is not None:
        findings.append(
            f"Kịch bản cơ sở ({base_scen.horizon_months} tháng): lợi nhuận hoạt động {_fmt_vnd(base_scen.total_operating_profit_vnd)}, tiền mặt cuối kỳ {_fmt_vnd(base_scen.ending_cash_vnd)}, vốn nằm trong tồn kho {_fmt_vnd(base_scen.ending_inventory_value_vnd)}."
        )
    if base_scen is not None and base_scen.profitable_but_cash_constrained:
        findings.append(
            "Cảnh báo dòng tiền: Lợi nhuận hoạt động dương nhưng bị thiếu tiền mặt xoay vòng nhập lô tiếp theo."
        )
    elif slow_scen is not None:
        findings.append(
            f"Kịch bản bán chậm ({slow_scen.horizon_months} tháng): lợi nhuận hoạt động {_fmt_vnd(slow_scen.total_operating_profit_vnd)}, tiền mặt cuối kỳ {_fmt_vnd(slow_scen.ending_cash_vnd)}."
        )

    if report.personal_cashflow_stress and report.personal_cashflow_stress.get("cashflow_provided"):
        runway = report.personal_cashflow_stress.get("post_invest_runway_months")
        cf_note = f"Đối chiếu dòng tiền cá nhân: sau khi trích vốn dự kiến còn {runway} tháng quỹ dự phòng sinh hoạt."
    elif report.trial_budget is not None:
        cf_note = report.trial_budget.note
    else:
        cf_note = "Chưa gắn hồ sơ dòng tiền cá nhân để kiểm tra quỹ dự phòng sinh hoạt."

    missing_note = (
        "Một số chi phí biến đổi còn 'Chưa biết' (không tự coi bằng 0): " + "; ".join(ue.unknown_cost_items[:3])
        if ue is not None and ue.unknown_cost_items
        else None
    )

    return VentureV2Memo(
        headline=(
            f"Kịch bản cơ sở {base_scen.horizon_months} tháng cho '{prod}': LN hoạt động {_fmt_vnd(base_scen.total_operating_profit_vnd)}"
            if base_scen is not None
            else f"Đã hoàn tất phân tích V2 cho '{prod}'"
        ),
        key_findings=findings[:3],
        confirmed_vs_assumed_note=(
            "Các con số giá vốn, giá bán, sản lượng cơ sở lấy từ dữ liệu bạn cung cấp; "
            "kịch bản bán chậm/bán tốt và các tham số có gắn nhãn giả định/tham chiếu được tách rõ trong phần Nguồn & Giới hạn."
        ),
        missing_data_note=missing_note,
        next_verification_steps=[item.action for item in report.verification_checklist[:3]],
        cashflow_note=cf_note,
        disclaimer=V2_MEMO_DISCLAIMER_VI,
        memo_source="deterministic_template",
        verification_status=verification_status,  # type: ignore[arg-type]
    )


class VentureV2MemoGenerator:
    """Grounded V2 Memo Generator (existing gpt-6-luna -> deepseek-flash -> verified deterministic fallback)."""

    def __init__(
        self,
        *,
        openai_api_key: Optional[str] = None,
        primary_model: str = OCR_DEFAULT_MODEL,
        primary_base_url: str = OCR_API_BASE_URL,
        primary_timeout: float = 45.0,
        reasoning_effort: Optional[str] = "low",
        deepseek_api_key: Optional[str] = None,
        fallback_model: str = DEEPSEEK_MODEL,
        fallback_url: str = DEEPSEEK_API_URL,
        fallback_timeout: float = 30.0,
        temperature: float = 0.1,
    ) -> None:
        self.openai_api_key = openai_api_key if openai_api_key is not None else os.getenv("OPENAI_API_KEY")
        self.primary_model = primary_model
        self.primary_api_url = f"{primary_base_url.rstrip('/')}/chat/completions"
        self.primary_timeout = primary_timeout
        self.reasoning_effort = reasoning_effort

        self.deepseek_api_key = deepseek_api_key if deepseek_api_key is not None else os.getenv("LLM_API_KEY")
        self.fallback_model = fallback_model
        self.fallback_api_url = fallback_url
        self.fallback_timeout = fallback_timeout
        self.temperature = temperature

    async def _post_memo_json(
        self,
        *,
        url: str,
        api_key: str,
        model: str,
        user_content: str,
        timeout: float,
        reasoning_effort: Optional[str],
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": V2_MEMO_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
        }
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        if "error" in data:
            raise RuntimeError(f"V2 Memo LLM error ({model}): {data['error']}")
        content = data["choices"][0]["message"]["content"]
        parsed = _extract_json_object(content if isinstance(content, str) else str(content))
        if parsed is None:
            raise ValueError(f"V2 Memo LLM ({model}) returned invalid JSON")
        return parsed

    async def generate_memo(self, report: VentureV2Report) -> VentureV2Memo:
        compact_facts = report.model_dump(exclude={"ai_memo"})
        user_content = (
            "Hãy diễn giải báo cáo Venture Advisor V2 sau theo đúng JSON schema (tuyệt đối không thêm số liệu hay kết luận ngoài JSON):\n"
            + json.dumps(compact_facts, ensure_ascii=False, separators=(",", ":"))
        )

        raw: Optional[Dict[str, Any]] = None
        source: str = "deterministic_template"

        if self.openai_api_key:
            try:
                raw = await self._post_memo_json(
                    url=self.primary_api_url,
                    api_key=self.openai_api_key,
                    model=self.primary_model,
                    user_content=user_content,
                    timeout=self.primary_timeout,
                    reasoning_effort=self.reasoning_effort,
                )
                source = "llm_primary_gpt"
            except Exception as exc:
                logger.warning("V2 Memo primary LLM failed (%s); trying DeepSeek fallback.", exc)

        if raw is None and self.deepseek_api_key:
            try:
                raw = await self._post_memo_json(
                    url=self.fallback_api_url,
                    api_key=self.deepseek_api_key,
                    model=self.fallback_model,
                    user_content=user_content,
                    timeout=self.fallback_timeout,
                    reasoning_effort=None,
                )
                source = "llm_fallback_deepseek"
            except Exception as exc:
                logger.warning("V2 Memo fallback LLM failed (%s); using deterministic template.", exc)

        if raw is not None:
            ok, reason = verify_v2_memo_grounding(raw, report)
            if ok:
                fallback = build_deterministic_v2_memo(report)
                return VentureV2Memo(
                    headline=_clean_text(raw.get("headline"), fallback=fallback.headline),
                    key_findings=_clean_str_list(raw.get("key_findings"), max_items=4) or fallback.key_findings,
                    confirmed_vs_assumed_note=_clean_text(
                        raw.get("confirmed_vs_assumed_note"),
                        fallback=fallback.confirmed_vs_assumed_note,
                    ),
                    missing_data_note=_clean_text(raw.get("missing_data_note")) or fallback.missing_data_note,
                    next_verification_steps=_clean_str_list(raw.get("next_verification_steps"), max_items=4)
                    or fallback.next_verification_steps,
                    cashflow_note=_clean_text(raw.get("cashflow_note")) or fallback.cashflow_note,
                    disclaimer=V2_MEMO_DISCLAIMER_VI,
                    memo_source=source,  # type: ignore[arg-type]
                    verification_status="verified_against_report",
                )
            logger.warning("V2 Memo LLM output rejected by grounding check (%s); falling back to deterministic template.", reason)
            return build_deterministic_v2_memo(
                report,
                verification_status="fallback_due_to_unverified_llm",
            )

        return build_deterministic_v2_memo(report, verification_status="verified_against_report")

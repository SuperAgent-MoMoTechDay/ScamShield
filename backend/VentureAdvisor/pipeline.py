"""Layer 5 — Unified Neuro-Symbolic Pipeline, Deterministic Playbook & Optional Devil's Advocate Memo.

Kiến trúc 1-Call Nhanh + Endpoint Memo Phụ (đã xác nhận):
    - `analyze_other_investment(...)`: Chỉ gọi LLM đúng 1 lần ở Layer 1 (`llm_intake.py`),
      sau đó chạy 100% Python/NumPy ở Layer 2-3-4-5 (`<15ms`), trừ khi Layer 1 phát hiện
      có `counterparty_name` cần xác minh qua Tier 2 WebSearch.
    - `VentureDevilAdvocateMemoGenerator`: Endpoint/chế độ phụ gọi LLM lần 2 (`gpt-6-luna` chính
      + `deepseek-flash` fallback + deterministic fallback) để viết bài phản biện "Luật Sư Của Quỷ"
      chuyên sâu dựa trên 100% số liệu Điểm Gãy & Monte Carlo vừa tính.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import httpx
from dotenv import load_dotenv

from backend.DataContract.data_contracts import PersonalCashflow
from backend.FraudDetection.rules.common import TriggeredRule
from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.summarize import DEEPSEEK_API_URL, DEEPSEEK_MODEL
from backend.web_search import WebSearch

from .llm_intake import (
    SCAM_SCHEME_LABELS_VI,
    VentureIntakeLLMClient,
    VentureIntakeResult,
    _clean_str_list,
    _clean_text,
    _extract_json_object,
    run_venture_intake,
)
from .market_intelligence import (
    fetch_live_market_signals,
    get_category_benchmark,
    impute_missing_parameters,
)
from .rules import (
    DEFAULT_STUDENT_MIN_RESERVE_MONTHS,
    evaluate_venture_rules,
    stress_test_student_cashflow,
)
from .simulators import (
    DEFAULT_N_SIMULATIONS,
    build_opportunity_cost_matrix,
    run_polymorphic_simulation,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger("backend.VentureAdvisor.pipeline")

VALID_VERDICTS = (
    "SCAM_BLOCK",
    "HIGH_RISK_AVOID",
    "CAUTION_MICRO_TEST",
    "VIABLE_WITH_GUARDRAILS",
)

VALID_MEMO_STANCES = ("AVOID_SCAM", "AVOID", "CAUTIOUS", "CONSTRUCTIVE")

STANDARD_VENTURE_DISCLAIMER_VI = (
    "Kết quả được ước tính từ nhiều tình huống kinh doanh, số liệu tham khảo và thông tin thu nhập, chi tiêu đã cung cấp "
    "nhằm quản trị rủi ro cho sinh viên, không phải cam kết lợi nhuận hay tư vấn pháp lý chính thức."
)

DEVIL_ADVOCATE_MEMO_PROMPT = """Bạn là Chuyên gia Phản Biện Rủi Ro ("Luật Sư Của Quỷ" — Devil's Advocate) của ScamShield dành cho sinh viên Việt Nam.
Nhiệm vụ: Đọc JSON kết quả đã được Python/NumPy tính toán sẵn (Monte Carlo, Điểm Gãy Breaking Points, Cashflow Stress-Test, Luật cảnh báo OTH-*) và viết bản phản biện sắc bén, thẳng thắn, thực chiến bằng tiếng Việt.

QUY TẮC BẮT BUỘC:
- Người đọc chưa học tài chính. Viết như đang giải thích cho một người mới bắt đầu bán hàng. Mỗi câu tối đa 20 từ, mỗi ý tối đa 2 câu.
- Không dùng từ kịch bản, chen chúc, biên, ngách, vốn khóa, cashflow. Dùng cách nói bán chậm, nhiều quán cạnh tranh, tiền mua hàng hoặc thiết bị, thu nhập và chi tiêu.
- Phần nhận xét chính tập trung việc có thể bán được không, chi phí nào dễ bỏ sót và cần làm gì trước khi chi tiền. Tránh nhồi nhiều con số vào một câu.
- Không đưa phân vị, ngưỡng 95%, mức lỗ trung bình 5% hay điểm cạnh tranh dạng 81/100 vào nhận xét chính. Các số liệu thống kê đã có ở bảng chi tiết.
- Nếu thiếu thu nhập và chi tiêu, nói rõ chưa kiểm tra được tiền sinh hoạt còn lại. Không khẳng định người dùng chắc chắn có đủ tiền dự phòng.
- Trong các giá trị văn bản trả cho người dùng, tuyệt đối không dùng PersonalCashflow, CVaR, VaR, P05, P50, P90, Monte Carlo, tên trường JSON hay mã trạng thái nội bộ.
- Diễn giải tương ứng bằng thông tin thu nhập và chi tiêu, mức lỗ trung bình trong 5% tình huống xấu nhất, mức lỗ tại ngưỡng 95% tình huống, trường hợp bất lợi, trường hợp ở giữa, trường hợp thuận lợi và mô phỏng nhiều tình huống.
- Viết rõ tiền còn lại sau giá vốn, tiền dành cho kinh doanh, mức độ cạnh tranh. Tránh cách nói biên gộp, vốn khóa, điểm chen chúc.
- Giữ nguyên các con số và ý nghĩa thống kê. Không gọi mức lỗ tại ngưỡng 95% là mức lỗ tối đa. Các khóa JSON và mã stance_badge vẫn tuân theo cấu trúc bên dưới.
1. CHỈ sử dụng các con số, Điểm Gãy, cảnh báo và trích dẫn có sẵn trong JSON đầu vào. TUYỆT ĐỐI KHÔNG tự tính lại, KHÔNG bịa số liệu mới, KHÔNG chiều lòng người dùng (chống Sycophancy Bias).
2. Nếu `verdict == "SCAM_BLOCK"`: `stance_badge` BẮT BUỘC là `"AVOID_SCAM"`, tập trung vạch trần cơ chế bẫy lừa đảo từ `forensic_analysis` và khẳng định ngân sách thử nghiệm = 0 ₫.
3. Nếu `verdict == "HIGH_RISK_AVOID"`: `stance_badge` KHÔNG được là `"CONSTRUCTIVE"`.
4. Cực kỳ súc tích, thực tế, gắn thẳng số liệu thật (VNĐ, %, điểm gãy):
   - `headline`: 1 câu ngắn tối đa 25 từ.
   - `devil_advocate_critique`: đúng 3 luận điểm phản biện đắt giá nhất (mỗi ý tối đa 32 từ).
   - `survival_conditions`: đúng 3 điều kiện bắt buộc phải đạt được trước khi bỏ tiền (mỗi ý tối đa 30 từ).
   - `cashflow_verdict_note`: 1–2 câu về việc giữ riêng tiền ăn, tiền trọ và các khoản cần trả. Không nhắc thống kê xác suất.
   - `next_48h_action`: 1 hành động cụ thể nhất sinh viên cần làm ngay trong 48 giờ tới (0 ₫ rủi ro).

CHỈ TRẢ VỀ DUY NHẤT 1 JSON OBJECT (không markdown, không văn bản ngoài JSON):
{
  "stance_badge": "AVOID_SCAM" | "AVOID" | "CAUTIOUS" | "CONSTRUCTIVE",
  "headline": "...",
  "devil_advocate_critique": ["...", "...", "..."],
  "survival_conditions": ["...", "...", "..."],
  "cashflow_verdict_note": "...",
  "next_48h_action": "..."
}"""


def _fmt_vnd(amount: float) -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + " ₫"


def compute_risk_score_and_verdict(
    intake: VentureIntakeResult,
    rules: List[TriggeredRule],
    benchmark: Optional[Dict[str, Any]],
    market_signals: Dict[str, Any],
    sim_result: Optional[Dict[str, Any]],
    cashflow_stress: Dict[str, Any],
) -> Tuple[int, str]:
    """Compute deterministic 0-100 risk score and final verdict."""
    if intake.is_scam_blocked:
        score = max(92, min(100, int(round(intake.scam_probability * 100))))
        return score, "SCAM_BLOCK"

    score = 18.0
    if benchmark:
        crowding = float(benchmark.get("crowding_score", 60))
        score += max(0.0, (crowding - 40.0) * 0.25)

    if sim_result:
        mc = sim_result.get("monte_carlo_summary") or {}
        prob_loss = float(mc.get("prob_loss_pct", 0.0))
        score += prob_loss * 0.42
        if float(mc.get("p50_net_profit_vnd", 0.0)) < 0:
            score += 10.0

    # Add weight for triggered rules
    for r in rules:
        if r.severity == "high":
            score += 14.0
        elif r.severity == "medium":
            score += 6.0
        else:
            score += 2.0

    # Gray-zone scam signal bump
    if intake.is_scam_warning:
        score += 15.0

    final_score = int(max(5, min(98, round(score))))

    cp_ver = market_signals.get("counterparty_verification")
    cp_high_alert = isinstance(cp_ver, dict) and cp_ver.get("scam_alert_level") == "high"
    cf_insufficient = cashflow_stress.get("status") == "insufficient_liquidity"

    if cp_high_alert or cf_insufficient or final_score >= 72:
        verdict = "HIGH_RISK_AVOID"
    elif final_score >= 42:
        verdict = "CAUTION_MICRO_TEST"
    else:
        verdict = "VIABLE_WITH_GUARDRAILS"

    return final_score, verdict


def _build_kill_criteria(
    archetype: Optional[str],
    sim_result: Optional[Dict[str, Any]],
) -> str:
    bp = (sim_result or {}).get("breaking_points") or {}
    if archetype == "INVENTORY_RESALE":
        min_p = bp.get("min_viable_selling_price_vnd")
        max_ret = bp.get("max_tolerable_return_rate_pct")
        parts: List[str] = []
        if min_p is not None:
            parts.append(f"giá bán thực tế không giữ được trên ngưỡng gãy {_fmt_vnd(float(min_p))}")
        if max_ret is not None:
            parts.append(f"tỷ lệ hoàn đơn vượt {float(max_ret):.1f}%")
        if parts:
            return "Dừng nhập thêm hàng ngay nếu sau 14 ngày " + " hoặc ".join(parts) + "."
    elif archetype == "MICRO_OFFLINE_FNB":
        daily = bp.get("daily_breakeven_cups_or_orders")
        liq = bp.get("liquidation_loss_if_exit_2m_vnd")
        if daily is not None:
            liq_note = f" (tránh kéo dài để không vượt mức lỗ thanh lý {_fmt_vnd(float(liq))})" if liq is not None else ""
            return f"Cắt lỗ dừng thuê chỗ ngay nếu sau 21 ngày trung bình bán dưới {float(daily):.1f} ly-suất/ngày{liq_note}."
    elif archetype == "CREATOR_AFFILIATE":
        min_views = bp.get("min_monthly_views_for_parttime_parity")
        min_cr = bp.get("min_conversion_rate_pct_for_parttime_parity")
        return (
            f"Dừng chi thêm tiền mua mẫu/đạo cụ nếu sau 30 video nghiêm túc kênh không đạt tối thiểu "
            f"~{int(min_views or 50000):,} lượt xem/tháng hoặc tỷ lệ chuyển đổi dưới {float(min_cr or 1.5):.2f}%."
        ).replace(",", ".")
    elif archetype == "PASSIVE_POOL_CRYPTO":
        max_dd = bp.get("max_drawdown_p95_pct")
        var95 = bp.get("var_95_drawdown_loss_vnd")
        return (
            f"Kích hoạt nguyên tắc bảo vệ vốn (không nạp thêm gỡ lỗ) nếu khoản đầu tư sụt giảm vượt "
            f"{min(25.0, float(max_dd or 20.0)):.0f}% hoặc lỗ vượt ngưỡng {_fmt_vnd(float(var95 or 0))}."
        )
    elif archetype == "TOOL_SKILL_INVEST":
        jobs = bp.get("payback_jobs_count")
        min_m = bp.get("min_monthly_jobs_for_6m_payback")
        return (
            f"Không nâng cấp thêm thiết bị/khóa học nâng cao nếu trong 60 ngày đầu không chốt được tối thiểu "
            f"{max(1, round(float(min_m or 2.0)))} job thật/tháng (cần tổng cộng {int(jobs or 10)} job để hoàn vốn)."
        )

    return "Dừng mở rộng ngay nếu sau 14–30 ngày thử nghiệm dòng tiền thực tế âm so với ngưỡng hòa vốn đã tính."


def build_validation_playbook(
    intake: VentureIntakeResult,
    verdict: str,
    capital_vnd: float,
    sim_result: Optional[Dict[str, Any]],
    benchmark: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Assemble deterministic 48h field-check playbook & hard budget guardrails."""
    if verdict == "SCAM_BLOCK":
        scheme_label = SCAM_SCHEME_LABELS_VI.get(intake.scam_scheme_type, "Mô hình lừa đảo tài chính")
        return {
            "is_enabled": False,
            "max_test_budget_vnd": 0,
            "capital_preserved_vnd": int(round(max(capital_vnd, 0.0))),
            "scam_block_reason": intake.trap_mechanism_explanation or scheme_label,
            "evidence_quotes": list(intake.evidence_quotes),
            "field_check_steps": [
                "Bước 1 (Khóa ví 100%): Tuyệt đối KHÔNG chuyển khoản tiền cọc, phí kích hoạt, tiền nạp đơn hàng hay vay app theo hướng dẫn.",
                "Bước 2 (Ngắt liên lạc & lưu bằng chứng): Chụp màn hình đoạn chat, số tài khoản ngân hàng, đường link app/web và rời khỏi các nhóm Telegram/Zalo dụ dỗ.",
                "Bước 3 (Kiểm chứng chính thống): Tra cứu cảnh báo trên Cổng thông tin Bộ Công An / Cục Cạnh tranh & Bảo vệ người tiêu dùng nếu đã lỡ chuyển tiền."
            ],
            "hidden_cost_warnings": list(intake.hidden_cost_warnings),
            "kill_criteria": "NGẮT MẠCH NGAY LẬP TỨC — Không thử nghiệm dù chỉ 100.000 ₫ vì các kịch bản lừa đảo thường cố tình cho rút lãi nhỏ ban đầu để dẫn dụ nạp số tiền lớn hơn.",
        }

    # Cap test budget: <=10% for gray-zone scam warning or HIGH_RISK_AVOID; 15% otherwise
    if intake.is_scam_warning or verdict == "HIGH_RISK_AVOID":
        cap_ratio = 0.10
    else:
        cap_ratio = 0.15

    max_test_budget = int(round(max(capital_vnd, 0.0) * cap_ratio))
    capital_preserved = int(round(max(capital_vnd - max_test_budget, 0.0)))

    # Merge Layer 1 custom_field_checks with Tier 1 curated field_check_templates
    steps: List[str] = []
    for item in intake.custom_field_checks:
        if item and item not in steps:
            steps.append(item)
    for tmpl in (benchmark or {}).get("field_check_templates") or []:
        if len(steps) >= 3:
            break
        if tmpl and tmpl not in steps:
            steps.append(tmpl)

    # Combine hidden cost warnings from LLM + Tier 1 market notes
    hidden_warnings: List[str] = []
    for w in intake.hidden_cost_warnings:
        if w and w not in hidden_warnings:
            hidden_warnings.append(w)
    for note in (benchmark or {}).get("market_notes") or []:
        if len(hidden_warnings) >= 4:
            break
        if note and note not in hidden_warnings:
            hidden_warnings.append(note)

    return {
        "is_enabled": True,
        "test_budget_cap_pct": int(round(cap_ratio * 100)),
        "max_test_budget_vnd": max_test_budget,
        "capital_preserved_vnd": capital_preserved,
        "field_check_steps": steps[:3],
        "hidden_cost_warnings": hidden_warnings[:4],
        "kill_criteria": _build_kill_criteria(intake.archetype, sim_result),
    }


def build_ecosystem_links(
    intake: VentureIntakeResult,
    verdict: str,
) -> Dict[str, Optional[str]]:
    """Map venture context to other ScamShield modules (Contract Checker, StockAdvisor, GoldInfo)."""
    recommended_contract_checker: Optional[str] = None
    if intake.is_partnership_or_rental:
        if intake.archetype == "MICRO_OFFLINE_FNB":
            recommended_contract_checker = "rental_contract"
        else:
            recommended_contract_checker = "investment_contract"
    elif intake.scam_scheme_type == "SCAM_TASK_CTV":
        recommended_contract_checker = "employment_contract"
    elif intake.scam_scheme_type in {"SCAM_PONZI_HIGH_YIELD", "SCAM_MLM_PYRAMID", "SCAM_FAKE_FRANCHISE_COURSE"}:
        recommended_contract_checker = "investment_contract"

    return {
        "recommended_contract_checker": recommended_contract_checker,
        "recommended_stock_comparison_url": "/api/stock/universe",
        "recommended_gold_comparison_url": "/api/gold/quant",
        "recommended_memo_url": "/api/market/other/memo" if verdict != "SCAM_BLOCK" else "/api/market/other/memo",
    }


# ---------------------------------------------------------------------------
# Optional Layer 5 Deep AI Devil's Advocate Memo Generator
# ---------------------------------------------------------------------------


def _build_deterministic_fallback_memo(analysis: Dict[str, Any]) -> Dict[str, Any]:
    """100% deterministic fallback memo when LLM providers are unavailable."""
    verdict = str(analysis.get("verdict") or "CAUTION_MICRO_TEST")
    cls = analysis.get("ml_classification") or {}
    sim = analysis.get("polymorphic_simulation") or {}
    mc = sim.get("monte_carlo_summary") or {}
    cf = analysis.get("cashflow_stress_test") or {}
    playbook = analysis.get("validation_playbook") or {}
    rules = analysis.get("triggered_rules") or []
    forensic = analysis.get("forensic_analysis") or {}

    if verdict == "SCAM_BLOCK":
        trap = forensic.get("trap_mechanism_explanation") or cls.get("scam_scheme_label") or "Mô hình có dấu hiệu lừa đảo tài chính."
        quotes = forensic.get("evidence_quotes") or []
        critique = [
            f"Hệ thống phát hiện dấu hiệu lừa đảo với mức rủi ro ước tính {float(cls.get('scam_probability', 0.95)) * 100:.0f}%.",
            str(trap),
            (
                f"Bằng chứng câu chữ trực tiếp: {'; '.join(quotes[:2])}."
                if quotes
                else "Ngân sách thử nghiệm bị khóa cứng về 0 ₫ để bảo toàn 100% vốn cho sinh viên."
            ),
        ]
        return {
            "stance_badge": "AVOID_SCAM",
            "headline": f"CẢNH BÁO ĐỎ: Ngắt mạch ngay — {cls.get('scam_scheme_label') or 'Dấu hiệu lừa đảo'}",
            "devil_advocate_critique": critique,
            "survival_conditions": [
                "Tuyệt đối không chuyển khoản đặt cọc, nạp tiền hoàn đơn hay đóng phí kích hoạt.",
                "Không vay app tín dụng hoặc mượn bạn bè để tham gia bất kỳ cam kết 'bao lỗ' nào.",
                "Kiểm tra chéo giấy phép doanh nghiệp và lưu lại bằng chứng nếu đã tương tác.",
            ],
            "cashflow_verdict_note": f"Khóa bảo toàn 100% số vốn {_fmt_vnd(float(playbook.get('capital_preserved_vnd', 0)))} khỏi bẫy lừa đảo.",
            "next_48h_action": "Chặn liên hệ, thoát khỏi nhóm mời chào và không chuyển bất kỳ khoản tiền thử nghiệm nào.",
            "disclaimer": STANDARD_VENTURE_DISCLAIMER_VI,
            "memo_source": "deterministic_fallback",
        }

    stance = "AVOID" if verdict == "HIGH_RISK_AVOID" else ("CAUTIOUS" if verdict == "CAUTION_MICRO_TEST" else "CONSTRUCTIVE")
    prob_loss = float(mc.get("prob_loss_pct", 0.0))
    var95 = float(mc.get("mc_var_95_loss_vnd", 0.0))
    p50 = float(mc.get("p50_net_profit_vnd", 0.0))
    horizon = int(mc.get("horizon_months", 3))

    critique: List[str] = [
        f"Qua 2.000 tình huống kinh doanh ({horizon} tháng), xác suất lỗ vốn là {prob_loss:.1f}%, lợi nhuận ở trường hợp giữa {_fmt_vnd(p50)} và mức lỗ tại ngưỡng 95% tình huống là {_fmt_vnd(var95)}."
    ]
    for r in rules[:2]:
        title = str(r.get("title") or "").strip()
        if title:
            critique.append(title)
    while len(critique) < 3:
        critique.append("Cần kiểm chứng nhu cầu thực tế bằng chi phí 0 ₫ trước khi cam kết vốn cố định.")

    steps = playbook.get("field_check_steps") or []
    survival = [str(s) for s in steps[:2]]
    kill = str(playbook.get("kill_criteria") or "")
    if kill:
        survival.append(kill)
    while len(survival) < 3:
        survival.append(f"Giới hạn ngân sách thử nghiệm tối đa {_fmt_vnd(float(playbook.get('max_test_budget_vnd', 0)))}.")

    runway = cf.get("post_invest_runway_months")
    if runway is not None:
        cf_note = (
            f"Sau khi trích vốn, quỹ dự phòng sinh hoạt còn {float(runway):.2f} tháng "
            f"và mức lỗ tại ngưỡng 95% tình huống là {_fmt_vnd(var95)}."
        )
    else:
        cf_note = (
            f"Chưa có thông tin thu nhập và chi tiêu cá nhân; mức lỗ tại ngưỡng 95% tình huống ước tính {_fmt_vnd(var95)} — "
            "hãy đảm bảo luôn giữ tối thiểu 2 tháng tiền trọ & sinh hoạt riêng biệt."
        )

    return {
        "stance_badge": stance,
        "headline": f"Xác suất lỗ {prob_loss:.1f}%, giới hạn test tối đa {_fmt_vnd(float(playbook.get('max_test_budget_vnd', 0)))}",
        "devil_advocate_critique": critique[:3],
        "survival_conditions": survival[:3],
        "cashflow_verdict_note": cf_note,
        "next_48h_action": steps[0] if steps else "Thực hiện khảo sát thực địa 48 giờ với ngân sách 0 ₫ trước khi chi tiền.",
        "disclaimer": STANDARD_VENTURE_DISCLAIMER_VI,
        "memo_source": "deterministic_fallback",
    }


def _normalize_devil_advocate_memo(
    raw: Dict[str, Any],
    analysis: Dict[str, Any],
    *,
    memo_source: str,
) -> Dict[str, Any]:
    fallback = _build_deterministic_fallback_memo(analysis)
    verdict = str(analysis.get("verdict") or "CAUTION_MICRO_TEST")

    stance = str(raw.get("stance_badge") or "").strip().upper()
    if stance not in VALID_MEMO_STANCES:
        stance = fallback["stance_badge"]

    # Guardrail: prevent LLM sycophancy overriding hard verdicts
    if verdict == "SCAM_BLOCK":
        stance = "AVOID_SCAM"
    elif verdict == "HIGH_RISK_AVOID" and stance == "CONSTRUCTIVE":
        stance = "AVOID"
    elif verdict == "CAUTION_MICRO_TEST" and stance == "CONSTRUCTIVE":
        stance = "CAUTIOUS"

    headline = _clean_text(raw.get("headline"), fallback=fallback["headline"])
    critique = _clean_str_list(raw.get("devil_advocate_critique"), max_items=3) or fallback["devil_advocate_critique"]
    survival = _clean_str_list(raw.get("survival_conditions"), max_items=3) or fallback["survival_conditions"]
    cf_note = _clean_text(raw.get("cashflow_verdict_note"), fallback=fallback["cashflow_verdict_note"])
    next_48h = _clean_text(raw.get("next_48h_action"), fallback=fallback["next_48h_action"])

    return {
        "stance_badge": stance,
        "headline": headline,
        "devil_advocate_critique": critique,
        "survival_conditions": survival,
        "cashflow_verdict_note": cf_note,
        "next_48h_action": next_48h,
        "disclaimer": STANDARD_VENTURE_DISCLAIMER_VI,
        "memo_source": memo_source,
    }


class VentureDevilAdvocateMemoGenerator:
    """Optional Layer 5 deep Devil's Advocate Memo (gpt-6-luna primary -> deepseek-flash -> deterministic fallback)."""

    def __init__(
        self,
        *,
        openai_api_key: Optional[str] = None,
        primary_model: str = OCR_DEFAULT_MODEL,
        primary_base_url: str = OCR_API_BASE_URL,
        primary_timeout: float = 60.0,
        reasoning_effort: Optional[str] = "low",
        deepseek_api_key: Optional[str] = None,
        fallback_model: str = DEEPSEEK_MODEL,
        fallback_url: str = DEEPSEEK_API_URL,
        fallback_timeout: float = 35.0,
        temperature: float = 0.2,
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
                {"role": "system", "content": DEVIL_ADVOCATE_MEMO_PROMPT},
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
            err = data["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"Memo LLM error ({model}): {msg}")

        content = data["choices"][0]["message"]["content"]
        parsed = _extract_json_object(content if isinstance(content, str) else str(content))
        if parsed is None:
            raise ValueError(f"Memo LLM ({model}) did not return valid JSON")
        return parsed

    async def generate_memo(self, analysis: Dict[str, Any]) -> Dict[str, Any]:
        compact_facts = {
            "verdict": analysis.get("verdict"),
            "risk_score": analysis.get("risk_score"),
            "ml_classification": analysis.get("ml_classification"),
            "forensic_analysis": analysis.get("forensic_analysis"),
            "market_intelligence": analysis.get("market_intelligence"),
            "polymorphic_simulation": analysis.get("polymorphic_simulation"),
            "opportunity_cost_comparison": analysis.get("opportunity_cost_comparison"),
            "cashflow_stress_test": analysis.get("cashflow_stress_test"),
            "triggered_rules": analysis.get("triggered_rules"),
            "validation_playbook": analysis.get("validation_playbook"),
        }
        user_content = (
            "Dưới đây là JSON kết quả định lượng đã tính xong. Hãy viết bản phản biện Devil's Advocate đúng schema:\n"
            + json.dumps(compact_facts, ensure_ascii=False, separators=(",", ":"))
        )

        if self.openai_api_key:
            try:
                parsed = await self._post_memo_json(
                    url=self.primary_api_url,
                    api_key=self.openai_api_key,
                    model=self.primary_model,
                    user_content=user_content,
                    timeout=self.primary_timeout,
                    reasoning_effort=self.reasoning_effort,
                )
                return _normalize_devil_advocate_memo(parsed, analysis, memo_source="llm_primary_gpt")
            except Exception as exc:
                logger.warning("Devil's Advocate Memo primary LLM failed (%s); trying DeepSeek fallback.", exc)

        if self.deepseek_api_key:
            try:
                parsed = await self._post_memo_json(
                    url=self.fallback_api_url,
                    api_key=self.deepseek_api_key,
                    model=self.fallback_model,
                    user_content=user_content,
                    timeout=self.fallback_timeout,
                    reasoning_effort=None,
                )
                return _normalize_devil_advocate_memo(parsed, analysis, memo_source="llm_fallback_deepseek")
            except Exception as exc:
                logger.warning("Devil's Advocate Memo DeepSeek fallback failed (%s); using deterministic memo.", exc)

        return _build_deterministic_fallback_memo(analysis)


# ---------------------------------------------------------------------------
# Main 5-Layer Async Orchestrator
# ---------------------------------------------------------------------------


async def analyze_other_investment(
    *,
    idea_text: str,
    capital_vnd: float,
    weekly_hours: float = 15.0,
    user_overrides: Optional[Dict[str, Any]] = None,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    include_web_signals: bool = True,
    enable_market_web_search: bool = False,
    include_ai_memo: bool = False,
    minimum_reserve_months: int = DEFAULT_STUDENT_MIN_RESERVE_MONTHS,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
    llm_client: Optional[VentureIntakeLLMClient] = None,
    web_search: Optional[WebSearch] = None,
    memo_generator: Optional[VentureDevilAdvocateMemoGenerator] = None,
) -> Dict[str, Any]:
    """Run full 5-Layer Neuro-Symbolic VentureAdvisor pipeline for a student idea."""
    # --- LAYER 1: Structured LLM Intake + Hard Python Guardrails ---
    intake = await run_venture_intake(
        idea_text=idea_text,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        llm_client=llm_client,
    )

    # --- CIRCUIT BREAKER: SCAM_BLOCK ---
    if intake.is_scam_blocked:
        # Optional quick counterparty check only if explicit company name was found
        market_signals = await fetch_live_market_signals(
            sub_category_label=None,
            counterparty_name=intake.counterparty_name,
            web_search=web_search,
            include_web_signals=include_web_signals,
            enable_market_web_search=False,
        )
        cashflow_stress = stress_test_student_cashflow(
            capital_vnd=capital_vnd,
            sim_result=None,
            personal_cashflow=personal_cashflow,
            minimum_reserve_months=minimum_reserve_months,
        )
        rules = evaluate_venture_rules(
            intake=intake,
            benchmark=None,
            market_signals=market_signals,
            sim_result=None,
            cashflow_stress=cashflow_stress,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
        )
        risk_score, verdict = compute_risk_score_and_verdict(
            intake=intake,
            rules=rules,
            benchmark=None,
            market_signals=market_signals,
            sim_result=None,
            cashflow_stress=cashflow_stress,
        )
        playbook = build_validation_playbook(
            intake=intake,
            verdict=verdict,
            capital_vnd=capital_vnd,
            sim_result=None,
            benchmark=None,
        )
        response: Dict[str, Any] = {
            "verdict": verdict,
            "risk_score": risk_score,
            "ml_classification": intake.to_classification_dict(sub_category_label=None),
            "forensic_analysis": intake.to_forensic_dict(),
            "market_intelligence": {
                "data_tier_used": market_signals["data_tier_used"],
                "lifecycle_status": "BLOCKED_SCAM_PATTERN",
                "crowding_score": None,
                "benchmark_ranges": None,
                "assumed_parameters": [],
                "live_signals": {
                    "counterparty_verification": market_signals["counterparty_verification"],
                    "live_market_summary": None,
                    "market_notes": [
                        "Ngắt mạch mô phỏng tài chính vì phát hiện cấu trúc lừa đảo/đa cấp/bẫy tài chính."
                    ],
                },
            },
            "polymorphic_simulation": None,
            "opportunity_cost_comparison": [],
            "cashflow_stress_test": cashflow_stress,
            "triggered_rules": [r.to_dict() for r in rules],
            "validation_playbook": playbook,
            "ecosystem_links": build_ecosystem_links(intake, verdict),
            "ai_memo": None,
        }
        if include_ai_memo:
            gen = memo_generator if memo_generator is not None else VentureDevilAdvocateMemoGenerator()
            response["ai_memo"] = await gen.generate_memo(response)
        return response

    # --- LAYER 2: Tier 1 Curated Benchmarks + Slot Imputation + Conditional Tier 2 WebSearch ---
    archetype = intake.archetype or "INVENTORY_RESALE"
    benchmark = get_category_benchmark(intake.sub_category_id, archetype)
    resolved_params, assumed_parameters = impute_missing_parameters(
        user_overrides=user_overrides,
        extracted_slots=intake.extracted_financial_slots,
        benchmark=benchmark,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
    )
    market_signals = await fetch_live_market_signals(
        sub_category_label=benchmark.get("sub_category_label"),
        counterparty_name=intake.counterparty_name,
        web_search=web_search,
        include_web_signals=include_web_signals,
        enable_market_web_search=enable_market_web_search,
    )

    # --- LAYER 3: Polymorphic Economic & Monte Carlo Engine (2,000 NumPy Paths) ---
    sim_result = run_polymorphic_simulation(
        archetype=archetype,
        params=resolved_params,
        benchmark=benchmark,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        n_simulations=n_simulations,
        seed=seed,
    )
    opportunity_cost = build_opportunity_cost_matrix(
        sim_result=sim_result,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        archetype=archetype,
    )

    # --- LAYER 4: Student Cashflow Stress-Test & Quantitative Rules (`OTH-*`) ---
    cashflow_stress = stress_test_student_cashflow(
        capital_vnd=capital_vnd,
        sim_result=sim_result,
        personal_cashflow=personal_cashflow,
        minimum_reserve_months=minimum_reserve_months,
    )
    rules = evaluate_venture_rules(
        intake=intake,
        benchmark=benchmark,
        market_signals=market_signals,
        sim_result=sim_result,
        cashflow_stress=cashflow_stress,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
    )

    # --- LAYER 5: Verdict, Playbook, Ecosystem Links & Optional AI Memo ---
    risk_score, verdict = compute_risk_score_and_verdict(
        intake=intake,
        rules=rules,
        benchmark=benchmark,
        market_signals=market_signals,
        sim_result=sim_result,
        cashflow_stress=cashflow_stress,
    )
    playbook = build_validation_playbook(
        intake=intake,
        verdict=verdict,
        capital_vnd=capital_vnd,
        sim_result=sim_result,
        benchmark=benchmark,
    )

    response = {
        "verdict": verdict,
        "risk_score": risk_score,
        "ml_classification": intake.to_classification_dict(
            sub_category_label=benchmark.get("sub_category_label")
        ),
        "forensic_analysis": intake.to_forensic_dict(),
        "market_intelligence": {
            "data_tier_used": market_signals["data_tier_used"],
            "lifecycle_status": benchmark.get("lifecycle_status"),
            "crowding_score": benchmark.get("crowding_score"),
            "min_viable_capex_vnd": benchmark.get("min_viable_capex_vnd"),
            "benchmark_ranges": benchmark.get("benchmark_ranges"),
            "resolved_parameters": resolved_params,
            "assumed_parameters": assumed_parameters,
            "live_signals": {
                "counterparty_verification": market_signals["counterparty_verification"],
                "live_market_summary": market_signals["live_market_summary"],
                "market_notes": benchmark.get("market_notes") or [],
            },
        },
        "polymorphic_simulation": sim_result,
        "opportunity_cost_comparison": opportunity_cost,
        "cashflow_stress_test": cashflow_stress,
        "triggered_rules": [r.to_dict() for r in rules],
        "validation_playbook": playbook,
        "ecosystem_links": build_ecosystem_links(intake, verdict),
        "ai_memo": None,
    }

    if include_ai_memo:
        gen = memo_generator if memo_generator is not None else VentureDevilAdvocateMemoGenerator()
        response["ai_memo"] = await gen.generate_memo(response)

    return response

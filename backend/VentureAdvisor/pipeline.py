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

import asyncio
import copy
import hashlib
import json
import logging
import os
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple, Union
from uuid import uuid4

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
    needs_semantic_reintake,
    rescreen_intake_with_updates,
    run_venture_intake,
    fallback_local_intake,
    strip_vn_accents,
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
from .seven_step_engine import (
    apply_inputs_and_clarifications,
    add_market_guidance,
    build_clarification_questions,
    build_decision_and_experiment,
    compute_traceable_economics,
    evaluate_resource_fit,
    resolve_market_references,
    should_defer_search_for_clarification,
)
from .simulators import (
    DEFAULT_N_SIMULATIONS,
    build_opportunity_cost_matrix,
    run_polymorphic_simulation,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger("backend.VentureAdvisor.pipeline")

# Server-side TTL LRU cache for Layer 1 intake results keyed by normalized idea_text.
# Avoids re-calling LLM intake when the user only changes numbers or submits structured answers.
_INTAKE_CACHE_TTL_S = 1800.0
_INTAKE_CACHE_MAX_SIZE = 256
_VENTURE_INTAKE_CACHE: "OrderedDict[str, Tuple[float, VentureIntakeResult]]" = OrderedDict()

# Guard timeouts per external dependency (seconds) so slow upstreams never hang indefinitely.
_DEFAULT_CASHFLOW_TIMEOUT_S = 12.0
_DEFAULT_MARKET_SEARCH_TIMEOUT_S = 45.0
_DEFAULT_COUNTERPARTY_TIMEOUT_S = 30.0
_DEFAULT_MEMO_TIMEOUT_S = 60.0
VENTURE_REQUEST_TIMEOUT_S = 100.0
_DEFAULT_INTAKE_BUDGET_S = 35.0


def clear_venture_intake_cache() -> None:
    _VENTURE_INTAKE_CACHE.clear()


def _intake_cache_key(idea_text: str) -> str:
    norm = " ".join(strip_vn_accents(idea_text or "").strip().lower().split())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _get_cached_intake(cache_key: str) -> Optional[VentureIntakeResult]:
    entry = _VENTURE_INTAKE_CACHE.get(cache_key)
    if entry is None:
        return None
    expires_at, val = entry
    if time.monotonic() > expires_at:
        _VENTURE_INTAKE_CACHE.pop(cache_key, None)
        return None
    _VENTURE_INTAKE_CACHE.move_to_end(cache_key)
    return copy.deepcopy(val)


def _set_cached_intake(cache_key: str, value: VentureIntakeResult) -> None:
    _VENTURE_INTAKE_CACHE[cache_key] = (
        time.monotonic() + _INTAKE_CACHE_TTL_S,
        copy.deepcopy(value),
    )
    _VENTURE_INTAKE_CACHE.move_to_end(cache_key)
    while len(_VENTURE_INTAKE_CACHE) > _INTAKE_CACHE_MAX_SIZE:
        _VENTURE_INTAKE_CACHE.popitem(last=False)

VALID_VERDICTS = (
    "SCAM_BLOCK",
    "HIGH_RISK_AVOID",
    "CAUTION_MICRO_TEST",
    "VIABLE_WITH_GUARDRAILS",
    "INSUFFICIENT_DATA",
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
1. CHỈ sử dụng các con số, điều kiện khả thi, cảnh báo và trích dẫn có sẵn trong JSON đầu vào. TUYỆT ĐỐI KHÔNG tự tính lại, KHÔNG bịa số liệu mới, KHÔNG nhắc tới thời trang/xưởng may nếu sản phẩm không phải thời trang, KHÔNG nhắc 2.000 tình huống hay xác suất lỗ nếu `polymorphic_simulation` là null.
2. Nếu `verdict == "SCAM_BLOCK"`: `stance_badge` BẮT BUỘC là `"AVOID_SCAM"`, tập trung vạch trần cơ chế bẫy lừa đảo từ `forensic_analysis` và khẳng định ngân sách thử nghiệm = 0 ₫.
3. Nếu `verdict == "HIGH_RISK_AVOID"`: `stance_badge` KHÔNG được là `"CONSTRUCTIVE"`. Nếu `verdict == "INSUFFICIENT_DATA"`, nhấn mạnh cần bổ sung số liệu còn thiếu trước khi kết luận lợi nhuận.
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
    *,
    economic_analysis: Optional[Dict[str, Any]] = None,
    resource_fit: Optional[Dict[str, Any]] = None,
) -> Tuple[Optional[int], str]:
    """Compute deterministic verdict and optional 0-100 risk score.

    Does NOT fabricate a risk_score when Monte Carlo / grounded inputs are unavailable.
    """
    if intake.is_scam_blocked:
        score = max(92, min(100, int(round(intake.scam_probability * 100))))
        return score, "SCAM_BLOCK"

    cp_ver = market_signals.get("counterparty_verification")
    cp_high_alert = isinstance(cp_ver, dict) and cp_ver.get("scam_alert_level") == "high"
    cash_status = ((resource_fit or {}).get("cash_fit") or {}).get("status") if resource_fit else cashflow_stress.get("status")
    cf_insufficient = cash_status in {"insufficient_liquidity", "exceeds_capital_ceiling"}

    # When Monte Carlo did NOT run (unknown category / insufficient grounded inputs),
    # do NOT output a synthetic risk_score — derive verdict strictly from deterministic checks.
    if sim_result is None and economic_analysis is not None:
        ue = economic_analysis.get("unit_economics") or {}
        cm = ue.get("contribution_margin_per_unit_vnd")
        after_labor = (economic_analysis.get("production") or {}).get("contribution_after_owner_labor_vnd")
        if after_labor is not None:
            cm = after_labor
        readiness = economic_analysis.get("readiness_status")
        t_status = ((resource_fit or {}).get("time_fit") or {}).get("status")

        if cp_high_alert or cf_insufficient or (cm is not None and float(cm) <= 0):
            return None, "HIGH_RISK_AVOID"
        if readiness in {"insufficient_data", "exploratory_ready"}:
            return None, "CAUTION_MICRO_TEST"
        if (
            intake.is_scam_warning
            or cash_status == "below_minimum_reserve"
            or t_status == "exceeds_time_budget"
            or readiness == "unit_economics_only"
            or bool(ue.get("is_upper_bound_due_to_unknown_costs"))
            or cash_status in {"upfront_unknown", "upfront_partial", "cashflow_not_provided"}
        ):
            return None, "CAUTION_MICRO_TEST"
        return None, "VIABLE_WITH_GUARDRAILS"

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

    for r in rules:
        if r.severity == "high":
            score += 14.0
        elif r.severity == "medium":
            score += 6.0
        else:
            score += 2.0

    if intake.is_scam_warning:
        score += 15.0

    final_score = int(max(5, min(98, round(score))))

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
    *,
    validation_experiment: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assemble deterministic field-check playbook without defaulting to a fixed capital percentage."""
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
            "budget_basis": "Khóa cứng 0 ₫ vì phát hiện dấu hiệu lừa đảo.",
        }

    # Derive trial budget strictly from grounded experiment constraints (NO hardcoded 10%/15% of capital!)
    max_test_budget: Optional[int] = None
    capital_preserved: Optional[int] = None
    budget_basis: Optional[str] = None
    user_capital_ceiling: Optional[int] = int(round(max(capital_vnd, 0.0)))
    safe_cashflow_ceiling: Optional[int] = None
    acceptable_loss_limit: Optional[int] = None
    trial_stage: Optional[str] = None
    methodology_note: Optional[str] = None
    if isinstance(validation_experiment, dict):
        tb = validation_experiment.get("trial_budget_vnd")
        if tb is not None:
            max_test_budget = int(round(max(float(tb), 0.0)))
            capital_preserved = int(round(max(capital_vnd - max_test_budget, 0.0)))
        budget_basis = validation_experiment.get("budget_basis")
        user_capital_ceiling = validation_experiment.get("user_capital_ceiling_vnd", user_capital_ceiling)
        safe_cashflow_ceiling = validation_experiment.get("safe_cashflow_ceiling_vnd")
        acceptable_loss_limit = validation_experiment.get("acceptable_loss_limit_vnd")
        trial_stage = validation_experiment.get("trial_stage")
        methodology_note = validation_experiment.get("methodology_note")

    # Merge Layer 1 custom_field_checks with experiment steps & compatible benchmark templates
    steps: List[str] = []
    for item in intake.custom_field_checks:
        if item and item not in steps:
            steps.append(item)
    for item in (validation_experiment or {}).get("steps") or []:
        if len(steps) >= 3:
            break
        if item and item not in steps:
            steps.append(item)
    for tmpl in (benchmark or {}).get("field_check_templates") or []:
        if len(steps) >= 3:
            break
        if tmpl and tmpl not in steps:
            steps.append(tmpl)

    hidden_warnings: List[str] = []
    for w in intake.hidden_cost_warnings:
        if w and w not in hidden_warnings:
            hidden_warnings.append(w)
    for note in (benchmark or {}).get("market_notes") or []:
        if len(hidden_warnings) >= 4:
            break
        if note and note not in hidden_warnings:
            hidden_warnings.append(note)

    kill_criteria = (
        (validation_experiment or {}).get("evaluation_criteria")
        or _build_kill_criteria(intake.archetype, sim_result)
    )

    return {
        "is_enabled": True,
        "test_budget_cap_pct": None,
        "trial_stage": trial_stage,
        "max_test_budget_vnd": max_test_budget,
        "capital_preserved_vnd": capital_preserved,
        "user_capital_ceiling_vnd": user_capital_ceiling,
        "safe_cashflow_ceiling_vnd": safe_cashflow_ceiling,
        "acceptable_loss_limit_vnd": acceptable_loss_limit,
        "budget_basis": budget_basis,
        "methodology_note": methodology_note,
        "field_check_steps": steps[:3],
        "hidden_cost_warnings": hidden_warnings[:4],
        "kill_criteria": kill_criteria,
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

    stance = (
        "AVOID"
        if verdict == "HIGH_RISK_AVOID"
        else ("CAUTIOUS" if verdict in {"CAUTION_MICRO_TEST", "INSUFFICIENT_DATA"} else "CONSTRUCTIVE")
    )

    # Strictly grounded non-Monte-Carlo branch (when polymorphic_simulation did not run)
    if not mc:
        econ = analysis.get("economic_analysis") or {}
        decision = analysis.get("decision_summary") or {}
        experiment = analysis.get("validation_experiment") or {}
        res_fit = analysis.get("resource_fit") or {}
        clar = analysis.get("clarification") or {}
        ue = econ.get("unit_economics") or {}
        thresholds = econ.get("thresholds") or {}

        critique: List[str] = []
        hi = decision.get("highest_impact_assumption") or {}
        if hi.get("reason"):
            critique.append(f"Giả định ảnh hưởng lớn nhất ({hi.get('label', 'cốt lõi')}): {hi['reason']}")
        if thresholds.get("breakeven_note"):
            critique.append(str(thresholds["breakeven_note"]))
        for r in rules[:2]:
            title = str(r.get("title") or "").strip()
            if title and title not in critique:
                critique.append(title)
        if not critique:
            critique.append(str(econ.get("readiness_summary") or "Chưa đủ dữ liệu nền để khẳng định lợi nhuận tháng."))
        while len(critique) < 3:
            critique.append(
                str(decision.get("pre_capital_measurement") or "Cần kiểm chứng giá nhập thực tế và sức mua bằng phép thử nhỏ trước khi bỏ thêm vốn.")
            )

        survival = [str(c) for c in (decision.get("viability_conditions") or [])[:3]]
        while len(survival) < 3:
            for st in (experiment.get("steps") or playbook.get("field_check_steps") or []):
                if st not in survival:
                    survival.append(str(st))
                if len(survival) >= 3:
                    break
            else:
                survival.append("Hoàn thiện các số liệu còn thiếu và chỉ bỏ thêm vốn khi lãi đóng góp mỗi đơn dương.")

        cash_note = (res_fit.get("cash_fit") or {}).get("note")
        time_note = (res_fit.get("time_fit") or {}).get("note")
        cf_note = " ".join(x for x in (cash_note, time_note) if x) or (
            "Chưa có thông tin thu nhập và chi tiêu cá nhân nên chưa thể kết luận quỹ dự phòng là đủ."
        )

        cm = ue.get("contribution_margin_per_unit_vnd")
        if verdict == "INSUFFICIENT_DATA":
            q_count = len(clar.get("questions") or [])
            headline = (
                f"Chưa đủ dữ liệu tính lợi nhuận — cần bổ sung {q_count} thông tin ưu tiên"
                if q_count > 0
                else "Chưa đủ dữ liệu nền để khẳng định hiệu quả tài chính"
            )
        elif cm is not None:
            headline = f"Lãi đóng góp tạm tính {_fmt_vnd(float(cm))}/đơn — cần đo thực tế trước khi mở rộng"
        else:
            headline = "Cần kiểm chứng số liệu thực tế trước khi cam kết vốn"

        next_action = (
            (experiment.get("steps") or [None])[0]
            or (playbook.get("field_check_steps") or [None])[0]
            or str(decision.get("pre_capital_measurement") or "Thực hiện phép thử nhỏ đo nhu cầu và giá thực tế trước khi bỏ thêm vốn.")
        )
        return {
            "stance_badge": stance,
            "headline": headline,
            "devil_advocate_critique": critique[:3],
            "survival_conditions": survival[:3],
            "cashflow_verdict_note": cf_note,
            "next_48h_action": str(next_action),
            "disclaimer": STANDARD_VENTURE_DISCLAIMER_VI,
            "memo_source": "deterministic_fallback",
        }

    prob_loss = float(mc.get("prob_loss_pct", 0.0))
    var95 = float(mc.get("mc_var_95_loss_vnd", 0.0))
    p50 = float(mc.get("p50_net_profit_vnd", 0.0))
    horizon = int(mc.get("horizon_months", 3))

    critique = [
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
        max_tb = playbook.get("max_test_budget_vnd")
        survival.append(
            f"Giới hạn ngân sách thử nghiệm tối đa {_fmt_vnd(float(max_tb))}."
            if max_tb is not None
            else "Đo nhu cầu thực tế bằng lô thử nhỏ nhất trước khi nhập thêm hàng."
        )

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

    max_tb = playbook.get("max_test_budget_vnd")
    tb_str = f", giới hạn test tối đa {_fmt_vnd(float(max_tb))}" if max_tb is not None else ""
    return {
        "stance_badge": stance,
        "headline": f"Xác suất lỗ {prob_loss:.1f}%{tb_str}",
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

    # Anti-hallucination guard: reject wrong-industry fashion leaks or ungrounded Monte Carlo claims
    combined_raw = " ".join(
        str(x)
        for x in (
            raw.get("headline"),
            raw.get("cashflow_verdict_note"),
            raw.get("next_48h_action"),
            *(raw.get("devil_advocate_critique") or [] if isinstance(raw.get("devil_advocate_critique"), list) else []),
            *(raw.get("survival_conditions") or [] if isinstance(raw.get("survival_conditions"), list) else []),
        )
        if x
    )
    combined_ascii = strip_vn_accents(combined_raw)
    sub_cat = (analysis.get("ml_classification") or {}).get("sub_category_id")
    if sub_cat != "fashion_tiktok_shopee" and any(
        term in combined_ascii for term in ("xuong may", "lech size", "thoi trang pho thong")
    ):
        return fallback
    if not (analysis.get("polymorphic_simulation") or {}).get("monte_carlo_summary") and any(
        term in combined_ascii for term in ("2.000", "2000", "monte carlo", "xac suat lo")
    ):
        return fallback

    stance = str(raw.get("stance_badge") or "").strip().upper()
    if stance not in VALID_MEMO_STANCES:
        stance = fallback["stance_badge"]

    if verdict == "SCAM_BLOCK":
        stance = "AVOID_SCAM"
    elif verdict == "HIGH_RISK_AVOID" and stance == "CONSTRUCTIVE":
        stance = "AVOID"
    elif verdict in {"CAUTION_MICRO_TEST", "INSUFFICIENT_DATA"} and stance == "CONSTRUCTIVE":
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
        self.last_provider_calls = 0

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
            "readiness_status": analysis.get("readiness_status"),
            "ml_classification": analysis.get("ml_classification"),
            "idea_understanding": analysis.get("idea_understanding"),
            "forensic_analysis": analysis.get("forensic_analysis"),
            "market_intelligence": analysis.get("market_intelligence"),
            "economic_analysis": analysis.get("economic_analysis"),
            "resource_fit": analysis.get("resource_fit"),
            "decision_summary": analysis.get("decision_summary"),
            "validation_experiment": analysis.get("validation_experiment"),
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

        self.last_provider_calls = 0
        if self.openai_api_key:
            self.last_provider_calls += 1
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
            self.last_provider_calls += 1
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
    clarification_answers: Optional[List[Dict[str, Any]]] = None,
    previous_market_search_snapshot: Optional[Dict[str, Any]] = None,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    cashflow_resolver: Optional[Callable[[], Awaitable[Tuple[Optional[Dict[str, Any]], str]]]] = None,
    request_id: Optional[str] = None,
    include_web_signals: bool = True,
    enable_market_web_search: bool = False,
    include_ai_memo: bool = False,
    minimum_reserve_months: int = DEFAULT_STUDENT_MIN_RESERVE_MONTHS,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
    llm_client: Optional[VentureIntakeLLMClient] = None,
    web_search: Optional[WebSearch] = None,
    memo_generator: Optional[VentureDevilAdvocateMemoGenerator] = None,
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Run full 7-step VentureAdvisor pipeline with server-side caching, safe concurrency,
    strict anti-scam gate, optional refinements, and traceable economics.
    """
    t_total_start = time.perf_counter()
    req_id = (request_id or "").strip() or uuid4().hex[:16]

    timings_ms: Dict[str, float] = {
        "cashflow_ms": 0.0,
        "intake_primary_ms": 0.0,
        "intake_fallback_ms": 0.0,
        "intake_total_ms": 0.0,
        "clarification_ms": 0.0,
        "search_ms": 0.0,
        "counterparty_ms": 0.0,
        "economics_ms": 0.0,
        "memo_ms": 0.0,
        "total_ms": 0.0,
    }
    provider_calls: Dict[str, int] = {
        "intake_primary": 0,
        "intake_fallback": 0,
        "search": 0,
        "counterparty": 0,
        "memo": 0,
        "total": 0,
    }
    cache_hits: Dict[str, bool] = {
        "intake": False,
        "market_reference": False,
        "memo": False,
    }

    def progress(step: str, state: str, **details: Any) -> None:
        if progress_callback is not None:
            progress_callback({"request_id": req_id, "step": step, "state": state, **details})

    for step in ("intake", "research", "economics", "report"):
        progress(step, "pending")
    progress("intake", "running")

    # --- STEP 1 & 2: Cashflow fetch + Intake (concurrent ONLY when both require async I/O!) ---
    base_cache_key = _intake_cache_key(idea_text)
    semantic_reintake_needed = needs_semantic_reintake(clarification_answers)
    cached_intake = None if semantic_reintake_needed else _get_cached_intake(base_cache_key)

    async def _timed_cashflow() -> Tuple[Optional[Dict[str, Any]], str]:
        if cashflow_resolver is None:
            return None, "none"
        t_cf = time.perf_counter()
        try:
            res_cf = await asyncio.wait_for(
                cashflow_resolver(),
                timeout=_DEFAULT_CASHFLOW_TIMEOUT_S,
            )
            timings_ms["cashflow_ms"] = round((time.perf_counter() - t_cf) * 1000.0, 2)
            return res_cf
        except asyncio.TimeoutError:
            timings_ms["cashflow_ms"] = round((time.perf_counter() - t_cf) * 1000.0, 2)
            logger.warning(
                "VentureAdvisor cashflow fetch timed out after %.1fs (request_id=%s); continuing without saved cashflow.",
                _DEFAULT_CASHFLOW_TIMEOUT_S,
                req_id,
            )
            return None, "none"

    async def _timed_intake() -> VentureIntakeResult:
        if cached_intake is not None:
            cache_hits["intake"] = True
            return cached_intake

        effective_idea = idea_text
        if semantic_reintake_needed and clarification_answers:
            extra_notes = [
                f"{ans.get('field_path')}: {ans.get('value')}"
                for ans in clarification_answers
                if isinstance(ans, dict) and not ans.get("is_unknown") and isinstance(ans.get("value"), str) and ans.get("value").strip()
            ]
            if extra_notes:
                effective_idea = f"{idea_text.strip()}\nThông tin bổ sung: {'; '.join(extra_notes)}"

        t_in = time.perf_counter()
        client = llm_client if llm_client is not None else VentureIntakeLLMClient()
        try:
            res_in = await asyncio.wait_for(run_venture_intake(
                idea_text=effective_idea, capital_vnd=capital_vnd,
                weekly_hours=weekly_hours, llm_client=client,
            ), timeout=_DEFAULT_INTAKE_BUDGET_S)
        except asyncio.TimeoutError:
            res_in = fallback_local_intake(effective_idea, capital_vnd, weekly_hours)
            res_in.intake_provider_calls = int(getattr(client, "last_provider_calls", 0))
            res_in.intake_timings_ms = dict(getattr(client, "last_timings_ms", {}) or {})
            attempted = getattr(client, "last_attempted_providers", [])
            provider_calls["intake_primary"] = int("primary" in attempted)
            provider_calls["intake_fallback"] = int("fallback" in attempted)
        timings_ms["intake_total_ms"] = round((time.perf_counter() - t_in) * 1000.0, 2)
        in_t = res_in.intake_timings_ms or {}
        timings_ms["intake_primary_ms"] = round(float(in_t.get("intake_primary_ms", 0.0)), 2)
        timings_ms["intake_fallback_ms"] = round(float(in_t.get("intake_fallback_ms", 0.0)), 2)

        if res_in.intake_source == "llm_primary_gpt":
            provider_calls["intake_primary"] = 1
        elif res_in.intake_source == "llm_fallback_deepseek":
            provider_calls["intake_primary"] = 1 if timings_ms["intake_primary_ms"] > 0 else 0
            provider_calls["intake_fallback"] = 1
        elif res_in.intake_provider_calls > 0:
            provider_calls["intake_primary"] = max(provider_calls["intake_primary"], int(timings_ms["intake_primary_ms"] > 0))
            provider_calls["intake_fallback"] = max(provider_calls["intake_fallback"], int(timings_ms["intake_fallback_ms"] > 0))

        if not semantic_reintake_needed:
            _set_cached_intake(base_cache_key, res_in)
        return res_in

    if personal_cashflow is None and cashflow_resolver is not None:
        if cached_intake is None:
            (resolved_cf, _), intake = await asyncio.gather(
                _timed_cashflow(),
                _timed_intake(),
            )
        else:
            resolved_cf, _ = await _timed_cashflow()
            intake = await _timed_intake()
        personal_cashflow = resolved_cf
    else:
        intake = await _timed_intake()

    # ALWAYS re-screen deterministic Python anti-scam rules on any follow-up answers / overrides!
    intake = rescreen_intake_with_updates(
        intake,
        clarification_answers=clarification_answers,
        user_overrides=user_overrides,
    )

    understanding, user_params, marked_unknown, answered_history = apply_inputs_and_clarifications(
        intake=intake,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        user_overrides=user_overrides,
        clarification_answers=clarification_answers,
    )

    def _finalize_diagnostics(verdict_out: str, readiness_out: str, search_status_out: str, defer_reason_out: Optional[str] = None) -> Dict[str, Any]:
        provider_calls["total"] = (
            provider_calls["intake_primary"]
            + provider_calls["intake_fallback"]
            + provider_calls["search"]
            + provider_calls["counterparty"]
            + provider_calls["memo"]
        )
        timings_ms["total_ms"] = round((time.perf_counter() - t_total_start) * 1000.0, 2)
        diag = {
            "request_id": req_id,
            "timings_ms": dict(timings_ms),
            "provider_calls": dict(provider_calls),
            "cache_hits": dict(cache_hits),
        }
        logger.info(
            "VentureAdvisor analysis complete request_id=%s verdict=%s readiness=%s search_status=%s defer=%s timings_ms=%s calls=%s cache=%s",
            req_id,
            verdict_out,
            readiness_out,
            search_status_out,
            defer_reason_out or "none",
            timings_ms,
            provider_calls,
            cache_hits,
        )
        return diag

    progress("intake", "completed", cache_hit=cache_hits["intake"], source=intake.intake_source)

    # --- CIRCUIT BREAKER: SCAM_BLOCK (always BEFORE economics & external market search) ---
    if intake.is_scam_blocked:
        progress("research", "skipped", reason="scam_blocked")
        progress("economics", "skipped", reason="scam_blocked")
        progress("report", "running")
        t_cp = time.perf_counter()
        if intake.counterparty_name and include_web_signals and web_search is not None:
            provider_calls["counterparty"] = 1
        try:
            market_signals = await asyncio.wait_for(
                fetch_live_market_signals(
                    sub_category_label=None,
                    counterparty_name=intake.counterparty_name,
                    web_search=web_search,
                    include_web_signals=include_web_signals,
                    enable_market_web_search=False,
                ),
                timeout=_DEFAULT_COUNTERPARTY_TIMEOUT_S,
            )
        except asyncio.TimeoutError:
            market_signals = {
                "counterparty_verification": None,
                "live_market_summary": None,
                "data_tier_used": "TIER1_CURATED_BENCHMARK",
            }
        timings_ms["counterparty_ms"] = round((time.perf_counter() - t_cp) * 1000.0, 2)

        t_ec = time.perf_counter()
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
        clarification = build_clarification_questions(
            intake=intake,
            understanding=understanding,
            user_params=user_params,
            marked_unknown=marked_unknown,
            answered_history=answered_history,
        )
        scam_resource_fit = evaluate_resource_fit(
            economics={"financial_separation": {"upfront_cash_required_vnd": 0.0}, "thresholds": {}},
            cashflow_stress=cashflow_stress,
            user_params=user_params,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
            minimum_reserve_months=minimum_reserve_months,
        )
        decision_summary, validation_experiment = build_decision_and_experiment(
            intake=intake,
            understanding=understanding,
            economics={},
            resource_fit=scam_resource_fit,
            user_params=user_params,
            verdict=verdict,
            capital_vnd=capital_vnd,
            market_reference=None,
            clarification=clarification,
        )
        playbook = build_validation_playbook(
            intake=intake,
            verdict=verdict,
            capital_vnd=capital_vnd,
            sim_result=None,
            benchmark=None,
            validation_experiment=validation_experiment,
        )
        timings_ms["economics_ms"] = round((time.perf_counter() - t_ec) * 1000.0, 2)

        response: Dict[str, Any] = {
            "schema_version": 3,
            "verdict": verdict,
            "risk_score": risk_score,
            "readiness_status": "scam_blocked",
            "readiness_summary": "Đã kích hoạt ngắt mạch do phát hiện dấu hiệu lừa đảo / bẫy tài chính.",
            "ml_classification": intake.to_classification_dict(sub_category_label=None),
            "idea_understanding": understanding,
            "clarification": clarification,
            "forensic_analysis": intake.to_forensic_dict(),
            "market_intelligence": {
                "data_tier_used": market_signals["data_tier_used"],
                "lifecycle_status": "BLOCKED_SCAM_PATTERN",
                "crowding_score": None,
                "benchmark_ranges": None,
                "assumed_parameters": [],
                "external_search_snapshot": None,
                "live_signals": {
                    "counterparty_verification": market_signals["counterparty_verification"],
                    "live_market_summary": None,
                    "market_notes": [
                        "Ngắt mạch mô phỏng tài chính vì phát hiện cấu trúc lừa đảo/đa cấp/bẫy tài chính."
                    ],
                },
            },
            "market_reference": {
                "status": "skipped",
                "reused_from_snapshot": False,
                "request_count": 0,
                "internal_items": [],
                "external_items": [],
                "exploratory_offers": [],
                "rejected_items": [],
                "missing": [],
                "note": "Bỏ qua tra cứu thị trường vì đã chặn ở nhánh kiểm tra lừa đảo.",
            },
            "economic_analysis": None,
            "resource_fit": scam_resource_fit,
            "decision_summary": decision_summary,
            "validation_experiment": validation_experiment,
            "polymorphic_simulation": None,
            "opportunity_cost_comparison": [],
            "cashflow_stress_test": cashflow_stress,
            "triggered_rules": [r.to_dict() for r in rules],
            "validation_playbook": playbook,
            "ecosystem_links": build_ecosystem_links(intake, verdict),
            "ai_memo": None,
        }
        if include_ai_memo:
            t_m = time.perf_counter()
            gen = memo_generator if memo_generator is not None else VentureDevilAdvocateMemoGenerator()
            try:
                response["ai_memo"] = await asyncio.wait_for(
                    gen.generate_memo(response),
                    timeout=min(_DEFAULT_MEMO_TIMEOUT_S, max(0.05, VENTURE_REQUEST_TIMEOUT_S - (time.perf_counter() - t_total_start) - 1)),
                )
            except asyncio.TimeoutError:
                response["ai_memo"] = _build_deterministic_fallback_memo(response)
            timings_ms["memo_ms"] = round((time.perf_counter() - t_m) * 1000.0, 2)
            provider_calls["memo"] = int(getattr(gen, "last_provider_calls", 0))

        response["diagnostics"] = _finalize_diagnostics(verdict, "scam_blocked", "skipped")
        progress("report", "completed")
        return response

    # --- STEP 3: Clarification Questions (1–2 highest-impact unanswered questions) ---
    archetype = intake.archetype or "INVENTORY_RESALE"
    benchmark = get_category_benchmark(
        intake.sub_category_id,
        archetype,
        allow_default_fallback=False,
    )

    t_cl = time.perf_counter()
    clarification = build_clarification_questions(
        intake=intake,
        understanding=understanding,
        user_params=user_params,
        marked_unknown=marked_unknown,
        answered_history=answered_history,
    )
    defer_search, defer_reason = should_defer_search_for_clarification(
        intake=intake,
        understanding=understanding,
        user_params=user_params,
        marked_unknown=marked_unknown,
        benchmark=benchmark,
    )
    timings_ms["clarification_ms"] = round((time.perf_counter() - t_cl) * 1000.0, 2)

    # --- STEP 4: Input Resolution (Defer if scope unclear -> Server Cache -> ONE DeepSeek JSON Search) ---

    progress("research", "running")
    t_srch = time.perf_counter()
    try:
        market_reference = await asyncio.wait_for(
            resolve_market_references(
                intake=intake,
                understanding=understanding,
                user_params=user_params,
                benchmark=benchmark,
                previous_snapshot=previous_market_search_snapshot,
                web_search=web_search,
                include_web_signals=include_web_signals,
                enable_market_web_search=enable_market_web_search,
                marked_unknown=marked_unknown,
                counterparty_name=intake.counterparty_name,
                defer_search_reason=defer_reason if defer_search else None,
            ),
            timeout=_DEFAULT_MARKET_SEARCH_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        market_reference = {
            "scope_fingerprint": None,
            "status": "unavailable",
            "search_mode": "targeted",
            "reused_from_snapshot": False,
            "request_count": 1,
            "internal_items": [],
            "external_items": [],
            "exploratory_offers": [],
            "rejected_items": [],
            "missing": [],
            "verification_summary": {
                "json_valid": False,
                "provider_search_evidenced": False,
                "corroborated_count": 0,
                "unverified_count": 0,
                "calculation_eligible_count": 0,
            },
            "batched_counterparty_verification": None,
            "error": f"Quá thời gian chờ tra cứu thị trường ({int(_DEFAULT_MARKET_SEARCH_TIMEOUT_S)}s).",
            "note": "Nguồn tra cứu thị trường phản hồi quá chậm — tiếp tục phân tích bằng dữ liệu đã có.",
        }
    timings_ms["search_ms"] = round((time.perf_counter() - t_srch) * 1000.0, 2)
    provider_calls["search"] = int(market_reference.get("request_count") or 0)
    cache_hits["market_reference"] = bool(market_reference.get("reused_from_snapshot"))

    market_reference = add_market_guidance(understanding, market_reference)
    search_state = "skipped" if market_reference.get("status") == "skipped" else "error" if market_reference.get("status") == "unavailable" else "completed"
    progress("research", search_state, cache_hit=cache_hits["market_reference"], reason=market_reference.get("note"))

    # Counterparty verification: reuse batched result from Step 4 DeepSeek call when available!
    batched_cp = market_reference.get("batched_counterparty_verification")
    t_cp = time.perf_counter()
    if isinstance(batched_cp, dict):
        market_signals = {
            "counterparty_verification": batched_cp,
            "live_market_summary": None,
            "data_tier_used": "TIER1_CURATED_BENCHMARK + TIER2_LIVE_SIGNAL",
        }
    elif intake.counterparty_name and include_web_signals and web_search is not None and market_reference.get("status") == "skipped":
        provider_calls["counterparty"] = 1
        try:
            market_signals = await asyncio.wait_for(
                fetch_live_market_signals(
                    sub_category_label=benchmark.get("sub_category_label") if benchmark else None,
                    counterparty_name=intake.counterparty_name,
                    web_search=web_search,
                    include_web_signals=include_web_signals,
                    enable_market_web_search=False,
                ),
                timeout=_DEFAULT_COUNTERPARTY_TIMEOUT_S,
            )
        except asyncio.TimeoutError:
            market_signals = {
                "counterparty_verification": None,
                "live_market_summary": None,
                "data_tier_used": "TIER1_CURATED_BENCHMARK",
            }
    else:
        market_signals = {
            "counterparty_verification": None,
            "live_market_summary": None,
            "data_tier_used": "TIER1_CURATED_BENCHMARK",
        }
    timings_ms["counterparty_ms"] = round((time.perf_counter() - t_cp) * 1000.0, 2)

    # --- STEP 5: Traceable Economics, Feasibility Thresholds & Optional Grounded Simulation ---
    progress("economics", "running")
    await asyncio.sleep(0)
    t_ec = time.perf_counter()
    economics = compute_traceable_economics(
        intake=intake,
        understanding=understanding,
        user_params=user_params,
        market_reference=market_reference,
        benchmark=benchmark,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
    )

    sim_result: Optional[Dict[str, Any]] = None
    opportunity_cost: List[Dict[str, Any]] = []
    resolved_params: Dict[str, float] = {}
    assumed_parameters: List[str] = []

    if economics["should_run_monte_carlo"] and benchmark is not None:
        merged_overrides = dict(user_overrides or {})
        for k, entry in user_params.items():
            if k not in {"capital_vnd", "weekly_hours"} and entry.get("value") is not None:
                merged_overrides.setdefault(k, entry["value"])
        resolved_params, assumed_parameters = impute_missing_parameters(
            user_overrides=merged_overrides,
            extracted_slots=intake.extracted_financial_slots,
            benchmark=benchmark,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
        )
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
    else:
        for k, entry in user_params.items():
            if k not in {"capital_vnd", "weekly_hours"} and entry.get("value") is not None:
                resolved_params[k] = float(entry["value"])

    # --- STEP 6: Personal Cashflow & Time Resource Fit + Rules ---
    cashflow_stress = stress_test_student_cashflow(
        capital_vnd=capital_vnd,
        sim_result=sim_result,
        personal_cashflow=personal_cashflow,
        minimum_reserve_months=minimum_reserve_months,
    )
    cashflow_stress["comparison_basis"] = "capital_ceiling_scenario"
    cashflow_stress["capital_ceiling_vnd"] = capital_vnd
    resource_fit = evaluate_resource_fit(
        economics=economics,
        cashflow_stress=cashflow_stress,
        user_params=user_params,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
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
        economic_analysis=economics,
        resource_fit=resource_fit,
    )

    progress("economics", "completed")
    progress("report", "running")
    await asyncio.sleep(0)

    # --- STEP 7: Verdict, Decision Summary, Concrete Experiment & Playbook ---
    risk_score, verdict = compute_risk_score_and_verdict(
        intake=intake,
        rules=rules,
        benchmark=benchmark,
        market_signals=market_signals,
        sim_result=sim_result,
        cashflow_stress=cashflow_stress,
        economic_analysis=economics,
        resource_fit=resource_fit,
    )
    decision_summary, validation_experiment = build_decision_and_experiment(
        intake=intake,
        understanding=understanding,
        economics=economics,
        resource_fit=resource_fit,
        user_params=user_params,
        verdict=verdict,
        capital_vnd=capital_vnd,
        market_reference=market_reference,
        clarification=clarification,
    )
    playbook = build_validation_playbook(
        intake=intake,
        verdict=verdict,
        capital_vnd=capital_vnd,
        sim_result=sim_result,
        benchmark=benchmark,
        validation_experiment=validation_experiment,
    )
    timings_ms["economics_ms"] = round((time.perf_counter() - t_ec) * 1000.0, 2)

    # Determine honest data tier label (NEVER claim VERIFIED when corroboration is absent!)
    ver_summary = market_reference.get("verification_summary") or {}
    has_corroborated = int(ver_summary.get("corroborated_count") or 0) > 0
    has_ext = bool(market_reference.get("external_items"))
    has_offers = bool(market_reference.get("exploratory_offers"))

    if benchmark is not None and (
        market_signals["data_tier_used"] != "TIER1_CURATED_BENCHMARK"
        or has_ext
        or has_offers
    ):
        data_tier_used = "TIER1_CURATED_BENCHMARK + TIER2_LIVE_SIGNAL"
    elif benchmark is not None:
        data_tier_used = "TIER1_CURATED_BENCHMARK"
    elif has_corroborated:
        data_tier_used = "USER_INPUT + CORROBORATED_WEB_REFERENCE"
    elif has_offers and not has_ext:
        data_tier_used = "USER_INPUT + EXPLORATORY_WEB_REFERENCE"
    elif has_ext or has_offers:
        data_tier_used = "USER_INPUT + UNVERIFIED_WEB_REFERENCE"
    elif market_reference.get("internal_items"):
        data_tier_used = "USER_INPUT + INTERNAL_CHANNEL_REFERENCE"
    else:
        data_tier_used = "USER_INPUT_ONLY"

    sub_label = (
        benchmark.get("sub_category_label")
        if benchmark is not None
        else (
            f"Ngoài danh mục mẫu ({(understanding.get('product') or {}).get('value')})"
            if (understanding.get("product") or {}).get("value")
            else "Chưa phân loại nhóm mẫu (unknown)"
        )
    )

    response = {
        "schema_version": 3,
        "verdict": verdict,
        "risk_score": risk_score,
        "readiness_status": economics["readiness_status"],
        "readiness_summary": economics["readiness_summary"],
        "ml_classification": intake.to_classification_dict(sub_category_label=sub_label),
        "idea_understanding": understanding,
        "clarification": clarification,
        "forensic_analysis": intake.to_forensic_dict(),
        "market_intelligence": {
            "data_tier_used": data_tier_used,
            "lifecycle_status": benchmark.get("lifecycle_status") if benchmark else None,
            "crowding_score": benchmark.get("crowding_score") if benchmark else None,
            "min_viable_capex_vnd": benchmark.get("min_viable_capex_vnd") if benchmark else None,
            "benchmark_ranges": benchmark.get("benchmark_ranges") if benchmark else None,
            "resolved_parameters": resolved_params,
            "assumed_parameters": assumed_parameters,
            "external_search_snapshot": market_reference,
            "live_signals": {
                "counterparty_verification": market_signals["counterparty_verification"],
                "live_market_summary": market_signals["live_market_summary"],
                "market_notes": (benchmark.get("market_notes") or []) if benchmark else [],
            },
        },
        "market_reference": market_reference,
        "economic_analysis": economics,
        "resource_fit": resource_fit,
        "decision_summary": decision_summary,
        "validation_experiment": validation_experiment,
        "polymorphic_simulation": sim_result,
        "opportunity_cost_comparison": opportunity_cost,
        "cashflow_stress_test": cashflow_stress,
        "triggered_rules": [r.to_dict() for r in rules],
        "validation_playbook": playbook,
        "ecosystem_links": build_ecosystem_links(intake, verdict),
        "ai_memo": None,
    }

    if include_ai_memo:
        t_m = time.perf_counter()
        gen = memo_generator if memo_generator is not None else VentureDevilAdvocateMemoGenerator()
        try:
            response["ai_memo"] = await asyncio.wait_for(
                gen.generate_memo(response),
                timeout=min(_DEFAULT_MEMO_TIMEOUT_S, max(0.05, VENTURE_REQUEST_TIMEOUT_S - (time.perf_counter() - t_total_start) - 1)),
            )
        except asyncio.TimeoutError:
            response["ai_memo"] = _build_deterministic_fallback_memo(response)
        timings_ms["memo_ms"] = round((time.perf_counter() - t_m) * 1000.0, 2)
        provider_calls["memo"] = int(getattr(gen, "last_provider_calls", 0))

    progress("report", "completed")
    response["diagnostics"] = _finalize_diagnostics(
        verdict,
        str(economics["readiness_status"]),
        str(market_reference.get("status") or "unknown"),
        defer_reason if defer_search else None,
    )
    return response

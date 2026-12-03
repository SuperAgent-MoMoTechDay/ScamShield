"""Layer 4 — Student Cashflow Stress-Test & Quantitative Venture Rule Engine (`OTH-*`).

Tuân thủ chuẩn ScamShield:
    - Trả về danh sách `TriggeredRule` của `backend.FraudDetection.rules.common`
      với `severity` chuẩn hóa (`"low" | "medium" | "high"`).
    - Hỗ trợ an toàn cho sinh viên có `income == 0` hoặc chưa khai báo `PersonalCashflow`
      (không gây `ValueError` chia cho 0).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from backend.DataContract.data_contracts import PersonalCashflow
from backend.FraudDetection.rules.common import TriggeredRule

from .llm_intake import SCAM_SCHEME_LABELS_VI, VentureIntakeResult

DEFAULT_STUDENT_ESSENTIAL_SPENDING_VND = 3_500_000.0
DEFAULT_STUDENT_MIN_RESERVE_MONTHS = 2
PART_TIME_MIN_HOURLY_BENCHMARK_VND = 25_000.0

_SCAM_RULE_ID_MAP: Dict[str, str] = {
    "SCAM_MLM_PYRAMID": "OTH-SCAM01",
    "SCAM_PONZI_HIGH_YIELD": "OTH-SCAM02",
    "SCAM_FAKE_FRANCHISE_COURSE": "OTH-SCAM03",
    "SCAM_TASK_CTV": "OTH-SCAM04",
}


def _extract_cashflow_fields(
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]],
) -> Optional[Dict[str, float]]:
    if personal_cashflow is None:
        return None
    if isinstance(personal_cashflow, PersonalCashflow):
        return {
            "income": float(personal_cashflow.income),
            "essential_spending": float(personal_cashflow.essential_spending),
            "non_essential": float(personal_cashflow.non_essential),
            "repay": float(personal_cashflow.repay),
            "liquidity": float(personal_cashflow.liquidity),
            "invest": float(personal_cashflow.invest),
        }
    if isinstance(personal_cashflow, dict):
        required = ("income", "essential_spending", "non_essential", "repay", "liquidity", "invest")
        if all(k in personal_cashflow and personal_cashflow[k] is not None for k in required):
            return {k: float(personal_cashflow[k]) for k in required}
    return None


def stress_test_student_cashflow(
    capital_vnd: float,
    sim_result: Optional[Dict[str, Any]],
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]],
    *,
    minimum_reserve_months: int = DEFAULT_STUDENT_MIN_RESERVE_MONTHS,
) -> Dict[str, Any]:
    """Run cashflow survival stress-test tailored for students (safely handles income == 0 or None).

    Only emits VaR95 / probabilistic recovery metrics when `sim_result` actually contains
    a Monte Carlo simulation summary. Without simulation, separates the hypothetical
    +15% living expense shock clearly from VaR.
    """
    cf = _extract_cashflow_fields(personal_cashflow)
    mc = (sim_result or {}).get("monte_carlo_summary") or {}
    has_simulation = bool(isinstance(mc, dict) and mc.get("mc_var_95_loss_vnd") is not None)
    var_95_loss = float(mc.get("mc_var_95_loss_vnd", 0.0)) if has_simulation else 0.0
    locked_capital = float(mc.get("locked_capital_vnd", capital_vnd)) if has_simulation else float(capital_vnd)

    if cf is None:
        baseline_essential = DEFAULT_STUDENT_ESSENTIAL_SPENDING_VND
        capital_in_living_months = round(capital_vnd / baseline_essential, 2)
        return {
            "cashflow_provided": False,
            "has_var95_simulation": has_simulation,
            "monthly_essential_outflow_vnd": round(baseline_essential),
            "remaining_liquidity_after_invest_vnd": None,
            "post_invest_runway_months": None,
            "worst_case_runway_months_at_var95": None,
            "recoverable_capital_after_var95_vnd": None,
            "expense_shock_15pct_runway_months": None,
            "expense_shock_note": None,
            "capital_equivalent_living_months": capital_in_living_months,
            "minimum_reserve_months": minimum_reserve_months,
            "status": "cashflow_not_provided",
            "note": (
                f"Chưa có thông tin thu nhập và chi tiêu cá nhân; tạm quy đổi vốn đầu tư tương đương {capital_in_living_months:.1f} tháng "
                f"sinh hoạt cơ bản sinh viên (3,5 triệu ₫/tháng)."
            ),
        }

    essential_outflow = max(cf["essential_spending"] + cf["repay"], 0.0)
    effective_outflow = essential_outflow if essential_outflow > 0 else DEFAULT_STUDENT_ESSENTIAL_SPENDING_VND
    liquidity = cf["liquidity"]
    planned_capital = max(float(capital_vnd), 0.0)

    remaining_after_invest = liquidity - planned_capital
    post_invest_runway = round(max(0.0, remaining_after_invest) / effective_outflow, 2)
    stressed_outflow = effective_outflow * 1.15
    expense_shock_runway = round(max(0.0, remaining_after_invest) / stressed_outflow, 2)

    if has_simulation:
        recoverable_after_var95: Optional[int] = round(
            max(0.0, planned_capital - max(var_95_loss, locked_capital * 0.5))
        )
        extra_overhang_loss = max(0.0, var_95_loss - planned_capital)
        worst_case_cash = max(0.0, remaining_after_invest - extra_overhang_loss)
        worst_case_runway: Optional[float] = round(worst_case_cash / stressed_outflow, 2)
        expense_shock_note: Optional[str] = None
    else:
        recoverable_after_var95 = None
        worst_case_runway = None
        expense_shock_note = (
            "Kịch bản giả định chi phí sinh hoạt thiết yếu tăng 15% (không phải kết quả mô phỏng xác suất hay VaR 95%)."
        )

    if planned_capital > liquidity:
        status = "insufficient_liquidity"
    elif post_invest_runway < float(minimum_reserve_months):
        status = "below_minimum_reserve"
    else:
        status = "within_reserve_limit"

    return {
        "cashflow_provided": True,
        "has_var95_simulation": has_simulation,
        "monthly_income_vnd": round(cf["income"]),
        "monthly_essential_outflow_vnd": round(essential_outflow),
        "liquidity_before_invest_vnd": round(liquidity),
        "remaining_liquidity_after_invest_vnd": round(remaining_after_invest),
        "recoverable_capital_after_var95_vnd": recoverable_after_var95,
        "post_invest_runway_months": post_invest_runway,
        "worst_case_runway_months_at_var95": worst_case_runway,
        "expense_shock_15pct_runway_months": expense_shock_runway,
        "expense_shock_note": expense_shock_note,
        "minimum_reserve_months": minimum_reserve_months,
        "status": status,
    }


def _fmt_vnd(amount: float) -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + " ₫"


def evaluate_venture_rules(
    intake: VentureIntakeResult,
    benchmark: Optional[Dict[str, Any]],
    market_signals: Dict[str, Any],
    sim_result: Optional[Dict[str, Any]],
    cashflow_stress: Dict[str, Any],
    *,
    capital_vnd: float,
    weekly_hours: float,
    economic_analysis: Optional[Dict[str, Any]] = None,
    resource_fit: Optional[Dict[str, Any]] = None,
) -> List[TriggeredRule]:
    """Evaluate deterministic quantitative rules (`OTH-*`) returning standardized `TriggeredRule` list."""
    rules: List[TriggeredRule] = []

    # 1. Hard Scam Rules (OTH-SCAM01..04)
    if intake.is_scam_blocked:
        scheme = intake.scam_scheme_type
        rule_id = _SCAM_RULE_ID_MAP.get(scheme, "OTH-SCAM02")
        scheme_label = SCAM_SCHEME_LABELS_VI.get(scheme, "Mô hình có dấu hiệu lừa đảo / bẫy tài chính")
        quotes_str = "; ".join(f'"{q}"' for q in intake.evidence_quotes[:3])
        detail = intake.trap_mechanism_explanation or scheme_label
        if quotes_str:
            detail = f"{detail} Bằng chứng câu chữ: {quotes_str}."
        rules.append(
            TriggeredRule(
                rule_id=rule_id,
                severity="high",
                title=f"NGẮT MẠCH LỪA ĐẢO: {scheme_label}",
                detail=detail,
                evidence_fields=["predicted_label", "scam_probability", "evidence_quotes"],
            )
        )
        # Still check counterparty alert if verified
        cp_ver = market_signals.get("counterparty_verification")
        if isinstance(cp_ver, dict) and cp_ver.get("scam_alert_level") in {"warning", "high"}:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-VERIFY01",
                    severity="high",
                    title=f"Đối tác '{cp_ver.get('company_name')}' có cảnh báo lừa đảo/phốt trên nguồn công khai",
                    detail=str(cp_ver.get("summary") or "Phát hiện phản ánh tiêu cực từ kết quả xác minh trực tuyến."),
                    evidence_fields=["counterparty_name", "counterparty_verification"],
                )
            )
        return rules

    # 2. Gray-Zone Scam Warning (0.40 <= scam_probability < 0.70)
    if intake.is_scam_warning:
        quotes_str = "; ".join(f'"{q}"' for q in intake.evidence_quotes[:2])
        detail = (
            f"Xác suất rủi ro bẫy tài chính/mô hình mập mờ ở mức {intake.scam_probability * 100:.0f}% (vùng xám 40%–69%). "
            "Cần xác minh pháp lý, hợp đồng và nguồn gốc dòng tiền trước khi bỏ vốn."
        )
        if quotes_str:
            detail += f" Cụm từ cần xác minh kỹ: {quotes_str}."
        rules.append(
            TriggeredRule(
                rule_id="OTH-SCAM-WARN",
                severity="high",
                title="Phát hiện yếu tố mập mờ gần ranh giới lừa đảo — cần xác minh trước khi xuống tiền",
                detail=detail,
                evidence_fields=["scam_probability", "evidence_quotes"],
            )
        )

    # 3. Tier 2 Counterparty Verification Rule (OTH-VERIFY01)
    cp_ver = market_signals.get("counterparty_verification")
    if isinstance(cp_ver, dict):
        alert_lvl = cp_ver.get("scam_alert_level")
        exists_st = cp_ver.get("exists_status")
        cp_name = cp_ver.get("company_name") or intake.counterparty_name or "đối tác"
        if alert_lvl == "high":
            rules.append(
                TriggeredRule(
                    rule_id="OTH-VERIFY01",
                    severity="high",
                    title=f"Cảnh báo đỏ khi xác minh đối tác '{cp_name}'",
                    detail=str(cp_ver.get("summary") or "Có cảnh báo chính thức/báo chí về dấu hiệu lừa đảo hoặc huy động vốn trái phép."),
                    evidence_fields=["counterparty_name", "counterparty_verification"],
                )
            )
        elif alert_lvl == "warning" or exists_st in {"not_found", "inactive", "mismatch"}:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-VERIFY01",
                    severity="medium",
                    title=f"Chưa xác minh được tính minh bạch của đối tác '{cp_name}' ({exists_st})",
                    detail=str(cp_ver.get("summary") or "Không tìm thấy hồ sơ doanh nghiệp đang hoạt động hoặc có phản ánh tranh chấp."),
                    evidence_fields=["counterparty_name", "counterparty_verification"],
                )
            )

    # 4. Market Crowding Rule (OTH-MKT01)
    if benchmark:
        crowding = int(benchmark.get("crowding_score", 0))
        if crowding >= 75:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-MKT01",
                    severity="medium",
                    title=f"Thị trường đỏ / Cạnh tranh bão hòa (Điểm chen chúc {crowding}/100)",
                    detail=(
                        f"Ngách '{benchmark.get('sub_category_label')}' đang chịu áp lực cạnh tranh giá lớn từ xưởng/người bán cũ; "
                        "biên lợi nhuận thực tế rất dễ bị bào mòn bởi phí sàn và quảng cáo."
                    ),
                    evidence_fields=["crowding_score", "lifecycle_status"],
                )
            )

        min_capex = float(benchmark.get("min_viable_capex_vnd", 0))
        if min_capex > 0 and capital_vnd < min_capex * 0.75:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-ECON02",
                    severity="medium",
                    title=f"Vốn dự kiến ({_fmt_vnd(capital_vnd)}) thấp hơn ngưỡng vận hành tối thiểu của ngách ({_fmt_vnd(min_capex)})",
                    detail="Thiếu đệm vốn xoay vòng rất dễ khiến mô hình gãy dòng tiền ngay khi gặp tháng doanh thu thấp hoặc phát sinh chi phí ngoài dự kiến.",
                    evidence_fields=["capital_vnd", "min_viable_capex_vnd"],
                )
            )

    # 5. Pricing / Unit Economics Mismatch (OTH-MKT02) & Monte Carlo Loss (OTH-ECON01)
    if sim_result:
        unit_econ = sim_result.get("deterministic_unit_economics") or {}
        mc = sim_result.get("monte_carlo_summary") or {}
        bp = sim_result.get("breaking_points") or {}

        if intake.archetype == "INVENTORY_RESALE":
            user_p = float(unit_econ.get("at_user_price_vnd", 0))
            mkt_p50 = float(unit_econ.get("at_market_p50_price_vnd", 0))
            net_user = float(unit_econ.get("real_net_profit_per_unit_vnd", 0))
            net_p50 = float(unit_econ.get("net_profit_at_market_p50_vnd", 0))
            min_price = float(bp.get("min_viable_selling_price_vnd", 0))

            if net_user <= 0:
                rules.append(
                    TriggeredRule(
                        rule_id="OTH-MKT02",
                        severity="high",
                        title=f"Âm lợi nhuận ròng ngay ở giá bán dự kiến ({_fmt_vnd(net_user)}/đơn)",
                        detail=(
                            f"Sau khi trừ phí sàn, Ads/Affiliate và hoàn đơn, điểm gãy hòa vốn tối thiểu là {_fmt_vnd(min_price)}/đơn "
                            f"(cao hơn giá bạn định bán {_fmt_vnd(user_p)})."
                        ),
                        evidence_fields=["expected_price_vnd", "unit_cost_vnd", "min_viable_selling_price_vnd"],
                    )
                )
            elif user_p > mkt_p50 * 1.15 and net_p50 < 0:
                rules.append(
                    TriggeredRule(
                        rule_id="OTH-MKT02",
                        severity="high",
                        title=(
                            f"Định giá dự kiến ({_fmt_vnd(user_p)}) cao hơn trung vị thị trường ({_fmt_vnd(mkt_p50)}), "
                            f"nhưng hạ về trung vị thì âm biên lợi nhuận ({_fmt_vnd(net_p50)}/đơn)"
                        ),
                        detail=f"Điểm gãy giá bán tối thiểu để không lỗ với giá nhập hiện tại là {_fmt_vnd(min_price)}/đơn.",
                        evidence_fields=["expected_price_vnd", "unit_cost_vnd", "min_viable_selling_price_vnd"],
                    )
                )

        prob_loss = float(mc.get("prob_loss_pct", 0.0))
        p50_profit = float(mc.get("p50_net_profit_vnd", 0.0))
        var_95 = float(mc.get("mc_var_95_loss_vnd", 0.0))
        horizon = int(mc.get("horizon_months", 3))

        if prob_loss >= 45.0 or p50_profit < 0:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-ECON01",
                    severity="high",
                    title=f"Xác suất lỗ vốn qua 2.000 kịch bản Monte Carlo rất cao ({prob_loss:.1f}%)",
                    detail=(
                        f"Kịch bản trung vị (P50) trong {horizon} tháng chỉ đạt {_fmt_vnd(p50_profit)}, "
                        f"trong khi mức lỗ kịch bản xấu 5% (VaR 95%) lên tới {_fmt_vnd(var_95)}."
                    ),
                    evidence_fields=["prob_loss_pct", "p50_net_profit_vnd", "mc_var_95_loss_vnd"],
                )
            )
        elif prob_loss >= 30.0:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-ECON01",
                    severity="medium",
                    title=f"Rủi ro lỗ vốn đáng kể qua mô phỏng Monte Carlo ({prob_loss:.1f}%)",
                    detail=(
                        f"Mức lỗ kịch bản xấu 5% (VaR 95%) ước tính {_fmt_vnd(var_95)} trong {horizon} tháng; "
                        "cần khống chế quy mô thử nghiệm trước khi dồn toàn bộ vốn."
                    ),
                    evidence_fields=["prob_loss_pct", "mc_var_95_loss_vnd"],
                )
            )

        # Time opportunity cost (only for active ventures committing >= 10h/week)
        hourly_p50 = float(mc.get("effective_hourly_wage_p50_vnd", 0.0))
        if intake.archetype != "PASSIVE_POOL_CRYPTO" and weekly_hours >= 10.0 and hourly_p50 < PART_TIME_MIN_HOURLY_BENCHMARK_VND:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-TIME01",
                    severity="medium",
                    title=f"Lương quy đổi theo giờ ở kịch bản trung vị ({_fmt_vnd(hourly_p50)}/giờ) thấp hơn đi làm thêm",
                    detail=(
                        f"Với {weekly_hours:.0f} giờ/tuần, đi làm thêm/gia sư sinh viên mang lại ~30.000 ₫/giờ với 0 ₫ rủi ro vốn, "
                        "cao hơn rõ rệt so với lợi nhuận trung vị của phương án này."
                    ),
                    evidence_fields=["weekly_hours", "effective_hourly_wage_p50_vnd"],
                )
            )

    # 5b. Deterministic unit economics & resource fit rules when Monte Carlo did not run
    if not sim_result and isinstance(economic_analysis, dict):
        ue = economic_analysis.get("unit_economics") or {}
        cm = ue.get("contribution_margin_per_unit_vnd")
        min_p = (economic_analysis.get("thresholds") or {}).get("min_viable_selling_price_vnd")
        if cm is not None and float(cm) <= 0:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-MKT02",
                    severity="high",
                    title=f"Lãi đóng góp mỗi đơn không dương ({_fmt_vnd(float(cm))}/đơn)",
                    detail=(
                        f"Với giá nhập và chi phí hiện tại, giá bán tối thiểu để không lỗ từng đơn là "
                        f"{_fmt_vnd(float(min_p)) if min_p is not None else 'cao hơn hiện tại'}."
                    ),
                    evidence_fields=["expected_price_vnd", "unit_cost_vnd", "min_viable_selling_price_vnd"],
                )
            )
    if isinstance(resource_fit, dict):
        t_fit = resource_fit.get("time_fit") or {}
        if t_fit.get("status") == "exceeds_time_budget":
            rules.append(
                TriggeredRule(
                    rule_id="OTH-TIME03",
                    severity="high",
                    title="Số giờ cần để đạt ngưỡng hòa vốn vượt quỹ thời gian mỗi tuần",
                    detail=str(t_fit.get("note") or "Quỹ thời gian khai báo không đủ để đạt số đơn hòa vốn."),
                    evidence_fields=["weekly_hours"],
                )
            )

    # 6. Student Study Overload Check (OTH-TIME02)
    if weekly_hours > 25.0:
        rules.append(
            TriggeredRule(
                rule_id="OTH-TIME02",
                severity="medium",
                title=f"Quỹ thời gian cam kết ({weekly_hours:.0f} giờ/tuần) dễ gây quá tải lịch học",
                detail="Sinh viên dành trên 25 giờ/tuần cho kinh doanh tự vận hành có nguy cơ sụt GPA hoặc phải dừng dự án đột ngột vào mùa thi.",
                evidence_fields=["weekly_hours"],
            )
        )

    # 7. Student Cashflow Stress-Test Rules (OTH-CASH01 / OTH-CASH02)
    cf_status = cashflow_stress.get("status")
    runway = cashflow_stress.get("post_invest_runway_months")
    min_months = int(cashflow_stress.get("minimum_reserve_months", DEFAULT_STUDENT_MIN_RESERVE_MONTHS))

    if cf_status == "insufficient_liquidity":
        liq = float(cashflow_stress.get("liquidity_before_invest_vnd", 0))
        rules.append(
            TriggeredRule(
                rule_id="OTH-CASH01",
                severity="high",
                title=f"Vốn đầu tư ({_fmt_vnd(capital_vnd)}) vượt quá tổng tiền mặt thanh khoản hiện có ({_fmt_vnd(liq)})",
                detail="Tuyệt đối không vay nợ tiêu dùng, vay app hoặc dùng tiền học phí để bù phần vốn thiếu hụt.",
                evidence_fields=["liquidity", "capital_vnd"],
            )
        )
    elif cf_status == "below_minimum_reserve" and runway is not None:
        essential = float(cashflow_stress.get("monthly_essential_outflow_vnd", DEFAULT_STUDENT_ESSENTIAL_SPENDING_VND))
        liq = float(cashflow_stress.get("liquidity_before_invest_vnd", 0))
        rules.append(
            TriggeredRule(
                rule_id="OTH-CASH01",
                severity="high",
                title=(
                    f"Dồn {_fmt_vnd(capital_vnd)}/{_fmt_vnd(liq)} thanh khoản kéo quỹ dự phòng sinh hoạt xuống còn "
                    f"{runway:.2f} tháng"
                ),
                detail=(
                    f"Dưới ngưỡng an toàn tối thiểu {min_months} tháng chi phí thiết yếu ({_fmt_vnd(essential)}/tháng) của sinh viên."
                ),
                evidence_fields=["liquidity", "invest", "post_invest_runway_months"],
            )
        )
    elif cf_status == "cashflow_not_provided":
        living_months = float(cashflow_stress.get("capital_equivalent_living_months", 0.0))
        if living_months >= 4.0:
            rules.append(
                TriggeredRule(
                    rule_id="OTH-CASH02",
                    severity="medium",
                    title=f"Số vốn bỏ ra tương đương {living_months:.1f} tháng sinh hoạt sinh viên (chưa khai báo dòng tiền)",
                    detail="Hãy cập nhật thông tin thu nhập và chi tiêu cá nhân để hệ thống kiểm tra chính xác quỹ dự phòng tiền trọ & học phí còn lại sau đầu tư.",
                    evidence_fields=["capital_vnd", "capital_equivalent_living_months"],
                )
            )

    # 8. Legal / Contract Hygiene Rule (OTH-LEGAL01)
    if intake.is_partnership_or_rental:
        rules.append(
            TriggeredRule(
                rule_id="OTH-LEGAL01",
                severity="medium",
                title="Mô hình có yếu tố góp vốn chung / hợp tác / thuê mặt bằng — bắt buộc có hợp đồng rõ ràng",
                detail=(
                    "Rất nhiều sinh viên mất trắng tiền cọc hoặc xảy ra tranh chấp vì chỉ thỏa thuận miệng với bạn bè/chủ mặt bằng. "
                    "Hãy đưa bản nháp hợp đồng qua bộ Soi Hợp Đồng của ScamShield trước khi chuyển tiền."
                ),
                evidence_fields=["is_partnership_or_rental"],
            )
        )

    return rules

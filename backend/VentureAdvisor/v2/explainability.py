"""Explainability Trace Builder & Grounded Verification Checklist for Venture Advisor V2.

Every quantitative conclusion traces:
    Input / Reference Source -> Parameter -> Formula or Rule ID -> Result -> Conclusion & Limits.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .engine import ResolvedCostStructure
from .schemas import (
    BreakevenResultV2,
    ExplanationInputRef,
    ExplanationTrace,
    ReadinessStatus,
    ReferenceSelectionResult,
    ScamScreeningV2,
    ScenarioResultV2,
    TrialBudgetResultV2,
    UnitEconomicsResultV2,
    VentureProfileV2,
    VerificationItemV2,
)


def _fmt_vnd(amount: Optional[float]) -> str:
    if amount is None:
        return "Chưa biết"
    return f"{int(round(amount)):,}".replace(",", ".") + " ₫"


def _status_label(status: str) -> str:
    return {
        "user_stated": "Người dùng nêu",
        "user_confirmed": "Người dùng xác nhận",
        "system_inferred": "Hệ thống suy luận",
        "unknown": "Chưa biết",
        "reference": "Dữ liệu tham chiếu có nguồn",
        "assumption": "Giả định có nhãn",
    }.get(status, status)


def build_explanations(
    *,
    profile: VentureProfileV2,
    readiness_status: ReadinessStatus,
    scam_screening: ScamScreeningV2,
    reference_selection: ReferenceSelectionResult,
    unit_econ: Optional[UnitEconomicsResultV2],
    cost_struct: Optional[ResolvedCostStructure],
    breakeven: Optional[BreakevenResultV2],
    scenarios: List[ScenarioResultV2],
    trial_budget: Optional[TrialBudgetResultV2],
    personal_cashflow_stress: Optional[Dict[str, Any]],
) -> List[ExplanationTrace]:
    """Assemble full machine-verifiable explanation traces for every major conclusion."""
    traces: List[ExplanationTrace] = []

    # 1. Scam Screening Trace (always auditable)
    if scam_screening.status != "none":
        traces.append(
            ExplanationTrace(
                conclusion_id="SCAM_SCREENING",
                title="Sàng lọc dấu hiệu lừa đảo / bẫy tài chính",
                summary=scam_screening.trap_mechanism_explanation or scam_screening.scheme_label,
                inputs_used=[
                    ExplanationInputRef(
                        field_path="idea_text",
                        label="Mô tả phương án",
                        value=scam_screening.evidence_quotes,
                        formatted_value="; ".join(f'"{q}"' for q in scam_screening.evidence_quotes) or "Không có trích đoạn",
                        status="user_stated",
                        source_label="Câu mô tả gốc của người dùng",
                        evidence_quote=scam_screening.evidence_quotes[0] if scam_screening.evidence_quotes else None,
                    )
                ],
                formula_or_rule_id=", ".join(scam_screening.guardrail_overrides) or f"V2-SCAM-{scam_screening.scheme_type}",
                result_value=scam_screening.status,
                formatted_result=f"{scam_screening.status.upper()} ({scam_screening.scheme_label})",
                applicable_conditions=["Kiểm tra độc lập với trạng thái đủ dữ liệu và không bị tắt khi LLM lỗi."],
                missing_information=[],
                what_would_change_it=[
                    "Chỉ thay đổi khi mô hình thực tế không yêu cầu nạp tiền mở khóa, không cam kết lãi cố định >=15%/tháng và không chia hoa hồng tuyển tuyến dưới."
                ],
            )
        )

    # 2. Unit Contribution Margin Trace
    if unit_econ is not None and cost_struct is not None:
        ue_inputs = [
            ExplanationInputRef(
                field_path="unit_economics.selling_price_vnd",
                label="Giá bán dự kiến",
                value=unit_econ.selling_price_vnd,
                formatted_value=_fmt_vnd(unit_econ.selling_price_vnd),
                status=profile.unit_economics.selling_price_vnd.status,
                source_label=_status_label(profile.unit_economics.selling_price_vnd.status),
                evidence_quote=profile.unit_economics.selling_price_vnd.evidence_quote,
            ),
            ExplanationInputRef(
                field_path="unit_economics.purchase_cost_per_unit_vnd",
                label="Giá nhập sản phẩm",
                value=unit_econ.purchase_cost_per_unit_vnd,
                formatted_value=_fmt_vnd(unit_econ.purchase_cost_per_unit_vnd),
                status=profile.unit_economics.purchase_cost_per_unit_vnd.status,
                source_label=_status_label(profile.unit_economics.purchase_cost_per_unit_vnd.status),
                evidence_quote=profile.unit_economics.purchase_cost_per_unit_vnd.evidence_quote,
            ),
        ]
        if unit_econ.inbound_shipping_per_unit_vnd is not None:
            ue_inputs.append(
                ExplanationInputRef(
                    field_path="unit_economics.inbound_shipping_per_unit_vnd",
                    label="Phí vận chuyển đưa hàng về",
                    value=unit_econ.inbound_shipping_per_unit_vnd,
                    formatted_value=_fmt_vnd(unit_econ.inbound_shipping_per_unit_vnd),
                    status=profile.unit_economics.inbound_shipping_per_unit_vnd.status,
                    source_label=_status_label(profile.unit_economics.inbound_shipping_per_unit_vnd.status),
                    evidence_quote=profile.unit_economics.inbound_shipping_per_unit_vnd.evidence_quote,
                )
            )
        if unit_econ.packaging_and_prep_per_unit_vnd is not None:
            ue_inputs.append(
                ExplanationInputRef(
                    field_path="unit_economics.packaging_and_prep_per_unit_vnd",
                    label="Bao bì / đóng gói",
                    value=unit_econ.packaging_and_prep_per_unit_vnd,
                    formatted_value=_fmt_vnd(unit_econ.packaging_and_prep_per_unit_vnd),
                    status=profile.unit_economics.packaging_and_prep_per_unit_vnd.status,
                    source_label=_status_label(profile.unit_economics.packaging_and_prep_per_unit_vnd.status),
                    evidence_quote=profile.unit_economics.packaging_and_prep_per_unit_vnd.evidence_quote,
                )
            )
        ue_inputs.append(
            ExplanationInputRef(
                field_path="unit_economics.variable_selling_cost_per_unit_vnd",
                label="Chi phí bán hàng biến đổi",
                value=unit_econ.variable_selling_cost_per_unit_vnd,
                formatted_value=_fmt_vnd(unit_econ.variable_selling_cost_per_unit_vnd),
                status="reference" if "tham chiếu" in cost_struct.selling_fee_source_note.lower() else "user_confirmed",
                source_label=cost_struct.selling_fee_source_note,
            )
        )
        if unit_econ.return_defect_drag_per_unit_vnd is not None:
            ue_inputs.append(
                ExplanationInputRef(
                    field_path="unit_economics.return_or_defect_rate_pct",
                    label="Chi phí kỳ vọng do hàng lỗi / hoàn đơn",
                    value=unit_econ.return_defect_drag_per_unit_vnd,
                    formatted_value=_fmt_vnd(unit_econ.return_defect_drag_per_unit_vnd),
                    status=profile.unit_economics.return_or_defect_rate_pct.status,
                    source_label=_status_label(profile.unit_economics.return_or_defect_rate_pct.status),
                    evidence_quote=profile.unit_economics.return_or_defect_rate_pct.evidence_quote,
                )
            )

        ret_term = (
            f" - Chi phí hoàn/lỗi ({_fmt_vnd(unit_econ.return_defect_drag_per_unit_vnd)})"
            if unit_econ.return_defect_drag_per_unit_vnd is not None
            else " [chưa trừ chi phí hoàn/lỗi vì chưa biết]"
        )
        formula = (
            f"Lãi đóng góp/đơn = Giá bán ({_fmt_vnd(unit_econ.selling_price_vnd)}) "
            f"- Giá vốn đưa về ({_fmt_vnd(unit_econ.landed_unit_cost_vnd)}) "
            f"- Phí bán biến đổi ({_fmt_vnd(unit_econ.variable_selling_cost_per_unit_vnd)})"
            f"{ret_term} = {_fmt_vnd(unit_econ.contribution_margin_per_unit_vnd)}"
        )

        ch_label = profile.sales_channel.primary_channel.value or "chưa rõ"
        conditions = [
            f"Áp dụng cho kênh bán: {ch_label}.",
            f"Nguồn nhập ({profile.sourcing.source_channel.value or 'chưa rõ'}) được tách biệt hoàn toàn khỏi biểu phí kênh bán.",
        ]
        if unit_econ.is_upper_bound_due_to_unknown_costs:
            conditions.append("Đây là mức trần tạm tính vì còn khoản chi phí biến đổi chưa biết (không tự coi bằng 0).")

        min_price_approx = unit_econ.landed_unit_cost_vnd + unit_econ.variable_selling_cost_per_unit_vnd + float(unit_econ.return_defect_drag_per_unit_vnd or 0.0)
        traces.append(
            ExplanationTrace(
                conclusion_id="UNIT_CONTRIBUTION_MARGIN",
                title="Lãi đóng góp trên mỗi sản phẩm bán ra",
                summary=(
                    f"Mỗi sản phẩm bán ra tạo lãi đóng góp {_fmt_vnd(unit_econ.contribution_margin_per_unit_vnd)} "
                    f"({unit_econ.contribution_margin_pct:.1f}% giá bán)."
                    + (
                        " Kết quả này chưa trừ các khoản chi phí chưa biết nên thực tế có thể thấp hơn."
                        if unit_econ.is_upper_bound_due_to_unknown_costs
                        else ""
                    )
                ),
                inputs_used=ue_inputs,
                formula_or_rule_id=formula,
                result_value=unit_econ.contribution_margin_per_unit_vnd,
                formatted_result=f"{_fmt_vnd(unit_econ.contribution_margin_per_unit_vnd)}/đơn ({unit_econ.contribution_margin_pct:.1f}%)",
                applicable_conditions=conditions,
                missing_information=list(unit_econ.unknown_cost_items),
                what_would_change_it=[
                    f"Nếu giá bán giảm dưới ~{_fmt_vnd(min_price_approx)} hoặc tổng chi phí biến đổi tăng thêm quá {_fmt_vnd(max(0.0, unit_econ.contribution_margin_per_unit_vnd))}/đơn thì mỗi đơn bán ra sẽ lỗ."
                ],
            )
        )

    # 3. Break-Even Trace
    if breakeven is not None and unit_econ is not None:
        be_inputs = [
            ExplanationInputRef(
                field_path="unit_economics.contribution_margin_per_unit_vnd",
                label="Lãi đóng góp mỗi đơn",
                value=unit_econ.contribution_margin_per_unit_vnd,
                formatted_value=_fmt_vnd(unit_econ.contribution_margin_per_unit_vnd),
                status="system_inferred",
                source_label="Tính từ kinh tế từng đơn",
            ),
            ExplanationInputRef(
                field_path="resources.monthly_fixed_cost_vnd",
                label="Chi phí cố định hàng tháng",
                value=breakeven.monthly_fixed_cost_vnd,
                formatted_value=_fmt_vnd(breakeven.monthly_fixed_cost_vnd),
                status=profile.resources.monthly_fixed_cost_vnd.status,
                source_label=_status_label(profile.resources.monthly_fixed_cost_vnd.status),
                evidence_quote=profile.resources.monthly_fixed_cost_vnd.evidence_quote,
            ),
        ]
        if breakeven.status == "computed" and breakeven.breakeven_units_per_month is not None:
            be_formula = (
                f"Sản lượng hòa vốn/tháng = ceil(Chi phí cố định ({_fmt_vnd(breakeven.monthly_fixed_cost_vnd)}) "
                f"/ Lãi đóng góp ({_fmt_vnd(unit_econ.contribution_margin_per_unit_vnd)})) = {breakeven.breakeven_units_per_month} sản phẩm/tháng"
            )
            be_formatted = f"{breakeven.breakeven_units_per_month} sản phẩm/tháng"
        elif breakeven.status == "non_positive_contribution_margin":
            be_formula = "V2-RULE-BREAKEVEN-NONPOSITIVE: Không tính ngưỡng hòa vốn hữu hạn khi lãi đóng góp <= 0"
            be_formatted = "Không thể hòa vốn ở mức giá/chi phí hiện tại"
        elif breakeven.status == "zero_fixed_cost":
            be_formula = "Chi phí cố định = 0 ₫ và lãi đóng góp > 0 => Hòa vốn hoạt động từ đơn đầu tiên"
            be_formatted = "0 sản phẩm/tháng (chi phí cố định = 0 ₫)"
        else:
            be_formula = "V2-RULE-BREAKEVEN-MISSING-FIXED: Thiếu chi phí cố định hàng tháng"
            be_formatted = "Chưa đủ dữ liệu"

        traces.append(
            ExplanationTrace(
                conclusion_id="MONTHLY_BREAKEVEN",
                title="Ngưỡng hòa vốn hàng tháng",
                summary=breakeven.note,
                inputs_used=be_inputs,
                formula_or_rule_id=be_formula,
                result_value=breakeven.breakeven_units_per_month,
                formatted_result=be_formatted,
                applicable_conditions=["Tính trên cùng đơn vị tháng và giữ nguyên giá bán/chi phí biến đổi."],
                missing_information=(
                    ["Chi phí cố định hàng tháng"] if breakeven.status == "missing_fixed_costs" else list(unit_econ.unknown_cost_items)
                ),
                what_would_change_it=[
                    "Nếu phát sinh thêm chi phí thuê chỗ bán, vận chuyển hay giảm giá bán thực tế, số đơn hòa vốn sẽ tăng lên."
                ],
            )
        )

    # 4. Scenario & Cashflow Traces
    for scen in scenarios:
        scen_inputs = [
            ExplanationInputRef(
                field_path=f"scenario.{scen.scenario_id}.{a.parameter}",
                label=a.parameter,
                value=a.value_label,
                formatted_value=a.value_label,
                status="user_confirmed" if a.basis in {"user_confirmed", "user_stated"} else ("reference" if a.basis == "verified_reference" else "assumption"),
                source_label=a.note,
            )
            for a in scen.assumptions
        ]
        summary = (
            f"Trong {scen.horizon_months} tháng: bán {scen.total_units_sold:g} sản phẩm, "
            f"lợi nhuận hoạt động {_fmt_vnd(scen.total_operating_profit_vnd)}, "
            f"tiền mặt cuối kỳ {_fmt_vnd(scen.ending_cash_vnd)}, "
            f"vốn đang nằm trong hàng tồn {_fmt_vnd(scen.ending_inventory_value_vnd)}."
        )
        if scen.profitable_but_cash_constrained:
            summary += " CẢNH BÁO DÒNG TIỀN: Lợi nhuận hoạt động dương nhưng thiếu tiền mặt để nhập lại hàng hoặc bị âm tiền trong kỳ."

        traces.append(
            ExplanationTrace(
                conclusion_id=scen.explanation_id,
                title=f"{scen.label} ({scen.horizon_months} tháng)",
                summary=summary,
                inputs_used=scen_inputs,
                formula_or_rule_id=(
                    "Lợi nhuận hoạt động = Tổng (Số bán thực tế × Lãi đóng góp - Chi phí cố định) [không trừ tiền nhập hàng 2 lần]; "
                    "Dòng tiền cuối kỳ = Vốn đầu kỳ - Đầu tư ban đầu - Tiền nhập hàng thực chi + Tiền thu về sau độ trễ - Chi phí cố định"
                ),
                result_value={
                    "total_operating_profit_vnd": scen.total_operating_profit_vnd,
                    "ending_cash_vnd": scen.ending_cash_vnd,
                    "ending_inventory_value_vnd": scen.ending_inventory_value_vnd,
                },
                formatted_result=f"LN hoạt động: {_fmt_vnd(scen.total_operating_profit_vnd)} · Tiền cuối kỳ: {_fmt_vnd(scen.ending_cash_vnd)}",
                applicable_conditions=[
                    "Số lượng bán mỗi tháng không vượt quá tồn kho đầu kỳ + số lượng nhập thêm đủ tiền chi trả.",
                    "Hàng tồn cuối kỳ được theo dõi riêng như vốn bị giữ trong hàng tồn, không tự tính là lỗ 100%.",
                ],
                missing_information=list(unit_econ.unknown_cost_items) if unit_econ else [],
                what_would_change_it=[
                    "Nếu khách trả chậm/sàn giữ tiền lâu hơn hoặc phải nhập lô tối thiểu lớn hơn, dòng tiền sẽ căng hơn lợi nhuận kế toán.",
                    "Nếu hàng tồn cuối kỳ phải thanh lý giảm giá sâu, kết quả kinh tế ròng khi dừng sẽ giảm tương ứng.",
                ],
            )
        )

    # 5. Trial Budget Trace
    if trial_budget is not None:
        traces.append(
            ExplanationTrace(
                conclusion_id="TRIAL_BUDGET",
                title="Ngân sách thử nghiệm đề xuất",
                summary=trial_budget.note,
                inputs_used=[
                    ExplanationInputRef(
                        field_path=f"trial_budget.constraint_{idx}",
                        label=f"Ràng buộc #{idx + 1}",
                        value=text,
                        formatted_value=text,
                        status="system_inferred",
                        source_label="Quy tắc tính ngân sách thử theo quy mô thử và giới hạn an toàn",
                    )
                    for idx, text in enumerate(trial_budget.constraints_considered)
                ],
                formula_or_rule_id="V2-TRIAL-BUDGET: min(Chi phí lô thử nghiệm, Giới hạn lỗ người dùng chấp nhận, Vốn hiện có, Dư tiền mặt an toàn)",
                result_value=trial_budget.recommended_trial_budget_vnd,
                formatted_result=_fmt_vnd(trial_budget.recommended_trial_budget_vnd),
                applicable_conditions=["Không dùng mốc cứng 15% vốn; tính theo quy mô thử và trần rủi ro thực tế."],
                missing_information=(
                    ["Giới hạn mức lỗ tối đa bạn chấp nhận"]
                    if profile.resources.max_acceptable_test_loss_vnd.value is None
                    else []
                ),
                what_would_change_it=[
                    "Nếu bạn khai báo giới hạn lỗ tối đa thấp hơn hoặc cập nhật hồ sơ dòng tiền cá nhân, ngân sách thử sẽ co lại tương ứng."
                ],
            )
        )

    # 6. Personal Cashflow Trace (if provided)
    if personal_cashflow_stress and personal_cashflow_stress.get("cashflow_provided"):
        runway = personal_cashflow_stress.get("post_invest_runway_months")
        status = personal_cashflow_stress.get("status")
        traces.append(
            ExplanationTrace(
                conclusion_id="PERSONAL_CASHFLOW_RUNWAY",
                title="Đối chiếu quỹ dự phòng sinh hoạt cá nhân",
                summary=(
                    f"Tiền mặt sẵn có {_fmt_vnd(personal_cashflow_stress.get('liquidity_before_invest_vnd'))}; "
                    f"sau khi trích vốn dự kiến còn {_fmt_vnd(personal_cashflow_stress.get('remaining_liquidity_after_invest_vnd'))} "
                    f"(tương đương {runway} tháng chi tiêu thiết yếu + trả nợ)."
                ),
                inputs_used=[
                    ExplanationInputRef(
                        field_path="personal_cashflow.liquidity",
                        label="Tiền mặt sẵn có",
                        value=personal_cashflow_stress.get("liquidity_before_invest_vnd"),
                        formatted_value=_fmt_vnd(personal_cashflow_stress.get("liquidity_before_invest_vnd")),
                        status="user_confirmed",
                        source_label="Hồ sơ dòng tiền cá nhân",
                    ),
                    ExplanationInputRef(
                        field_path="personal_cashflow.essential_outflow",
                        label="Chi tiêu thiết yếu + trả nợ / tháng",
                        value=personal_cashflow_stress.get("monthly_essential_outflow_vnd"),
                        formatted_value=_fmt_vnd(personal_cashflow_stress.get("monthly_essential_outflow_vnd")),
                        status="user_confirmed",
                        source_label="Hồ sơ dòng tiền cá nhân",
                    ),
                ],
                formula_or_rule_id="Tháng dự phòng còn lại = max(0, Thanh khoản - Vốn dự kiến) / (Chi tiêu thiết yếu + Trả nợ)",
                result_value=runway,
                formatted_result=f"{runway} tháng ({status})",
                applicable_conditions=[f"So với ngưỡng dự phòng tối thiểu {personal_cashflow_stress.get('minimum_reserve_months', 2)} tháng."],
                missing_information=[],
                what_would_change_it=["Giảm số vốn bỏ vào ban đầu về mức ngân sách thử sẽ giữ quỹ dự phòng cao hơn."],
            )
        )

    return traces


def build_verification_checklist(
    *,
    profile: VentureProfileV2,
    readiness_status: ReadinessStatus,
    scam_screening: ScamScreeningV2,
    reference_selection: ReferenceSelectionResult,
    unit_econ: Optional[UnitEconomicsResultV2],
    scenarios: List[ScenarioResultV2],
) -> List[VerificationItemV2]:
    """Generate concrete, domain-appropriate next verification actions (never unrelated fashion advice)."""
    if scam_screening.status == "blocked":
        return [
            VerificationItemV2(
                item_id="scam_protect_1",
                priority="high",
                title="Dừng mọi giao dịch chuyển tiền / đặt cọc",
                action=step,
                why_it_matters="Bảo toàn 100% vốn trước dấu hiệu bẫy tài chính đã phát hiện.",
                target_fields=["idea_text"],
            )
            for step in scam_screening.protection_steps[:3]
        ]

    if readiness_status == "out_of_scope":
        return [
            VerificationItemV2(
                item_id="scope_check_1",
                priority="high",
                title="Chọn đúng luồng phân tích cho mô hình của bạn",
                action="Xác nhận lại mô hình có phải bán lẻ hàng hóa vật lý không, hoặc chủ động chuyển sang luồng cũ V1 / phân hệ phù hợp.",
                why_it_matters="Tránh áp dụng sai cấu trúc chi phí của bán lẻ sang mô hình khác.",
                target_fields=["business_model_scope"],
            )
        ]

    items: List[VerificationItemV2] = []
    prod = profile.product.specific_item.value or profile.product.category.value or "sản phẩm dự kiến"
    channel = profile.sales_channel.primary_channel.value or "unknown"
    source = profile.sourcing.source_channel.value

    if profile.unit_economics.purchase_cost_per_unit_vnd.value is None or profile.unit_economics.inbound_shipping_per_unit_vnd.value is None:
        src_hint = f" trên {source}" if source else ""
        items.append(
            VerificationItemV2(
                item_id="verify_landed_cost",
                priority="high",
                title=f"Chốt giá nhập thực tế về tận tay cho '{prod}'",
                action=f"Hỏi báo giá ít nhất 2–3 nhà cung cấp{src_hint} kèm phí vận chuyển về tay, số lượng tối thiểu (MOQ) và chính sách đổi hàng lỗi.",
                why_it_matters="Giá mua niêm yết thường chưa gồm ship vận chuyển, bao bì và tỷ lệ sản phẩm lỗi trong lô.",
                target_fields=[
                    "unit_economics.purchase_cost_per_unit_vnd",
                    "unit_economics.inbound_shipping_per_unit_vnd",
                ],
            )
        )

    if profile.target_customer.segment.value is None or profile.market_geography.location.value is None:
        items.append(
            VerificationItemV2(
                item_id="verify_customer_location",
                priority="high",
                title="Xác định rõ người mua và điểm bán thực tế",
                action=f"Khảo sát trực tiếp khu vực dự kiến bán '{prod}' để xem ai thực sự mua, giá đối thủ xung quanh và quy định/chi phí chỗ bán (nếu bán trực tiếp).",
                why_it_matters="Cùng một sản phẩm nhưng khác địa điểm và người mua sẽ cho mức giá bán và lượng bán rất khác nhau.",
                target_fields=["target_customer.segment", "market_geography.location", "resources.monthly_fixed_cost_vnd"],
            )
        )

    if profile.demand_evidence.evidence_type.value in {None, "estimate_only", "none", "unknown"}:
        items.append(
            VerificationItemV2(
                item_id="verify_demand_pilot",
                priority="high",
                title="Kiểm chứng sức mua trước khi nhập lô lớn",
                action=(
                    f"Chào bán thử / nhận đặt trước (pre-order) hoặc bán lô nhỏ thử nghiệm cho '{prod}' "
                    "để đo số người thực sự trả tiền ở mức giá dự kiến."
                ),
                why_it_matters="Tránh kẹt vốn vào hàng tồn nếu khách chỉ hỏi giá nhưng không chốt mua.",
                target_fields=["demand_evidence.expected_monthly_units", "demand_evidence.evidence_type"],
            )
        )

    if channel in {"online_marketplace", "hybrid"}:
        items.append(
            VerificationItemV2(
                item_id="verify_marketplace_fees",
                priority="medium",
                title="Kiểm tra biểu phí và chu kỳ giữ tiền trên sàn",
                action="Đối chiếu biểu phí cố định, phí thanh toán, gói Freeship/Voucher và thời gian sàn giải ngân trên Seller Center cho đúng ngành hàng.",
                why_it_matters="Phí sàn và độ trễ giải ngân tác động trực tiếp đến lãi từng đơn và tiền mặt nhập lô kế tiếp.",
                target_fields=["unit_economics.selling_fee_pct", "operations.payout_delay_days"],
            )
        )
    elif channel == "offline_direct":
        items.append(
            VerificationItemV2(
                item_id="verify_offline_overhead",
                priority="medium",
                title="Kiểm tra chi phí điểm bán và quy định bán trực tiếp",
                action="Xác nhận trước phí thuê chỗ/gửi đồ, chi phí đi lại, túi đựng và quy định tại điểm bán trực tiếp (chợ phiên, KTX, mặt bằng).",
                why_it_matters="Bán trực tiếp không tốn phí sàn TMĐT nhưng dễ bỏ sót chi phí cố định chỗ đứng và hàng hư hỏng khi mang đi lại.",
                target_fields=["resources.monthly_fixed_cost_vnd", "unit_economics.packaging_and_prep_per_unit_vnd"],
            )
        )

    if any(s.profitable_but_cash_constrained for s in scenarios):
        items.append(
            VerificationItemV2(
                item_id="verify_working_capital",
                priority="high",
                title="Xử lý nguy cơ thiếu tiền mặt nhập lô tiếp theo",
                action="Giảm quy mô lô nhập đầu, đàm phán rút ngắn độ trễ thu tiền hoặc yêu cầu khách đặt cọc để không bị đứt hàng dù đơn vẫn có lãi.",
                why_it_matters="Kịch bản cho thấy mô hình có thể lãi trên sổ nhưng vẫn thiếu tiền mặt để xoay vòng nhập hàng.",
                target_fields=["operations.initial_batch_units", "operations.payout_delay_days"],
            )
        )

    if reference_selection.conflicts:
        items.append(
            VerificationItemV2(
                item_id="verify_conflicting_refs",
                priority="medium",
                title="Tự xác nhận tham số đang có nguồn mâu thuẫn",
                action="Kiểm tra trực tiếp nguồn gốc chính thức của tham số bị đánh dấu mâu thuẫn và nhập con số thực tế của bạn.",
                why_it_matters="Hệ thống không tự lấy trung bình các nguồn mâu thuẫn để tránh sai lệch kết quả.",
                target_fields=[c.parameter_key for c in reference_selection.conflicts],
            )
        )

    if unit_econ and unit_econ.is_upper_bound_due_to_unknown_costs:
        items.append(
            VerificationItemV2(
                item_id="verify_unknown_costs",
                priority="medium",
                title="Bổ sung các khoản chi phí biến đổi còn 'Chưa biết'",
                action="Xác minh và điền các khoản: " + "; ".join(unit_econ.unknown_cost_items[:3]) + ".",
                why_it_matters="Lãi đóng góp hiện tại là mức trần tạm tính vì chưa trừ các khoản chưa biết.",
                target_fields=["unit_economics.inbound_shipping_per_unit_vnd", "unit_economics.return_or_defect_rate_pct"],
            )
        )

    if profile.is_partnership_or_rental.value:
        items.append(
            VerificationItemV2(
                item_id="verify_contract",
                priority="medium",
                title="Soát hợp đồng thuê chỗ hoặc thỏa thuận góp vốn",
                action="Chốt điều khoản đặt cọc, thời gian báo trước và chia trách nhiệm bằng văn bản trước khi chuyển tiền.",
                why_it_matters="Tránh rủi ro mất cọc hoặc tranh chấp khi dừng sớm.",
                target_fields=["is_partnership_or_rental"],
            )
        )

    return items[:6]

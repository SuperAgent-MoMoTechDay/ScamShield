"""Đánh giá tương thích dòng tiền cá nhân & bộ lọc rủi ro đặc thù cho đầu tư Vàng.

100% Python thuần (tất định, chạy < 2ms, không gọi LLM/API ngoài), gồm 3 lớp:
    - Lớp A: Thực tế mua vàng tại VN (quy đổi lượng/chỉ, lỗ chênh lệch mua–bán tức thì, % cần tăng để hòa vốn)
    - Lớp B: Khiên Dòng tiền Cá nhân (`CF-01`..`CF-06` + Double-Shock Stress Test bằng VNĐ)
    - Lớp C: Luật cảnh báo đặc thù Vàng (`GLD-RF01`..`GLD-RF04` từ Gold Quant)
"""

from __future__ import annotations

import math
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple, Union

from backend.cashflow_analysis import analyze_cashflow
from backend.DataContract.data_contracts import PersonalCashflow
from backend.FraudDetection.rules.common import TriggeredRule

DEFAULT_INCOME_DROP_PCT = 30.0
DEFAULT_EXPENSE_INCREASE_PCT = 10.0
DEFAULT_MINIMUM_RESERVE_MONTHS = 6
CHI_PER_LUONG = 10.0


def _fmt_vnd(amount: Optional[float]) -> str:
    if amount is None:
        return "N/A"
    return f"{int(round(amount)):,} ₫".replace(",", ".")


def _fmt_number(value: float, decimals: int = 2) -> str:
    return f"{value:.{decimals}f}".replace(".", ",")


def _validate_intended_amount(amount: float) -> float:
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount < 0:
        raise ValueError("intended_investment_vnd must be a finite, non-negative number")
    return float(amount)


def _coerce_personal_cashflow(
    personal_cashflow: Union[PersonalCashflow, Dict[str, Any]],
    intended_investment_vnd: float,
) -> PersonalCashflow:
    if isinstance(personal_cashflow, PersonalCashflow):
        return PersonalCashflow(
            income=personal_cashflow.income,
            essential_spending=personal_cashflow.essential_spending,
            non_essential=personal_cashflow.non_essential,
            repay=personal_cashflow.repay,
            liquidity=personal_cashflow.liquidity,
            invest=intended_investment_vnd,
        )
    if isinstance(personal_cashflow, dict):
        required = ("income", "essential_spending", "non_essential", "repay", "liquidity")
        missing = [k for k in required if k not in personal_cashflow]
        if missing:
            raise ValueError(f"PersonalCashflow missing required fields: {', '.join(missing)}")
        return PersonalCashflow(
            income=personal_cashflow["income"],
            essential_spending=personal_cashflow["essential_spending"],
            non_essential=personal_cashflow["non_essential"],
            repay=personal_cashflow["repay"],
            liquidity=personal_cashflow["liquidity"],
            invest=intended_investment_vnd,
        )
    raise TypeError(f"Unsupported personal_cashflow type: {type(personal_cashflow).__name__}")


def compute_gold_cash_stress(
    quant_report: Dict[str, Any],
    investment_amount: float,
) -> Optional[Dict[str, Any]]:
    """Tính lại quy đổi rủi ro Gold Quant sang tiền mặt theo `investment_amount` (< 1ms)."""
    amount = _validate_intended_amount(investment_amount)
    if amount <= 0:
        return None

    summary = quant_report.get("summary") or {}
    selected = summary.get("selected_risk") or {}
    horizon_risk = quant_report.get("historical_horizon_risk") or {}
    simulation = quant_report.get("simulation") or {}
    stress = quant_report.get("stress_scenario") or {}

    def _cash_loss(ratio: Any) -> Optional[float]:
        if ratio is None:
            return None
        val = float(ratio)
        return round(amount * max(0.0, val), 2)

    spread_ratio = float(summary.get("spread_ratio") or 0.0)
    return {
        "currency": summary.get("currency", "VND"),
        "investment_amount": round(amount, 2),
        "immediate_exit_loss": round(amount * max(0.0, spread_ratio), 2),
        "historical_var_loss": _cash_loss(horizon_risk.get("after_spread_var")),
        "historical_cvar_loss": _cash_loss(horizon_risk.get("after_spread_cvar")),
        "simulated_var_loss": _cash_loss(simulation.get("after_spread_var")),
        "simulated_cvar_loss": _cash_loss(simulation.get("after_spread_cvar")),
        "selected_var_loss": _cash_loss(selected.get("var")),
        "selected_cvar_loss": _cash_loss(selected.get("cvar")),
        "historical_joint_stress_loss": _cash_loss(stress.get("loss")),
    }


def compute_gold_order_reality(
    quant_report: Dict[str, Any],
    intended_investment_vnd: float,
    *,
    product: str = "sjc",
) -> Dict[str, Any]:
    """Lớp A: Quy đổi số tiền mua vàng sang lượng/chỉ, lỗ chênh lệch tức thì và ngưỡng hòa vốn."""
    amount = _validate_intended_amount(intended_investment_vnd)
    summary = quant_report.get("summary") or {}
    buy_price = float(summary.get("buy_price") or 0.0)
    sell_price = float(summary.get("sell_price") or 0.0)
    spread_ratio = float(summary.get("spread_ratio") or 0.0)
    currency = str(summary.get("currency") or "VND")
    weight_unit = str(summary.get("weight_unit") or "lượng")

    is_vnd_luong = currency.upper() == "VND" and weight_unit.lower() in {"lượng", "luong", "tael"}
    spread_per_unit = max(0.0, sell_price - buy_price)
    breakeven_gain_pct = ((sell_price - buy_price) / buy_price * 100.0) if buy_price > 0 else 0.0
    immediate_exit_loss_vnd = round(amount * spread_ratio) if amount > 0 else 0

    estimated_luong = round(amount / sell_price, 4) if sell_price > 0 else 0.0
    estimated_chi = round(estimated_luong * CHI_PER_LUONG, 2) if is_vnd_luong else None
    price_per_chi_vnd = round(sell_price / CHI_PER_LUONG) if (is_vnd_luong and sell_price > 0) else None

    if is_vnd_luong:
        if product == "sjc":
            min_standard_unit_label = "1 lượng vàng miếng SJC"
            min_standard_unit_cost_vnd = round(sell_price)
            # Miếng SJC chuẩn thanh khoản tốt nhất là 1 lượng; dưới 1 lượng thường phí gia công cao hoặc chuyển sang nhẫn 9999
            meets_standard_unit = amount >= min_standard_unit_cost_vnd if amount > 0 else False
        else:
            min_standard_unit_label = "1 chỉ nhẫn trơn 9999"
            min_standard_unit_cost_vnd = round(sell_price / CHI_PER_LUONG)
            meets_standard_unit = amount >= min_standard_unit_cost_vnd if amount > 0 else False
    else:
        min_standard_unit_label = f"1 {weight_unit}"
        min_standard_unit_cost_vnd = round(sell_price, 2)
        meets_standard_unit = amount >= sell_price if (amount > 0 and sell_price > 0) else False

    if amount == 0:
        note_vi = (
            f"Giá bán ra hiện tại khoảng {_fmt_vnd(sell_price)}/{weight_unit}, "
            f"chênh lệch mua–bán {spread_ratio * 100:.2f}% (giá cần tăng ít nhất {breakeven_gain_pct:.2f}% để hòa vốn)."
        )
    elif is_vnd_luong and estimated_chi is not None:
        unit_desc = (
            f"khoảng {_fmt_number(estimated_luong, 2)} lượng (~{_fmt_number(estimated_chi, 1)} chỉ)"
            if estimated_luong >= 1.0
            else f"khoảng {_fmt_number(estimated_chi, 1)} chỉ"
        )
        if product == "sjc" and not meets_standard_unit:
            note_vi = (
                f"Với {_fmt_vnd(amount)} (tương đương {unit_desc}), chưa đủ mua tròn 1 lượng vàng miếng SJC "
                f"(cần khoảng {_fmt_vnd(min_standard_unit_cost_vnd)}). Nếu mua số tiền nhỏ hơn, bạn có thể cân nhắc nhẫn trơn 9999 "
                f"mua lẻ từng chỉ để tránh phí gia công cao. Chênh lệch mua–bán ngay lập tức ~{_fmt_vnd(immediate_exit_loss_vnd)}."
            )
        else:
            note_vi = (
                f"Với {_fmt_vnd(amount)}, bạn mua được {unit_desc}. Nếu bán lại ngay hôm nay, "
                f"khoản chênh lệch mua–bán khoảng {_fmt_vnd(immediate_exit_loss_vnd)} ({spread_ratio * 100:.2f}%); "
                f"giá mua vào cần tăng tối thiểu {breakeven_gain_pct:.2f}% để hòa vốn."
            )
    else:
        note_vi = (
            f"Với số tiền {amount:,.2f} {currency}, quy đổi được khoảng {estimated_luong:.3f} {weight_unit}. "
            f"Chênh lệch mua–bán hiện tại {spread_ratio * 100:.2f}% (cần tăng {breakeven_gain_pct:.2f}% để hòa vốn)."
        )

    return {
        "product": product,
        "currency": currency,
        "weight_unit": weight_unit,
        "is_vnd_luong": is_vnd_luong,
        "buy_price": round(buy_price, 2),
        "sell_price": round(sell_price, 2),
        "price_per_chi_vnd": price_per_chi_vnd,
        "spread_per_unit": round(spread_per_unit, 2),
        "spread_pct": round(spread_ratio * 100.0, 2),
        "breakeven_gain_pct": round(breakeven_gain_pct, 2),
        "immediate_exit_loss_vnd": immediate_exit_loss_vnd,
        "estimated_luong": estimated_luong,
        "estimated_chi": estimated_chi,
        "min_standard_unit_label": min_standard_unit_label,
        "min_standard_unit_cost_vnd": min_standard_unit_cost_vnd,
        "meets_standard_unit": meets_standard_unit,
        "note_vi": note_vi,
    }


def evaluate_gold_risk_flags(
    quant_report: Dict[str, Any],
    *,
    product_name: str,
) -> List[TriggeredRule]:
    """Lớp C: 4 luật cảnh báo đặc thù Vàng (`GLD-RF01` .. `GLD-RF04`)."""
    flags: List[TriggeredRule] = []
    summary = quant_report.get("summary") or {}
    garch = quant_report.get("garch") or {}
    horizon_risk = quant_report.get("historical_horizon_risk") or {}
    stress = quant_report.get("stress_scenario") or {}
    selected = summary.get("selected_risk") or {}

    spread_ratio = float(summary.get("spread_ratio") or 0.0)
    z20 = summary.get("relative_spread_z_score_20")
    z60 = summary.get("relative_spread_z_score_60")
    prob_loss = summary.get("probability_of_loss_after_spread")
    horizon = int(summary.get("horizon") or 21)
    selected_cvar = selected.get("cvar")
    stress_loss = stress.get("loss")

    # GLD-RF01: Chênh lệch mua–bán rộng hoặc giãn bất thường
    max_z = max(
        (float(v) for v in (z20, z60) if v is not None),
        default=None,
    )
    if spread_ratio >= 0.035 or (max_z is not None and max_z >= 2.0):
        z_note = f" (cao hơn mức bình thường +{max_z:.1f} độ lệch chuẩn)" if max_z is not None and max_z >= 2.0 else ""
        flags.append(
            TriggeredRule(
                rule_id="GLD-RF01",
                severity="high",
                title="Chênh lệch mua–bán đang giãn rộng bất thường",
                detail=(
                    f"Chênh lệch mua–bán của {product_name} hiện ở mức {spread_ratio * 100:.2f}%{z_note}. "
                    f"Mua vào lúc tiệm vàng kéo giãn chênh lệch khiến bạn chịu thiệt ngay từ đầu."
                ),
                evidence_fields=[
                    "summary.spread_ratio",
                    "summary.relative_spread_z_score_20",
                    "summary.relative_spread_z_score_60",
                ],
                verification_item="Tránh mua đuổi theo đám đông khi chênh lệch mua–bán giãn rộng; cân nhắc chia nhỏ đợt mua hoặc so sánh thêm loại vàng có chênh lệch hẹp hơn.",
            )
        )
    elif spread_ratio >= 0.025 or (max_z is not None and max_z >= 1.5):
        flags.append(
            TriggeredRule(
                rule_id="GLD-RF01",
                severity="medium",
                title="Chênh lệch mua–bán đang nhỉnh hơn mức thông thường",
                detail=(
                    f"Chênh lệch mua–bán của {product_name} hiện là {spread_ratio * 100:.2f}%. "
                    f"Nếu bạn cần bán sớm trong vài tuần, mức chênh lệch này dễ ăn mòn hết phần lãi."
                ),
                evidence_fields=["summary.spread_ratio", "summary.relative_spread_z_score_20"],
                verification_item="Chỉ nên mua nếu dự định nắm giữ đủ lâu để biên độ tăng giá bù đắp phần chênh lệch mua–bán.",
            )
        )

    # GLD-RF02: Xác suất lỗ ngắn hạn sau chênh lệch mua–bán cao
    if prob_loss is not None:
        p = float(prob_loss)
        if p >= 0.65:
            flags.append(
                TriggeredRule(
                    rule_id="GLD-RF02",
                    severity="high",
                    title=f"Xác suất lỗ sau chênh lệch mua–bán rất cao trong {horizon} phiên tới",
                    detail=(
                        f"Mô phỏng 5.000 kịch bản cho thấy có khoảng {p * 100:.1f}% khả năng vẫn bị lỗ "
                        f"nếu mua hôm nay và bán lại sau {horizon} phiên (đã tính chênh lệch mua–bán)."
                    ),
                    evidence_fields=["summary.probability_of_loss_after_spread", "summary.horizon"],
                    verification_item="Vàng không phù hợp để lướt sóng ngắn hạn bằng khoản tiền sắp cần dùng; hãy kéo dài tầm nhìn nắm giữ hoặc giảm tỷ trọng.",
                )
            )
        elif p >= 0.55:
            flags.append(
                TriggeredRule(
                    rule_id="GLD-RF02",
                    severity="medium",
                    title=f"Tầm nhìn {horizon} phiên khá ngắn so với chi phí chênh lệch mua–bán",
                    detail=(
                        f"Xác suất vẫn còn lỗ sau {horizon} phiên khoảng {p * 100:.1f}% do giá vàng cần vượt qua "
                        f"phần chênh lệch mua–bán trước khi bắt đầu có lãi."
                    ),
                    evidence_fields=["summary.probability_of_loss_after_spread", "summary.horizon"],
                    verification_item="Ưu tiên dùng tiền nhàn rỗi có thể giữ từ 3–6 tháng trở lên thay vì kỳ vọng lãi nhanh.",
                )
            )

    # GLD-RF03: Rủi ro đuôi hoặc cú sốc kép sâu
    cvar_val = float(selected_cvar) if selected_cvar is not None else None
    stress_val = float(stress_loss) if stress_loss is not None else None
    if (cvar_val is not None and cvar_val >= 0.12) or (stress_val is not None and stress_val >= 0.15):
        parts = []
        if cvar_val is not None:
            parts.append(f"kịch bản rất xấu (5% đuôi) có thể giảm {cvar_val * 100:.1f}%")
        if stress_val is not None:
            parts.append(f"cú sốc kép lịch sử từng gây lỗ {stress_val * 100:.1f}%")
        flags.append(
            TriggeredRule(
                rule_id="GLD-RF03",
                severity="high",
                title="Biên độ giảm giá trong kịch bản xấu tương đối sâu",
                detail=f"Với {product_name} trong tầm nhìn {horizon} phiên: {'; '.join(parts)} (đã gồm chênh lệch mua–bán).",
                evidence_fields=["summary.selected_risk.cvar", "stress_scenario.loss"],
                verification_item="Không dồn toàn bộ vốn mua một lần; chia thành 2–3 đợt để giảm rủi ro mua đúng đỉnh ngắn hạn.",
            )
        )
    elif (cvar_val is not None and cvar_val >= 0.08) or (stress_val is not None and stress_val >= 0.10):
        flags.append(
            TriggeredRule(
                rule_id="GLD-RF03",
                severity="medium",
                title="Cần dự phòng biên độ dao động giá đáng kể",
                detail=(
                    f"Trong kịch bản xấu ({horizon} phiên), mức lỗ ước tính sau chênh lệch có thể đạt "
                    f"{(cvar_val or stress_val or 0.0) * 100:.1f}%."
                ),
                evidence_fields=["summary.selected_risk.cvar", "stress_scenario.loss"],
                verification_item="Đảm bảo khoản tiền mua vàng không phải tiền cần rút gấp nếu giá điều chỉnh ngắn hạn.",
            )
        )

    # GLD-RF04: Minh bạch độ phủ dữ liệu
    garch_status = str(garch.get("status") or "")
    hist_status = str(horizon_risk.get("status") or "")
    if garch_status != "ok" or hist_status == "insufficient_data":
        flags.append(
            TriggeredRule(
                rule_id="GLD-RF04",
                severity="low",
                title="Chuỗi dữ liệu lịch sử chưa đủ dài cho mô hình biến động nâng cao",
                detail=(
                    "Hệ thống đang sử dụng số liệu lịch sử sẵn có để ước tính rủi ro "
                    f"(trạng thái GARCH: {garch_status or 'N/A'}, dữ liệu lịch sử: {hist_status or 'N/A'})."
                ),
                evidence_fields=["garch.status", "historical_horizon_risk.status"],
                verification_item="Kết quả định lượng mang tính tham khảo thận trọng; nên kết hợp thêm diễn biến giá thực tế dài hạn.",
            )
        )

    return flags


def _compute_gold_allocation_cap(
    gold_flags: List[TriggeredRule],
    *,
    product: str,
) -> Tuple[float, str]:
    """Xác định tỷ lệ trần giải ngân vàng (0.0 .. 1.0 trên phần vốn nhàn rỗi)."""
    n_high = sum(1 for r in gold_flags if r.severity == "high")
    n_medium = sum(1 for r in gold_flags if r.severity == "medium")

    if n_high >= 2:
        return 0.25, "tối đa 25% vốn nhàn rỗi do chênh lệch mua–bán và rủi ro ngắn hạn đang cao"
    if n_high == 1:
        return 0.35, "tối đa 35% vốn nhàn rỗi để hạn chế thiệt hại nếu phải bán sớm"
    if n_medium >= 2:
        return 0.45, "tối đa 45% vốn nhàn rỗi để giữ sự cân bằng tài sản"
    if product == "pnj-ring":
        return 0.55, "tối đa 55% vốn nhàn rỗi (vàng nhẫn 9999 linh hoạt chia nhỏ theo chỉ)"
    return 0.50, "tối đa 50% vốn nhàn rỗi để vẫn giữ phần tiền mặt dự phòng cơ hội"


def _evaluate_gold_cashflow_rules(
    *,
    product_name: str,
    cashflow: PersonalCashflow,
    cf_analysis: Any,
    cash_stress: Optional[Dict[str, Any]],
    gold_flags: List[TriggeredRule],
    minimum_reserve_months: int,
) -> List[TriggeredRule]:
    """Lớp B: Đánh giá 6 luật tương thích dòng tiền cá nhân (`CF-01` .. `CF-06`)."""
    rules: List[TriggeredRule] = []
    health = cf_analysis.financial_health
    impact = cf_analysis.investment_impact
    stress = cf_analysis.stress_test
    rec = cf_analysis.recommendation
    intended = cashflow.invest
    has_high_gold_flag = any(r.severity == "high" for r in gold_flags)

    # CF-01 (CRITICAL): Vượt thanh khoản hoặc dòng tiền hàng tháng không dương
    if intended > cashflow.liquidity or health.monthly_surplus <= 0:
        reasons: List[str] = []
        evidence: List[str] = []
        if intended > cashflow.liquidity:
            reasons.append(
                f"số tiền dự định mua ({_fmt_vnd(intended)}) vượt quá tiền mặt/thanh khoản hiện có ({_fmt_vnd(cashflow.liquidity)})"
            )
            evidence.extend(["cashflow.invest", "cashflow.liquidity"])
        if health.monthly_surplus <= 0:
            reasons.append(
                f"thu chi hàng tháng hiện không còn dư ({_fmt_vnd(health.monthly_surplus)}/tháng)"
            )
            evidence.append("cashflow_analysis.financial_health.monthly_surplus")
        rules.append(
            TriggeredRule(
                rule_id="CF-01",
                severity="critical",
                title="Không đủ tiền mặt sẵn có hoặc thu chi hàng tháng đang thâm hụt",
                detail=f"Chưa nên giải ngân vào {product_name}: {'; '.join(reasons)}.",
                evidence_fields=evidence,
                verification_item="Tuyệt đối không vay mượn hoặc rút tiền sinh hoạt đang thiếu hụt để mua vàng.",
            )
        )

    # CF-02 (HIGH): Áp lực trả nợ cao (DTI >= 40%)
    if (
        health.debt_to_income_ratio is not None
        and health.debt_to_income_ratio >= 0.40
        and intended > 0
        and (has_high_gold_flag or (impact.liquidity_allocation_ratio or 0) >= 0.25)
    ):
        rules.append(
            TriggeredRule(
                rule_id="CF-02",
                severity="high",
                title="Gánh nặng trả nợ hàng tháng đang cao (từ 40% thu nhập trở lên)",
                detail=(
                    f"Tiền trả nợ hiện chiếm {health.debt_to_income_ratio * 100:.1f}% thu nhập hàng tháng. "
                    f"Nếu mua vàng rồi cần tiền gấp, bạn dễ phải bán lỗ phần chênh lệch mua–bán."
                ),
                evidence_fields=["cashflow_analysis.financial_health.debt_to_income_ratio"],
                verification_item="Ưu tiên giảm gánh nặng trả nợ xuống dưới 35% thu nhập trước khi mua thêm vàng với tỷ trọng lớn.",
            )
        )

    # CF-03 (HIGH): Quỹ dự phòng tụt dưới ngưỡng sinh tồn 3 tháng
    if impact.emergency_runway_months is not None and impact.emergency_runway_months < 3.0 and intended > 0:
        rules.append(
            TriggeredRule(
                rule_id="CF-03",
                severity="high",
                title="Quỹ dự phòng sau khi mua tụt dưới ngưỡng tối thiểu 3 tháng",
                detail=(
                    f"Nếu dùng {_fmt_vnd(intended)} mua {product_name}, tiền mặt còn lại {_fmt_vnd(impact.remaining_liquidity)} "
                    f"chỉ đủ trang trải {impact.emergency_runway_months:.1f} tháng chi thiết yếu và trả nợ (< 3,0 tháng)."
                ),
                evidence_fields=[
                    "cashflow_analysis.investment_impact.remaining_liquidity",
                    "cashflow_analysis.investment_impact.emergency_runway_months",
                ],
                verification_item="Giữ tối thiểu 3–6 tháng chi phí thiết yếu bằng tiền mặt/tiền gửi linh hoạt để tránh phải bán vàng gấp khi có việc đột xuất.",
            )
        )
    # CF-04 (MEDIUM/HIGH): Quỹ dự phòng dưới mốc mục tiêu
    elif (
        impact.emergency_runway_months is not None
        and impact.emergency_runway_months < minimum_reserve_months
        and intended > 0
    ):
        severity = "high" if has_high_gold_flag else "medium"
        rules.append(
            TriggeredRule(
                rule_id="CF-04",
                severity=severity,
                title=f"Khoản mua làm quỹ dự phòng tụt dưới mốc mục tiêu {minimum_reserve_months} tháng",
                detail=(
                    f"Sau khi mua {_fmt_vnd(intended)}, quỹ dự phòng còn {impact.emergency_runway_months:.1f} tháng "
                    f"(mốc mục tiêu {minimum_reserve_months} tháng; phần vốn nhàn rỗi tối đa hiện có là {_fmt_vnd(rec.suggested_max_investment)})."
                ),
                evidence_fields=[
                    "cashflow_analysis.investment_impact.emergency_runway_months",
                    "cashflow_analysis.recommendation.suggested_max_investment",
                ],
                verification_item="Hạ số tiền mua về trong phần vốn nhàn rỗi vượt quỹ dự phòng để yên tâm nắm giữ dài hạn.",
            )
        )

    # CF-05 (MEDIUM): Dồn tỷ trọng quá lớn một lần
    if (
        intended > 0
        and rec.suggested_max_investment > 0
        and intended > 0.65 * rec.suggested_max_investment
        and (impact.liquidity_allocation_ratio is not None and impact.liquidity_allocation_ratio >= 0.35)
    ):
        pct_of_investable = (intended / rec.suggested_max_investment) * 100.0
        rules.append(
            TriggeredRule(
                rule_id="CF-05",
                severity="medium",
                title="Đang dồn tỷ trọng lớn vốn nhàn rỗi vào một lần mua vàng",
                detail=(
                    f"Khoản mua {_fmt_vnd(intended)} chiếm {pct_of_investable:.0f}% vốn nhàn rỗi tối đa "
                    f"và {impact.liquidity_allocation_ratio * 100:.1f}% tổng tiền mặt sẵn có."
                ),
                evidence_fields=[
                    "cashflow_analysis.recommendation.suggested_max_investment",
                    "cashflow_analysis.investment_impact.liquidity_allocation_ratio",
                ],
                verification_item="Nên chia thành 2–3 đợt mua rải đều theo thời gian thay vì xuống tiền một lần.",
            )
        )

    # CF-06 (HIGH): Cú sốc kép (giảm thu nhập + lỗ đuôi vàng/cú sốc kép lịch sử)
    worst_loss = None
    if cash_stress:
        candidates = [
            cash_stress.get("selected_cvar_loss"),
            cash_stress.get("historical_joint_stress_loss"),
        ]
        valid = [float(v) for v in candidates if v is not None and float(v) > 0]
        if valid:
            worst_loss = max(valid)
    if intended > 0 and worst_loss is not None:
        surplus_months_wiped = (worst_loss / health.monthly_surplus) if health.monthly_surplus > 0 else None
        liquidity_hit_ratio = (worst_loss / cashflow.liquidity) if cashflow.liquidity > 0 else None
        double_shock_breach = (
            stress.stressed_monthly_surplus < 0
            and stress.deficit_runway_months is not None
            and stress.deficit_runway_months < minimum_reserve_months
            and (surplus_months_wiped is None or surplus_months_wiped >= 1.5)
        )
        severe_liquidity_hit = liquidity_hit_ratio is not None and liquidity_hit_ratio >= 0.15
        if double_shock_breach or severe_liquidity_hit:
            loss_ctx = (
                f"tương đương {surplus_months_wiped:.1f} tháng tiết kiệm ròng ({liquidity_hit_ratio * 100:.1f}% tiền mặt sẵn có)"
                if surplus_months_wiped is not None and liquidity_hit_ratio is not None
                else f"chiếm {liquidity_hit_ratio * 100:.1f}% tiền mặt sẵn có"
                if liquidity_hit_ratio is not None
                else "trong khi không còn thanh khoản dự phòng"
            )
            rules.append(
                TriggeredRule(
                    rule_id="CF-06",
                    severity="high",
                    title="Áp lực nếu thu nhập giảm đúng lúc giá vàng điều chỉnh mạnh",
                    detail=(
                        f"Trong kịch bản xấu nhất (CVaR 95% / cú sốc kép lịch sử), khoản {_fmt_vnd(intended)} mua {product_name} "
                        f"có thể tạm giảm ~{_fmt_vnd(worst_loss)} ({loss_ctx}). Nếu đồng thời thu nhập giảm {stress.income_drop_pct:.0f}% "
                        f"và chi phí tăng {stress.expense_increase_pct:.0f}%, bạn dễ bị ép bán cắt lỗ."
                    ),
                    evidence_fields=[
                        "cash_stress.selected_cvar_loss",
                        "cash_stress.historical_joint_stress_loss",
                        "cashflow_analysis.stress_test.deficit_runway_months",
                    ],
                    verification_item="Giảm quy mô mua vàng sao cho ngay cả khi giá giảm tạm thời cũng không ảnh hưởng đến tiền sinh hoạt.",
                )
            )

    return rules


def evaluate_gold_suitability(
    quant_report: Dict[str, Any],
    *,
    product: str = "sjc",
    product_name: str = "Vàng miếng SJC",
    intended_investment_vnd: float = 0.0,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    income_drop_pct: float = DEFAULT_INCOME_DROP_PCT,
    expense_increase_pct: float = DEFAULT_EXPENSE_INCREASE_PCT,
    minimum_reserve_months: int = DEFAULT_MINIMUM_RESERVE_MONTHS,
) -> Dict[str, Any]:
    """Tổng hợp đầy đủ Order Reality + Cash Stress + Personal Cashflow Shield + Gold Risk Flags."""
    amount = _validate_intended_amount(intended_investment_vnd)
    order_reality = compute_gold_order_reality(quant_report, amount, product=product)
    cash_stress = compute_gold_cash_stress(quant_report, amount)
    gold_flags = evaluate_gold_risk_flags(quant_report, product_name=product_name)
    cap_ratio, cap_reason = _compute_gold_allocation_cap(gold_flags, product=product)

    cashflow_flags: List[TriggeredRule] = []
    cf_analysis_dict: Optional[Dict[str, Any]] = None
    cashflow_checked = False
    cashflow_investable_surplus_vnd: Optional[int] = None
    recommended_max_for_gold_vnd: Optional[int] = None
    post_runway: Optional[float] = None
    remaining_liquidity: Optional[float] = None
    monthly_surplus: Optional[float] = None
    liquidity_allocation_pct: Optional[float] = None
    cvar_in_surplus_months: Optional[float] = None

    if personal_cashflow is not None:
        cashflow = _coerce_personal_cashflow(personal_cashflow, amount)
        cf_analysis = analyze_cashflow(
            cashflow,
            income_drop_pct=income_drop_pct,
            expense_increase_pct=expense_increase_pct,
            minimum_reserve_months=minimum_reserve_months,
        )
        cashflow_checked = True
        cf_analysis_dict = asdict(cf_analysis)
        health = cf_analysis.financial_health
        impact = cf_analysis.investment_impact
        rec = cf_analysis.recommendation

        cashflow_flags = _evaluate_gold_cashflow_rules(
            product_name=product_name,
            cashflow=cashflow,
            cf_analysis=cf_analysis,
            cash_stress=cash_stress,
            gold_flags=gold_flags,
            minimum_reserve_months=minimum_reserve_months,
        )

        cashflow_investable_surplus_vnd = int(round(rec.suggested_max_investment))
        if health.monthly_surplus <= 0 or cashflow_investable_surplus_vnd <= 0:
            recommended_max_for_gold_vnd = 0
        else:
            recommended_max_for_gold_vnd = int(round(cashflow_investable_surplus_vnd * cap_ratio))

        post_runway = round(impact.emergency_runway_months, 2) if impact.emergency_runway_months is not None else None
        remaining_liquidity = round(impact.remaining_liquidity, 2)
        monthly_surplus = round(health.monthly_surplus, 2)
        liquidity_allocation_pct = (
            round(impact.liquidity_allocation_ratio * 100.0, 1)
            if impact.liquidity_allocation_ratio is not None
            else None
        )
        sel_cvar_loss = (cash_stress or {}).get("selected_cvar_loss")
        if sel_cvar_loss is not None and health.monthly_surplus > 0:
            cvar_in_surplus_months = round(float(sel_cvar_loss) / health.monthly_surplus, 2)

    all_flags = cashflow_flags + gold_flags

    # Determine final suitability verdict
    if any(r.severity == "critical" for r in all_flags):
        status = "BLOCKED"
    else:
        high_cf = sum(1 for r in cashflow_flags if r.severity == "high")
        high_gld = sum(1 for r in gold_flags if r.severity == "high")
        med_all = sum(1 for r in all_flags if r.severity == "medium")

        if high_cf > 0 or high_gld >= 2:
            status = "NOT_SUITABLE"
        elif cashflow_checked and amount > 0 and recommended_max_for_gold_vnd == 0:
            status = "NOT_SUITABLE"
        elif high_gld >= 1 or med_all > 0:
            status = "CAUTION"
        elif (
            cashflow_checked
            and amount > 0
            and recommended_max_for_gold_vnd is not None
            and amount > recommended_max_for_gold_vnd
        ):
            status = "CAUTION"
        elif amount > 0 and product == "sjc" and not order_reality["meets_standard_unit"]:
            status = "CAUTION"
        else:
            status = "SUITABLE"

    # Build plain-Vietnamese verdict & actionable steps
    if status == "BLOCKED":
        verdict_vi = (
            f"Không nên mua {product_name} ở thời điểm này vì khoản {_fmt_vnd(amount)} "
            f"vượt khả năng tiền mặt sẵn có hoặc thu chi hàng tháng đang âm."
        )
    elif status == "NOT_SUITABLE":
        if cashflow_checked and recommended_max_for_gold_vnd == 0:
            verdict_vi = (
                f"Chưa phù hợp mua {product_name}: bạn cần giữ toàn bộ tiền mặt hiện có "
                f"cho quỹ dự phòng {minimum_reserve_months} tháng trước khi mua vàng."
            )
        elif cashflow_checked and recommended_max_for_gold_vnd is not None and recommended_max_for_gold_vnd > 0:
            verdict_vi = (
                f"Khoản {_fmt_vnd(amount)} đang vượt ngưỡng an toàn cho ví tiền của bạn. "
                f"Mức đề xuất an toàn cho {product_name} hiện tối đa khoảng {_fmt_vnd(recommended_max_for_gold_vnd)}."
            )
        else:
            verdict_vi = (
                f"Chưa thuận lợi để mua ngay {product_name} do chênh lệch mua–bán và rủi ro ngắn hạn đang ở mức cao."
            )
    elif status == "CAUTION":
        if cashflow_checked and recommended_max_for_gold_vnd is not None and amount > recommended_max_for_gold_vnd:
            verdict_vi = (
                f"Cần cân nhắc trước khi mua {_fmt_vnd(amount)} {product_name}: số tiền này đang cao hơn "
                f"mức an toàn gợi ý ({_fmt_vnd(recommended_max_for_gold_vnd)})."
            )
        else:
            verdict_vi = (
                f"Có thể cân nhắc mua {product_name} nếu xác định giữ dài hạn, nhưng cần chú ý "
                f"chênh lệch mua–bán ({order_reality['spread_pct']:.2f}%) và các cảnh báo bên dưới."
            )
    else:
        if cashflow_checked:
            verdict_vi = (
                f"Khoản {_fmt_vnd(amount)} vào {product_name} nằm trong vùng an toàn với dòng tiền hiện tại "
                f"(quỹ dự phòng còn {post_runway:.1f} tháng)."
                if post_runway is not None
                else f"Khoản {_fmt_vnd(amount)} vào {product_name} phù hợp với dòng tiền hiện tại."
            )
        else:
            verdict_vi = (
                f"Các chỉ số chênh lệch mua–bán và rủi ro của {product_name} đang ở mức chấp nhận được. "
                f"Hãy nhập thêm Dòng tiền cá nhân để kiểm tra chính xác mức an toàn cho ví tiền của bạn."
            )

    steps: List[str] = []
    if status == "BLOCKED":
        steps.append("Tạm dừng kế hoạch mua vàng; ưu tiên cân bằng thu chi dương và tích lũy tiền mặt trước.")
    elif cashflow_checked and recommended_max_for_gold_vnd is not None and amount > recommended_max_for_gold_vnd > 0:
        steps.append(
            f"Điều chỉnh số tiền mua xuống tối đa {_fmt_vnd(recommended_max_for_gold_vnd)} để bảo toàn quỹ dự phòng {minimum_reserve_months} tháng."
        )
    if not cashflow_checked:
        steps.append("Nhập hoặc kết nối hồ sơ Dòng tiền cá nhân để hệ thống tự tính hạn mức mua vàng an toàn cho riêng bạn.")
    if amount > 0 and product == "sjc" and not order_reality["meets_standard_unit"]:
        steps.append("Với số tiền nhỏ hơn 1 lượng SJC, cân nhắc chọn Nhẫn trơn PNJ 9999 để dễ mua lẻ theo từng chỉ.")
    for flag in all_flags:
        if flag.verification_item and flag.verification_item not in steps:
            steps.append(flag.verification_item)
        if len(steps) >= 4:
            break

    suggested_tranches = 1
    if status in {"CAUTION", "NOT_SUITABLE"} and amount >= 30_000_000:
        suggested_tranches = 3
    elif amount >= 50_000_000 or any(f.rule_id == "GLD-RF01" for f in gold_flags):
        suggested_tranches = 2

    sizing_recommendation = {
        "cashflow_investable_surplus_vnd": cashflow_investable_surplus_vnd,
        "gold_allocation_cap_pct": round(cap_ratio * 100.0, 1),
        "cap_reason_vi": cap_reason,
        "recommended_max_for_gold_vnd": recommended_max_for_gold_vnd,
        "suggested_tranches": suggested_tranches,
    }

    cashflow_fit = {
        "suitability_status": status,
        "verdict_vi": verdict_vi,
        "cashflow_checked": cashflow_checked,
        "intended_investment_vnd": round(amount, 2),
        "monthly_surplus_vnd": monthly_surplus,
        "remaining_liquidity_vnd": remaining_liquidity,
        "post_investment_runway_months": post_runway,
        "liquidity_allocation_pct": liquidity_allocation_pct,
        "cvar_loss_in_surplus_months": cvar_in_surplus_months,
    }

    return {
        "suitability_status": status,
        "cashflow_checked": cashflow_checked,
        "order_reality": order_reality,
        "cash_stress": cash_stress,
        "sizing_recommendation": sizing_recommendation,
        "cashflow_fit": cashflow_fit,
        "cashflow_analysis": cf_analysis_dict,
        "gold_risk_flags": [r.to_dict() for r in gold_flags],
        "cashflow_risk_flags": [r.to_dict() for r in cashflow_flags],
        "risk_flags": [r.to_dict() for r in all_flags],
        "actionable_steps": steps,
    }

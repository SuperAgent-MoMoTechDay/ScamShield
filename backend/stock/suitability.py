"""Tính năng 3 — Kiểm tra Tương thích Dòng tiền Cá nhân, Lô giao dịch VN & Bộ lọc Chống Rủi ro.

100% Python thuần (tất định, chạy < 2ms, không gọi LLM/API ngoài), gồm 3 lớp:
    - Lớp A: Thực tế khớp lệnh TTCK Việt Nam (lô chẵn 100 cp, phí mua 0,15%, phí+thuế bán 0,25%, T+2.5)
    - Lớp B: Khiên Dòng tiền Cá nhân (`CF-01`..`CF-06` + Double-Shock Stress Test bằng VNĐ)
    - Lớp C: Khiên Cổ phiếu (`STK-RF01`..`STK-RF06` từ `backend/stock/rules.py`)
"""

from __future__ import annotations

import math
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from backend.cashflow_analysis import analyze_cashflow
from backend.DataContract.data_contracts import PersonalCashflow
from backend.FraudDetection.rules.common import TriggeredRule
from backend.stock.loader import (
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_QUANT_PATH,
    DEFAULT_SCORECARDS_PATH,
    get_symbol_fundamentals,
    get_symbol_quant,
    get_symbol_scorecard,
)
from backend.stock.quant.monte_carlo import stress_test_investment
from backend.stock.rules import evaluate_stock_red_flags

VN_BOARD_LOT_SHARES = 100
DEFAULT_BUY_FEE_RATE = 0.0015  # 0.15% phí mua chứng khoán phổ biến tại VN
DEFAULT_SELL_FEE_AND_TAX_RATE = 0.0025  # 0.15% phí bán + 0.10% thuế TNCN chuyển nhượng
VN_SETTLEMENT_CYCLE = "T+2.5"

DEFAULT_INCOME_DROP_PCT = 30.0
DEFAULT_EXPENSE_INCREASE_PCT = 10.0
DEFAULT_MINIMUM_RESERVE_MONTHS = 6


def _fmt_vnd(amount: Optional[float]) -> str:
    if amount is None:
        return "N/A"
    return f"{int(round(amount)):,} ₫".replace(",", ".")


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


def _total_cost_for_board_lots(lots: int, price: float, buy_fee_rate: float) -> Tuple[int, int, int]:
    """Tính chính xác (order_value_vnd, buy_fee_vnd, total_cost_vnd) cho `lots` lô chẵn 100 cp."""
    if lots <= 0:
        return 0, 0, 0
    shares = lots * VN_BOARD_LOT_SHARES
    order_value_vnd = int(round(shares * price))
    buy_fee_vnd = int(math.ceil(order_value_vnd * buy_fee_rate)) if order_value_vnd > 0 else 0
    return order_value_vnd, buy_fee_vnd, order_value_vnd + buy_fee_vnd


def _max_affordable_board_lots(amount_vnd: float, price: float, buy_fee_rate: float) -> int:
    """Tìm số lô chẵn tối đa k sao cho total_cost(k) <= round(amount_vnd) < total_cost(k + 1)."""
    budget = int(round(amount_vnd))
    if budget <= 0 or price <= 0:
        return 0
    lot_gross = price * VN_BOARD_LOT_SHARES
    unit_cost_est = lot_gross * (1.0 + buy_fee_rate)
    lots = int(budget // unit_cost_est) if unit_cost_est > 0 else 0
    while _total_cost_for_board_lots(lots + 1, price, buy_fee_rate)[2] <= budget:
        lots += 1
    while lots > 0 and _total_cost_for_board_lots(lots, price, buy_fee_rate)[2] > budget:
        lots -= 1
    return lots


def compute_vn_order_reality(
    close_price_vnd: float,
    intended_investment_vnd: float,
    *,
    exchange: str = "HOSE",
    buy_fee_rate: float = DEFAULT_BUY_FEE_RATE,
    sell_fee_and_tax_rate: float = DEFAULT_SELL_FEE_AND_TAX_RATE,
) -> Dict[str, Any]:
    """Lớp A: Quy đổi số tiền dự định mua sang lô chẵn 100 cổ phiếu, phí/thuế & T+2.5 tại TTCK VN."""
    amount = _validate_intended_amount(intended_investment_vnd)
    if (
        isinstance(close_price_vnd, bool)
        or not isinstance(close_price_vnd, (int, float))
        or not math.isfinite(close_price_vnd)
        or close_price_vnd <= 0
    ):
        raise ValueError("close_price_vnd must be a positive finite number")

    price = float(close_price_vnd)
    _, _, min_lot_cost_vnd = _total_cost_for_board_lots(1, price, buy_fee_rate)
    affordable_lots = _max_affordable_board_lots(amount, price, buy_fee_rate)
    affordable_shares = affordable_lots * VN_BOARD_LOT_SHARES
    order_value_vnd, buy_fee_vnd, total_cost_vnd = _total_cost_for_board_lots(
        affordable_lots, price, buy_fee_rate
    )
    unallocated_cash_vnd = max(0, int(round(amount)) - total_cost_vnd)
    can_buy_board_lot = affordable_lots >= 1
    round_trip_cost_pct = round((buy_fee_rate + sell_fee_and_tax_rate) * 100.0, 2)

    if amount == 0:
        note_vi = (
            f"1 lô chẵn ({VN_BOARD_LOT_SHARES} cp) trên sàn {exchange} cần tối thiểu {_fmt_vnd(min_lot_cost_vnd)} "
            f"(đã gồm phí mua {buy_fee_rate * 100:.2f}%)."
        )
    elif not can_buy_board_lot:
        note_vi = (
            f"Số tiền {_fmt_vnd(amount)} chưa đủ mua 1 lô chẵn {VN_BOARD_LOT_SHARES} cp trên {exchange} "
            f"(cần tối thiểu {_fmt_vnd(min_lot_cost_vnd)}). Giao dịch lô lẻ (1–99 cp) thường kém thanh khoản và bất lợi chênh lệch giá."
        )
    else:
        note_vi = (
            f"Với {_fmt_vnd(amount)}, bạn mua được tối đa {affordable_shares:,} cp ({affordable_lots} lô chẵn) "
            f"hết khoảng {_fmt_vnd(total_cost_vnd)} (gồm phí mua ~{_fmt_vnd(buy_fee_vnd)}), dư {_fmt_vnd(unallocated_cash_vnd)} tiền mặt. "
            f"Lưu ý chu kỳ thanh toán {VN_SETTLEMENT_CYCLE} khi bán và chi phí khứ hồi ~{round_trip_cost_pct:.2f}%."
        ).replace(",", ".")

    return {
        "exchange": exchange,
        "close_price_vnd": round(price, 2),
        "board_lot_shares": VN_BOARD_LOT_SHARES,
        "min_lot_cost_vnd": min_lot_cost_vnd,
        "can_buy_board_lot": can_buy_board_lot,
        "affordable_board_lots": affordable_lots,
        "affordable_shares": affordable_shares,
        "estimated_order_value_vnd": order_value_vnd,
        "estimated_buy_fee_vnd": buy_fee_vnd,
        "estimated_total_cost_vnd": total_cost_vnd,
        "unallocated_cash_vnd": unallocated_cash_vnd,
        "estimated_round_trip_cost_pct": round_trip_cost_pct,
        "settlement_cycle": VN_SETTLEMENT_CYCLE,
        "note_vi": note_vi,
    }


def _compute_stock_allocation_cap(
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    stock_flags: List[TriggeredRule],
) -> Tuple[float, str]:
    """Xác định tỷ lệ trần giải ngân (0.0 .. 1.0 trên phần vốn nhàn rỗi) dựa trên rủi ro của mã."""
    overall_score = float(scorecard.get("overall_score") or 0.0)
    stability_score = float((quant.get("summary") or {}).get("quant_stability_score") or 0.0)

    n_critical = sum(1 for r in stock_flags if r.severity == "critical")
    n_high = sum(1 for r in stock_flags if r.severity == "high")
    n_medium = sum(1 for r in stock_flags if r.severity == "medium")

    if n_critical > 0 or n_high >= 2 or overall_score < 40.0:
        return 0.0, "Không khuyến nghị giải ngân mới do rủi ro cơ bản/định lượng ở mức cao."
    if n_high == 1 or overall_score < 55.0 or stability_score < 40.0:
        return 0.20, "Chỉ nên thăm dò tối đa 20% phần vốn nhàn rỗi vượt quỹ dự phòng."
    if n_medium > 0 or overall_score < 68.0 or stability_score < 55.0:
        return 0.60, "Nên giới hạn tối đa 60% phần vốn nhàn rỗi và giải ngân chia đợt."
    return 1.00, "Cổ phiếu có nền tảng cơ bản và độ ổn định tốt, có thể phân bổ trong hạn mức vốn nhàn rỗi."


def _evaluate_cashflow_rules(
    *,
    symbol: str,
    cashflow: PersonalCashflow,
    cf_analysis: Any,
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    stock_flags: List[TriggeredRule],
    stock_stress: Dict[str, Any],
    minimum_reserve_months: int,
) -> List[TriggeredRule]:
    """Lớp B: Đánh giá 6 luật cứng tương thích ví tiền (`CF-01` .. `CF-06`)."""
    rules: List[TriggeredRule] = []
    health = cf_analysis.financial_health
    impact = cf_analysis.investment_impact
    stress = cf_analysis.stress_test
    rec = cf_analysis.recommendation

    intended = cashflow.invest
    overall_score = float(scorecard.get("overall_score") or 0.0)
    stability_score = float((quant.get("summary") or {}).get("quant_stability_score") or 0.0)
    risk_tier = str((quant.get("summary") or {}).get("risk_tier") or "UNKNOWN")
    has_high_stock_flag = any(r.severity in {"high", "critical"} for r in stock_flags)

    # --- CF-01 (CRITICAL): Vượt thanh khoản sẵn có hoặc dòng tiền hàng tháng đang âm ---
    if intended > cashflow.liquidity or health.monthly_surplus <= 0:
        reasons: List[str] = []
        evidence: List[str] = []
        if intended > cashflow.liquidity:
            reasons.append(
                f"số tiền dự định mua ({_fmt_vnd(intended)}) vượt quá thanh khoản sẵn có ({_fmt_vnd(cashflow.liquidity)})"
            )
            evidence.extend(["cashflow.invest", "cashflow.liquidity"])
        if health.monthly_surplus <= 0:
            reasons.append(
                f"dòng tiền ròng hàng tháng không dương ({_fmt_vnd(health.monthly_surplus)}/tháng)"
            )
            evidence.append("cashflow_analysis.financial_health.monthly_surplus")
        rules.append(
            TriggeredRule(
                rule_id="CF-01",
                severity="critical",
                title="Không đủ thanh khoản hoặc dòng tiền hàng tháng đang thâm hụt",
                detail=f"Chặn giải ngân vào {symbol}: {'; '.join(reasons)}.",
                evidence_fields=evidence,
                verification_item="Tuyệt đối không vay nợ/dùng margin hoặc rút tiền sinh hoạt đang thiếu hụt để mua cổ phiếu.",
            )
        )

    # --- CF-02 (HIGH): Gánh nặng trả nợ cao (DTI >= 40%) nhưng chọn mã biến động/rủi ro cao ---
    if health.debt_to_income_ratio is not None and health.debt_to_income_ratio >= 0.40 and (risk_tier == "HIGH" or stability_score < 50.0):
        rules.append(
            TriggeredRule(
                rule_id="CF-02",
                severity="high",
                title="Áp lực trả nợ hàng tháng cao, không phù hợp cổ phiếu biến động mạnh",
                detail=(
                    f"Tỷ lệ trả nợ/thu nhập (DTI) hiện ở mức {health.debt_to_income_ratio * 100:.1f}% (>=40%), "
                    f"trong khi {symbol} có mức độ rủi ro giá cao (risk_tier={risk_tier}, điểm ổn định={stability_score:.1f}/100)."
                ),
                evidence_fields=[
                    "cashflow_analysis.financial_health.debt_to_income_ratio",
                    "quant.summary.risk_tier",
                    "quant.summary.quant_stability_score",
                ],
                verification_item="Ưu tiên giảm gánh nặng nợ hàng tháng xuống dưới 35–40% thu nhập trước khi mua cổ phiếu biến động cao.",
            )
        )

    # --- CF-03 (HIGH): Xâm phạm mốc sinh tồn tối thiểu < 3 tháng chi thiết yếu + trả nợ ---
    if impact.emergency_runway_months is not None and impact.emergency_runway_months < 3.0 and intended > 0:
        rules.append(
            TriggeredRule(
                rule_id="CF-03",
                severity="high",
                title="Quỹ dự phòng sau đầu tư tụt dưới ngưỡng sinh tồn 3 tháng",
                detail=(
                    f"Nếu giải ngân {_fmt_vnd(intended)} vào {symbol}, thanh khoản còn lại {_fmt_vnd(impact.remaining_liquidity)} "
                    f"chỉ đủ duy trì {impact.emergency_runway_months:.1f} tháng chi thiết yếu + trả nợ (< 3,0 tháng)."
                ),
                evidence_fields=[
                    "cashflow_analysis.investment_impact.remaining_liquidity",
                    "cashflow_analysis.investment_impact.emergency_runway_months",
                ],
                verification_item="Giữ nguyên tối thiểu 3–6 tháng chi phí thiết yếu bằng tiền mặt/tiền gửi thanh khoản cao, không đưa vào cổ phiếu.",
            )
        )
    # --- CF-04 (HIGH/MEDIUM): Quỹ dự phòng mỏng (3 .. < target) ---
    elif impact.emergency_runway_months is not None and impact.emergency_runway_months < minimum_reserve_months and intended > 0:
        risky_for_thin_buffer = stability_score < 45.0 or overall_score < 55.0 or has_high_stock_flag
        severity = "high" if risky_for_thin_buffer else "medium"
        if risky_for_thin_buffer:
            title = "Quỹ dự phòng mỏng nhưng chọn cổ phiếu nền tảng yếu / biến động mạnh"
            detail = (
                f"Sau khi mua {_fmt_vnd(intended)}, quỹ dự phòng chỉ còn {impact.emergency_runway_months:.1f} tháng "
                f"(< mốc {minimum_reserve_months} tháng), trong khi {symbol} có điểm cơ bản {overall_score:.1f}/100 "
                f"và điểm ổn định giá {stability_score:.1f}/100."
            )
        else:
            title = f"Khoản đầu tư làm quỹ dự phòng tụt dưới mốc mục tiêu {minimum_reserve_months} tháng"
            detail = (
                f"Sau khi giải ngân {_fmt_vnd(intended)} vào {symbol}, quỹ dự phòng còn {impact.emergency_runway_months:.1f} tháng "
                f"(mức an toàn mục tiêu là {minimum_reserve_months} tháng, tối đa gợi ý {_fmt_vnd(rec.suggested_max_investment)})."
            )
        rules.append(
            TriggeredRule(
                rule_id="CF-04",
                severity=severity,
                title=title,
                detail=detail,
                evidence_fields=[
                    "cashflow_analysis.investment_impact.emergency_runway_months",
                    "cashflow_analysis.recommendation.suggested_max_investment",
                    "scorecard.overall_score",
                    "quant.summary.quant_stability_score",
                ],
                verification_item="Giảm quy mô xuống tiền về trong hạn mức vốn nhàn rỗi để bảo toàn quỹ dự phòng.",
            )
        )

    # --- CF-05 (MEDIUM): Rủi ro tập trung quá mức vào 1 cổ phiếu duy nhất ---
    is_top_tier_bluechip = overall_score >= 68.0 and stability_score >= 55.0 and not has_high_stock_flag
    exceeds_half_surplus = rec.suggested_max_investment > 0 and intended > 0.50 * rec.suggested_max_investment
    large_or_heavy_single_bet = intended >= 50_000_000 or (
        impact.liquidity_allocation_ratio is not None and impact.liquidity_allocation_ratio >= 0.35
    )
    if intended > 0 and exceeds_half_surplus and (not is_top_tier_bluechip or large_or_heavy_single_bet):
        pct_of_investable = (intended / rec.suggested_max_investment) * 100.0
        rules.append(
            TriggeredRule(
                rule_id="CF-05",
                severity="medium",
                title="Rủi ro tập trung quá lớn vào một mã cổ phiếu duy nhất",
                detail=(
                    f"Khoản mua {_fmt_vnd(intended)} chiếm {pct_of_investable:.0f}% phần vốn nhàn rỗi tối đa "
                    f"({_fmt_vnd(rec.suggested_max_investment)}) và {impact.liquidity_allocation_ratio * 100:.1f}% tổng thanh khoản."
                ),
                evidence_fields=[
                    "cashflow_analysis.recommendation.suggested_max_investment",
                    "cashflow_analysis.investment_impact.liquidity_allocation_ratio",
                ],
                verification_item="Không nên dồn toàn bộ vốn nhàn rỗi vào 1 mã duy nhất; hãy chia 2–3 đợt giải ngân hoặc phân bổ đa dạng.",
            )
        )

    # --- CF-06 (HIGH): Double-Shock Stress Test (Cú sốc thu nhập + Đuôi lỗ 5% cổ phiếu) ---
    cvar_loss_vnd = stock_stress.get("conservative_monthly_cvar_loss_vnd")
    if intended > 0 and cvar_loss_vnd is not None and cvar_loss_vnd > 0:
        surplus_months_wiped = (cvar_loss_vnd / health.monthly_surplus) if health.monthly_surplus > 0 else None
        liquidity_hit_ratio = cvar_loss_vnd / cashflow.liquidity if cashflow.liquidity > 0 else None
        double_shock_breach = (
            stress.stressed_monthly_surplus < 0
            and stress.deficit_runway_months is not None
            and stress.deficit_runway_months < minimum_reserve_months
            and (surplus_months_wiped is None or surplus_months_wiped >= 1.0)
        )
        severe_liquidity_hit = liquidity_hit_ratio is not None and liquidity_hit_ratio >= 0.15
        if double_shock_breach or severe_liquidity_hit:
            if liquidity_hit_ratio is None:
                loss_context = "trong khi không có thanh khoản sẵn có để bù lỗ"
            elif surplus_months_wiped is not None:
                loss_context = f"tương đương {surplus_months_wiped:.1f} tháng tiết kiệm ròng ({liquidity_hit_ratio * 100:.1f}% tổng thanh khoản)"
            else:
                loss_context = f"chiếm {liquidity_hit_ratio * 100:.1f}% tổng thanh khoản sẵn có"
            deficit_context = (
                f"quỹ thanh khoản còn lại chỉ gồng thâm hụt được {stress.deficit_runway_months:.1f} tháng."
                if stress.deficit_runway_months is not None
                else "dòng tiền sau stress vẫn không âm, nhưng mức lỗ có thể ảnh hưởng lớn đến thanh khoản."
            )
            rules.append(
                TriggeredRule(
                    rule_id="CF-06",
                    severity="high",
                    title="Cảnh báo Cú sốc kép: Áp lực bán cắt lỗ đáy nếu đồng thời giảm thu nhập & cổ phiếu sập mạnh",
                    detail=(
                        f"Trong 5% kịch bản tháng xấu nhất (Conservative CVaR 95%), khoản {_fmt_vnd(intended)} vào {symbol} "
                        f"có thể tạm lỗ ~{_fmt_vnd(cvar_loss_vnd)} ({loss_context}). "
                        f"Nếu đồng thời thu nhập giảm {stress.income_drop_pct:.0f}% và chi phí tăng {stress.expense_increase_pct:.0f}%, "
                        f"{deficit_context}"
                    ),
                    evidence_fields=[
                        "stress_test_vnd.conservative_monthly_cvar_loss_vnd",
                        "cashflow_analysis.stress_test.stressed_monthly_surplus",
                        "cashflow_analysis.stress_test.deficit_runway_months",
                    ],
                    verification_item="Hạ quy mô đầu tư sao cho mức lỗ đuôi xấu 1 tháng không vượt quá ngưỡng chịu đựng tâm lý và không buộc phải bán tháo lấy tiền sinh hoạt.",
                )
            )

    return rules


def _determine_verdict(
    *,
    intended_investment_vnd: float,
    cashflow_checked: bool,
    cashflow_flags: List[TriggeredRule],
    stock_flags: List[TriggeredRule],
    scorecard: Dict[str, Any],
    order_reality: Dict[str, Any],
    recommended_max_for_stock_vnd: Optional[int],
) -> str:
    """Tổng hợp trạng thái cuối cùng: SUITABLE | CAUTION | NOT_SUITABLE | BLOCKED."""
    all_flags = cashflow_flags + stock_flags
    if any(r.severity == "critical" for r in all_flags):
        return "BLOCKED"

    overall_score = float(scorecard.get("overall_score") or 0.0)
    high_cf = sum(1 for r in cashflow_flags if r.severity == "high")
    high_stk = sum(1 for r in stock_flags if r.severity == "high")
    medium_all = sum(1 for r in all_flags if r.severity == "medium")

    if high_cf > 0 or high_stk >= 2 or (high_stk >= 1 and overall_score < 55.0):
        return "NOT_SUITABLE"
    if (
        cashflow_checked
        and intended_investment_vnd > 0
        and recommended_max_for_stock_vnd is not None
        and recommended_max_for_stock_vnd == 0
    ):
        return "NOT_SUITABLE"

    if high_stk >= 1 or medium_all > 0:
        return "CAUTION"
    if intended_investment_vnd > 0 and not order_reality["can_buy_board_lot"]:
        return "CAUTION"
    if (
        cashflow_checked
        and intended_investment_vnd > 0
        and recommended_max_for_stock_vnd is not None
        and intended_investment_vnd > recommended_max_for_stock_vnd
    ):
        return "CAUTION"

    return "SUITABLE"


def _build_guidance_and_actions(
    *,
    symbol: str,
    verdict: str,
    intended_investment_vnd: float,
    cashflow_checked: bool,
    cf_analysis: Any,
    order_reality: Dict[str, Any],
    stock_stress: Dict[str, Any],
    recommended_max_for_stock_vnd: Optional[int],
    recommended_shares: Optional[int],
    cap_reason: str,
    cashflow_flags: List[TriggeredRule],
    stock_flags: List[TriggeredRule],
) -> Tuple[str, List[str]]:
    actions: List[str] = []

    if verdict == "BLOCKED":
        guidance = (
            f"Không nên giải ngân vào {symbol} lúc này do vi phạm giới hạn thanh khoản hoặc dòng tiền ròng hàng tháng đang âm."
        )
        actions.append("Cân bằng lại thu chi hàng tháng và tích lũy quỹ dự phòng tiền mặt trước khi tham gia cổ phiếu.")
    elif verdict == "NOT_SUITABLE":
        guidance = (
            f"Khoản dự định {_fmt_vnd(intended_investment_vnd)} vào {symbol} hiện KHÔNG PHÙ HỢP với hồ sơ rủi ro "
            f"({len(cashflow_flags)} cảnh báo dòng tiền, {len(stock_flags)} cảnh báo cổ phiếu)."
        )
        if cashflow_checked and recommended_max_for_stock_vnd is not None:
            if recommended_max_for_stock_vnd == 0:
                actions.append(f"Mức giải ngân khuyến nghị cho {symbol} hiện tại: 0 ₫ ({cap_reason})")
            elif recommended_shares and recommended_shares >= VN_BOARD_LOT_SHARES:
                actions.append(
                    f"Nếu vẫn muốn thăm dò, hạ quy mô xuống tối đa {_fmt_vnd(recommended_max_for_stock_vnd)} "
                    f"(tối đa {recommended_shares:,} cp chẵn).".replace(",", ".")
                )
            else:
                actions.append(
                    f"Hạn mức an toàn cho {symbol} ({_fmt_vnd(recommended_max_for_stock_vnd)}) chưa đủ 1 lô chẵn "
                    f"({_fmt_vnd(order_reality['min_lot_cost_vnd'])}); nên tạm đứng ngoài quan sát."
                )
    elif verdict == "CAUTION":
        guidance = (
            f"Cần THẬN TRỌNG khi giải ngân {_fmt_vnd(intended_investment_vnd)} vào {symbol}: "
            f"ghi nhận {len(cashflow_flags) + len(stock_flags)} lưu ý về dòng tiền/rủi ro cổ phiếu hoặc lô giao dịch."
        )
        if cashflow_checked and recommended_max_for_stock_vnd is not None and intended_investment_vnd > recommended_max_for_stock_vnd:
            if recommended_shares and recommended_shares >= VN_BOARD_LOT_SHARES:
                actions.append(
                    f"Điều chỉnh quy mô về tối đa {_fmt_vnd(recommended_max_for_stock_vnd)} "
                    f"(tương đương {recommended_shares:,} cp lô chẵn) và chia 2–3 đợt mua.".replace(",", ".")
                )
            else:
                actions.append(
                    f"Mức tối đa khuyến nghị cho {symbol} là {_fmt_vnd(recommended_max_for_stock_vnd)} ({cap_reason})"
                )
    else:
        if cashflow_checked:
            runway = cf_analysis.investment_impact.emergency_runway_months
            reserve_context = (
                f"giữ lại quỹ dự phòng {runway:.1f} tháng"
                if runway is not None else "chưa ghi nhận chi thiết yếu hoặc trả nợ để tính số tháng dự phòng"
            )
            guidance = (
                f"Khoản đầu tư {_fmt_vnd(intended_investment_vnd)} vào {symbol} PHÙ HỢP với sức chịu tải ví tiền "
                f"({reserve_context}) và mã không kích hoạt cờ rủi ro nào."
            )
        else:
            guidance = (
                f"{symbol} không kích hoạt cờ rủi ro cơ bản/định lượng nào ở mức {_fmt_vnd(intended_investment_vnd)}. "
                "Hãy kết nối hồ sơ dòng tiền cá nhân để kiểm tra thêm ngưỡng quỹ dự phòng."
            )

    if intended_investment_vnd > 0 and not order_reality["can_buy_board_lot"]:
        actions.append(
            f"Cần tối thiểu {_fmt_vnd(order_reality['min_lot_cost_vnd'])} để mua 1 lô chẵn {VN_BOARD_LOT_SHARES} cp {symbol} trên {order_reality['exchange']}."
        )
    elif intended_investment_vnd > 0 and order_reality["affordable_shares"] > 0 and verdict in {"SUITABLE", "CAUTION"}:
        actions.append(
            f"Khớp lệnh lô chẵn thực tế: {order_reality['affordable_shares']:,} cp ≈ {_fmt_vnd(order_reality['estimated_total_cost_vnd'])} "
            f"(còn dư {_fmt_vnd(order_reality['unallocated_cash_vnd'])} tiền mặt).".replace(",", ".")
        )

    cvar_vnd = stock_stress.get("conservative_monthly_cvar_loss_vnd")
    if intended_investment_vnd > 0 and cvar_vnd is not None:
        actions.append(
            f"Chuẩn bị tâm lý cho kịch bản tháng xấu (CVaR 95%): khoản đầu tư có thể tạm biến động giảm ~{_fmt_vnd(cvar_vnd)}."
        )

    if not cashflow_checked:
        actions.append("Nhập 6 chỉ số dòng tiền cá nhân để kích hoạt Khiên bảo vệ quỹ dự phòng & Cú sốc kép.")

    return guidance, actions


def assess_stock_suitability_from_records(
    *,
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    intended_investment_vnd: float,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    income_drop_pct: float = DEFAULT_INCOME_DROP_PCT,
    expense_increase_pct: float = DEFAULT_EXPENSE_INCREASE_PCT,
    minimum_reserve_months: int = DEFAULT_MINIMUM_RESERVE_MONTHS,
) -> Dict[str, Any]:
    """Đánh giá đầy đủ Tính năng 3 từ bản ghi dữ liệu đã nạp (thuần Python, không I/O)."""
    amount = _validate_intended_amount(intended_investment_vnd)
    symbol = str(fundamentals.get("symbol") or scorecard.get("symbol") or quant.get("symbol") or "").upper()
    exchange = str(fundamentals.get("exchange") or quant.get("exchange") or "HOSE").upper()

    close_price = float(
        (quant.get("trend") or {}).get("close_price_vnd")
        or (quant.get("summary") or {}).get("close_price_vnd")
        or fundamentals.get("current_price_vnd")
        or 0.0
    )

    # Lớp A: Quy đổi thực tế lô chẵn 100 cp + phí/thuế + T+2.5
    order_reality = compute_vn_order_reality(
        close_price_vnd=close_price,
        intended_investment_vnd=amount,
        exchange=exchange,
    )

    # Quy đổi VaR / CVaR / MDD sang VNĐ thực tế
    stock_stress = stress_test_investment(quant, amount)

    # Lớp C: Khiên Cổ phiếu (STK-RF01 .. STK-RF06)
    stock_flags = evaluate_stock_red_flags(fundamentals, scorecard, quant)
    allocation_cap_ratio, cap_reason = _compute_stock_allocation_cap(scorecard, quant, stock_flags)

    # Lớp B: Khiên Dòng tiền Cá nhân (nếu có PersonalCashflow)
    cashflow_checked = personal_cashflow is not None
    cashflow_flags: List[TriggeredRule] = []
    cf_analysis = None
    cf_snapshot: Optional[Dict[str, Any]] = None
    recommended_max_for_stock_vnd: Optional[int] = None
    recommended_board_lots: Optional[int] = None
    recommended_shares: Optional[int] = None
    cvar_loss_in_surplus_months: Optional[float] = None
    cvar_loss_pct_of_liquidity: Optional[float] = None

    if cashflow_checked:
        cf_obj = _coerce_personal_cashflow(personal_cashflow, amount)
        cf_analysis = analyze_cashflow(
            cf_obj,
            income_drop_pct=income_drop_pct,
            expense_increase_pct=expense_increase_pct,
            minimum_reserve_months=minimum_reserve_months,
        )
        cashflow_flags = _evaluate_cashflow_rules(
            symbol=symbol,
            cashflow=cf_obj,
            cf_analysis=cf_analysis,
            scorecard=scorecard,
            quant=quant,
            stock_flags=stock_flags,
            stock_stress=stock_stress,
            minimum_reserve_months=minimum_reserve_months,
        )

        # Mức giải ngân tối đa an toàn riêng cho mã này
        if cf_analysis.financial_health.monthly_surplus <= 0 or cf_analysis.recommendation.suggested_max_investment <= 0:
            recommended_max_for_stock_vnd = 0
        else:
            recommended_max_for_stock_vnd = int(
                round(cf_analysis.recommendation.suggested_max_investment * allocation_cap_ratio)
            )
        recommended_board_lots = _max_affordable_board_lots(
            recommended_max_for_stock_vnd, close_price, DEFAULT_BUY_FEE_RATE
        )
        recommended_shares = recommended_board_lots * VN_BOARD_LOT_SHARES

        cvar_loss = stock_stress.get("conservative_monthly_cvar_loss_vnd")
        if cvar_loss is not None:
            if cf_analysis.financial_health.monthly_surplus > 0:
                cvar_loss_in_surplus_months = round(cvar_loss / cf_analysis.financial_health.monthly_surplus, 2)
            if cf_obj.liquidity > 0:
                cvar_loss_pct_of_liquidity = round((cvar_loss / cf_obj.liquidity) * 100.0, 2)

        cf_snapshot = {
            **asdict(cf_analysis),
            "cvar_loss_in_surplus_months": cvar_loss_in_surplus_months,
            "cvar_loss_pct_of_liquidity": cvar_loss_pct_of_liquidity,
        }

    verdict = _determine_verdict(
        intended_investment_vnd=amount,
        cashflow_checked=cashflow_checked,
        cashflow_flags=cashflow_flags,
        stock_flags=stock_flags,
        scorecard=scorecard,
        order_reality=order_reality,
        recommended_max_for_stock_vnd=recommended_max_for_stock_vnd,
    )

    guidance, actionable_steps = _build_guidance_and_actions(
        symbol=symbol,
        verdict=verdict,
        intended_investment_vnd=amount,
        cashflow_checked=cashflow_checked,
        cf_analysis=cf_analysis,
        order_reality=order_reality,
        stock_stress=stock_stress,
        recommended_max_for_stock_vnd=recommended_max_for_stock_vnd,
        recommended_shares=recommended_shares,
        cap_reason=cap_reason,
        cashflow_flags=cashflow_flags,
        stock_flags=stock_flags,
    )

    return {
        "symbol": symbol,
        "exchange": exchange,
        "accounting_regime": fundamentals.get("accounting_regime"),
        "suitability_status": verdict,
        "intended_investment_vnd": int(round(amount)),
        "cashflow_checked": cashflow_checked,
        "order_reality": order_reality,
        "stress_test_vnd": stock_stress,
        "sizing_recommendation": {
            "stock_allocation_cap_ratio": allocation_cap_ratio,
            "stock_allocation_cap_reason": cap_reason,
            "general_suggested_max_investment_vnd": (
                int(round(cf_analysis.recommendation.suggested_max_investment))
                if cf_analysis is not None
                else None
            ),
            "recommended_max_for_stock_vnd": recommended_max_for_stock_vnd,
            "recommended_board_lots": recommended_board_lots,
            "recommended_shares": recommended_shares,
        },
        "cashflow_fit": {
            "suitability_status": verdict,
            "intended_amount_vnd": int(round(amount)),
            "estimated_monthly_var_loss_vnd": stock_stress.get("conservative_monthly_var_loss_vnd"),
            "estimated_monthly_cvar_loss_vnd": stock_stress.get("conservative_monthly_cvar_loss_vnd"),
            "historical_worst_drawdown_vnd": stock_stress.get("historical_worst_1y_drawdown_loss_vnd"),
            "post_investment_runway_months": (
                round(cf_analysis.investment_impact.emergency_runway_months, 2)
                if cf_analysis is not None and cf_analysis.investment_impact.emergency_runway_months is not None
                else None
            ),
            "cvar_loss_in_surplus_months": cvar_loss_in_surplus_months,
            "cvar_loss_pct_of_liquidity": cvar_loss_pct_of_liquidity,
            "guidance": guidance,
        },
        "cashflow_analysis": cf_snapshot,
        "stock_risk_flags": [r.to_dict() for r in stock_flags],
        "cashflow_risk_flags": [r.to_dict() for r in cashflow_flags],
        "all_risk_flags": [r.to_dict() for r in (cashflow_flags + stock_flags)],
        "actionable_steps": actionable_steps,
    }


def assess_stock_suitability(
    symbol: str,
    intended_investment_vnd: float,
    *,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    income_drop_pct: float = DEFAULT_INCOME_DROP_PCT,
    expense_increase_pct: float = DEFAULT_EXPENSE_INCREASE_PCT,
    minimum_reserve_months: int = DEFAULT_MINIMUM_RESERVE_MONTHS,
    fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH,
    scorecards_path: Path = DEFAULT_SCORECARDS_PATH,
    quant_path: Path = DEFAULT_QUANT_PATH,
) -> Dict[str, Any]:
    """Tiện ích tải dữ liệu offline của 1 mã VN50 và chạy đầy đủ Tính năng 3."""
    sym = symbol.strip().upper()
    fundamentals = get_symbol_fundamentals(sym, path=fundamentals_path)
    scorecard = get_symbol_scorecard(sym, path=scorecards_path)
    quant = get_symbol_quant(sym, path=quant_path)
    return assess_stock_suitability_from_records(
        fundamentals=fundamentals,
        scorecard=scorecard,
        quant=quant,
        intended_investment_vnd=intended_investment_vnd,
        personal_cashflow=personal_cashflow,
        income_drop_pct=income_drop_pct,
        expense_increase_pct=expense_increase_pct,
        minimum_reserve_months=minimum_reserve_months,
    )

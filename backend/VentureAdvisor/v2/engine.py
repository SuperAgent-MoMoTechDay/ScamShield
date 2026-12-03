"""Deterministic Financial Engine for Venture Advisor V2.

Core accounting & economic principles (Section 7):
- Separates landed unit cost, variable selling costs, fixed monthly costs, upfront setup capex,
  and inventory/returns/liquidation.
- Never applies marketplace fees to offline direct sales (buying on TikTok != selling on TikTok Shop).
- Allocates hybrid revenue & variable costs strictly by channel mix.
- Never silently treats unknown fees/costs as 0 (flags them explicitly).
- Never double-counts inventory purchases in operating profit; separates operating profit from cashflow.
- Never treats ending inventory as 100% loss.
- Caps units sold at available supply in every period.
- Never returns finite break-even units when contribution margin <= 0.
- Uses 3 named scenarios (Bán chậm / Cơ sở / Bán tốt) + sensitivity; NO Monte Carlo, NO prob_loss, NO risk_score.
- Derives trial budget from pilot batch cost, user's risk limit, and personal cashflow reserve (NOT default 15%).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .reference_data import find_applied_reference, select_references_for_profile
from .schemas import (
    BreakevenResultV2,
    ChannelUnitEconomicsV2,
    PeriodCashflowRow,
    ReferenceCatalogV2,
    ReferenceSelectionResult,
    ScenarioAssumption,
    ScenarioResultV2,
    SensitivityRowV2,
    TrialBudgetResultV2,
    UnitEconomicsResultV2,
    VentureProfileV2,
)

DEFAULT_HORIZON_MONTHS = 3


def _fmt_vnd(amount: float) -> str:
    return f"{int(round(amount)):,}".replace(",", ".") + " ₫"


@dataclass
class ResolvedCostStructure:
    selling_price_vnd: float
    purchase_cost_vnd: float
    inbound_shipping_vnd: Optional[float]
    packaging_vnd: Optional[float]
    landed_unit_cost_vnd: float
    variable_selling_cost_vnd: float
    return_defect_drag_vnd: Optional[float]
    contribution_margin_vnd: float
    contribution_margin_pct: float
    unknown_cost_items: List[str]
    channel_breakdown: List[ChannelUnitEconomicsV2]
    selling_fee_pct_effective: Optional[float]
    selling_fee_source_note: str
    payout_delay_days_effective: float
    payout_delay_source_note: str


def compute_unit_economics(
    profile: VentureProfileV2,
    reference_selection: ReferenceSelectionResult,
    *,
    catalog: Optional[ReferenceCatalogV2] = None,
) -> Tuple[UnitEconomicsResultV2, ResolvedCostStructure]:
    """Compute per-unit landed cost, variable selling costs, and contribution margin."""
    ue = profile.unit_economics
    purchase = ue.purchase_cost_per_unit_vnd.value
    price = ue.selling_price_vnd.value
    if purchase is None or price is None:
        raise ValueError("Cannot compute unit economics without purchase_cost_per_unit_vnd and selling_price_vnd")

    unknown_items: List[str] = []

    inbound = ue.inbound_shipping_per_unit_vnd.value
    if inbound is None:
        unknown_items.append("Phí vận chuyển đưa hàng về (chưa tính vào giá vốn)")
    packaging = ue.packaging_and_prep_per_unit_vnd.value
    if packaging is None:
        unknown_items.append("Chi phí bao bì / đóng gói mỗi đơn (chưa tính vào giá vốn)")

    landed = float(purchase) + float(inbound or 0.0) + float(packaging or 0.0)

    channel = profile.sales_channel.primary_channel.value or "unknown"
    channel_breakdown: List[ChannelUnitEconomicsV2] = []
    selling_fee_pct_eff: Optional[float] = None
    selling_fee_note = ""

    # Payout delay resolution
    if profile.operations.payout_delay_days.value is not None:
        payout_days = float(profile.operations.payout_delay_days.value)
        payout_note = f"Người dùng khai báo ({payout_days:g} ngày)"
    else:
        payout_ref = find_applied_reference(reference_selection, "payout_delay_days")
        if payout_ref is not None and payout_ref.value_mid is not None:
            payout_days = float(payout_ref.value_mid)
            payout_note = f"Tham chiếu '{payout_ref.label}' ({payout_days:g} ngày, quan sát {payout_ref.observed_at})"
        elif channel == "offline_direct":
            payout_days = 0.0
            payout_note = "Bán trực tiếp thu tiền ngay (0 ngày)"
        else:
            payout_days = 0.0
            payout_note = "Chưa khai báo độ trễ thu tiền (tạm tính 0 ngày trong dòng tiền; cần xác nhận)"

    if channel == "hybrid" and profile.sales_channel.channel_mix:
        total_share = sum(item.revenue_share_pct for item in profile.sales_channel.channel_mix)
        if total_share <= 0:
            raise ValueError("Hybrid channel mix total revenue share must be > 0")

        weighted_var_sell = 0.0
        weighted_return_drag = 0.0
        any_return_unknown = False
        weighted_fee_pct = 0.0

        for item in profile.sales_channel.channel_mix:
            weight = item.revenue_share_pct / total_share
            ch_unknowns: List[str] = []

            if item.variable_fee_pct is not None:
                ch_fee_pct = float(item.variable_fee_pct)
            elif item.channel_id == "offline_direct":
                ch_fee_pct = 0.0
            elif item.channel_id == "online_marketplace":
                ch_sel = select_references_for_profile(
                    profile,
                    catalog=catalog,
                    channel_override="online_marketplace",
                    platform_override=item.platform,
                )
                ref_fee = find_applied_reference(ch_sel, "selling_fee_pct")
                if ref_fee is not None and ref_fee.value_mid is not None:
                    ch_fee_pct = float(ref_fee.value_mid)
                else:
                    ch_fee_pct = 0.0
                    ch_unknowns.append(f"Phí sàn % cho kênh {item.label}")
            else:
                ch_fee_pct = 0.0
                ch_unknowns.append(f"Phí bán hàng % cho kênh {item.label}")

            ch_fee_fixed = float(item.variable_fee_fixed_per_unit_vnd or 0.0)
            if item.variable_fee_fixed_per_unit_vnd is None and item.channel_id != "offline_direct":
                ch_unknowns.append(f"Phí giao hàng/đơn cố định kênh {item.label}")

            ch_mkt = float(item.marketing_cost_per_unit_vnd or 0.0)
            if item.marketing_cost_per_unit_vnd is None and item.channel_id != "offline_direct":
                ch_unknowns.append(f"Chi phí quảng cáo/CTV kênh {item.label}")

            ch_var_sell = price * (ch_fee_pct / 100.0) + ch_fee_fixed + ch_mkt

            if item.return_rate_pct is not None:
                r = min(0.95, max(0.0, float(item.return_rate_pct) / 100.0))
                if r == 0.0:
                    ch_ret_drag: Optional[float] = 0.0
                elif item.return_handling_cost_per_unit_vnd is not None:
                    ch_ret_drag = (r / (1.0 - r)) * float(item.return_handling_cost_per_unit_vnd)
                else:
                    ch_ret_drag = None
                    ch_unknowns.append(f"Chi phí xử lý mỗi đơn hoàn kênh {item.label}")
            else:
                ch_ret_drag = None
                ch_unknowns.append(f"Tỷ lệ hoàn/hàng lỗi kênh {item.label}")

            ch_cm = price - landed - ch_var_sell - float(ch_ret_drag or 0.0)
            ch_cm_pct = round((ch_cm / price) * 100.0, 2) if price > 0 else 0.0

            channel_breakdown.append(
                ChannelUnitEconomicsV2(
                    channel_id=item.channel_id,
                    label=item.label,
                    revenue_share_pct=round(item.revenue_share_pct, 2),
                    selling_price_vnd=round(price, 2),
                    landed_unit_cost_vnd=round(landed, 2),
                    variable_selling_cost_vnd=round(ch_var_sell, 2),
                    return_defect_drag_vnd=round(ch_ret_drag, 2) if ch_ret_drag is not None else None,
                    contribution_margin_vnd=round(ch_cm, 2),
                    contribution_margin_pct=ch_cm_pct,
                    unknown_cost_items=ch_unknowns,
                )
            )
            weighted_var_sell += weight * ch_var_sell
            weighted_fee_pct += weight * ch_fee_pct
            if ch_ret_drag is None:
                any_return_unknown = True
            else:
                weighted_return_drag += weight * ch_ret_drag
            for unk in ch_unknowns:
                if unk not in unknown_items:
                    unknown_items.append(unk)

        var_sell = weighted_var_sell
        return_drag: Optional[float] = None if any_return_unknown else weighted_return_drag
        selling_fee_pct_eff = round(weighted_fee_pct, 2)
        selling_fee_note = "Phân bổ theo tỷ trọng doanh thu từng kênh bán kết hợp."
    else:
        # Single channel
        if ue.selling_fee_pct.value is not None:
            fee_pct = float(ue.selling_fee_pct.value)
            selling_fee_pct_eff = fee_pct
            selling_fee_note = f"Người dùng khai báo ({fee_pct:g}% doanh thu)"
        elif channel == "offline_direct":
            fee_pct = 0.0
            selling_fee_pct_eff = 0.0
            selling_fee_note = "Bán trực tiếp ngoài đời: phí sàn TMĐT = 0% (không áp phí TikTok Shop/Shopee)."
        elif channel == "online_marketplace":
            fee_ref = find_applied_reference(reference_selection, "selling_fee_pct")
            if fee_ref is not None and fee_ref.value_mid is not None:
                fee_pct = float(fee_ref.value_mid)
                selling_fee_pct_eff = fee_pct
                selling_fee_note = (
                    f"Áp dụng mức giữa tham chiếu '{fee_ref.label}' = {fee_pct:g}% "
                    f"(khoảng {fee_ref.value_min:g}%–{fee_ref.value_max:g}%, quan sát {fee_ref.observed_at})"
                )
            else:
                fee_pct = 0.0
                selling_fee_pct_eff = None
                selling_fee_note = "Chưa xác định phí sàn TMĐT (chưa cộng vào chi phí bán)."
                unknown_items.append("Phí sàn TMĐT (%) — chưa biết, không tự coi bằng 0")
        else:
            fee_pct = 0.0
            selling_fee_pct_eff = None
            selling_fee_note = "Kênh mạng xã hội/online: chưa khai báo phí bán hàng theo %."
            unknown_items.append("Phí bán hàng biến đổi / phí thanh toán (%) — chưa biết")

        fee_fixed = ue.selling_fee_fixed_per_unit_vnd.value
        if fee_fixed is None:
            if channel in {"online_marketplace", "social_online"}:
                unknown_items.append("Phí hỗ trợ vận chuyển / phí cố định trên mỗi đơn — chưa biết")
        mkt = ue.marketing_cost_per_unit_vnd.value
        if mkt is None:
            unknown_items.append("Chi phí quảng cáo / hoa hồng CTV trên mỗi đơn (nếu có) — chưa biết")

        var_sell = price * (fee_pct / 100.0) + float(fee_fixed or 0.0) + float(mkt or 0.0)

        ret_rate_pct = ue.return_or_defect_rate_pct.value
        ret_cost = ue.return_handling_cost_per_unit_vnd.value
        if ret_rate_pct is None:
            return_drag = None
            unknown_items.append("Tỷ lệ hàng lỗi / hoàn đơn (%) — chưa biết, không tự coi bằng 0")
        elif float(ret_rate_pct) == 0.0:
            return_drag = 0.0
        else:
            r = min(0.95, max(0.0, float(ret_rate_pct) / 100.0))
            if ret_cost is not None:
                return_drag = (r / (1.0 - r)) * float(ret_cost)
            else:
                return_drag = None
                unknown_items.append("Chi phí xử lý / tổn thất mỗi đơn hoàn hoặc hàng lỗi — chưa biết")

    cm = price - landed - var_sell - float(return_drag or 0.0)
    cm_pct = round((cm / price) * 100.0, 2) if price > 0 else 0.0

    resolved = ResolvedCostStructure(
        selling_price_vnd=round(price, 2),
        purchase_cost_vnd=round(float(purchase), 2),
        inbound_shipping_vnd=round(float(inbound), 2) if inbound is not None else None,
        packaging_vnd=round(float(packaging), 2) if packaging is not None else None,
        landed_unit_cost_vnd=round(landed, 2),
        variable_selling_cost_vnd=round(var_sell, 2),
        return_defect_drag_vnd=round(return_drag, 2) if return_drag is not None else None,
        contribution_margin_vnd=round(cm, 2),
        contribution_margin_pct=cm_pct,
        unknown_cost_items=unknown_items,
        channel_breakdown=channel_breakdown,
        selling_fee_pct_effective=selling_fee_pct_eff,
        selling_fee_source_note=selling_fee_note,
        payout_delay_days_effective=payout_days,
        payout_delay_source_note=payout_note,
    )

    result = UnitEconomicsResultV2(
        selling_price_vnd=resolved.selling_price_vnd,
        purchase_cost_per_unit_vnd=resolved.purchase_cost_vnd,
        inbound_shipping_per_unit_vnd=resolved.inbound_shipping_vnd,
        packaging_and_prep_per_unit_vnd=resolved.packaging_vnd,
        landed_unit_cost_vnd=resolved.landed_unit_cost_vnd,
        variable_selling_cost_per_unit_vnd=resolved.variable_selling_cost_vnd,
        return_defect_drag_per_unit_vnd=resolved.return_defect_drag_vnd,
        contribution_margin_per_unit_vnd=resolved.contribution_margin_vnd,
        contribution_margin_pct=resolved.contribution_margin_pct,
        is_upper_bound_due_to_unknown_costs=len(unknown_items) > 0,
        unknown_cost_items=unknown_items,
        channel_breakdown=channel_breakdown,
    )
    return result, resolved


def compute_breakeven(
    profile: VentureProfileV2,
    unit_econ: UnitEconomicsResultV2,
) -> BreakevenResultV2:
    """Compute monthly operating break-even and upfront capex payback units safely."""
    cm = unit_econ.contribution_margin_per_unit_vnd
    price = unit_econ.selling_price_vnd
    fixed = profile.resources.monthly_fixed_cost_vnd.value
    capex = profile.resources.upfront_setup_capex_vnd.value

    # Invariant: NEVER return finite break-even units when contribution margin <= 0!
    if cm <= 0:
        return BreakevenResultV2(
            status="non_positive_contribution_margin",
            monthly_fixed_cost_vnd=round(float(fixed), 2) if fixed is not None else None,
            breakeven_units_per_month=None,
            breakeven_revenue_per_month_vnd=None,
            upfront_capex_vnd=round(float(capex), 2) if capex is not None else None,
            capex_payback_units=None,
            note=(
                f"Không tồn tại điểm hòa vốn hữu hạn vì lãi đóng góp mỗi đơn không dương "
                f"({_fmt_vnd(cm)}/đơn). Càng bán nhiều càng lỗ thêm; cần hạ giá vốn/chi phí bán hoặc tăng giá bán."
            ),
        )

    capex_units = int(math.ceil(float(capex) / cm)) if capex is not None and capex > 0 else (0 if capex == 0 else None)

    if fixed is None:
        return BreakevenResultV2(
            status="missing_fixed_costs",
            monthly_fixed_cost_vnd=None,
            breakeven_units_per_month=None,
            breakeven_revenue_per_month_vnd=None,
            upfront_capex_vnd=round(float(capex), 2) if capex is not None else None,
            capex_payback_units=capex_units,
            note="Chưa khai báo chi phí cố định hàng tháng nên chưa tính được sản lượng hòa vốn tháng (nhập 0 nếu chắc chắn không có).",
        )

    fixed_val = float(fixed)
    if fixed_val == 0.0:
        capex_note = (
            f" Nếu tính thu hồi đầu tư ban đầu ({_fmt_vnd(capex)}), cần bán tối thiểu {capex_units} sản phẩm."
            if capex is not None and capex > 0 and capex_units is not None
            else ""
        )
        return BreakevenResultV2(
            status="zero_fixed_cost",
            monthly_fixed_cost_vnd=0.0,
            breakeven_units_per_month=0,
            breakeven_revenue_per_month_vnd=0.0,
            upfront_capex_vnd=round(float(capex), 2) if capex is not None else None,
            capex_payback_units=capex_units,
            note=f"Chi phí cố định hàng tháng bằng 0 ₫ và lãi đóng góp dương ({_fmt_vnd(cm)}/đơn), nên có lãi hoạt động ngay từ đơn đầu tiên.{capex_note}",
        )

    be_units = int(math.ceil(fixed_val / cm))
    be_rev = round(be_units * price, 2)
    extra = (
        " Lưu ý: một số chi phí biến đổi chưa biết nên ngưỡng hòa vốn thực tế có thể cao hơn."
        if unit_econ.is_upper_bound_due_to_unknown_costs
        else ""
    )
    return BreakevenResultV2(
        status="computed",
        monthly_fixed_cost_vnd=round(fixed_val, 2),
        breakeven_units_per_month=be_units,
        breakeven_revenue_per_month_vnd=be_rev,
        upfront_capex_vnd=round(float(capex), 2) if capex is not None else None,
        capex_payback_units=capex_units,
        note=(
            f"Cần bán tối thiểu {be_units} sản phẩm/tháng (doanh thu ~{_fmt_vnd(be_rev)}) để bù chi phí cố định "
            f"{_fmt_vnd(fixed_val)}/tháng với lãi đóng góp {_fmt_vnd(cm)}/đơn.{extra}"
        ),
    )


def _run_cashflow_horizon(
    *,
    scenario_id: str,
    label: str,
    horizon_months: int,
    capital_vnd: float,
    upfront_capex_vnd: float,
    monthly_fixed_cost_vnd: float,
    monthly_demand_units: float,
    selling_price_vnd: float,
    landed_unit_cost_vnd: float,
    variable_selling_cost_vnd: float,
    return_defect_drag_vnd: float,
    fulfillment_mode: str,
    payment_terms: Optional[str],
    payout_delay_days: float,
    explicit_initial_batch_units: Optional[float],
    liquidation_recovery_pct: Optional[float],
    assumptions: List[ScenarioAssumption],
) -> ScenarioResultV2:
    """Deterministic period-by-period P&L and Cashflow engine (zero double-counting, strict supply cap)."""
    cm = selling_price_vnd - landed_unit_cost_vnd - variable_selling_cost_vnd - return_defect_drag_vnd
    receivable_frac = min(0.95, max(0.0, payout_delay_days / 30.0))

    # Period 0 (Setup & Initial Inventory Purchase)
    cash_after_capex = capital_vnd - upfront_capex_vnd
    if fulfillment_mode == "preorder":
        initial_units = 0.0
    elif explicit_initial_batch_units is not None:
        initial_units = max(0.0, float(explicit_initial_batch_units))
    else:
        desired_init = math.ceil(monthly_demand_units * (0.5 if fulfillment_mode == "hybrid_stock_preorder" else 1.0))
        if landed_unit_cost_vnd > 0:
            max_affordable = math.floor(max(0.0, cash_after_capex) / landed_unit_cost_vnd)
            initial_units = float(min(desired_init, max_affordable))
        else:
            initial_units = float(desired_init)

    opening_cash = cash_after_capex - initial_units * landed_unit_cost_vnd
    opening_inventory = initial_units
    prior_receivables = 0.0

    periods: List[PeriodCashflowRow] = []
    min_cash = opening_cash
    total_units_sold = 0.0
    total_unmet = 0.0
    total_revenue = 0.0
    total_op_profit = 0.0
    cash_shortfall_periods: List[int] = []
    any_cash_constrained_restock = False

    for period_idx in range(1, horizon_months + 1):
        demand = max(0.0, float(monthly_demand_units))

        if fulfillment_mode == "preorder":
            if payment_terms == "supplier_prepaid" and landed_unit_cost_vnd > 0:
                affordable = float(math.floor((max(0.0, opening_cash) + 1e-6) / landed_unit_cost_vnd))
                restock = min(demand, affordable)
                cash_constrained = restock + 1e-6 < demand
            else:
                restock = demand
                cash_constrained = False
        else:
            desired_restock = max(0.0, math.ceil(demand) - opening_inventory)
            if desired_restock > 0 and landed_unit_cost_vnd > 0:
                affordable = float(math.floor((max(0.0, opening_cash) + 1e-6) / landed_unit_cost_vnd))
                restock = min(desired_restock, affordable)
                cash_constrained = restock + 1e-6 < desired_restock
            else:
                restock = desired_restock
                cash_constrained = False

        if cash_constrained:
            any_cash_constrained_restock = True

        # Supply cap invariant: units_sold <= opening_inventory + restock
        available_supply = opening_inventory + restock
        units_sold = min(demand, available_supply)
        unmet = max(0.0, demand - units_sold)
        ending_inventory = max(0.0, available_supply - units_sold)
        inv_value_locked = ending_inventory * landed_unit_cost_vnd

        # Accrual P&L (NO double-counting of inventory purchases!)
        revenue = units_sold * selling_price_vnd
        cogs = units_sold * landed_unit_cost_vnd
        var_sell = units_sold * variable_selling_cost_vnd
        ret_cost = units_sold * return_defect_drag_vnd
        op_profit = revenue - cogs - var_sell - ret_cost - monthly_fixed_cost_vnd

        # Cashflow (tracks actual cash timing, receivables & inventory cash outlays)
        cash_inflow = prior_receivables + revenue * (1.0 - receivable_frac) - var_sell - ret_cost
        cash_out_inv = restock * landed_unit_cost_vnd
        cash_out_fixed = monthly_fixed_cost_vnd
        net_cashflow = cash_inflow - cash_out_inv - cash_out_fixed
        ending_cash = opening_cash + net_cashflow
        receivables_ending = revenue * receivable_frac

        min_cash = min(min_cash, ending_cash)
        if cash_constrained or ending_cash < 0:
            cash_shortfall_periods.append(period_idx)

        periods.append(
            PeriodCashflowRow(
                period_index=period_idx,
                period_label=f"Tháng {period_idx}",
                demand_units=round(demand, 2),
                opening_inventory_units=round(opening_inventory, 2),
                restocked_units=round(restock, 2),
                units_sold=round(units_sold, 2),
                unmet_demand_units=round(unmet, 2),
                ending_inventory_units=round(ending_inventory, 2),
                inventory_value_locked_vnd=round(inv_value_locked, 2),
                revenue_vnd=round(revenue, 2),
                cogs_vnd=round(cogs, 2),
                variable_selling_cost_vnd=round(var_sell, 2),
                return_defect_cost_vnd=round(ret_cost, 2),
                fixed_cost_vnd=round(monthly_fixed_cost_vnd, 2),
                operating_profit_vnd=round(op_profit, 2),
                cash_inflow_vnd=round(cash_inflow, 2),
                cash_outflow_inventory_vnd=round(cash_out_inv, 2),
                cash_outflow_fixed_vnd=round(cash_out_fixed, 2),
                net_cashflow_vnd=round(net_cashflow, 2),
                ending_cash_vnd=round(ending_cash, 2),
                receivables_ending_vnd=round(receivables_ending, 2),
                cash_constrained_restock=cash_constrained,
            )
        )

        total_units_sold += units_sold
        total_unmet += unmet
        total_revenue += revenue
        total_op_profit += op_profit

        opening_cash = round(ending_cash, 2)
        opening_inventory = ending_inventory
        prior_receivables = round(receivables_ending, 2)

    ending_inv_units = periods[-1].ending_inventory_units if periods else opening_inventory
    ending_inv_value = periods[-1].inventory_value_locked_vnd if periods else opening_inventory * landed_unit_cost_vnd
    ending_cash_final = periods[-1].ending_cash_vnd if periods else opening_cash
    receivables_final = periods[-1].receivables_ending_vnd if periods else 0.0

    # Liquidation recovery only computed if explicitly known; ending inventory is NEVER auto-counted as 100% loss!
    if liquidation_recovery_pct is not None:
        rec_frac = min(1.0, max(0.0, liquidation_recovery_pct / 100.0))
        est_liq_val: Optional[float] = round(ending_inv_value * rec_frac, 2)
        net_exit: Optional[float] = round(total_op_profit - ending_inv_value * (1.0 - rec_frac), 2)
    else:
        est_liq_val = None
        net_exit = None

    profitable_but_cash_starved = (
        total_op_profit > 0.0 and (any_cash_constrained_restock or min_cash < 0.0)
    )

    return ScenarioResultV2(
        scenario_id=scenario_id,  # type: ignore[arg-type]
        label=label,
        horizon_months=horizon_months,
        monthly_demand_units=round(monthly_demand_units, 2),
        selling_price_vnd=round(selling_price_vnd, 2),
        landed_unit_cost_vnd=round(landed_unit_cost_vnd, 2),
        contribution_margin_per_unit_vnd=round(cm, 2),
        total_units_sold=round(total_units_sold, 2),
        total_unmet_demand_units=round(total_unmet, 2),
        total_revenue_vnd=round(total_revenue, 2),
        total_operating_profit_vnd=round(total_op_profit, 2),
        average_monthly_operating_profit_vnd=round(total_op_profit / max(horizon_months, 1), 2),
        ending_cash_vnd=round(ending_cash_final, 2),
        min_cash_balance_vnd=round(min_cash, 2),
        ending_inventory_units=round(ending_inv_units, 2),
        ending_inventory_value_vnd=round(ending_inv_value, 2),
        receivables_ending_vnd=round(receivables_final, 2),
        estimated_liquidation_value_vnd=est_liq_val,
        net_economic_result_if_exit_vnd=net_exit,
        profitable_but_cash_constrained=profitable_but_cash_starved,
        cash_shortfall_periods=cash_shortfall_periods,
        periods=periods,
        assumptions=assumptions,
        explanation_id=f"SCENARIO_{scenario_id.upper()}",
    )


def compute_scenarios_and_sensitivity(
    profile: VentureProfileV2,
    unit_econ: UnitEconomicsResultV2,
    cost_struct: ResolvedCostStructure,
    *,
    horizon_months: int = DEFAULT_HORIZON_MONTHS,
) -> Tuple[List[ScenarioResultV2], List[SensitivityRowV2]]:
    """Build 3 explicit named scenarios (Bán chậm / Cơ sở / Bán tốt) and one-at-a-time sensitivity."""
    base_demand = profile.demand_evidence.expected_monthly_units.value
    capital = profile.resources.capital_vnd.value
    fixed_cost = profile.resources.monthly_fixed_cost_vnd.value
    if base_demand is None or capital is None or fixed_cost is None:
        raise ValueError("Missing demand, capital, or fixed cost required for scenarios")

    upfront_capex = float(profile.resources.upfront_setup_capex_vnd.value or 0.0)
    fulfillment = profile.operations.fulfillment_mode.value or "inventory_stock"
    payment_terms = profile.operations.payment_terms.value
    explicit_init = profile.operations.initial_batch_units.value
    liq_pct = profile.unit_economics.unsold_liquidation_recovery_pct.value
    ret_drag = float(cost_struct.return_defect_drag_vnd or 0.0)

    # Slow scenario demand & assumptions
    if profile.demand_evidence.slow_monthly_units.value is not None:
        slow_demand = float(profile.demand_evidence.slow_monthly_units.value)
        slow_demand_basis: Any = (
            "user_confirmed"
            if profile.demand_evidence.slow_monthly_units.status == "user_confirmed"
            else "user_stated"
        )
        slow_demand_note = "Dựa trên mức bán chậm người dùng cung cấp."
    else:
        slow_demand = float(max(1, round(float(base_demand) * 0.55))) if float(base_demand) > 0 else 0.0
        slow_demand_basis = "explicit_assumption"
        slow_demand_note = "Giả định rõ: lượng bán bằng ~55% mức cơ sở (làm tròn nguyên sản phẩm) khi nhu cầu chậm hơn dự kiến."

    slow_price = round(cost_struct.selling_price_vnd * 0.95, 2)
    slow_fee_pct = cost_struct.selling_fee_pct_effective or 0.0
    slow_var_sell = max(
        0.0,
        cost_struct.variable_selling_cost_vnd
        - (cost_struct.selling_price_vnd - slow_price) * (slow_fee_pct / 100.0),
    )

    # Good scenario demand & assumptions
    if profile.demand_evidence.good_monthly_units.value is not None:
        good_demand = float(profile.demand_evidence.good_monthly_units.value)
        good_demand_basis: Any = (
            "user_confirmed"
            if profile.demand_evidence.good_monthly_units.status == "user_confirmed"
            else "user_stated"
        )
        good_demand_note = "Dựa trên mức bán tốt người dùng cung cấp."
    else:
        good_demand = float(max(int(round(float(base_demand))), round(float(base_demand) * 1.35))) if float(base_demand) > 0 else 0.0
        good_demand_basis = "explicit_assumption"
        good_demand_note = "Giả định rõ: lượng bán bằng ~135% mức cơ sở (làm tròn nguyên sản phẩm, vẫn bị chặn bởi tồn kho và tiền mặt nhập lại)."

    base_basis: Any = (
        "user_confirmed"
        if profile.demand_evidence.expected_monthly_units.status == "user_confirmed"
        else "user_stated"
    )

    common_assumptions = [
        ScenarioAssumption(
            parameter="Giá vốn đưa hàng về",
            value_label=_fmt_vnd(cost_struct.landed_unit_cost_vnd) + "/đơn",
            basis="user_confirmed" if profile.unit_economics.purchase_cost_per_unit_vnd.status == "user_confirmed" else "user_stated",
            note="Gồm giá nhập" + (" + ship về + bao bì đã khai báo" if (cost_struct.inbound_shipping_vnd or cost_struct.packaging_vnd) else " (các phí đưa hàng về chưa biết được tách riêng)"),
        ),
        ScenarioAssumption(
            parameter="Phí bán hàng biến đổi",
            value_label=_fmt_vnd(cost_struct.variable_selling_cost_vnd) + "/đơn",
            basis="verified_reference" if "Tham chiếu" in cost_struct.selling_fee_source_note or "tham chiếu" in cost_struct.selling_fee_source_note else "user_confirmed",
            note=cost_struct.selling_fee_source_note,
        ),
        ScenarioAssumption(
            parameter="Chi phí cố định hàng tháng",
            value_label=_fmt_vnd(float(fixed_cost)) + "/tháng",
            basis="user_confirmed" if profile.resources.monthly_fixed_cost_vnd.status == "user_confirmed" else "user_stated",
            note="Trừ đều mỗi tháng vào kết quả hoạt động và dòng tiền.",
        ),
        ScenarioAssumption(
            parameter="Độ trễ thu tiền bán hàng",
            value_label=f"{cost_struct.payout_delay_days_effective:g} ngày",
            basis="verified_reference" if "Tham chiếu" in cost_struct.payout_delay_source_note else "user_confirmed",
            note=cost_struct.payout_delay_source_note,
        ),
    ]

    slow_scenario = _run_cashflow_horizon(
        scenario_id="slow",
        label="Kịch bản bán chậm",
        horizon_months=horizon_months,
        capital_vnd=float(capital),
        upfront_capex_vnd=upfront_capex,
        monthly_fixed_cost_vnd=float(fixed_cost),
        monthly_demand_units=slow_demand,
        selling_price_vnd=slow_price,
        landed_unit_cost_vnd=cost_struct.landed_unit_cost_vnd,
        variable_selling_cost_vnd=slow_var_sell,
        return_defect_drag_vnd=ret_drag,
        fulfillment_mode=fulfillment,
        payment_terms=payment_terms,
        payout_delay_days=cost_struct.payout_delay_days_effective,
        explicit_initial_batch_units=explicit_init,
        liquidation_recovery_pct=liq_pct,
        assumptions=[
            ScenarioAssumption(
                parameter="Sản lượng nhu cầu/tháng",
                value_label=f"{slow_demand:g} sản phẩm/tháng",
                basis=slow_demand_basis,
                note=slow_demand_note,
            ),
            ScenarioAssumption(
                parameter="Giá bán thực tế",
                value_label=_fmt_vnd(slow_price) + "/đơn",
                basis="explicit_assumption",
                note="Giả định giảm giá 5% so với giá cơ sở để đẩy hàng khi bán chậm.",
            ),
            *common_assumptions,
        ],
    )

    base_scenario = _run_cashflow_horizon(
        scenario_id="base",
        label="Kịch bản cơ sở",
        horizon_months=horizon_months,
        capital_vnd=float(capital),
        upfront_capex_vnd=upfront_capex,
        monthly_fixed_cost_vnd=float(fixed_cost),
        monthly_demand_units=float(base_demand),
        selling_price_vnd=cost_struct.selling_price_vnd,
        landed_unit_cost_vnd=cost_struct.landed_unit_cost_vnd,
        variable_selling_cost_vnd=cost_struct.variable_selling_cost_vnd,
        return_defect_drag_vnd=ret_drag,
        fulfillment_mode=fulfillment,
        payment_terms=payment_terms,
        payout_delay_days=cost_struct.payout_delay_days_effective,
        explicit_initial_batch_units=explicit_init,
        liquidation_recovery_pct=liq_pct,
        assumptions=[
            ScenarioAssumption(
                parameter="Sản lượng nhu cầu/tháng",
                value_label=f"{float(base_demand):g} sản phẩm/tháng",
                basis=base_basis,
                note="Theo số lượng người dùng dự kiến.",
            ),
            ScenarioAssumption(
                parameter="Giá bán thực tế",
                value_label=_fmt_vnd(cost_struct.selling_price_vnd) + "/đơn",
                basis="user_confirmed" if profile.unit_economics.selling_price_vnd.status == "user_confirmed" else "user_stated",
                note="Theo giá bán dự kiến của người dùng.",
            ),
            *common_assumptions,
        ],
    )

    good_scenario = _run_cashflow_horizon(
        scenario_id="good",
        label="Kịch bản bán tốt",
        horizon_months=horizon_months,
        capital_vnd=float(capital),
        upfront_capex_vnd=upfront_capex,
        monthly_fixed_cost_vnd=float(fixed_cost),
        monthly_demand_units=good_demand,
        selling_price_vnd=cost_struct.selling_price_vnd,
        landed_unit_cost_vnd=cost_struct.landed_unit_cost_vnd,
        variable_selling_cost_vnd=cost_struct.variable_selling_cost_vnd,
        return_defect_drag_vnd=ret_drag,
        fulfillment_mode=fulfillment,
        payment_terms=payment_terms,
        payout_delay_days=cost_struct.payout_delay_days_effective,
        explicit_initial_batch_units=explicit_init,
        liquidation_recovery_pct=liq_pct,
        assumptions=[
            ScenarioAssumption(
                parameter="Sản lượng nhu cầu/tháng",
                value_label=f"{good_demand:g} sản phẩm/tháng",
                basis=good_demand_basis,
                note=good_demand_note,
            ),
            ScenarioAssumption(
                parameter="Giá bán thực tế",
                value_label=_fmt_vnd(cost_struct.selling_price_vnd) + "/đơn",
                basis="user_confirmed" if profile.unit_economics.selling_price_vnd.status == "user_confirmed" else "user_stated",
                note="Giữ nguyên giá bán cơ sở khi cầu thuận lợi.",
            ),
            *common_assumptions,
        ],
    )

    # One-at-a-Time Sensitivity Analysis around Base Scenario
    sensitivity: List[SensitivityRowV2] = []
    base_profit = base_scenario.total_operating_profit_vnd
    base_cash = base_scenario.ending_cash_vnd

    def add_sensitivity(
        *,
        driver_key: str,
        driver_label: str,
        shock_label: str,
        demand: float = float(base_demand),
        price: float = cost_struct.selling_price_vnd,
        landed: float = cost_struct.landed_unit_cost_vnd,
        var_sell: float = cost_struct.variable_selling_cost_vnd,
        fixed: float = float(fixed_cost),
        ret: float = ret_drag,
        note: str,
    ) -> None:
        shocked = _run_cashflow_horizon(
            scenario_id="base",
            label="sensitivity",
            horizon_months=horizon_months,
            capital_vnd=float(capital),
            upfront_capex_vnd=upfront_capex,
            monthly_fixed_cost_vnd=fixed,
            monthly_demand_units=demand,
            selling_price_vnd=price,
            landed_unit_cost_vnd=landed,
            variable_selling_cost_vnd=var_sell,
            return_defect_drag_vnd=ret,
            fulfillment_mode=fulfillment,
            payment_terms=payment_terms,
            payout_delay_days=cost_struct.payout_delay_days_effective,
            explicit_initial_batch_units=explicit_init,
            liquidation_recovery_pct=liq_pct,
            assumptions=[],
        )
        sensitivity.append(
            SensitivityRowV2(
                driver_key=driver_key,
                driver_label=driver_label,
                shock_label=shock_label,
                base_operating_profit_vnd=base_profit,
                shocked_operating_profit_vnd=shocked.total_operating_profit_vnd,
                delta_operating_profit_vnd=round(shocked.total_operating_profit_vnd - base_profit, 2),
                shocked_ending_cash_vnd=shocked.ending_cash_vnd,
                delta_ending_cash_vnd=round(shocked.ending_cash_vnd - base_cash, 2),
                note=note,
            )
        )

    add_sensitivity(
        driver_key="selling_price_vnd",
        driver_label="Giá bán mỗi sản phẩm",
        shock_label="Giảm 10%",
        price=round(cost_struct.selling_price_vnd * 0.90, 2),
        note="Kiểm tra áp lực giảm giá cạnh tranh lên lợi nhuận 3 tháng.",
    )
    add_sensitivity(
        driver_key="landed_unit_cost_vnd",
        driver_label="Giá vốn đưa hàng về",
        shock_label="Tăng 10%",
        landed=round(cost_struct.landed_unit_cost_vnd * 1.10, 2),
        note="Phản ánh rủi ro nhà cung cấp tăng giá nhập hoặc phát sinh thêm ship về.",
    )
    add_sensitivity(
        driver_key="expected_monthly_units",
        driver_label="Sản lượng bán hàng tháng",
        shock_label="Giảm 30%",
        demand=round(float(base_demand) * 0.70, 2),
        note="Phản ánh sức mua thực tế chậm hơn 30% so với dự tính.",
    )
    if float(fixed_cost) > 0:
        add_sensitivity(
            driver_key="monthly_fixed_cost_vnd",
            driver_label="Chi phí cố định hàng tháng",
            shock_label="Tăng 20%",
            fixed=round(float(fixed_cost) * 1.20, 2),
            note="Phản ánh rủi ro tăng chi phí chỗ bán, điện nước hoặc đi lại.",
        )
    if cost_struct.selling_price_vnd > 0:
        add_sensitivity(
            driver_key="variable_selling_cost_vnd",
            driver_label="Chi phí bán hàng biến đổi",
            shock_label="Tăng thêm 5% doanh thu",
            var_sell=round(cost_struct.variable_selling_cost_vnd + cost_struct.selling_price_vnd * 0.05, 2),
            note="Phản ánh phát sinh chiết khấu, phí thanh toán, bao bì hoặc quảng cáo thêm 5%.",
        )

    sensitivity.sort(key=lambda r: abs(r.delta_operating_profit_vnd), reverse=True)
    return [slow_scenario, base_scenario, good_scenario], sensitivity


def compute_trial_budget(
    profile: VentureProfileV2,
    *,
    unit_econ: Optional[UnitEconomicsResultV2],
    personal_cashflow_stress: Optional[Dict[str, Any]],
    scam_blocked: bool,
) -> TrialBudgetResultV2:
    """Derive trial budget from pilot batch size, landed cost, user risk tolerance & personal cashflow.

    NEVER defaults to a hardcoded 15% of capital!
    """
    if scam_blocked:
        return TrialBudgetResultV2(
            recommended_trial_budget_vnd=0.0,
            trial_batch_units=0,
            estimated_batch_cost_vnd=0.0,
            binding_constraint="scam_circuit_breaker",
            constraints_considered=["Ngắt mạch cảnh báo lừa đảo: ngân sách thử nghiệm = 0 ₫"],
            note="Phát hiện dấu hiệu lừa đảo/bẫy tài chính — khóa tuyệt đối ngân sách thử về 0 ₫.",
        )

    fulfillment = profile.operations.fulfillment_mode.value or "unknown"
    capital = profile.resources.capital_vnd.value
    user_risk_limit = profile.resources.max_acceptable_test_loss_vnd.value
    user_trial_units = profile.resources.trial_batch_units.value
    expected_units = profile.demand_evidence.expected_monthly_units.value
    landed = unit_econ.landed_unit_cost_vnd if unit_econ is not None else profile.unit_economics.purchase_cost_per_unit_vnd.value

    constraints_text: List[str] = []
    ceilings: List[Tuple[float, str]] = []

    # 1. Pilot batch size & cost
    if fulfillment == "preorder":
        pilot_units: Optional[int] = 0
        batch_cost: Optional[float] = 0.0
        constraints_text.append("Mô hình đặt trước (pre-order): có thể gom đơn/cọc thử nghiệm với 0 ₫ vốn ôm tồn kho.")
        ceilings.append((0.0, "preorder_zero_inventory_pilot"))
    elif landed is not None and landed > 0:
        if user_trial_units is not None:
            pilot_units = max(1, int(round(user_trial_units)))
            batch_basis = f"Theo quy mô lô thử người dùng chọn ({pilot_units} sản phẩm)"
        elif expected_units is not None and expected_units > 0:
            pilot_units = max(3, min(15, int(math.ceil(expected_units * 0.25))))
            batch_basis = f"Đề xuất lô thử ~1 tuần bán ({pilot_units} sản phẩm = 25% lượng bán tháng cơ sở, chặn trong 3–15 sản phẩm)"
        else:
            pilot_units = 5
            batch_basis = "Đề xuất lô thử nhỏ tối thiểu (5 sản phẩm, giả định kiểm chứng ban đầu)"
        batch_cost = round(pilot_units * float(landed), 2)
        constraints_text.append(f"{batch_basis}: {_fmt_vnd(batch_cost)} (giá vốn {_fmt_vnd(float(landed))}/đơn).")
        ceilings.append((batch_cost, "pilot_batch_cost"))
    else:
        pilot_units = int(round(user_trial_units)) if user_trial_units is not None else None
        batch_cost = None
        constraints_text.append("Chưa có giá vốn mỗi sản phẩm nên chưa ước tính được chi phí lô thử nghiệm.")

    # 2. User's own risk tolerance
    if user_risk_limit is not None:
        ceilings.append((float(user_risk_limit), "user_max_acceptable_loss"))
        constraints_text.append(f"Giới hạn mức lỗ tối đa bạn chấp nhận: {_fmt_vnd(float(user_risk_limit))}.")

    # 3. Available capital
    if capital is not None:
        ceilings.append((float(capital), "available_capital"))
        constraints_text.append(f"Tổng vốn dự kiến bạn có: {_fmt_vnd(float(capital))}.")

    # 4. Personal cashflow safety ceiling
    if personal_cashflow_stress and personal_cashflow_stress.get("cashflow_provided"):
        liq = float(personal_cashflow_stress.get("liquidity_before_invest_vnd") or 0.0)
        essential = float(personal_cashflow_stress.get("monthly_essential_outflow_vnd") or 0.0)
        min_months = int(personal_cashflow_stress.get("minimum_reserve_months") or 2)
        safe_surplus = max(0.0, liq - essential * min_months)
        ceilings.append((safe_surplus, "personal_cashflow_reserve_ceiling"))
        constraints_text.append(
            f"Trần dư tiền mặt an toàn sau khi giữ riêng {min_months} tháng sinh hoạt thiết yếu: {_fmt_vnd(safe_surplus)}."
        )

    if not ceilings:
        return TrialBudgetResultV2(
            recommended_trial_budget_vnd=None,
            trial_batch_units=pilot_units,
            estimated_batch_cost_vnd=batch_cost,
            binding_constraint="insufficient_cost_and_limit_data",
            constraints_considered=constraints_text,
            note="Chưa đủ dữ liệu giá vốn, quy mô thử hoặc giới hạn chấp nhận lỗ để chốt ngân sách thử cụ thể (hệ thống không áp cứng 15% vốn).",
        )

    min_val, binding = min(ceilings, key=lambda pair: pair[0])
    binding_labels = {
        "preorder_zero_inventory_pilot": "Mô hình đặt trước không cần ôm tồn kho ban đầu",
        "pilot_batch_cost": "Chi phí lô thử nghiệm nhỏ",
        "user_max_acceptable_loss": "Giới hạn lỗ tối đa bạn chấp nhận",
        "available_capital": "Tổng vốn dự kiến hiện có",
        "personal_cashflow_reserve_ceiling": "Ngưỡng bảo vệ quỹ dự phòng sinh hoạt cá nhân",
    }

    adjusted_units = pilot_units
    if landed is not None and landed > 0 and min_val < (batch_cost or 0.0):
        adjusted_units = int(math.floor(min_val / float(landed)))

    return TrialBudgetResultV2(
        recommended_trial_budget_vnd=round(min_val, 2),
        trial_batch_units=adjusted_units,
        estimated_batch_cost_vnd=batch_cost,
        binding_constraint=binding,
        constraints_considered=constraints_text,
        note=(
            f"Ngân sách thử đề xuất {_fmt_vnd(min_val)} được quyết định bởi ràng buộc chặt nhất: "
            f"{binding_labels.get(binding, binding)}."
            + (
                f" Tương đương tối đa {adjusted_units} sản phẩm cho đợt thử đầu tiên."
                if adjusted_units is not None and landed is not None and landed > 0
                else ""
            )
        ),
    )

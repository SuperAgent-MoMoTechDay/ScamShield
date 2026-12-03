from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from .schemas import CostInput, Cashflow


def calculate(data: CostInput | dict) -> dict:
    c = data if isinstance(data, CostInput) else CostInput.model_validate(data)
    fields = ("unit_cost_vnd", "packaging_vnd", "fees_vnd", "shipping_vnd", "acquisition_vnd", "loss_vnd")
    missing = [name for name in fields if getattr(c, name) is None]
    variable = None if missing else sum(getattr(c, k) for k in fields)
    contribution = None if c.price_vnd is None or variable is None else c.price_vnd - variable

    def units(target):
        if contribution is None or contribution <= 0 or target is None:
            return None
        return int((Decimal(target) / Decimal(contribution)).to_integral_value(rounding=ROUND_CEILING))
    capacity = None
    if all(getattr(c, k) is not None for k in ("weekly_hours",
           "acquisition_hours", "preparation_hours", "hours_per_unit")):
        hours = max(0, Decimal(str(c.weekly_hours)) -
                    Decimal(str(c.acquisition_hours)) -
                    Decimal(str(c.preparation_hours)))
        capacity = int((hours / Decimal(str(c.hours_per_unit))).to_integral_value(rounding=ROUND_FLOOR))
    balance, low = 0, 0
    # Cash events represent actual dated cash, never add inventory cost again at fulfillment.
    ledger = []
    for event in sorted(c.cash_events, key=lambda e: (e.at, e.id)):
        event = event.model_dump()
        amount = event.get("amount_vnd")
        if type(amount) is not int or abs(amount) > 10**12 or not event.get("at"):
            raise ValueError("cash events need date and integer signed amount_vnd")
        balance += amount
        low = min(low, balance)
        ledger.append({**event, "balance_vnd": balance})
    return {
        "calculation_version": "2.0", "unit": c.unit, "period": c.period,
        "variable_cost_vnd": variable, "contribution_vnd": contribution,
        "break_even_units": units(c.fixed_cost_vnd),
        "target_units": units(None if c.fixed_cost_vnd is None or c.income_target_vnd is None else c.fixed_cost_vnd + c.income_target_vnd),
        "weekly_capacity": capacity, "cash_ledger": ledger,
        "funding_gap_vnd": -low if ledger else None,
        "capital_required_vnd": -low + c.reserve_vnd if ledger else None,
        "missing": missing + (["price_vnd"] if c.price_vnd is None else []),
        "limitations": (["Biên đóng góp không dương: tăng số đơn không tạo hòa vốn."] if contribution is not None and contribution <= 0 else [])
        + (["Chưa có lịch thu chi; chưa xác định được vốn bù thiếu."] if not ledger else []),
        "input_refs": list(c.model_dump()),
    }


def budget_limit(project_input: dict, cashflow: dict | None) -> dict:
    capital = project_input["capital_vnd"]
    reserve = None
    available = capital
    if cashflow is not None:
        cashflow = Cashflow.model_validate(cashflow).model_dump()
        reserve = round((cashflow.get("essential_spending", 0) + cashflow.get("repay", 0))
                        * project_input["minimum_reserve_months"])
        # liquidity is current available cash; invest is already deployed, not deducted twice.
        available = min(capital, max(0, round(cashflow.get("liquidity", 0)) - reserve))
    return {"capital_cap_vnd": available, "living_reserve_vnd": reserve, "cashflow_known": cashflow is not None}

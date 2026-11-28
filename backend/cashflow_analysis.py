"""Deterministic cashflow analysis in VND, with explicit undefined ratios."""

import json
from dataclasses import asdict, fields
from decimal import Decimal, ROUND_HALF_UP, localcontext
from math import isfinite

from .DataContract.data_contracts import (
    CashflowAnalysis, FinancialHealth, InvestmentImpact, PersonalCashflow, Recommendation, StressTest,
)


def _amount(field: str, value: float) -> Decimal:
    try:
        if type(value) in (int, float) and isfinite(value) and value >= 0:
            return Decimal(str(value))
    except OverflowError:
        pass
    raise ValueError(f"{field} must be a finite, non-negative number")


def _number(field: str, value: Decimal, *, money: bool = False) -> float:
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"{field} exceeds the finite numeric range")
    if money:
        result = float(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return result


def _ratio(field: str, numerator: Decimal, denominator: Decimal) -> float | None:
    return _number(field, numerator / denominator) if denominator else None


def _calculate(cashflow: PersonalCashflow) -> tuple[FinancialHealth, InvestmentImpact, dict[str, Decimal]]:
    values = {field.name: _amount(field.name, getattr(cashflow, field.name)) for field in fields(PersonalCashflow)}
    values["monthly_expenses"] = values["essential_spending"] + values["non_essential"]
    values["essential_outflow"] = values["essential_spending"] + values["repay"]
    values["monthly_surplus"] = values["income"] - values["monthly_expenses"] - values["repay"]
    values["remaining_liquidity"] = values["liquidity"] - values["invest"]
    for name, value in values.items():
        _number(name, value)
    health = FinancialHealth(
        monthly_income=_number("monthly_income", values["income"], money=True),
        monthly_expenses=_number("monthly_expenses", values["monthly_expenses"], money=True),
        monthly_debt_payment=_number("monthly_debt_payment", values["repay"], money=True),
        monthly_surplus=_number("monthly_surplus", values["monthly_surplus"], money=True),
        debt_to_income_ratio=_ratio("debt_to_income_ratio", values["repay"], values["income"]),
    )
    impact = InvestmentImpact(
        investment_amount=_number("investment_amount", values["invest"], money=True),
        remaining_liquidity=_number("remaining_liquidity", values["remaining_liquidity"], money=True),
        liquidity_allocation_ratio=_ratio("liquidity_allocation_ratio", values["invest"], values["liquidity"]),
        emergency_runway_months=_ratio(
            "emergency_runway_months", max(Decimal(0), values["remaining_liquidity"]), values["essential_outflow"],
        ),
    )
    return health, impact, values


def calculate_cashflow(cashflow: PersonalCashflow) -> tuple[FinancialHealth, InvestmentImpact]:
    """Return financial health and investment impact, rounded to whole VND."""
    with localcontext() as context:
        # Covers sums/products across the full finite float input range.
        context.prec = 700
        health, impact, _ = _calculate(cashflow)
        return health, impact


def analyze_cashflow(
    cashflow: PersonalCashflow,
    income_drop_pct: float,
    expense_increase_pct: float,
    minimum_reserve_months: int | float,
) -> CashflowAnalysis:
    """Evaluate exact decimal amounts before rounding monetary outputs."""
    income_drop = _amount("income_drop_pct", income_drop_pct)
    if income_drop > 100:
        raise ValueError("income_drop_pct must be between 0 and 100")
    expense_increase = _amount("expense_increase_pct", expense_increase_pct)
    months = _amount("minimum_reserve_months", minimum_reserve_months)
    if months != months.to_integral_value():
        raise ValueError("minimum_reserve_months must be a non-negative integer")

    with localcontext() as context:
        context.prec = 700
        health, impact, values = _calculate(cashflow)
        stressed_income = values["income"] * (1 - income_drop / 100)
        stressed_expenses = values["monthly_expenses"] * (1 + expense_increase / 100)
        stressed_surplus = stressed_income - stressed_expenses - values["repay"]
        required_reserve = months * values["essential_outflow"]
        for name, value in (
            ("stressed_income", stressed_income), ("stressed_expenses", stressed_expenses),
            ("stressed_monthly_surplus", stressed_surplus), ("required_reserve", required_reserve),
        ):
            _number(name, value)
        deficit_runway = None
        if stressed_surplus < 0:
            deficit_runway = _ratio(
                "deficit_runway_months", max(Decimal(0), values["remaining_liquidity"]), -stressed_surplus,
            )
        conditions = (
            ("insufficient_liquidity", values["invest"] > values["liquidity"]),
            ("monthly_deficit", values["monthly_surplus"] < 0),
            ("below_minimum_reserve", values["remaining_liquidity"] < required_reserve),
            ("stress_deficit", stressed_surplus < 0),
        )
        reasons = [name for name, applies in conditions if applies]
        return CashflowAnalysis(
            financial_health=health,
            investment_impact=impact,
            stress_test=StressTest(
                income_drop_pct=float(income_drop),
                expense_increase_pct=float(expense_increase),
                stressed_monthly_surplus=_number("stressed_monthly_surplus", stressed_surplus, money=True),
                deficit_runway_months=deficit_runway,
            ),
            recommendation=Recommendation(
                status=reasons[0] if reasons else "within_reserve_limit",
                minimum_reserve_months=int(months),
                # A reserve-based cash ceiling. Deficits remain inputs to suitability.
                suggested_max_investment=_number(
                    "suggested_max_investment", max(Decimal(0), values["liquidity"] - required_reserve), money=True,
                ),
                reasons=reasons,
            ),
        )


def _reject_json_constant(token: str) -> None:
    raise ValueError(f"Invalid JSON number: {token}")


def analyze_cashflow_json(payload: str) -> str:
    """Analyze the six cashflow fields and three scenario fields at the top level."""
    if not isinstance(payload, str):
        raise ValueError("Cash flow input must be a JSON string")
    try:
        data = json.loads(payload, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid cash flow JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("Cash flow JSON must contain an object")
    cashflow_fields = tuple(field.name for field in fields(PersonalCashflow))
    scenario_fields = ("income_drop_pct", "expense_increase_pct", "minimum_reserve_months")
    missing = [name for name in cashflow_fields + scenario_fields if name not in data]
    if missing:
        raise ValueError(f"Missing required fields: {', '.join(missing)}")
    result = analyze_cashflow(
        PersonalCashflow(**{name: data[name] for name in cashflow_fields}),
        **{name: data[name] for name in scenario_fields},
    )
    return json.dumps(asdict(result), allow_nan=False)

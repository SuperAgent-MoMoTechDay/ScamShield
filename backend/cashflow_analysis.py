import json
from dataclasses import asdict, fields
from math import isfinite

from .DataContract.data_contracts import (
    CashflowAnalysis,
    FinancialHealth,
    InvestmentImpact,
    PersonalCashflow,
    Recommendation,
    StressTest,
)


def _validate_amount(field: str, value: float) -> None:
    try:
        if type(value) in (int, float) and isfinite(value) and value >= 0:
            return
    except OverflowError:
        pass
    raise ValueError(f"{field} must be a finite, non-negative number")


def calculate_cashflow(
    cashflow: PersonalCashflow,
) -> tuple[FinancialHealth, InvestmentImpact]:
    """Calculate monthly financial health and one-time investment impact in VND."""
    for field in (
        "income", "essential_spending", "non_essential", "repay", "liquidity", "invest"
    ):
        _validate_amount(field, getattr(cashflow, field))

    if cashflow.income == 0:
        raise ValueError("income must be greater than zero")
    if cashflow.liquidity == 0:
        raise ValueError("liquidity must be greater than zero")
    essential_outflow = cashflow.essential_spending + cashflow.repay
    if essential_outflow == 0:
        raise ValueError("essential_spending + repay must be greater than zero")
    _validate_amount("essential_spending + repay", essential_outflow)

    monthly_expenses = cashflow.essential_spending + cashflow.non_essential
    remaining_liquidity = cashflow.liquidity - cashflow.invest

    financial_health = FinancialHealth(
        monthly_income=cashflow.income,
        monthly_expenses=monthly_expenses,
        monthly_debt_payment=cashflow.repay,
        monthly_surplus=cashflow.income - monthly_expenses - cashflow.repay,
        debt_to_income_ratio=cashflow.repay / cashflow.income,
    )
    investment_impact = InvestmentImpact(
        investment_amount=cashflow.invest,
        remaining_liquidity=remaining_liquidity,
        liquidity_allocation_ratio=cashflow.invest / cashflow.liquidity,
        emergency_runway_months=max(0, remaining_liquidity) / essential_outflow,
    )
    for result in (financial_health, investment_impact):
        for field, value in vars(result).items():
            try:
                if isfinite(value):
                    continue
            except OverflowError:
                pass
            raise ValueError(f"{field} exceeds the finite numeric range")

    return financial_health, investment_impact


def analyze_cashflow(
    cashflow: PersonalCashflow,
    income_drop_pct: float,
    expense_increase_pct: float,
    minimum_reserve_months: int,
) -> CashflowAnalysis:
    """Analyze cash flow using percentage points for the stress scenario."""
    _validate_amount("income_drop_pct", income_drop_pct)
    if income_drop_pct > 100:
        raise ValueError("income_drop_pct must be between 0 and 100")
    _validate_amount("expense_increase_pct", expense_increase_pct)
    if type(minimum_reserve_months) is not int or minimum_reserve_months < 0:
        raise ValueError("minimum_reserve_months must be a non-negative integer")

    health, impact = calculate_cashflow(cashflow)
    stressed_income = health.monthly_income * (1 - income_drop_pct / 100)
    stressed_expenses = health.monthly_expenses * (1 + expense_increase_pct / 100)
    stressed_surplus = stressed_income - stressed_expenses - health.monthly_debt_payment
    if not isfinite(stressed_surplus):
        raise ValueError("stressed_monthly_surplus exceeds the finite numeric range")

    # A non-negative surplus has no deficit, so its runway is reported as 0.0.
    deficit_runway = 0.0
    if stressed_surplus < 0:
        deficit_runway = max(0, impact.remaining_liquidity) / abs(stressed_surplus)
        if not isfinite(deficit_runway):
            raise ValueError("deficit_runway_months exceeds the finite numeric range")

    essential_outflow = cashflow.essential_spending + cashflow.repay
    try:
        required_reserve = minimum_reserve_months * essential_outflow
    except OverflowError:
        raise ValueError("required reserve exceeds the finite numeric range") from None

    if cashflow.invest > cashflow.liquidity:
        status = "insufficient_liquidity"
    elif impact.remaining_liquidity < required_reserve:
        status = "below_minimum_reserve"
    else:
        status = "within_reserve_limit"

    return CashflowAnalysis(
        financial_health=health,
        investment_impact=impact,
        stress_test=StressTest(
            income_drop_pct=income_drop_pct,
            expense_increase_pct=expense_increase_pct,
            stressed_monthly_surplus=stressed_surplus,
            deficit_runway_months=deficit_runway,
        ),
        recommendation=Recommendation(
            status=status,
            minimum_reserve_months=minimum_reserve_months,
            suggested_max_investment=max(0, cashflow.liquidity - required_reserve),
        ),
    )


def _reject_json_constant(token: str) -> None:
    raise ValueError(f"Invalid JSON number: {token}")


def analyze_cashflow_json(payload: str) -> str:
    """Analyze a JSON object with cash flow and scenario fields at the top level."""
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

    cashflow = PersonalCashflow(**{name: data[name] for name in cashflow_fields})
    result = analyze_cashflow(cashflow, **{name: data[name] for name in scenario_fields})
    return json.dumps(asdict(result), allow_nan=False)

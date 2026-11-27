"""GARCH(1,1) volatility forecasts from the historical gold returns."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite, sqrt
from typing import Literal

from arch import arch_model

from .historical import GoldObservedReturn

_MIN_RETURNS = 50
_PERCENT_SCALE = 100.0


@dataclass(frozen=True)
class GoldGarchForecast:
    step: int
    variance: float
    volatility: float


@dataclass(frozen=True)
class GoldGarchParameters:
    omega: float
    alpha: float
    beta: float


@dataclass(frozen=True)
class GoldGarchResult:
    status: Literal[
        "ok", "insufficient_data", "constant_returns", "non_converged", "invalid_forecast"
    ]
    return_count: int
    forecasts: tuple[GoldGarchForecast, ...] = ()
    parameters: GoldGarchParameters | None = None


def forecast_gold_volatility(
    returns: Sequence[GoldObservedReturn], horizon: int = 1
) -> GoldGarchResult:
    """Fit normal GARCH(1,1) with a constant mean on at least 50 simple returns.

    The input is a decimal return (0.01 means 1%). Each step forecasts one
    future observation interval. Variance is in squared decimal return units,
    and volatility is its square root in decimal units, without annualization
    or aggregation over preceding forecast steps.
    """
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")

    count = len(returns)
    if count < _MIN_RETURNS:
        return GoldGarchResult("insufficient_data", count)

    percent_returns = [float(item.simple_return) * _PERCENT_SCALE for item in returns]
    if not all(isfinite(value) for value in percent_returns):
        raise ValueError("returns must be finite in percentage units")
    if min(percent_returns) == max(percent_returns):
        return GoldGarchResult("constant_returns", count)

    try:
        model = arch_model(
            percent_returns, mean="Constant", vol="GARCH", p=1, o=0, q=1,
            dist="normal", rescale=True,
        )
        fitted = model.fit(disp="off", show_warning=False)
    except (ArithmeticError, ValueError):
        return GoldGarchResult("non_converged", count)
    if fitted.convergence_flag != 0:
        return GoldGarchResult("non_converged", count)

    try:
        forecast = fitted.forecast(horizon=horizon, method="analytic", reindex=False)
        # Undo both the input percentage conversion and arch's internal rescaling.
        scale = _PERCENT_SCALE * fitted.scale
        variances = tuple(float(value) / scale / scale for value in forecast.residual_variance.iloc[-1])
        parameters = GoldGarchParameters(
            omega=float(fitted.params["omega"]) / scale / scale,
            alpha=float(fitted.params["alpha[1]"]),
            beta=float(fitted.params["beta[1]"]),
        )
    except (ArithmeticError, ValueError, IndexError):
        return GoldGarchResult("invalid_forecast", count)
    coefficients = (parameters.omega, parameters.alpha, parameters.beta)
    if (
        len(variances) != horizon
        or any(not isfinite(v) or v < 0 for v in (*variances, *coefficients))
        or parameters.alpha + parameters.beta > 1.0 + 1e-8
    ):
        return GoldGarchResult("invalid_forecast", count)

    forecasts = tuple(
        GoldGarchForecast(step, variance, sqrt(variance))
        for step, variance in enumerate(variances, start=1)
    )
    return GoldGarchResult("ok", count, forecasts, parameters)

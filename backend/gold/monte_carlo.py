"""Monte Carlo tail risk using the Gold Pipeline GARCH variance forecasts."""

from dataclasses import dataclass, replace
from decimal import Decimal
from math import expm1, fsum, isfinite, log1p, sqrt
from random import Random
from typing import Literal

from .garch import GoldGarchResult
from .historical import estimate_loss_tail, parse_confidence_level


@dataclass(frozen=True)
class GoldMonteCarloResult:
    status: Literal[
        "ok", "garch_unavailable", "insufficient_forecast_horizon",
        "invalid_garch_forecast", "invalid_simulation"
    ]
    horizon: int
    simulations: int
    confidence_level: Decimal
    seed: int
    var: Decimal | None = None
    cvar: Decimal | None = None
    method: str = "monte_carlo_garch_lognormal"
    horizon_unit: str = "observation_interval"
    unit: str = "decimal_ratio"


def simulate_gold_risk(
    garch: GoldGarchResult,
    *,
    horizon: int,
    simulations: int,
    confidence_level: float,
    seed: int,
) -> GoldMonteCarloResult:
    """Estimate tail risk on compounded simple returns, with positive values for loss.

    Each step uses its own analytic GARCH variance, shared across all paths.
    Lognormal gross returns are independent across steps and calibrated so that
    each simple return has zero expected drift and the given variance.
    """
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    if type(simulations) is not int or simulations < 1:
        raise ValueError("simulations must be a positive integer")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    confidence = parse_confidence_level(confidence_level)

    result = GoldMonteCarloResult("garch_unavailable", horizon, simulations, confidence, seed)
    if garch.status != "ok":
        return result
    if len(garch.forecasts) < horizon:
        return replace(result, status="insufficient_forecast_horizon")

    steps = garch.forecasts[:horizon]
    if any(
        point.step != step or not isfinite(point.variance) or point.variance < 0
        for step, point in enumerate(steps, start=1)
    ):
        return replace(result, status="invalid_garch_forecast")

    # For lognormal gross return with mean 1, its variance is exp(log_variance) - 1.
    log_variances = [log1p(point.variance) for point in steps]
    log_parameters = [(-variance / 2, sqrt(variance)) for variance in log_variances]
    rng = Random(seed)
    losses = (
        -Decimal(str(expm1(fsum(rng.gauss(mean, sigma) for mean, sigma in log_parameters))))
        for _ in range(simulations)
    )
    try:
        var, cvar = estimate_loss_tail(losses, confidence)
    except OverflowError:
        return replace(result, status="invalid_simulation")
    return replace(result, status="ok", var=var, cvar=cvar)

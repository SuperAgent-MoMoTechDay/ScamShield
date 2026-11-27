"""Monte Carlo tail risk using the Gold Pipeline GARCH variance forecasts."""

from dataclasses import dataclass, replace
from decimal import Decimal
from math import isfinite
from typing import Literal

import numpy as np

from .garch import GoldGarchResult
from .historical import empirical_tail_cutoff, parse_confidence_level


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
    exit_spread_ratio: float = 0.0
    after_spread_var: Decimal | None = None
    after_spread_cvar: Decimal | None = None
    probability_of_loss_after_spread: float | None = None
    effective_tail_simulations: Decimal | None = None


def simulate_gold_risk(
    garch: GoldGarchResult,
    *,
    horizon: int,
    simulations: int,
    confidence_level: float,
    seed: int,
    exit_spread_ratio: float = 0.0,
) -> GoldMonteCarloResult:
    """Estimate tail risk on compounded simple returns, with positive values for loss.

    Lognormal gross returns have conditional mean one. With fitted parameters,
    each path updates its own variance using the realized simple-return shock.
    Exit proceeds assume the specified bid-ask spread as a share of the exit ask.
    """
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    if type(simulations) is not int or simulations < 1:
        raise ValueError("simulations must be a positive integer")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if not 0 <= exit_spread_ratio < 1:
        raise ValueError("exit_spread_ratio must be between 0 and 1, excluding 1")
    confidence = parse_confidence_level(confidence_level)

    result = GoldMonteCarloResult(
        "garch_unavailable", horizon, simulations, confidence, seed,
        exit_spread_ratio=exit_spread_ratio,
    )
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

    parameters = garch.parameters
    if parameters is not None and (
        any(not isfinite(v) or v < 0 for v in (parameters.omega, parameters.alpha, parameters.beta))
        or parameters.alpha + parameters.beta > 1.0 + 1e-8
    ):
        return replace(result, status="invalid_garch_forecast")
    if parameters is not None:
        result = replace(result, method="monte_carlo_dynamic_garch_lognormal")

    rng = np.random.default_rng(seed if seed >= 0 else -2 * seed - 1 + 2**64)
    terminal_log_return = np.zeros(simulations)
    variance = steps[0].variance
    try:
        with np.errstate(over="raise", invalid="raise"):
            for index, point in enumerate(steps):
                if parameters is None:
                    variance = point.variance
                log_variance = np.log1p(variance)
                step_log_return = rng.standard_normal(simulations) * np.sqrt(log_variance) - log_variance / 2
                terminal_log_return += step_log_return
                if parameters is not None and index < horizon - 1:
                    shock = np.expm1(step_log_return)
                    variance = parameters.omega + parameters.alpha * np.square(shock) + parameters.beta * variance
            losses = -np.expm1(terminal_log_return)
    except FloatingPointError:
        return replace(result, status="invalid_simulation")
    cutoff, tail_count = empirical_tail_cutoff(simulations, confidence)
    losses.partition(cutoff)
    var = Decimal(str(losses[cutoff]))
    # Only the upper partition contributes excess loss. The cutoff observation
    # contributes any fractional weight through the denominator.
    excess = ((losses[cutoff + 1:] - losses[cutoff]) / float(tail_count)).sum()
    cvar = var + Decimal(str(excess))
    # The exit spread is a monotonic affine transform of quote loss.
    # VaR and expected shortfall transform directly, so no second sort is needed.
    spread = Decimal(str(exit_spread_ratio))
    return replace(
        result, status="ok", var=var, cvar=cvar,
        after_spread_var=spread + (1 - spread) * var,
        after_spread_cvar=spread + (1 - spread) * cvar,
        probability_of_loss_after_spread=float(np.mean(terminal_log_return < -np.log1p(-exit_spread_ratio))),
        effective_tail_simulations=tail_count,
    )

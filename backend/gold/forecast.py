"""Gold risk forecasts shared by the API and walk-forward evaluation."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from .garch import GoldGarchResult, forecast_gold_volatility
from .historical import GoldHistoricalAnalysis, GoldHorizonRisk, analyze_gold_history, measure_gold_horizon_risk
from .monte_carlo import GoldMonteCarloResult, simulate_gold_risk
from .prices import GoldPriceSeries
from .stress import GoldStressScenario, relative_spread, replay_gold_joint_stress


DEFAULT_LOOKBACK = 756


@dataclass(frozen=True)
class GoldRiskEstimate:
    method: Literal["garch_monte_carlo", "historical", "unavailable"]
    status: str
    var: Decimal | None = None
    cvar: Decimal | None = None


@dataclass(frozen=True)
class GoldForecast:
    training: GoldPriceSeries
    history: GoldHistoricalAnalysis
    horizon_risk: GoldHorizonRisk
    garch: GoldGarchResult
    simulation: GoldMonteCarloResult
    stress: GoldStressScenario

    @property
    def selected_risk(self) -> GoldRiskEstimate:
        simulation = self.simulation
        history = self.horizon_risk
        if simulation.status == "ok":
            return GoldRiskEstimate("garch_monte_carlo", "ok", simulation.after_spread_var, simulation.after_spread_cvar)
        if history.after_spread_var is not None and history.after_spread_cvar is not None:
            return GoldRiskEstimate("historical", history.status, history.after_spread_var, history.after_spread_cvar)
        return GoldRiskEstimate("unavailable", "insufficient_data")


def forecast_gold_risk(
    series: GoldPriceSeries,
    *,
    horizon: int,
    simulations: int,
    confidence_level: float,
    seed: int,
    lookback: int = DEFAULT_LOOKBACK,
) -> GoldForecast:
    if type(lookback) is not int or lookback < 2:
        raise ValueError("lookback must be an integer of at least two quotes")
    training = GoldPriceSeries(series.feed, series.prices[-lookback:])
    history = analyze_gold_history(training, confidence_level)
    horizon_risk = measure_gold_horizon_risk(training, horizon, confidence_level)
    garch = forecast_gold_volatility(history.returns, horizon)
    spread = relative_spread(training.prices[-1])
    simulation = simulate_gold_risk(
        garch, horizon=horizon, simulations=simulations, confidence_level=confidence_level,
        seed=seed, exit_spread_ratio=float(spread),
    )
    return GoldForecast(training, history, horizon_risk, garch, simulation, replay_gold_joint_stress(training, horizon))

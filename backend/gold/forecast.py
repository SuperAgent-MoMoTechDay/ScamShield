"""Gold risk forecasts shared by the API and walk-forward evaluation."""

from dataclasses import dataclass

from .garch import GoldGarchResult, forecast_gold_volatility
from .historical import GoldHistoricalAnalysis, GoldHorizonRisk, analyze_gold_history, measure_gold_horizon_risk
from .monte_carlo import GoldMonteCarloResult, simulate_gold_risk
from .prices import GoldPriceSeries


DEFAULT_LOOKBACK = 756


@dataclass(frozen=True)
class GoldForecast:
    training: GoldPriceSeries
    history: GoldHistoricalAnalysis
    horizon_risk: GoldHorizonRisk
    garch: GoldGarchResult
    simulation: GoldMonteCarloResult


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
    latest = training.prices[-1]
    spread = (latest.sell_price - latest.buy_price) / latest.sell_price
    simulation = simulate_gold_risk(
        garch, horizon=horizon, simulations=simulations, confidence_level=confidence_level,
        seed=seed, exit_spread_ratio=float(spread),
    )
    return GoldForecast(training, history, horizon_risk, garch, simulation)

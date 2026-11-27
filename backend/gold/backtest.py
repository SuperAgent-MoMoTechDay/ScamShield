"""Walk-forward evaluation of Gold Quant on a normalized daily quote CSV."""

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from statistics import mean

from .forecast import DEFAULT_LOOKBACK, forecast_gold_risk
from .historical import parse_confidence_level
from .prices import GoldPriceFeed, GoldPriceSeries, load_gold_price_series
from .stress import relative_spread


@dataclass(frozen=True)
class RiskForecast:
    var: float
    cvar: float


@dataclass(frozen=True)
class BacktestObservation:
    entry_date: date
    exit_date: date
    entry_spread: float
    exit_spread: float
    realized_loss: float
    historical: RiskForecast
    garch_status: str
    simulation_status: str
    simulated: RiskForecast | None
    selected_method: str
    selected: RiskForecast
    joint_stress_loss: float | None


def walk_forward(
    series: GoldPriceSeries,
    *,
    lookback: int = DEFAULT_LOOKBACK,
    horizon: int = 21,
    stride: int = 21,
    offset: int = 0,
    confidence: float = 0.95,
    simulations: int = 5000,
    seed: int = 2026,
) -> list[BacktestObservation]:
    """Use the last lookback quotes through entry and observe liquidation at entry + horizon."""
    parse_confidence_level(confidence)
    if min(horizon, stride, simulations) < 1 or not 0 <= offset < stride or lookback <= horizon:
        raise ValueError("Require positive horizon, stride and simulations, 0 <= offset < stride, and lookback > horizon")
    prices = series.prices
    observations = []
    for entry_index in range(lookback - 1 + offset, len(prices) - horizon, stride):
        entry = prices[entry_index]
        training = GoldPriceSeries(series.feed, prices[entry_index - lookback + 1:entry_index + 1])
        forecast = forecast_gold_risk(
            training, horizon=horizon, confidence_level=confidence, simulations=simulations,
            seed=seed, lookback=lookback,
        )
        historical_risk = forecast.horizon_risk
        simulation = forecast.simulation
        selected = forecast.selected_risk
        exit_quote = prices[entry_index + horizon]
        observations.append(BacktestObservation(
            entry.date,
            exit_quote.date,
            simulation.exit_spread_ratio,
            float(relative_spread(exit_quote)),
            float((entry.sell_price - exit_quote.buy_price) / entry.sell_price),
            RiskForecast(float(historical_risk.after_spread_var), float(historical_risk.after_spread_cvar)),
            forecast.garch.status,
            simulation.status,
            RiskForecast(float(simulation.after_spread_var), float(simulation.after_spread_cvar))
            if simulation.status == "ok" else None,
            selected.method,
            RiskForecast(float(selected.var), float(selected.cvar)),
            float(forecast.stress.loss) if forecast.stress.loss is not None else None,
        ))
    if not observations:
        raise ValueError("Not enough quotes for the training window and an observed exit")
    return observations


def calibration_summary(
    observations: list[BacktestObservation], model: str, confidence: float
) -> dict[str, float | int | None]:
    forecasts = [
        (row.realized_loss, forecast)
        for row in observations
        if (forecast := getattr(row, model)) is not None
    ]
    breaches = [(loss, prediction) for loss, prediction in forecasts if loss > prediction.var]
    tail_probability = 1 - confidence
    return {
        "forecasts": len(forecasts),
        "var_breaches": len(breaches),
        "var_breach_rate": len(breaches) / len(forecasts) if forecasts else None,
        "mean_var": mean(p.var for _, p in forecasts) if forecasts else None,
        "mean_realized_loss_when_breached": mean(loss for loss, _ in breaches) if breaches else None,
        "mean_forecast_cvar_when_breached": mean(p.cvar for _, p in breaches) if breaches else None,
        "mean_var_quantile_loss": mean(
            (confidence if loss > p.var else tail_probability) * abs(loss - p.var)
            for loss, p in forecasts
        ) if forecasts else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="Normalized date,buy_price,sell_price CSV")
    parser.add_argument("--source", required=True)
    parser.add_argument("--lookback", type=int, default=DEFAULT_LOOKBACK, help="Number of past quotes including entry")
    parser.add_argument("--horizon", type=int, default=21, help="Number of observation intervals held")
    parser.add_argument("--stride", type=int, default=21, help="Observation intervals between entries")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--confidence", type=float, default=0.95)
    parser.add_argument("--simulations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    parameters = {
        key: getattr(args, key) for key in ("lookback", "horizon", "stride", "offset", "confidence", "simulations", "seed")
    }
    try:
        feed = GoldPriceFeed("SJC", "VN", args.source, "VND", "luong")
        with args.csv.open(encoding="utf-8-sig", newline="") as stream:
            series = load_gold_price_series(stream, feed)
        observations = walk_forward(series, **parameters)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    paired = [row for row in observations if row.simulated is not None]
    stress_windows = [row for row in observations if row.joint_stress_loss is not None]
    stress_overshoots = [row for row in stress_windows if row.realized_loss > row.joint_stress_loss]
    print(json.dumps({
        "feed": asdict(series.feed),
        "quote_count": len(series.prices),
        "parameters": parameters,
        "summary": {
            "historical": calibration_summary(observations, "historical", args.confidence),
            "historical_paired": calibration_summary(paired, "historical", args.confidence),
            "simulated": calibration_summary(paired, "simulated", args.confidence),
            "selected": calibration_summary(observations, "selected", args.confidence),
            "joint_stress": {
                "scenarios": len(stress_windows),
                "realized_losses_above_scenario": len(stress_overshoots),
            },
        },
        "observations": [asdict(row) for row in observations],
    }, default=date.isoformat, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

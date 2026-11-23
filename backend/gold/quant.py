"""JSON entry point for the proposed Gold Quant output contract."""

from dataclasses import asdict
from datetime import date
from decimal import Decimal
import json
from typing import TextIO

from .garch import forecast_gold_volatility
from .historical import analyze_gold_history
from .monte_carlo import simulate_gold_risk
from .prices import GoldPriceFeed, load_gold_price_series


def _encode_value(value: object) -> float | str:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Cannot encode {type(value).__name__} as Gold Quant JSON")


def analyze_gold_quant_json(
    stream: TextIO,
    feed: GoldPriceFeed,
    *,
    horizon: int,
    simulations: int,
    confidence_level: float,
    seed: int,
) -> str:
    """Read daily gold quotes and return the five Gold Quant result sections.

    Horizon is in observation intervals. Unsupported metrics carry a status
    and null values or an empty forecast list. Invalid input raises ValueError.
    """
    series = load_gold_price_series(stream, feed)
    history = analyze_gold_history(series, confidence_level)
    garch = forecast_gold_volatility(history.returns, horizon)
    simulation = simulate_gold_risk(
        garch, horizon=horizon, simulations=simulations,
        confidence_level=confidence_level, seed=seed,
    )
    historical_risk = history.historical_risk

    output = {
        "series_metadata": {
            **asdict(series.feed),
            "start_date": series.prices[0].date,
            "end_date": series.prices[-1].date,
            "observation_count": len(series.prices),
            "return_price": "sell_price",
        },
        "historical_risk": {
            **asdict(historical_risk),
            "returns": [asdict(item) for item in history.returns],
            "return_type": "simple",
            "volatility_method": "sample_standard_deviation",
            "volatility_status": "insufficient_data" if historical_risk.volatility is None else "ok",
            "var_method": "historical_nearest_rank",
            "cvar_method": "weighted_empirical_tail",
            "loss_convention": "positive_loss",
        },
        "spread": {**asdict(history.spread), "method": "z_score_prior_observations"},
        "garch": {
            **asdict(garch),
            "method": "garch_1_1_normal_analytic",
            "horizon": horizon,
            "horizon_unit": "observation_interval",
            "variance_unit": "decimal_ratio_squared",
            "volatility_unit": "decimal_ratio",
        },
        "simulation": {**asdict(simulation), "loss_convention": "positive_loss"},
    }
    return json.dumps(output, default=_encode_value, ensure_ascii=False, allow_nan=False)

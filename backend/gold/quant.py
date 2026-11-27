"""JSON entry point for the proposed Gold Quant output contract."""

from dataclasses import asdict
from datetime import date
from decimal import Decimal
import json
from typing import TextIO

from .forecast import DEFAULT_LOOKBACK, forecast_gold_risk
from .historical import summarize_gold_market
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
    investment_amount: Decimal | None = None,
    include_returns: bool = True,
) -> str:
    """Read daily quotes and return the Gold Quant summary and model details.

    Horizon is in observation intervals. Unsupported metrics carry a status
    and null values or an empty forecast list. Invalid input raises ValueError.
    Investment amount, if supplied, is in the feed currency.
    """
    if investment_amount is not None and (not investment_amount.is_finite() or investment_amount <= 0):
        raise ValueError("investment_amount must be finite and positive")

    series = load_gold_price_series(stream, feed)
    forecast = forecast_gold_risk(
        series, horizon=horizon, simulations=simulations, confidence_level=confidence_level, seed=seed,
    )
    history = forecast.history
    market = summarize_gold_market(forecast.training)
    horizon_risk = forecast.horizon_risk
    garch = forecast.garch
    simulation = forecast.simulation
    selected = forecast.selected_risk
    historical_risk = history.historical_risk

    output = {
        "schema_version": "1.2.0",
        "summary": {
            **asdict(market),
            "currency": feed.currency,
            "weight_unit": feed.weight_unit,
            "horizon": horizon,
            "horizon_unit": "observation_interval",
            "confidence_level": historical_risk.confidence_level,
            "historical_risk_status": horizon_risk.status,
            "simulation_status": simulation.status,
            "selected_risk": asdict(selected),
            "historical_after_spread_var": horizon_risk.after_spread_var,
            "historical_after_spread_cvar": horizon_risk.after_spread_cvar,
            "simulated_after_spread_var": simulation.after_spread_var,
            "simulated_after_spread_cvar": simulation.after_spread_cvar,
            "probability_of_loss_after_spread": simulation.probability_of_loss_after_spread,
            "loss_convention": "positive_loss",
            "ratio_unit": "decimal_ratio",
        },
        "series_metadata": {
            **asdict(series.feed),
            "start_date": series.prices[0].date,
            "end_date": series.prices[-1].date,
            "observation_count": len(series.prices),
            "return_price": "sell_price",
        },
        "training_window": {
            "lookback": DEFAULT_LOOKBACK,
            "start_date": forecast.training.prices[0].date,
            "end_date": forecast.training.prices[-1].date,
            "observation_count": len(forecast.training.prices),
        },
        "historical_risk": {
            **asdict(historical_risk),
            "return_type": "simple",
            "volatility_method": "sample_standard_deviation",
            "volatility_status": "insufficient_data" if historical_risk.volatility is None else "ok",
            "var_method": "historical_nearest_rank",
            "cvar_method": "weighted_empirical_tail",
            "loss_convention": "positive_loss",
        },
        "historical_horizon_risk": {
            **asdict(horizon_risk),
            "horizon_unit": "observation_interval",
            "unit": "decimal_ratio",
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
        "simulation": {
            **asdict(simulation),
            "loss_convention": "positive_loss",
            "exit_spread_assumption": "latest_relative_spread",
        },
        "stress_scenario": {
            **asdict(forecast.stress),
            "method": "historical_joint_price_decline_and_spread_widening",
            "exit_spread_assumption": "latest_relative_spread_plus_historical_widening",
            "horizon": horizon,
            "horizon_unit": "observation_interval",
            "unit": "decimal_ratio",
        },
    }
    if include_returns:
        output["historical_risk"]["returns"] = [asdict(item) for item in history.returns]
    if investment_amount is not None:
        output["cash_stress"] = {
            "currency": feed.currency,
            "investment_amount": investment_amount,
            "immediate_exit_loss": investment_amount * market.spread_ratio,
            "historical_var_loss": _cash_loss(investment_amount, horizon_risk.after_spread_var),
            "historical_cvar_loss": _cash_loss(investment_amount, horizon_risk.after_spread_cvar),
            "simulated_var_loss": _cash_loss(investment_amount, simulation.after_spread_var),
            "simulated_cvar_loss": _cash_loss(investment_amount, simulation.after_spread_cvar),
            "selected_var_loss": _cash_loss(investment_amount, selected.var),
            "selected_cvar_loss": _cash_loss(investment_amount, selected.cvar),
            "historical_joint_stress_loss": _cash_loss(investment_amount, forecast.stress.loss),
        }
    return json.dumps(output, default=_encode_value, ensure_ascii=False, allow_nan=False)


def _cash_loss(amount: Decimal, loss_ratio: Decimal | None) -> Decimal | None:
    return amount * max(Decimal(0), loss_ratio) if loss_ratio is not None else None

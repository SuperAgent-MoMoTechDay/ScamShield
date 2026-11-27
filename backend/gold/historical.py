"""Historical risk and quoted bid-ask spread for one gold price series."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import mean, stdev
from typing import Literal

from .prices import GoldPriceSeries


@dataclass(frozen=True)
class GoldObservedReturn:
    start_date: date
    end_date: date
    simple_return: Decimal


@dataclass(frozen=True)
class GoldHistoricalRisk:
    confidence_level: Decimal
    return_count: int
    volatility: Decimal | None
    var: Decimal
    cvar: Decimal
    horizon: str = "one_observation_interval"
    unit: str = "decimal_ratio"


@dataclass(frozen=True)
class GoldSpreadScore:
    as_of_date: date
    latest_spread: Decimal
    baseline_count: int
    z_score: Decimal | None
    status: Literal["ok", "insufficient_data", "zero_std"]
    currency: str
    weight_unit: str
    spread_type: str = "sell_minus_buy"


@dataclass(frozen=True)
class GoldHistoricalAnalysis:
    returns: tuple[GoldObservedReturn, ...]
    historical_risk: GoldHistoricalRisk
    spread: GoldSpreadScore


@dataclass(frozen=True)
class GoldHorizonRisk:
    horizon: int
    sample_count: int
    non_overlapping_sample_count: int
    confidence_level: Decimal
    status: Literal["insufficient_data", "limited_tail_data", "ok"]
    quote_var: Decimal | None = None
    quote_cvar: Decimal | None = None
    after_spread_var: Decimal | None = None
    after_spread_cvar: Decimal | None = None


def measure_gold_horizon_risk(
    series: GoldPriceSeries, horizon: int, confidence_level: float
) -> GoldHorizonRisk:
    """Compare rolling quote returns and executable buy-to-sell returns."""
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    confidence = parse_confidence_level(confidence_level)
    prices = series.prices
    count = max(0, len(prices) - horizon)
    non_overlapping = (len(prices) - 1) // horizon
    if not count:
        return GoldHorizonRisk(horizon, count, non_overlapping, confidence, "insufficient_data")

    quote_losses = []
    after_spread_losses = []
    for entry, exit_quote in zip(prices, prices[horizon:]):
        quote_losses.append((entry.sell_price - exit_quote.sell_price) / entry.sell_price)
        after_spread_losses.append((entry.sell_price - exit_quote.buy_price) / entry.sell_price)

    quote_var, quote_cvar = estimate_loss_tail(quote_losses, confidence)
    after_spread_var, after_spread_cvar = estimate_loss_tail(after_spread_losses, confidence)
    status = "limited_tail_data" if non_overlapping * (1 - confidence) < 5 else "ok"
    return GoldHorizonRisk(
        horizon, count, non_overlapping, confidence, status,
        quote_var, quote_cvar, after_spread_var, after_spread_cvar,
    )


@dataclass(frozen=True)
class GoldMarketSummary:
    as_of_date: date
    buy_price: Decimal
    sell_price: Decimal
    spread_ratio: Decimal
    relative_spread_z_score_20: Decimal | None
    relative_spread_z_score_60: Decimal | None
    return_21: Decimal | None
    return_63: Decimal | None
    return_252: Decimal | None
    max_drawdown_252: Decimal | None
    intervals_spanning_multiple_days: int


def summarize_gold_market(series: GoldPriceSeries) -> GoldMarketSummary:
    """Summarize trend and relative spread in observation intervals."""
    prices = series.prices
    latest = prices[-1]
    spread_ratios = [(p.sell_price - p.buy_price) / p.sell_price for p in prices[-61:]]

    def relative_spread_z_score(window: int) -> Decimal | None:
        baseline = spread_ratios[-window - 1:-1]
        if len(baseline) < window:
            return None
        deviation = stdev(baseline)
        return (spread_ratios[-1] - mean(baseline)) / deviation if deviation else None

    def period_return(intervals: int) -> Decimal | None:
        if len(prices) <= intervals:
            return None
        earlier = prices[-intervals - 1].sell_price
        return (latest.sell_price - earlier) / earlier

    drawdown = None
    if len(prices) >= 253:
        peak = prices[-253].sell_price
        drawdown = Decimal(0)
        for quote in prices[-252:]:
            peak = max(peak, quote.sell_price)
            drawdown = min(drawdown, (quote.sell_price - peak) / peak)

    return GoldMarketSummary(
        latest.date, latest.buy_price, latest.sell_price, spread_ratios[-1],
        relative_spread_z_score(20), relative_spread_z_score(60),
        period_return(21), period_return(63), period_return(252), drawdown,
        sum((end.date - start.date).days > 1 for start, end in zip(prices, prices[1:])),
    )


def parse_confidence_level(confidence_level: float) -> Decimal:
    if (
        isinstance(confidence_level, bool)
        or not isinstance(confidence_level, (int, float))
        or not 0 < confidence_level < 1
    ):
        raise ValueError("confidence_level must be between 0 and 1, exclusive")
    return Decimal(str(confidence_level))


def empirical_tail_cutoff(count: int, confidence_level: Decimal) -> tuple[int, Decimal]:
    """Return the zero-based nearest rank and exact size of the upper loss tail."""
    tail_count = (1 - confidence_level) * count
    # Decimal may round 1 - confidence to 1 for extremely small confidence.
    return max(0, count - int(tail_count) - 1), tail_count


def estimate_loss_tail(
    losses: Iterable[Decimal], confidence_level: Decimal
) -> tuple[Decimal, Decimal]:
    """Return nearest-rank VaR and the weighted expected shortfall."""
    losses = sorted(losses)
    count = len(losses)
    if not count:
        raise ValueError("At least one loss observation is required")

    cutoff, tail_count = empirical_tail_cutoff(count, confidence_level)
    var = losses[cutoff]

    # Average exactly the worst (1 - confidence_level) share of observations.
    # At the cutoff, include only the fraction of the observation still needed.
    # The fractional observation is the cutoff itself, whose excess over VaR is zero.
    tail_excess = sum((loss - var for loss in losses[cutoff + 1:]), Decimal(0))

    return var, var + tail_excess / tail_count


def _historical_tail_risk(
    returns: tuple[GoldObservedReturn, ...], confidence_level: Decimal
) -> GoldHistoricalRisk:
    values = [observation.simple_return for observation in returns]
    count = len(values)
    var, cvar = estimate_loss_tail((-value for value in values), confidence_level)
    return GoldHistoricalRisk(
        confidence_level=confidence_level,
        return_count=count,
        volatility=stdev(values) if count >= 2 else None,
        var=var,
        cvar=cvar,
    )


def _score_latest_spread(series: GoldPriceSeries) -> GoldSpreadScore:
    spreads = [price.sell_price - price.buy_price for price in series.prices]
    latest = spreads[-1]
    baseline = spreads[:-1]
    status: Literal["ok", "insufficient_data", "zero_std"] = "insufficient_data"
    z_score = None

    if len(baseline) >= 2:
        deviation = stdev(baseline)
        if deviation == 0:
            status = "zero_std"
        else:
            status = "ok"
            z_score = (latest - mean(baseline)) / deviation

    return GoldSpreadScore(
        as_of_date=series.prices[-1].date,
        latest_spread=latest,
        baseline_count=len(baseline),
        z_score=z_score,
        status=status,
        currency=series.feed.currency,
        weight_unit=series.feed.weight_unit,
    )


def analyze_gold_history(
    series: GoldPriceSeries, confidence_level: float
) -> GoldHistoricalAnalysis:
    """Use simple sell-price returns over successive observed dates.

    Volatility is the sample standard deviation, without annualization. VaR
    and CVaR are expressed as signed losses (positive for loss). An observation
    interval can span multiple calendar days when quotes are missing.
    """
    confidence = parse_confidence_level(confidence_level)
    if len(series.prices) < 2:
        raise ValueError("At least two daily observations are required")

    returns = tuple(
        GoldObservedReturn(
            start_date=previous.date,
            end_date=current.date,
            simple_return=(current.sell_price - previous.sell_price) / previous.sell_price,
        )
        for previous, current in zip(series.prices, series.prices[1:])
    )
    return GoldHistoricalAnalysis(
        returns=returns,
        historical_risk=_historical_tail_risk(returns, confidence),
        spread=_score_latest_spread(series),
    )

"""Replay a historical price decline and exit-spread widening together."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from .prices import GoldDailyPrice, GoldPriceSeries


@dataclass(frozen=True)
class GoldStressScenario:
    status: Literal["ok", "insufficient_data", "no_joint_shock"]
    historical_entry_date: date | None = None
    historical_exit_date: date | None = None
    quote_decline: Decimal | None = None
    spread_widening: Decimal | None = None
    exit_spread: Decimal | None = None
    loss: Decimal | None = None


def relative_spread(quote: GoldDailyPrice) -> Decimal:
    return (quote.sell_price - quote.buy_price) / quote.sell_price


def replay_gold_joint_stress(series: GoldPriceSeries, horizon: int) -> GoldStressScenario:
    """Replay the worst realized past trade with both an ask decline and spread widening."""
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    prices = series.prices
    if len(prices) <= horizon:
        return GoldStressScenario("insufficient_data")

    latest_spread = relative_spread(prices[-1])
    spreads = [relative_spread(quote) for quote in prices]
    worst = GoldStressScenario("no_joint_shock")
    worst_historical_loss = Decimal(0)
    for index, (entry, exit_quote) in enumerate(zip(prices, prices[horizon:])):
        spread_widening = spreads[index + horizon] - spreads[index]
        if exit_quote.sell_price >= entry.sell_price or spread_widening <= 0:
            continue
        historical_loss = (entry.sell_price - exit_quote.buy_price) / entry.sell_price
        if historical_loss > worst_historical_loss:
            worst_historical_loss = historical_loss
            gross_return = exit_quote.sell_price / entry.sell_price
            stressed_spread = min(Decimal(1), latest_spread + spread_widening)
            worst = GoldStressScenario(
                "ok", entry.date, exit_quote.date, 1 - gross_return, spread_widening,
                stressed_spread, 1 - gross_return * (1 - stressed_spread),
            )
    return worst

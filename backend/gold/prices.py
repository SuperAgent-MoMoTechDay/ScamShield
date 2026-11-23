"""Load daily buy and sell quotes from a single gold price feed."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import TextIO


@dataclass(frozen=True)
class GoldPriceFeed:
    gold_type: str
    market: str
    source: str
    currency: str
    weight_unit: str


@dataclass(frozen=True)
class GoldDailyPrice:
    date: date
    buy_price: Decimal
    sell_price: Decimal


@dataclass(frozen=True)
class GoldPriceSeries:
    feed: GoldPriceFeed
    prices: tuple[GoldDailyPrice, ...]


def _parse_price(value: str | None, field: str, line: int) -> Decimal:
    if value is None or not value.strip():
        raise ValueError(f"CSV line {line}: missing {field}")
    try:
        price = Decimal(value.strip())
    except InvalidOperation:
        raise ValueError(f"CSV line {line}: invalid {field}") from None
    if not price.is_finite() or price <= 0:
        raise ValueError(f"CSV line {line}: {field} must be finite and positive")
    return price


def load_gold_price_series(stream: TextIO, feed: GoldPriceFeed) -> GoldPriceSeries:
    """Read ISO-dated CSV quotes sorted by date, with both prices on each row.

    Use sell_price as the reference for returns. Both prices are expressed in
    feed.currency per feed.weight_unit, for the same feed and observation date.
    """
    for field in ("gold_type", "market", "source", "currency", "weight_unit"):
        value = getattr(feed, field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"feed.{field} must be a non-empty string")

    reader = csv.DictReader(stream, strict=True)
    prices: dict[date, GoldDailyPrice] = {}
    try:
        header = reader.fieldnames or []
        required = {"date", "buy_price", "sell_price"}
        if not required.issubset(header) or len(header) != len(set(header)):
            raise ValueError("CSV must have unique date, buy_price and sell_price columns")

        for row in reader:
            line = reader.line_num
            if None in row:
                raise ValueError(f"CSV line {line}: more values than header columns")
            date_text = (row["date"] or "").strip()
            try:
                observed_on = date.fromisoformat(date_text)
                if observed_on.isoformat() != date_text:
                    raise ValueError
            except ValueError:
                raise ValueError(f"CSV line {line}: date must be YYYY-MM-DD") from None
            if observed_on in prices:
                raise ValueError(f"CSV line {line}: duplicate date {observed_on}")

            buy = _parse_price(row["buy_price"], "buy_price", line)
            sell = _parse_price(row["sell_price"], "sell_price", line)
            if sell < buy:
                raise ValueError(f"CSV line {line}: sell_price must be at least buy_price")
            prices[observed_on] = GoldDailyPrice(observed_on, buy, sell)
    except csv.Error as exc:
        raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc

    if len(prices) < 2:
        raise ValueError("At least two daily observations are required")
    return GoldPriceSeries(feed=feed, prices=tuple(prices[day] for day in sorted(prices)))

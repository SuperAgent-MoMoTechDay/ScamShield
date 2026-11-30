"""Populate the daily Firestore market summaries from a scheduled job."""

import argparse
import asyncio
import logging
from datetime import datetime

from backend.stock.universe import VN50_BY_SYMBOL

from .market_info import VIETNAM_TIMEZONE, MarketInfo

logger = logging.getLogger(__name__)


async def refresh_market(market: MarketInfo, symbols: list[str]) -> bool:
    success = True
    for symbol in (None, *symbols):
        label = symbol or "GoldInfo"
        day = datetime.now(VIETNAM_TIMEZONE).date()
        try:
            if symbol is None:
                await market.get_gold_info()
            else:
                await market.get_stock_info(symbol, VN50_BY_SYMBOL[symbol].exchange)
            logger.info("%s is available in Firestore for %s", label, day)
        except Exception:
            logger.exception("Could not refresh %s for %s", label, day)
            success = False
    return success


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbols", nargs="*", help="VN50 codes to refresh along with gold")
    parser.add_argument("--all-stocks", action="store_true", help="Refresh all VN50 summaries")
    args = parser.parse_args()
    if args.all_stocks and args.symbols:
        parser.error("Choose named symbols or --all-stocks")
    symbols = list(VN50_BY_SYMBOL) if args.all_stocks else list(dict.fromkeys(
        symbol.strip().upper() for symbol in args.symbols
    ))
    invalid = [symbol for symbol in symbols if symbol not in VN50_BY_SYMBOL]
    if invalid:
        parser.error(f"Symbols outside VN50: {', '.join(invalid)}")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    return 0 if asyncio.run(refresh_market(MarketInfo(), symbols)) else 1


if __name__ == "__main__":
    raise SystemExit(main())

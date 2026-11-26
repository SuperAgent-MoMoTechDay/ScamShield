"""VN50 Stock Data Snapshot, Offline Loader & Fundamental Scorecard (ScamSheild)."""

from stock.loader import (
    DEFAULT_DATA_DIR,
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_OHLCV_PATH,
    DEFAULT_SCORECARDS_PATH,
    get_symbol_fundamentals,
    get_symbol_ohlcv,
    get_symbol_scorecard,
    load_fundamentals,
    load_ohlcv,
    load_scorecards,
    load_snapshot_metadata,
)
from stock.universe import (
    BENCHMARK_SYMBOL,
    VN50_SYMBOLS,
    VN50_UNIVERSE,
    AccountingRegime,
    StockUniverseItem,
)

__all__ = [
    "AccountingRegime",
    "BENCHMARK_SYMBOL",
    "DEFAULT_DATA_DIR",
    "DEFAULT_FUNDAMENTALS_PATH",
    "DEFAULT_METADATA_PATH",
    "DEFAULT_OHLCV_PATH",
    "DEFAULT_SCORECARDS_PATH",
    "StockUniverseItem",
    "VN50_SYMBOLS",
    "VN50_UNIVERSE",
    "build_scorecards_file",
    "get_symbol_fundamentals",
    "get_symbol_ohlcv",
    "get_symbol_scorecard",
    "load_fundamentals",
    "load_ohlcv",
    "load_scorecards",
    "load_snapshot_metadata",
    "score_all_vn50",
    "score_symbol",
]


def __getattr__(name: str):
    if name in {"build_scorecards_file", "score_all_vn50", "score_symbol"}:
        from stock import fundamental_scorer

        return getattr(fundamental_scorer, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

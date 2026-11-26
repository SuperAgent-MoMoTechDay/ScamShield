"""VN50 Stock Data Snapshot, Offline Loader, Fundamental Scorecard & Quant Engine."""

from backend.stock.loader import (
    DEFAULT_DATA_DIR,
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_OHLCV_PATH,
    DEFAULT_QUANT_PATH,
    DEFAULT_SCORECARDS_PATH,
    clear_caches,
    get_symbol_fundamentals,
    get_symbol_ohlcv,
    get_symbol_quant,
    get_symbol_scorecard,
    load_fundamentals,
    load_ohlcv,
    load_quant,
    load_scorecards,
    load_snapshot_metadata,
)
from backend.stock.universe import (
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
    "DEFAULT_QUANT_PATH",
    "DEFAULT_SCORECARDS_PATH",
    "StockMemoGenerator",
    "StockUniverseItem",
    "VN50_SYMBOLS",
    "VN50_UNIVERSE",
    "analyze_all_vn50_quant",
    "analyze_stock_full",
    "analyze_symbol_quant",
    "assess_stock_suitability",
    "assess_stock_suitability_from_records",
    "build_memo_input_payload",
    "build_quant_file",
    "build_scorecards_file",
    "clear_caches",
    "compute_vn_order_reality",
    "evaluate_stock_red_flags",
    "evaluate_symbol_red_flags",
    "get_symbol_fundamentals",
    "get_symbol_ohlcv",
    "get_symbol_quant",
    "get_symbol_scorecard",
    "load_fundamentals",
    "load_ohlcv",
    "load_quant",
    "load_scorecards",
    "load_snapshot_metadata",
    "run_stock_pipeline",
    "score_all_vn50",
    "score_symbol",
    "stress_test_investment",
]


def __getattr__(name: str):
    if name in {"build_scorecards_file", "score_all_vn50", "score_symbol"}:
        from backend.stock import fundamental_scorer

        return getattr(fundamental_scorer, name)
    if name in {"analyze_all_vn50_quant", "analyze_symbol_quant", "build_quant_file"}:
        from backend.stock.quant import engine

        return getattr(engine, name)
    if name == "stress_test_investment":
        from backend.stock.quant import monte_carlo

        return getattr(monte_carlo, name)
    if name in {"evaluate_stock_red_flags", "evaluate_symbol_red_flags"}:
        from backend.stock import rules

        return getattr(rules, name)
    if name in {
        "assess_stock_suitability",
        "assess_stock_suitability_from_records",
        "compute_vn_order_reality",
    }:
        from backend.stock import suitability

        return getattr(suitability, name)
    if name in {"StockMemoGenerator", "analyze_stock_full", "build_memo_input_payload"}:
        from backend.stock import memo

        return getattr(memo, name)
    if name == "run_stock_pipeline":
        from backend.stock import pipeline

        return getattr(pipeline, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

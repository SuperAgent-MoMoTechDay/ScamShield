"""Offline data loaders for VN50 fundamentals JSON and OHLCV Parquet snapshots."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

import pandas as pd

DEFAULT_DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_FUNDAMENTALS_PATH = DEFAULT_DATA_DIR / "vn50_fundamentals.json"
DEFAULT_OHLCV_PATH = DEFAULT_DATA_DIR / "vn50_ohlcv.parquet"
DEFAULT_METADATA_PATH = DEFAULT_DATA_DIR / "snapshot_metadata.json"
DEFAULT_SCORECARDS_PATH = DEFAULT_DATA_DIR / "vn50_scorecards.json"
DEFAULT_QUANT_PATH = DEFAULT_DATA_DIR / "vn50_quant.json"


@lru_cache(maxsize=4)
def load_fundamentals(path: Path = DEFAULT_FUNDAMENTALS_PATH) -> Dict[str, Any]:
    """Load the full VN50 fundamentals snapshot JSON."""
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=4)
def load_scorecards(path: Path = DEFAULT_SCORECARDS_PATH) -> Dict[str, Any]:
    """Load precomputed VN50 Fundamental Scorecards JSON."""
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=4)
def load_quant(path: Path = DEFAULT_QUANT_PATH) -> Dict[str, Any]:
    """Load precomputed VN50 Quant Analytics JSON."""
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=4)
def load_snapshot_metadata(path: Path = DEFAULT_METADATA_PATH) -> Dict[str, Any]:
    """Load snapshot generation metadata and quality summary."""
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=4)
def load_ohlcv(path: Path = DEFAULT_OHLCV_PATH) -> pd.DataFrame:
    """Load the full VN50 + VNINDEX daily OHLCV DataFrame from Parquet."""
    df = pd.read_parquet(Path(path))
    df["date"] = pd.to_datetime(df["date"])
    return df


def get_symbol_fundamentals(symbol: str, path: Path = DEFAULT_FUNDAMENTALS_PATH) -> Dict[str, Any]:
    """Return normalized fundamentals dict for a single VN50 ticker."""
    sym = symbol.strip().upper()
    doc = load_fundamentals(path)
    stocks = doc.get("stocks") or {}
    if sym not in stocks:
        raise KeyError(f"Symbol '{sym}' not found in fundamentals snapshot.")
    return stocks[sym]


def get_symbol_scorecard(symbol: str, path: Path = DEFAULT_SCORECARDS_PATH) -> Dict[str, Any]:
    """Return precomputed Fundamental Scorecard dict for a single VN50 ticker."""
    sym = symbol.strip().upper()
    doc = load_scorecards(path)
    cards = doc.get("scorecards") or {}
    if sym not in cards:
        raise KeyError(f"Symbol '{sym}' not found in scorecards snapshot.")
    return cards[sym]


def get_symbol_quant(symbol: str, path: Path = DEFAULT_QUANT_PATH) -> Dict[str, Any]:
    """Return precomputed Quant Analytics dict for a single VN50 ticker."""
    sym = symbol.strip().upper()
    doc = load_quant(path)
    stocks = doc.get("stocks") or {}
    if sym not in stocks:
        raise KeyError(f"Symbol '{sym}' not found in quant snapshot.")
    return stocks[sym]


def get_symbol_ohlcv(symbol: str, path: Path = DEFAULT_OHLCV_PATH) -> pd.DataFrame:
    """Return daily OHLCV DataFrame sorted ascending by date for a single symbol (or VNINDEX)."""
    sym = symbol.strip().upper()
    df = load_ohlcv(path)
    sub = df[df["symbol"] == sym].sort_values("date").reset_index(drop=True)
    if sub.empty:
        raise KeyError(f"Symbol '{sym}' not found in OHLCV snapshot.")
    return sub


def clear_caches() -> None:
    """Clear in-memory LRU caches (call after refreshing daily snapshot files)."""
    load_fundamentals.cache_clear()
    load_scorecards.cache_clear()
    load_quant.cache_clear()
    load_snapshot_metadata.cache_clear()
    load_ohlcv.cache_clear()

"""Verification tests for Task 2.1 VN50 offline stock data snapshot in backend/stock."""

from __future__ import annotations

import unittest
from pathlib import Path

from backend.stock import (
    BENCHMARK_SYMBOL,
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_OHLCV_PATH,
    VN50_SYMBOLS,
    VN50_UNIVERSE,
    AccountingRegime,
    get_symbol_fundamentals,
    get_symbol_ohlcv,
    load_fundamentals,
    load_ohlcv,
    load_snapshot_metadata,
)


class StockSnapshotTests(unittest.TestCase):
    def test_universe_matches_bctc_prompt_exactly(self):
        self.assertEqual(len(VN50_SYMBOLS), 50)
        self.assertEqual(len(set(VN50_SYMBOLS)), 50)
        sectors = {item.sector_vi for item in VN50_UNIVERSE}
        self.assertEqual(len(sectors), 13)
        banks = [i.symbol for i in VN50_UNIVERSE if i.accounting_regime == AccountingRegime.BANK]
        securities = [i.symbol for i in VN50_UNIVERSE if i.accounting_regime == AccountingRegime.SECURITIES]
        self.assertEqual(set(banks), {"VCB", "BID", "CTG", "TCB", "MBB", "ACB", "VPB", "STB"})
        self.assertEqual(set(securities), {"SSI", "VND", "HCM", "VCI"})

    def test_snapshot_files_exist(self):
        self.assertTrue(Path(DEFAULT_FUNDAMENTALS_PATH).exists())
        self.assertTrue(Path(DEFAULT_OHLCV_PATH).exists())
        self.assertTrue(Path(DEFAULT_METADATA_PATH).exists())

    def test_ohlcv_parquet_completeness_and_integrity(self):
        df = load_ohlcv()
        expected_symbols = set(VN50_SYMBOLS) | {BENCHMARK_SYMBOL}
        self.assertEqual(set(df["symbol"].unique()), expected_symbols)
        self.assertEqual(df.isna().sum().sum(), 0)
        self.assertTrue((df["close"] > 0).all())
        self.assertTrue((df["volume"] >= 0).all())
        self.assertTrue((df["high"] >= df["low"]).all())
        self.assertTrue((df["high"] >= df["open"]).all())
        self.assertTrue((df["high"] >= df["close"]).all())
        self.assertTrue((df["low"] <= df["open"]).all())
        self.assertTrue((df["low"] <= df["close"]).all())

        # Every symbol must cover ~3 years (~700+ trading sessions) with strictly ascending dates
        for sym in expected_symbols:
            sub = get_symbol_ohlcv(sym)
            self.assertGreaterEqual(len(sub), 700, f"{sym} has fewer than 700 OHLCV bars")
            self.assertTrue(sub["date"].is_monotonic_increasing)
            self.assertTrue(sub["date"].is_unique)

    def test_fundamentals_coverage_and_regime_fields(self):
        doc = load_fundamentals()
        stocks = doc["stocks"]
        self.assertEqual(doc["symbol_count"], 50)
        self.assertEqual(set(stocks.keys()), set(VN50_SYMBOLS))
        self.assertEqual(len(doc["sector_medians"]), 13)

        required_all = (
            "pe",
            "pb",
            "eps_ttm_vnd",
            "roe_pct",
            "roa_pct",
            "revenue_yoy_pct",
            "net_profit_margin_pct",
            "cfo_vnd",
            "cfo_ttm_vnd",
        )
        for item in VN50_UNIVERSE:
            data = get_symbol_fundamentals(item.symbol)
            self.assertGreaterEqual(len(data["quarters"]), 12)
            self.assertGreaterEqual(len(data["years"]), 4)
            self.assertEqual(len(data["official_filings"]), 2)
            latest = data["latest"]
            for field in required_all:
                self.assertIsNotNone(latest.get(field), f"{item.symbol} missing {field}")

            if item.accounting_regime == AccountingRegime.BANK:
                self.assertIsNone(latest["debt_to_equity"])
                self.assertIsNotNone(latest["nim_pct"], f"{item.symbol} missing nim_pct")
                self.assertIsNotNone(latest["npl_pct"], f"{item.symbol} missing npl_pct")
                self.assertGreater(latest["nim_pct"], 0)
                self.assertGreaterEqual(latest["npl_pct"], 0)
            else:
                self.assertIsNotNone(latest["debt_to_equity"], f"{item.symbol} missing debt_to_equity")
                self.assertIsNone(latest["nim_pct"])
                self.assertIsNone(latest["npl_pct"])

    def test_price_alignment_and_metadata(self):
        meta = load_snapshot_metadata()
        self.assertEqual(meta["fundamentals_symbol_count"], 50)
        self.assertEqual(meta["ohlcv_symbol_count"], 51)
        self.assertEqual(meta["warnings"], [])

        for sym in ("FPT", "VCB", "SSI", "HPG", "PVS", "QNS"):
            fund = get_symbol_fundamentals(sym)
            ohlc = get_symbol_ohlcv(sym)
            self.assertEqual(fund["current_price_vnd"], ohlc.iloc[-1]["close"])

    def test_filing_flags_from_bctc_sources(self):
        mwg = get_symbol_fundamentals("MWG")
        self.assertTrue(any(f["has_restatement_or_adjustment"] for f in mwg["official_filings"]))
        for standalone_sym in ("DHG", "HCM", "VCI", "VND"):
            sdata = get_symbol_fundamentals(standalone_sym)
            self.assertTrue(all(f["is_standalone_only"] for f in sdata["official_filings"]))


if __name__ == "__main__":
    unittest.main()

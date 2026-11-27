"""Unit tests for backend/stock/refresh_daily.py and mtime-aware cache reload in backend/stock/loader.py."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from backend.stock.loader import (
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_METADATA_PATH,
    DEFAULT_OHLCV_PATH,
    load_fundamentals,
    load_quant,
    load_scorecards,
    load_snapshot_metadata,
)
from backend.stock.refresh_daily import ICT_TZ, refresh_daily


class RefreshDailyTests(unittest.TestCase):
    def test_skips_weekends_unless_forced(self):
        saturday = datetime(2026, 11, 28, 15, 30, tzinfo=ICT_TZ)  # Saturday
        with tempfile.TemporaryDirectory() as tmp:
            res = refresh_daily(output_dir=Path(tmp), now_ict=saturday, force=False)
            self.assertEqual(res["status"], "skipped_weekend")
            self.assertEqual(res["updated_files"], [])

    def test_full_refresh_stages_validates_and_commits_atomically(self):
        weekday = datetime(2026, 11, 25, 15, 35, tzinfo=ICT_TZ)  # Wednesday

        def fake_run_snapshot(*, output_dir: Path, **kwargs):
            shutil.copy2(DEFAULT_FUNDAMENTALS_PATH, output_dir / "vn50_fundamentals.json")
            shutil.copy2(DEFAULT_OHLCV_PATH, output_dir / "vn50_ohlcv.parquet")
            shutil.copy2(DEFAULT_METADATA_PATH, output_dir / "snapshot_metadata.json")
            with (output_dir / "snapshot_metadata.json").open("r", encoding="utf-8") as f:
                return json.load(f)

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            with patch("backend.stock.refresh_daily.run_snapshot", side_effect=fake_run_snapshot):
                res = refresh_daily(
                    output_dir=target,
                    now_ict=weekday,
                    n_simulations=500,
                )

            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["mode"], "full")
            self.assertEqual(
                set(res["updated_files"]),
                {
                    "vn50_fundamentals.json",
                    "vn50_ohlcv.parquet",
                    "vn50_scorecards.json",
                    "vn50_quant.json",
                    "snapshot_metadata.json",
                },
            )
            # Staging directory must be cleaned up
            leftover_staging = [p for p in target.iterdir() if p.name.startswith(".staging_")]
            self.assertEqual(leftover_staging, [])

            # Committed outputs must be valid and loadable
            self.assertEqual(load_scorecards(target / "vn50_scorecards.json")["symbol_count"], 50)
            self.assertEqual(load_quant(target / "vn50_quant.json")["symbol_count"], 50)
            meta = load_snapshot_metadata(target / "snapshot_metadata.json")
            self.assertEqual(meta["last_refresh_mode"], "full")
            self.assertIn("quant_bytes", meta["files"])
            self.assertIn("scorecards_bytes", meta["files"])

    def test_failure_preserves_existing_production_files(self):
        weekday = datetime(2026, 11, 25, 15, 35, tzinfo=ICT_TZ)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            sentinel = target / "vn50_quant.json"
            sentinel.write_text('{"sentinel": true}', encoding="utf-8")

            with patch("backend.stock.refresh_daily.run_snapshot", side_effect=RuntimeError("network down")):
                with self.assertRaises(RuntimeError):
                    refresh_daily(output_dir=target, now_ict=weekday)

            # Original file untouched and staging cleaned up
            self.assertEqual(sentinel.read_text(encoding="utf-8"), '{"sentinel": true}')
            leftover_staging = [p for p in target.iterdir() if p.name.startswith(".staging_")]
            self.assertEqual(leftover_staging, [])

    def test_loader_auto_reloads_when_file_replaced_on_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "sample.json"
            p.write_text(json.dumps({"version": 1}), encoding="utf-8")
            self.assertEqual(load_fundamentals(p)["version"], 1)

            # Atomic replace with new content and bumped mtime
            tmp_new = Path(tmp) / "sample.json.tmp"
            tmp_new.write_text(json.dumps({"version": 2, "extra": "fresh"}), encoding="utf-8")
            os.replace(tmp_new, p)
            st = p.stat()
            os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))

            # Without calling clear_caches(), loader detects updated file immediately
            self.assertEqual(load_fundamentals(p)["version"], 2)


if __name__ == "__main__":
    unittest.main()

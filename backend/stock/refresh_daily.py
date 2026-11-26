#!/usr/bin/env python3
"""Daily Automated Refresh Pipeline for ScamSheild VN50 Stock Data.

Script chạy định kỳ mỗi ngày sau giờ đóng cửa TTCK Việt Nam (khuyến nghị 15:30 ICT, T2–T6)
để cập nhật trọn bộ dữ liệu cho module cổ phiếu:
    1. Kéo OHLCV 3 năm (~800 phiên) + Chỉ số cơ bản (BCTC, P/E, P/B, ROE, NIM/NPL...)
    2. Tính lại Fundamental Health Scorecard (50 mã -> `vn50_scorecards.json`)
    3. Tính lại Quant Analytics: Trend, Risk, Spread Z-Score, GARCH(1,1), Monte Carlo (`vn50_quant.json`)
    4. Kiểm tra toàn vẹn (sanity check) trong thư mục tạm `.staging_<pid>` rồi đổi tên nguyên tử
       (`os.replace`) sang `backend/stock/data/` — đảm bảo nếu mất mạng/lỗi API giữa chừng thì dữ liệu cũ
       tuyệt đối KHÔNG bị hỏng.

Cách chạy thủ công:
    # Chế độ mặc định (Full: OHLCV + Fundamentals + Scorecard + Quant, ~40 giây)
    python3 -m backend.stock.refresh_daily

    # Chế độ nhanh chỉ cập nhật giá OHLCV + Quant (~10 giây)
    python3 -m backend.stock.refresh_daily --ohlcv-only

    # Bỏ qua kiểm tra cuối tuần (nếu muốn ép chạy vào Thứ 7 / Chủ Nhật)
    python3 -m backend.stock.refresh_daily --force

Ví dụ đặt lịch bằng Linux cron (`crontab -e`, chạy 15:30 T2-T6 giờ VN):
    CRON_TZ=Asia/Ho_Chi_Minh
    30 15 * * 1-5 cd /home/nhminh/AI_Project/ScamSheild && /home/nhminh/miniconda3/envs/DL_Env/bin/python3 -m backend.stock.refresh_daily >> /home/nhminh/AI_Project/ScamSheild/backend/stock/data/refresh_daily.log 2>&1
"""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import shutil
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pandas as pd

# Cho phép chạy trực tiếp `python3 backend/stock/refresh_daily.py` lẫn `python3 -m backend.stock.refresh_daily`
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend.stock.fetch_snapshot import run_snapshot
from backend.stock.fundamental_scorer import build_scorecards_file
from backend.stock.loader import DEFAULT_DATA_DIR, clear_caches
from backend.stock.quant.engine import build_quant_file
from backend.stock.universe import BENCHMARK_SYMBOL, VN50_SYMBOLS
from backend.stock.vci_client import StructuredMarketClient

ICT_TZ = timezone(timedelta(hours=7))

logger = logging.getLogger("backend.stock.refresh_daily")


def _configure_logging(log_file: Optional[Path] = None) -> None:
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


@contextmanager
def _exclusive_lock(lock_path: Path) -> Iterator[None]:
    """Khóa tiến trình bằng `fcntl.flock` để tránh 2 job cron chạy chồng lên nhau."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_file = lock_path.open("w", encoding="utf-8")
    try:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(
                f"Another refresh_daily process is already running (lock: {lock_path})."
            ) from exc
        lock_file.write(f"pid={os.getpid()} started_at={datetime.now(ICT_TZ).isoformat()}\n")
        lock_file.flush()
        yield
    finally:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        finally:
            lock_file.close()


def _fetch_ohlcv_only(
    staging_dir: Path,
    *,
    count_back: int = 800,
    include_intraday: bool = False,
) -> Dict[str, Any]:
    """Kéo nhanh chỉ dữ liệu giá OHLCV (50 mã VN50 + VNINDEX) vào `staging_dir`."""
    frames: List[pd.DataFrame] = []
    symbols_to_fetch = [BENCHMARK_SYMBOL, *VN50_SYMBOLS]

    with StructuredMarketClient() as client:
        for sym in symbols_to_fetch:
            rows = client.fetch_ohlcv(
                sym,
                count_back=count_back,
                include_intraday=include_intraday,
            )
            if not rows:
                raise RuntimeError(f"Empty OHLCV returned for symbol '{sym}'.")
            frames.append(pd.DataFrame(rows))

    ohlcv_df = pd.concat(frames, ignore_index=True)
    ohlcv_df["date"] = pd.to_datetime(ohlcv_df["date"])
    ohlcv_df["open"] = ohlcv_df["open"].astype("float64")
    ohlcv_df["high"] = ohlcv_df["high"].astype("float64")
    ohlcv_df["low"] = ohlcv_df["low"].astype("float64")
    ohlcv_df["close"] = ohlcv_df["close"].astype("float64")
    ohlcv_df["volume"] = ohlcv_df["volume"].astype("int64")
    ohlcv_df = ohlcv_df.sort_values(["symbol", "date"]).reset_index(drop=True)

    ohlcv_path = staging_dir / "vn50_ohlcv.parquet"
    ohlcv_df.to_parquet(ohlcv_path, index=False, engine="pyarrow", compression="snappy")

    per_symbol_counts = ohlcv_df.groupby("symbol").size().to_dict()
    return {
        "as_of_date": ohlcv_df["date"].max().strftime("%Y-%m-%d"),
        "ohlcv_start_date": ohlcv_df["date"].min().strftime("%Y-%m-%d"),
        "ohlcv_end_date": ohlcv_df["date"].max().strftime("%Y-%m-%d"),
        "ohlcv_symbol_count": int(ohlcv_df["symbol"].nunique()),
        "ohlcv_total_rows": int(len(ohlcv_df)),
        "ohlcv_min_rows_per_symbol": int(min(per_symbol_counts.values())),
        "ohlcv_max_rows_per_symbol": int(max(per_symbol_counts.values())),
        "ohlcv_bytes": ohlcv_path.stat().st_size,
    }


def _validate_staged_artifacts(staging_dir: Path, *, ohlcv_only: bool) -> None:
    """Kiểm tra toàn vẹn dữ liệu trong thư mục tạm TRƯỚC khi thay thế file production."""
    expected_ohlcv_symbols = set(VN50_SYMBOLS) | {BENCHMARK_SYMBOL}

    # 1. Validate OHLCV Parquet
    ohlcv_path = staging_dir / "vn50_ohlcv.parquet"
    if not ohlcv_path.exists():
        raise RuntimeError("Validation failed: vn50_ohlcv.parquet missing in staging.")
    df = pd.read_parquet(ohlcv_path)
    if set(df["symbol"].unique()) != expected_ohlcv_symbols:
        raise RuntimeError(
            f"Validation failed: OHLCV symbols mismatch ({df['symbol'].nunique()} != {len(expected_ohlcv_symbols)})."
        )
    if int(df.isna().sum().sum()) != 0:
        raise RuntimeError("Validation failed: OHLCV contains NaN values.")
    if not (df["close"] > 0).all():
        raise RuntimeError("Validation failed: OHLCV contains non-positive close prices.")

    # 2. Validate Quant JSON
    quant_path = staging_dir / "vn50_quant.json"
    with quant_path.open("r", encoding="utf-8") as f:
        quant_doc = json.load(f)
    if quant_doc.get("symbol_count") != len(VN50_SYMBOLS):
        raise RuntimeError(f"Validation failed: vn50_quant.json has {quant_doc.get('symbol_count')} symbols.")
    if set((quant_doc.get("stocks") or {}).keys()) != set(VN50_SYMBOLS):
        raise RuntimeError("Validation failed: vn50_quant.json missing VN50 symbols.")

    if ohlcv_only:
        return

    # 3. Validate Fundamentals JSON
    fund_path = staging_dir / "vn50_fundamentals.json"
    with fund_path.open("r", encoding="utf-8") as f:
        fund_doc = json.load(f)
    if fund_doc.get("symbol_count") != len(VN50_SYMBOLS):
        raise RuntimeError(f"Validation failed: vn50_fundamentals.json has {fund_doc.get('symbol_count')} symbols.")
    if set((fund_doc.get("stocks") or {}).keys()) != set(VN50_SYMBOLS):
        raise RuntimeError("Validation failed: vn50_fundamentals.json missing VN50 symbols.")

    # 4. Validate Scorecards JSON
    sc_path = staging_dir / "vn50_scorecards.json"
    with sc_path.open("r", encoding="utf-8") as f:
        sc_doc = json.load(f)
    if sc_doc.get("symbol_count") != len(VN50_SYMBOLS):
        raise RuntimeError(f"Validation failed: vn50_scorecards.json has {sc_doc.get('symbol_count')} symbols.")
    if set((sc_doc.get("scorecards") or {}).keys()) != set(VN50_SYMBOLS):
        raise RuntimeError("Validation failed: vn50_scorecards.json missing VN50 symbols.")


def _atomic_commit(staging_dir: Path, target_dir: Path, filenames: List[str]) -> None:
    """Đổi tên nguyên tử (`os.replace`) từng file từ staging sang thư mục chính."""
    for name in filenames:
        src = staging_dir / name
        dst = target_dir / name
        if not src.exists():
            raise RuntimeError(f"Expected staged artifact missing: {src}")
        os.replace(src, dst)


def refresh_daily(
    *,
    output_dir: Path = DEFAULT_DATA_DIR,
    ohlcv_only: bool = False,
    skip_weekends: bool = True,
    force: bool = False,
    count_back: int = 800,
    include_intraday: bool = False,
    n_simulations: int = 5000,
    now_ict: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Thực thi quy trình cập nhật dữ liệu hàng ngày an toàn (staging -> validate -> atomic swap).

    Returns:
        Dict tóm tắt trạng thái cập nhật (`status`, `mode`, `as_of_date`, `elapsed_seconds`, `updated_files`).
    """
    started_at = now_ict or datetime.now(ICT_TZ)
    t0 = time.monotonic()

    # 1. Bỏ qua Thứ 7 (5) và Chủ Nhật (6) trừ khi truyền `--force`
    if skip_weekends and not force and started_at.weekday() >= 5:
        logger.info("Skipping refresh on weekend (%s). Use --force to override.", started_at.strftime("%Y-%m-%d %A"))
        return {
            "status": "skipped_weekend",
            "mode": "ohlcv_only" if ohlcv_only else "full",
            "checked_at_ict": started_at.isoformat(),
            "updated_files": [],
        }

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    lock_path = output_dir / ".refresh.lock"
    staging_dir = output_dir / f".staging_{os.getpid()}_{int(time.time())}"

    mode_label = "ohlcv_only" if ohlcv_only else "full"
    logger.info("Starting daily VN50 refresh (mode=%s, output=%s)...", mode_label, output_dir)

    with _exclusive_lock(lock_path):
        staging_dir.mkdir(parents=True, exist_ok=True)
        try:
            if ohlcv_only:
                logger.info("[1/2] Fetching latest OHLCV for 50 VN50 stocks + VNINDEX...")
                ohlcv_meta = _fetch_ohlcv_only(
                    staging_dir,
                    count_back=count_back,
                    include_intraday=include_intraday,
                )

                logger.info("[2/2] Recomputing Quant Analytics (vn50_quant.json)...")
                quant_doc = build_quant_file(
                    ohlcv_path=staging_dir / "vn50_ohlcv.parquet",
                    output_path=staging_dir / "vn50_quant.json",
                    n_simulations=n_simulations,
                )

                # Cập nhật metadata hiện có (giữ nguyên thông tin fundamentals cũ nếu có)
                existing_meta_path = output_dir / "snapshot_metadata.json"
                meta: Dict[str, Any] = {}
                if existing_meta_path.exists():
                    with existing_meta_path.open("r", encoding="utf-8") as f:
                        meta = json.load(f)
                meta.update(
                    {
                        "fetched_at_ict": datetime.now(ICT_TZ).isoformat(),
                        "as_of_date": ohlcv_meta["as_of_date"],
                        "ohlcv_start_date": ohlcv_meta["ohlcv_start_date"],
                        "ohlcv_end_date": ohlcv_meta["ohlcv_end_date"],
                        "include_intraday": include_intraday,
                        "ohlcv_symbol_count": ohlcv_meta["ohlcv_symbol_count"],
                        "ohlcv_total_rows": ohlcv_meta["ohlcv_total_rows"],
                        "ohlcv_min_rows_per_symbol": ohlcv_meta["ohlcv_min_rows_per_symbol"],
                        "ohlcv_max_rows_per_symbol": ohlcv_meta["ohlcv_max_rows_per_symbol"],
                        "last_refresh_mode": "ohlcv_only",
                    }
                )
                meta.setdefault("files", {})["ohlcv_bytes"] = ohlcv_meta["ohlcv_bytes"]
                meta["files"]["quant_json"] = "vn50_quant.json"
                meta["files"]["quant_bytes"] = (staging_dir / "vn50_quant.json").stat().st_size

                with (staging_dir / "snapshot_metadata.json").open("w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False, indent=2)

                files_to_commit = [
                    "vn50_ohlcv.parquet",
                    "vn50_quant.json",
                    "snapshot_metadata.json",
                ]
                as_of_date = quant_doc["as_of_date"]
            else:
                logger.info("[1/3] Fetching full VN50 snapshot (OHLCV + Fundamentals + BCTC sources)...")
                meta = run_snapshot(
                    output_dir=staging_dir,
                    ohlcv_count_back=count_back,
                    include_intraday=include_intraday,
                )

                logger.info("[2/3] Recomputing Fundamental Health Scorecards (vn50_scorecards.json)...")
                build_scorecards_file(
                    fundamentals_path=staging_dir / "vn50_fundamentals.json",
                    output_path=staging_dir / "vn50_scorecards.json",
                )

                logger.info("[3/3] Recomputing Quant Analytics (vn50_quant.json)...")
                quant_doc = build_quant_file(
                    ohlcv_path=staging_dir / "vn50_ohlcv.parquet",
                    output_path=staging_dir / "vn50_quant.json",
                    n_simulations=n_simulations,
                )

                # Bổ sung kích thước file Scorecard & Quant vào snapshot_metadata.json
                meta["last_refresh_mode"] = "full"
                meta.setdefault("files", {}).update(
                    {
                        "scorecards_json": "vn50_scorecards.json",
                        "scorecards_bytes": (staging_dir / "vn50_scorecards.json").stat().st_size,
                        "quant_json": "vn50_quant.json",
                        "quant_bytes": (staging_dir / "vn50_quant.json").stat().st_size,
                    }
                )
                with (staging_dir / "snapshot_metadata.json").open("w", encoding="utf-8") as f:
                    json.dump(meta, f, ensure_ascii=False, indent=2)

                files_to_commit = [
                    "vn50_fundamentals.json",
                    "vn50_ohlcv.parquet",
                    "vn50_scorecards.json",
                    "vn50_quant.json",
                    "snapshot_metadata.json",
                ]
                as_of_date = quant_doc["as_of_date"]

            # Kiểm tra toàn vẹn trước khi ghi đè file chính
            logger.info("Validating staged artifacts before atomic commit...")
            _validate_staged_artifacts(staging_dir, ohlcv_only=ohlcv_only)

            # Đổi tên nguyên tử sang thư mục chính
            _atomic_commit(staging_dir, output_dir, files_to_commit)
            clear_caches()

            elapsed = round(time.monotonic() - t0, 2)
            logger.info(
                "Refresh succeeded in %.2fs | mode=%s | as_of_date=%s | files=%s",
                elapsed,
                mode_label,
                as_of_date,
                ", ".join(files_to_commit),
            )
            return {
                "status": "ok",
                "mode": mode_label,
                "as_of_date": as_of_date,
                "elapsed_seconds": elapsed,
                "updated_files": files_to_commit,
            }
        finally:
            if staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Daily automated refresh for ScamSheild VN50 stock data (OHLCV, Fundamentals, Scorecard, Quant)."
    )
    parser.add_argument(
        "--ohlcv-only",
        action="store_true",
        help="Fast mode: refresh only OHLCV + Quant (skip fundamentals & scorecard API calls).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Run even on weekends (Saturday/Sunday).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Target directory for snapshot files (default: backend/stock/data).",
    )
    parser.add_argument(
        "--count-back",
        type=int,
        default=800,
        help="Number of daily OHLCV bars per symbol (default: 800).",
    )
    parser.add_argument(
        "--include-intraday",
        action="store_true",
        help="Include today's partial intraday candle even before 15:00 ICT.",
    )
    parser.add_argument(
        "--simulations",
        type=int,
        default=5000,
        help="Monte Carlo simulation paths per stock (default: 5000).",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        default=None,
        help="Optional path to also write structured log entries.",
    )
    args = parser.parse_args(argv)
    _configure_logging(args.log_file)

    try:
        refresh_daily(
            output_dir=args.output_dir,
            ohlcv_only=args.ohlcv_only,
            force=args.force,
            count_back=args.count_back,
            include_intraday=args.include_intraday,
            n_simulations=args.simulations,
        )
        return 0
    except Exception:
        logger.exception("Daily refresh failed; existing data in %s was left untouched.", args.output_dir)
        return 1


if __name__ == "__main__":
    sys.exit(main())

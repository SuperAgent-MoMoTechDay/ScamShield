"""BỘ ĐIỀU PHỐI MODULE QUANT (Quant Orchestrator).

File này kết nối 5 module định lượng độc lập để phân tích từng mã hoặc toàn bộ 50 mã VN50
từ dữ liệu giá lịch sử `backend/stock/data/vn50_ohlcv.parquet`, và xuất ra 1 file data JSON duy nhất:
    `backend/stock/data/vn50_quant.json`

Kiến trúc 5 mảnh ghép (đọc lần lượt để học):
    1. `backend/stock/quant/trend.py`         -> Return 1M/3M/1Y, MA20/50/200, RSI(14), Volume Ratio, Trend Regime
    2. `backend/stock/quant/risk.py`          -> Volatility, Max Drawdown, Beta, Sharpe/Sortino, Historical VaR & CVaR
    3. `backend/stock/quant/spread_zscore.py` -> Relative Spread Z-Score so với VNINDEX (phát hiện chạy tách/FOMO)
    4. `backend/stock/quant/garch.py`         -> GARCH(1,1) dự báo biến động 1 ngày & 21 ngày tới
    5. `backend/stock/quant/monte_carlo.py`   -> Monte Carlo 5.000 kịch bản 1 tháng + Stress Test ra tiền VNĐ thật

Cách chạy để tạo/cập nhật file data `backend/stock/data/vn50_quant.json`:
    python3 -m backend.stock.quant.engine
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from backend.stock.loader import DEFAULT_DATA_DIR, DEFAULT_OHLCV_PATH, load_ohlcv
from backend.stock.quant.garch import fit_and_forecast_garch11
from backend.stock.quant.monte_carlo import run_monte_carlo_1m
from backend.stock.quant.risk import compute_risk_metrics
from backend.stock.quant.spread_zscore import compute_relative_spread_zscore
from backend.stock.quant.trend import compute_trend_metrics
from backend.stock.universe import BENCHMARK_SYMBOL, VN50_BY_SYMBOL, VN50_SYMBOLS

ICT_TZ = timezone(timedelta(hours=7))
DEFAULT_QUANT_PATH = DEFAULT_DATA_DIR / "vn50_quant.json"


def _compute_quant_risk_score(
    risk: Dict[str, Any],
    garch: Dict[str, Any],
    mc: Dict[str, Any],
) -> float:
    """Tính điểm An toàn Biến động (Quant Stability Score, thang 0–100: càng cao càng ÍT rủi ro giá).

    Gồm 4 thành phần đơn giản, minh bạch (tổng 100đ):
        - 30đ từ Max Drawdown 1Y (MDD <= 10% đạt tối đa, >= 50% về 0)
        - 30đ từ GARCH 21D Forecast Volatility (Vol <= 15% đạt tối đa, >= 55% về 0)
        - 25đ từ Historical/MC CVaR 95% 1 tháng (đuôi lỗ <= 8% đạt tối đa, >= 35% về 0; CVaR dương = 0% lỗ)
        - 15đ từ Beta (phòng thủ Beta <= 0.80 đạt tối đa, đầu cơ Beta >= 1.60 về 0)
    """
    def _lin(val: Optional[float], x_best: float, x_worst: float, max_pts: float) -> float:
        if val is None:
            return max_pts * 0.5
        t = (val - x_best) / (x_worst - x_best)
        t = max(0.0, min(1.0, t))
        return max_pts * (1.0 - t)

    mdd_abs = abs(min(0.0, float(risk["max_drawdown_1y_pct"]))) if risk.get("max_drawdown_1y_pct") is not None else None
    vol = garch.get("forecast_21d_vol_ann_pct") or risk.get("annualized_volatility_pct")
    cvar_candidates = [
        abs(min(0.0, float(v)))
        for v in (risk.get("cvar_95_monthly_pct"), mc.get("mc_cvar_95_pct"))
        if v is not None
    ]
    worst_cvar_abs = max(cvar_candidates) if cvar_candidates else None
    beta = risk.get("beta_vnindex")

    pts_mdd = _lin(mdd_abs, x_best=10.0, x_worst=50.0, max_pts=30.0)
    pts_vol = _lin(vol, x_best=15.0, x_worst=55.0, max_pts=30.0)
    pts_cvar = _lin(worst_cvar_abs, x_best=8.0, x_worst=35.0, max_pts=25.0)
    pts_beta = _lin(beta, x_best=0.80, x_worst=1.60, max_pts=15.0)

    return round(pts_mdd + pts_vol + pts_cvar + pts_beta, 1)


def analyze_symbol_quant(
    symbol: str,
    ohlcv_df: Optional[pd.DataFrame] = None,
    *,
    ohlcv_path: Path = DEFAULT_OHLCV_PATH,
    n_simulations: int = 5000,
) -> Dict[str, Any]:
    """Chạy toàn bộ 5 mô hình Quant cho 1 mã cổ phiếu VN50."""
    sym = symbol.strip().upper()
    if sym not in VN50_BY_SYMBOL:
        raise KeyError(f"Symbol '{sym}' is not in VN50 universe.")

    df = ohlcv_df if ohlcv_df is not None else load_ohlcv(ohlcv_path)
    stock_df = df[df["symbol"] == sym].sort_values("date").reset_index(drop=True)
    market_df = df[df["symbol"] == BENCHMARK_SYMBOL].sort_values("date").reset_index(drop=True)

    if stock_df.empty:
        raise ValueError(f"No OHLCV data found for symbol '{sym}'.")
    if market_df.empty:
        raise ValueError(f"No OHLCV data found for benchmark '{BENCHMARK_SYMBOL}'.")

    # Bước 1 -> 5 theo đúng thứ tự phụ thuộc (Monte Carlo chạy đường đi GARCH(1,1) động + biên độ sàn VN)
    item = VN50_BY_SYMBOL[sym]
    trend = compute_trend_metrics(stock_df)
    risk = compute_risk_metrics(stock_df, market_df)
    spread = compute_relative_spread_zscore(stock_df, market_df)
    garch = fit_and_forecast_garch11(stock_df)
    mc = run_monte_carlo_1m(
        sym,
        stock_df,
        garch_params=garch,
        exchange=item.exchange,
        n_simulations=n_simulations,
    )

    stability_score = _compute_quant_risk_score(risk, garch, mc)

    # Bản tóm tắt phẳng (khớp trực tiếp schema `quant_metrics` trong proposal mục 5)
    summary = {
        "close_price_vnd": trend["close_price_vnd"],
        "return_1m_pct": trend["return_1m_pct"],
        "return_3m_pct": trend["return_3m_pct"],
        "return_1y_pct": trend["return_1y_pct"],
        "ma20_gap_pct": trend["ma20_gap_pct"],
        "ma200_gap_pct": trend["ma200_gap_pct"],
        "trend_regime": trend["trend_regime"],
        "rsi_14": trend["rsi_14"],
        "volume_vs_ma20": trend["volume_vs_ma20"],
        "annualized_volatility_pct": risk["annualized_volatility_pct"],
        "garch_forecast_21d_vol_pct": garch["forecast_21d_vol_ann_pct"],
        "max_drawdown_1y_pct": risk["max_drawdown_1y_pct"],
        "beta_vnindex": risk["beta_vnindex"],
        "sharpe_1y": risk["sharpe_1y"],
        "var_95_monthly_pct": risk["var_95_monthly_pct"],
        "cvar_95_monthly_pct": risk["cvar_95_monthly_pct"],
        "mc_var_95_monthly_pct": mc["mc_var_95_pct"],
        "mc_cvar_95_monthly_pct": mc["mc_cvar_95_pct"],
        "spread_zscore_20d": spread["zscore_20d"],
        "risk_tier": risk["risk_tier"],
        "quant_stability_score": stability_score,
    }

    return {
        "symbol": sym,
        "exchange": item.exchange,
        "sector_vi": item.sector_vi,
        "as_of_date": stock_df["date"].iloc[-1].strftime("%Y-%m-%d"),
        "bars_count": int(len(stock_df)),
        "summary": summary,
        "trend": trend,
        "risk": risk,
        "spread_zscore": spread,
        "garch": garch,
        "monte_carlo_1m": mc,
    }


def analyze_all_vn50_quant(
    ohlcv_path: Path = DEFAULT_OHLCV_PATH,
    *,
    n_simulations: int = 5000,
) -> Dict[str, Any]:
    """Chạy toàn bộ Quant Engine cho đủ 50 mã VN50 + thống kê tham chiếu cho VNINDEX."""
    df = load_ohlcv(ohlcv_path)
    market_df = df[df["symbol"] == BENCHMARK_SYMBOL].sort_values("date").reset_index(drop=True)
    as_of_date = df["date"].max().strftime("%Y-%m-%d")

    benchmark_trend = compute_trend_metrics(market_df)
    benchmark_risk = compute_risk_metrics(market_df, market_df)

    stocks_quant: Dict[str, Dict[str, Any]] = {}
    for sym in VN50_SYMBOLS:
        stocks_quant[sym] = analyze_symbol_quant(
            sym,
            ohlcv_df=df,
            n_simulations=n_simulations,
        )

    # Xếp hạng theo độ ổn định giá (1 = ít rung lắc / an toàn giá nhất -> 50 = biến động mạnh nhất)
    ordered = sorted(
        stocks_quant.values(),
        key=lambda x: (-x["summary"]["quant_stability_score"], x["symbol"]),
    )
    for rank, rec in enumerate(ordered, start=1):
        rec["stability_rank_vn50"] = rank

    return {
        "schema_version": "1.0.0",
        "generated_at_ict": datetime.now(ICT_TZ).isoformat(),
        "as_of_date": as_of_date,
        "source_ohlcv": Path(ohlcv_path).name,
        "symbol_count": len(stocks_quant),
        "models_included": [
            "Trend & Momentum (MA20/50/200, RSI-14, Volume Ratio)",
            "Risk Quant (Annualized Vol, Max Drawdown 1Y/3Y, Beta, Sharpe/Sortino)",
            "Historical VaR 95% & CVaR 95% (Daily & Rolling 21D Monthly)",
            "Relative Spread Z-Score vs VNINDEX (20D & 60D)",
            "GARCH(1,1) Conditional Volatility Forecast (1D & 21D)",
            f"Monte Carlo Dynamic GARCH(1,1) Path ({n_simulations} paths, 21D Student-t + VN Exchange Limits)",
        ],
        "benchmark": {
            "symbol": BENCHMARK_SYMBOL,
            "close": benchmark_trend["close_price_vnd"],
            "return_1m_pct": benchmark_trend["return_1m_pct"],
            "return_3m_pct": benchmark_trend["return_3m_pct"],
            "return_1y_pct": benchmark_trend["return_1y_pct"],
            "trend_regime": benchmark_trend["trend_regime"],
            "annualized_volatility_pct": benchmark_risk["annualized_volatility_pct"],
            "max_drawdown_1y_pct": benchmark_risk["max_drawdown_1y_pct"],
        },
        "stability_ranking": [
            {
                "rank": rec["stability_rank_vn50"],
                "symbol": rec["symbol"],
                "sector_vi": rec["sector_vi"],
                "quant_stability_score": rec["summary"]["quant_stability_score"],
                "risk_tier": rec["summary"]["risk_tier"],
                "trend_regime": rec["summary"]["trend_regime"],
                "beta_vnindex": rec["summary"]["beta_vnindex"],
                "max_drawdown_1y_pct": rec["summary"]["max_drawdown_1y_pct"],
                "garch_forecast_21d_vol_pct": rec["summary"]["garch_forecast_21d_vol_pct"],
                "cvar_95_monthly_pct": rec["summary"]["cvar_95_monthly_pct"],
                "spread_zscore_20d": rec["summary"]["spread_zscore_20d"],
            }
            for rec in ordered
        ],
        "stocks": stocks_quant,
    }


def build_quant_file(
    *,
    ohlcv_path: Path = DEFAULT_OHLCV_PATH,
    output_path: Path = DEFAULT_QUANT_PATH,
    n_simulations: int = 5000,
) -> Dict[str, Any]:
    """Tính toàn bộ Quant cho 50 mã VN50 và lưu ra file `backend/stock/data/vn50_quant.json`."""
    result = analyze_all_vn50_quant(ohlcv_path=ohlcv_path, n_simulations=n_simulations)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(
        f"Saved {result['symbol_count']} Quant profiles -> {output_path} "
        f"({output_path.stat().st_size / 1024:.1f} KB)",
        flush=True,
    )
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Compute VN50 Quant Analytics Snapshot.")
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_OHLCV_PATH,
        help="Path to vn50_ohlcv.parquet",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_QUANT_PATH,
        help="Output path for vn50_quant.json",
    )
    parser.add_argument(
        "--simulations",
        type=int,
        default=5000,
        help="Number of Monte Carlo paths per symbol (default: 5000).",
    )
    args = parser.parse_args(argv)
    build_quant_file(
        ohlcv_path=args.input,
        output_path=args.output,
        n_simulations=args.simulations,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

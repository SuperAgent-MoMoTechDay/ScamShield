"""Module Quant định lượng cho VN50 (ScamSheild Stock Advisory).

Cấu trúc học & đọc code theo thứ tự từ cơ bản đến nâng cao:
    1. `trend.py`         — Xu hướng & Động lượng (Return, MA, RSI-14, Volume Ratio)
    2. `risk.py`          — Rủi ro thống kê (Volatility, Max Drawdown, Beta, Sharpe, Historical VaR/CVaR)
    3. `spread_zscore.py` — Relative Spread Z-Score so với VN-Index (phát hiện chạy tách/quá nhiệt)
    4. `garch.py`         — GARCH(1,1) dự báo biến động có điều kiện (MLE từ đầu bằng SciPy)
    5. `monte_carlo.py`   — Mô phỏng Monte Carlo 5.000 kịch bản + Stress Test quy đổi sang VNĐ
    6. `engine.py`        — Bộ điều phối ghép cả 5 module và xuất `backend/stock/data/vn50_quant.json`
"""

from backend.stock.quant.garch import fit_and_forecast_garch11
from backend.stock.quant.monte_carlo import run_monte_carlo_1m, stress_test_investment
from backend.stock.quant.risk import (
    compute_beta,
    compute_historical_var_cvar,
    compute_max_drawdown_pct,
    compute_risk_metrics,
)
from backend.stock.quant.spread_zscore import compute_relative_spread_zscore
from backend.stock.quant.trend import compute_rsi_wilder, compute_trend_metrics

__all__ = [
    "analyze_all_vn50_quant",
    "analyze_symbol_quant",
    "build_quant_file",
    "compute_beta",
    "compute_historical_var_cvar",
    "compute_max_drawdown_pct",
    "compute_relative_spread_zscore",
    "compute_risk_metrics",
    "compute_rsi_wilder",
    "compute_trend_metrics",
    "fit_and_forecast_garch11",
    "run_monte_carlo_1m",
    "stress_test_investment",
]


def __getattr__(name: str):
    if name in {"analyze_all_vn50_quant", "analyze_symbol_quant", "build_quant_file"}:
        from backend.stock.quant import engine

        return getattr(engine, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

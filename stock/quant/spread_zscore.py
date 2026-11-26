"""PHẦN 3 — RELATIVE SPREAD Z-SCORE (Đo độ lệch sức mạnh giá so với VN-Index).

Bối cảnh tài chính (vì sao chuyển thể từ Pairs Trading sang Relative Spread Z-Score?):
    - Trong sách giáo khoa Hedge Fund, Spread Z-Score thường dùng cho Pairs Trading
      (Mua mã A, Bán khống mã B khi chênh lệch giá lệch > 2 độ lệch chuẩn).
    - Tại TTCK Việt Nam, nhà đầu tư cá nhân KHÔNG được bán khống cổ phiếu cơ sở.
    - Tuy nhiên, ý tưởng toán học của Spread Z-Score cực kỳ hữu ích để làm
      "Radar phát hiện kéo giá bất thường / Chống FOMO" cho ScamSheild:

Công thức:
    1. Tính chuỗi Sức mạnh tương đối (Relative Strength Log-Spread) so với VN-Index:
           S[t] = ln(Close_stock[t]) - ln(Close_VNINDEX[t])
       (Dùng log để bất biến theo đơn vị giá và đối xứng tăng/giảm).

    2. Chuẩn hóa Z-Score trong cửa sổ trượt W phiên (mặc định W = 20 phiên ngắn hạn & 60 phiên trung hạn):
           Z[t] = (S[t] - Mean(S[t-W+1 : t])) / Std(S[t-W+1 : t])

Cách đọc Z-Score:
    - Z > +2.0 : Cổ phiếu đang chạy tách xa VN-Index bất thường (> +2 độ lệch chuẩn).
                 Cảnh báo nguy cơ "tăng nóng / kéo xả / FOMO ngắn hạn", dễ hồi quy về trung bình (Mean Reversion).
    - -1.5 <= Z <= +1.5 : Diễn biến bình thường, đồng pha với thị trường.
    - Z < -2.0 : Cổ phiếu bị bán tháo lệch pha mạnh hơn hẳn VN-Index (có thể có tin xấu riêng hoặc quá bán sâu).
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd


def _rolling_zscore(series: pd.Series, window: int) -> Optional[float]:
    """Tính Z-Score tại điểm cuối cùng của chuỗi trong cửa sổ `window` phiên."""
    if len(series) < window:
        return None
    sample = series.tail(window)
    mean = float(sample.mean())
    std = float(sample.std(ddof=1))
    if std <= 1e-12:
        return 0.0
    z = (float(sample.iloc[-1]) - mean) / std
    return round(z, 2)


def classify_spread_signal(z_20d: Optional[float], z_60d: Optional[float]) -> str:
    """Phân loại trạng thái lệch pha so với thị trường."""
    if z_20d is None:
        return "UNKNOWN"
    if z_20d >= 2.0:
        return "OVEREXTENDED_ABOVE_MARKET"
    if z_20d <= -2.0:
        return "OVERSOLD_BELOW_MARKET"
    if z_20d >= 1.2 and (z_60d is not None and z_60d >= 1.2):
        return "OUTPERFORMING"
    if z_20d <= -1.2 and (z_60d is not None and z_60d <= -1.2):
        return "UNDERPERFORMING"
    return "IN_LINE_WITH_MARKET"


def compute_relative_spread_zscore(
    stock_ohlcv: pd.DataFrame,
    market_ohlcv: pd.DataFrame,
) -> Dict[str, Any]:
    """Tính Relative Spread Z-Score (20 phiên và 60 phiên) giữa cổ phiếu và VN-Index."""
    stock_s = stock_ohlcv.set_index("date")["close"].astype(float).sort_index()
    mkt_s = market_ohlcv.set_index("date")["close"].astype(float).sort_index()

    aligned = pd.concat([stock_s.rename("stock"), mkt_s.rename("mkt")], axis=1, sort=True).dropna()
    if len(aligned) < 25:
        return {
            "benchmark": "VNINDEX",
            "zscore_20d": None,
            "zscore_60d": None,
            "relative_return_20d_pct": None,
            "relative_return_60d_pct": None,
            "signal": "UNKNOWN",
        }

    # Log-Spread: ln(Stock / VNINDEX) = ln(Stock) - ln(VNINDEX)
    log_spread = np.log(aligned["stock"]) - np.log(aligned["mkt"])

    z_20d = _rolling_zscore(log_spread, window=20)
    z_60d = _rolling_zscore(log_spread, window=60)

    # Hiệu suất vượt trội thực tế (Excess Return %) trong 20 phiên và 60 phiên
    rel_ret_20d: Optional[float] = None
    if len(aligned) > 20:
        s_ret = (aligned["stock"].iloc[-1] / aligned["stock"].iloc[-21]) - 1.0
        m_ret = (aligned["mkt"].iloc[-1] / aligned["mkt"].iloc[-21]) - 1.0
        rel_ret_20d = round(float((s_ret - m_ret) * 100.0), 2)

    rel_ret_60d: Optional[float] = None
    if len(aligned) > 60:
        s_ret = (aligned["stock"].iloc[-1] / aligned["stock"].iloc[-61]) - 1.0
        m_ret = (aligned["mkt"].iloc[-1] / aligned["mkt"].iloc[-61]) - 1.0
        rel_ret_60d = round(float((s_ret - m_ret) * 100.0), 2)

    return {
        "benchmark": "VNINDEX",
        "zscore_20d": z_20d,
        "zscore_60d": z_60d,
        "relative_return_20d_pct": rel_ret_20d,
        "relative_return_60d_pct": rel_ret_60d,
        "signal": classify_spread_signal(z_20d, z_60d),
    }

"""PHẦN 1 — XU HƯỚNG & ĐỘNG LƯỢNG (Trend & Momentum Indicators).

Mục tiêu của file này:
    Đọc chuỗi giá đóng cửa (close) và khối lượng (volume) theo ngày để trả lời:
    1. Cổ phiếu đã tăng/giảm bao nhiêu trong 1 tháng (21 phiên), 3 tháng (63 phiên), 1 năm (252 phiên)?
    2. Giá hiện tại đang ở trên hay dưới các đường trung bình MA20 / MA50 / MA200?
       -> Xác định pha xu hướng (UPTREND / SIDEWAYS / DOWNTREND).
    3. RSI(14) có đang quá nóng (>70) hay quá bán (<30) không?
    4. Khối lượng hôm nay có đột biến bất thường so với bình quân 20 phiên gần nhất không?

Quy ước số phiên giao dịch chuẩn (TTCK Việt Nam & Quốc tế):
    - 1 tháng  ≈ 21 phiên giao dịch
    - 3 tháng  ≈ 63 phiên giao dịch
    - 1 năm    ≈ 252 phiên giao dịch
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

TRADING_DAYS_1M = 21
TRADING_DAYS_3M = 63
TRADING_DAYS_1Y = 252


def compute_period_return_pct(close: pd.Series, lookback_days: int) -> Optional[float]:
    """Tính tỷ suất sinh lời (%) trong `lookback_days` phiên gần nhất.

    Công thức:
        Return = (Giá_hiện_tại / Giá_cách_đây_N_phiên - 1) * 100
    """
    if len(close) <= lookback_days:
        return None
    start_price = float(close.iloc[-(lookback_days + 1)])
    end_price = float(close.iloc[-1])
    if start_price <= 0:
        return None
    return round(((end_price / start_price) - 1.0) * 100.0, 2)


def compute_rsi_wilder(close: pd.Series, period: int = 14) -> Optional[float]:
    """Tính chỉ báo RSI(14) theo đúng định nghĩa gốc J. Welles Wilder (1978).

    Giải thích trực quan:
        - Bước 1: Tính chênh lệch giá từng ngày: delta = Close[t] - Close[t-1].
        - Bước 2: Tách thành 2 chuỗi không âm:
              gain = max(delta, 0)   (những ngày tăng)
              loss = max(-delta, 0)  (những ngày giảm)
        - Bước 3 (Khởi tạo chuẩn Wilder):
              avg_gain[0] = trung bình cộng (SMA) của `period` phiên đầu tiên
              avg_loss[0] = trung bình cộng (SMA) của `period` phiên đầu tiên
        - Bước 4 (Làm mượt đệ quy Wilder cho các phiên tiếp theo):
              avg_gain[t] = (avg_gain[t-1] * (period - 1) + gain[t]) / period
              avg_loss[t] = (avg_loss[t-1] * (period - 1) + loss[t]) / period
        - Bước 5:
              RS  = avg_gain / avg_loss
              RSI = 100 - 100 / (1 + RS)
        - Ý nghĩa:
              RSI > 70: Quá mua (Overbought — dễ gặp áp lực chốt lời / bẫy FOMO)
              RSI < 30: Quá bán (Oversold)
              45 - 65 : Vùng cân bằng lành mạnh
    """
    if len(close) < period + 1:
        return None

    delta = close.diff().dropna().to_numpy(dtype=np.float64)
    gains = np.clip(delta, 0.0, None)
    losses = np.clip(-delta, 0.0, None)

    # Khởi tạo bằng SMA đúng `period` phiên đầu (tránh lệch nặng trên chuỗi ngắn 15–30 phiên)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))

    for g, l in zip(gains[period:], losses[period:]):
        avg_gain = (avg_gain * (period - 1) + float(g)) / period
        avg_loss = (avg_loss * (period - 1) + float(l)) / period

    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0 else 50.0

    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return round(float(rsi), 2)


def _gap_pct(price: float, ma_val: Optional[float]) -> Optional[float]:
    """Khoảng cách (%) từ giá hiện tại đến đường MA: (Price / MA - 1) * 100."""
    if ma_val is None or ma_val <= 0:
        return None
    return round(((price / ma_val) - 1.0) * 100.0, 2)


def classify_trend_regime(
    close_price: float,
    ma20: Optional[float],
    ma50: Optional[float],
    ma200: Optional[float],
) -> str:
    """Phân loại trạng thái xu hướng dựa trên vị trí tương đối giữa Giá và MA20/MA50/MA200.

    Quy tắc phân loại:
        - STRONG_UPTREND   : Giá > MA20 > MA50 > MA200 (tất cả khung thời gian đồng thuận tăng)
        - UPTREND          : Giá > MA50 và Giá > MA200
        - RECOVERY         : Giá > MA50 nhưng vẫn dưới MA200 (đang hồi phục ngắn hạn)
        - PULLBACK         : Giá > MA200 nhưng dưới MA50 (điều chỉnh ngắn hạn trong xu hướng tăng dài)
        - STRONG_DOWNTREND : Giá < MA20 < MA50 < MA200 (đồng thuận giảm trên mọi khung)
        - DOWNTREND        : Giá < MA50 và Giá < MA200
        - SIDEWAYS         : Các trường hợp giằng co / thiếu dữ liệu MA200
    """
    if ma20 is None or ma50 is None or ma200 is None:
        return "SIDEWAYS"

    if close_price > ma20 > ma50 > ma200:
        return "STRONG_UPTREND"
    if close_price > ma50 and close_price > ma200:
        return "UPTREND"
    if close_price < ma20 < ma50 < ma200:
        return "STRONG_DOWNTREND"
    if close_price < ma50 and close_price < ma200:
        return "DOWNTREND"
    if close_price > ma50 and close_price <= ma200:
        return "RECOVERY"
    if close_price <= ma50 and close_price > ma200:
        return "PULLBACK"
    return "SIDEWAYS"


def compute_trend_metrics(ohlcv: pd.DataFrame) -> Dict[str, Any]:
    """Tính toàn bộ nhóm chỉ báo Xu hướng & Động lượng cho 1 mã cổ phiếu.

    Args:
        ohlcv: DataFrame chứa cột `date`, `close`, `volume` (và tùy chọn `high`, `low`).
               Hàm chủ động sắp xếp tăng dần theo `date` để tránh sai lệch khi đầu vào chưa sort.
    """
    df = ohlcv.sort_values("date").reset_index(drop=True) if "date" in ohlcv.columns else ohlcv.reset_index(drop=True)
    close = df["close"].astype(float)
    volume = df["volume"].astype(float)
    last_close = float(close.iloc[-1])

    # 1. Đường trung bình động giản đơn (SMA - Simple Moving Average)
    ma20 = round(float(close.tail(20).mean()), 2) if len(close) >= 20 else None
    ma50 = round(float(close.tail(50).mean()), 2) if len(close) >= 50 else None
    ma200 = round(float(close.tail(200).mean()), 2) if len(close) >= 200 else None

    # 2. Tỷ lệ khối lượng hiện tại & bình quân 5 phiên so với trung bình 20 phiên
    #    - volume_vs_ma20: phát hiện phiên đột biến đơn lẻ (dễ là phiên kéo xả/FOMO)
    #    - volume_5d_vs_ma20: đo xem dòng tiền có duy trì đều trong tuần qua không
    vol_ma20 = float(volume.tail(20).mean()) if len(volume) >= 20 else 0.0
    last_vol = float(volume.iloc[-1])
    vol_5d = float(volume.tail(5).mean()) if len(volume) >= 5 else last_vol
    vol_ratio = round(last_vol / vol_ma20, 2) if vol_ma20 > 0 else None
    vol_5d_ratio = round(vol_5d / vol_ma20, 2) if vol_ma20 > 0 else None

    # 3. RSI(14) & nhãn trạng thái nhiệt độ
    rsi_14 = compute_rsi_wilder(close, period=14)
    if rsi_14 is None:
        rsi_zone = "UNKNOWN"
    elif rsi_14 >= 70:
        rsi_zone = "OVERBOUGHT"
    elif rsi_14 <= 30:
        rsi_zone = "OVERSOLD"
    else:
        rsi_zone = "NEUTRAL"

    # 4. Đỉnh / Đáy 52 tuần (252 phiên) dùng giá High / Low thực tế trong phiên (fallback sang Close nếu thiếu)
    window_df = df.tail(TRADING_DAYS_1Y)
    high_series = window_df["high"].astype(float) if "high" in window_df.columns else window_df["close"].astype(float)
    low_series = window_df["low"].astype(float) if "low" in window_df.columns else window_df["close"].astype(float)
    high_52w = float(high_series.max())
    low_52w = float(low_series.min())
    dist_from_52w_high_pct = round(((last_close / high_52w) - 1.0) * 100.0, 2) if high_52w > 0 else None

    return {
        "close_price_vnd": round(last_close, 2),
        "return_1m_pct": compute_period_return_pct(close, TRADING_DAYS_1M),
        "return_3m_pct": compute_period_return_pct(close, TRADING_DAYS_3M),
        "return_1y_pct": compute_period_return_pct(close, TRADING_DAYS_1Y),
        "ma20_vnd": ma20,
        "ma50_vnd": ma50,
        "ma200_vnd": ma200,
        "ma20_gap_pct": _gap_pct(last_close, ma20),
        "ma50_gap_pct": _gap_pct(last_close, ma50),
        "ma200_gap_pct": _gap_pct(last_close, ma200),
        "trend_regime": classify_trend_regime(last_close, ma20, ma50, ma200),
        "rsi_14": rsi_14,
        "rsi_zone": rsi_zone,
        "volume_last": int(round(last_vol)),
        "volume_ma20": int(round(vol_ma20)),
        "volume_vs_ma20": vol_ratio,
        "volume_5d_vs_ma20": vol_5d_ratio,
        "high_52w_vnd": round(high_52w, 2),
        "low_52w_vnd": round(low_52w, 2),
        "distance_from_52w_high_pct": dist_from_52w_high_pct,
    }

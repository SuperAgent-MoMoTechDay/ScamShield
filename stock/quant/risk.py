"""PHẦN 2 — ĐO LƯỜNG RỦI RO & TƯƠNG QUAN THỊ TRƯỜNG (Risk Quant, Beta, Sharpe, VaR & CVaR).

Mục tiêu của file này:
    Trả lời câu hỏi cốt lõi của ScamSheild:
    "Mua cổ phiếu này độ rung lắc cỡ nào, nhạy với VN-Index ra sao,
     và trong kịch bản xấu lịch sử có thể lỗ tối đa bao nhiêu %?"

Các chỉ số định lượng được tính trong file này:
    1. Annualized Volatility (%): Độ biến động quy năm từ lợi suất ngày 1 năm gần nhất.
    2. Max Drawdown 1Y & 3Y (%): Mức sụt giảm sâu nhất từ đỉnh xuống đáy.
    3. Beta vs VNINDEX: Độ nhạy của cổ phiếu theo biến động thị trường chung.
    4. Sharpe Ratio & Sortino Ratio (1Y): Hiệu quả sinh lời trên mỗi đơn vị rủi ro
       (so với lãi suất phi rủi ro tiền gửi/TPCP Việt Nam mặc định = 4.5%/năm).
    5. Historical VaR 95% & CVaR 95% (Expected Shortfall) cho khung 1 ngày và 1 tháng (21 phiên):
       - VaR 95%  : Ngưỡng lỗ tại phân vị 5% xấu nhất.
       - CVaR 95% : Mức lỗ TRUNG BÌNH khi đã rơi vào 5% kịch bản tệ nhất đó (đuôi rủi ro).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252
TRADING_DAYS_1M = 21
DEFAULT_RISK_FREE_RATE_VN = 0.045  # 4.5%/năm (tham chiếu lãi suất tiết kiệm/TPCP VN)


def compute_max_drawdown_pct(close: pd.Series) -> Tuple[Optional[float], Optional[str], Optional[str]]:
    """Tính Max Drawdown (%) = mức sụt giảm lớn nhất từ Đỉnh (Peak) xuống Đáy (Trough).

    Ví dụ dễ hiểu:
        Giá tăng lên 100 -> tụt xuống 70 -> hồi lên 90.
        Đỉnh lịch sử chạy (running peak) = 100, đáy sau đó = 70
        => Drawdown = (70 / 100 - 1) * 100 = -30.0%.

    Returns:
        (max_drawdown_pct, peak_date_str, trough_date_str)
    """
    if len(close) < 2:
        return None, None, None

    running_peak = close.cummax()
    drawdown_series = (close / running_peak) - 1.0

    trough_idx = drawdown_series.idxmin()
    mdd = float(drawdown_series.loc[trough_idx])

    # Tìm ngày đạt đỉnh ngay trước ngày chạm đáy
    peak_slice = close.loc[:trough_idx]
    peak_idx = peak_slice.idxmax()

    peak_str = peak_idx.strftime("%Y-%m-%d") if hasattr(peak_idx, "strftime") else str(peak_idx)
    trough_str = trough_idx.strftime("%Y-%m-%d") if hasattr(trough_idx, "strftime") else str(trough_idx)
    return round(mdd * 100.0, 2), peak_str, trough_str


def compute_beta(stock_returns: pd.Series, market_returns: pd.Series) -> Optional[float]:
    """Tính hệ số Beta của cổ phiếu so với VN-Index.

    Công thức thống kê chuẩn (CAPM):
        Beta = Cov(R_stock, R_market) / Var(R_market)

    Cách đọc nhanh:
        - Beta < 0.8  : Cổ phiếu PHÒNG THỦ (ít biến động theo thị trường)
        - 0.8 - 1.2   : Đi sát nhịp thị trường chung
        - Beta > 1.3  : Cổ phiếu NHẠY SÓNG / ĐẦU CƠ (VN-Index rung 1%, mã này rung >1.3%)
    """
    aligned = pd.concat(
        [stock_returns.rename("stock"), market_returns.rename("mkt")],
        axis=1,
    ).dropna()

    if len(aligned) < 30:
        return None

    mkt_var = float(aligned["mkt"].var(ddof=1))
    if mkt_var <= 0:
        return None

    cov = float(aligned["stock"].cov(aligned["mkt"]))
    return round(cov / mkt_var, 2)


def compute_historical_var_cvar(
    returns: pd.Series,
    *,
    confidence: float = 0.95,
) -> Tuple[Optional[float], Optional[float]]:
    """Tính Historical VaR và CVaR (Expected Shortfall) ở mức tin cậy `confidence` (mặc định 95%).

    Phân biệt cực dễ nhớ giữa VaR và CVaR:
        Giả sử bạn có 100 tháng lịch sử lợi suất, sắp xếp từ lỗ nặng nhất đến lãi lớn nhất.
        Với mức tin cậy 95% (tức xét đuôi 5% tệ nhất = 5 tháng tệ nhất):
        - VaR 95%  = tháng tệ thứ 5 (phân vị 5%):
            "Trong 95% các tháng bình thường, bạn không lỗ quá mức này."
        - CVaR 95% = TRUNG BÌNH cộng của cả 5 tháng tệ nhất đó:
            "Nếu đen đủi rơi vào nhóm 5% tháng sập mạnh, TRUNG BÌNH bạn sẽ lỗ bao nhiêu?"
        => Luôn có: CVaR <= VaR (CVaR âm sâu hơn hoặc bằng VaR, phản ánh đúng rủi ro giảm sàn/đuôi dày).
    """
    clean = returns.dropna().to_numpy(dtype=float)
    if len(clean) < 20:
        return None, None

    alpha = 1.0 - confidence  # 0.05 cho mức tin cậy 95%
    var_val = float(np.percentile(clean, alpha * 100.0))
    tail = clean[clean <= var_val]
    cvar_val = float(tail.mean()) if len(tail) > 0 else var_val

    return round(var_val * 100.0, 2), round(cvar_val * 100.0, 2)


def classify_risk_profile(
    beta: Optional[float],
    vol_1y_pct: Optional[float],
    mdd_1y_pct: Optional[float],
) -> Tuple[str, str]:
    """Phân loại nhanh hồ sơ rủi ro (beta_profile, volatility_tier)."""
    if beta is None:
        beta_profile = "UNKNOWN"
    elif beta < 0.8:
        beta_profile = "DEFENSIVE"
    elif beta <= 1.2:
        beta_profile = "MARKET_LIKE"
    else:
        beta_profile = "HIGH_BETA_SPECULATIVE"

    vol = vol_1y_pct or 0.0
    mdd = abs(mdd_1y_pct or 0.0)
    if vol >= 40.0 or mdd >= 35.0:
        risk_tier = "HIGH"
    elif vol >= 26.0 or mdd >= 22.0:
        risk_tier = "MEDIUM"
    else:
        risk_tier = "LOW"

    return beta_profile, risk_tier


def compute_risk_metrics(
    stock_ohlcv: pd.DataFrame,
    market_ohlcv: pd.DataFrame,
    *,
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE_VN,
) -> Dict[str, Any]:
    """Tính toàn bộ chỉ số Risk Quant cho 1 mã cổ phiếu đối chiếu với VNINDEX."""
    stock_s = stock_ohlcv.set_index("date")["close"].astype(float).sort_index()
    mkt_s = market_ohlcv.set_index("date")["close"].astype(float).sort_index()

    # Lợi suất đơn theo ngày: R[t] = Close[t]/Close[t-1] - 1
    stock_ret_all = stock_s.pct_change().dropna()
    mkt_ret_all = mkt_s.pct_change().dropna()

    # Cửa sổ 1 năm gần nhất (252 phiên) cho Volatility, Beta, Sharpe, MDD 1Y
    stock_1y = stock_s.tail(TRADING_DAYS_PER_YEAR + 1)
    ret_1y = stock_1y.pct_change().dropna()
    mkt_ret_1y = mkt_ret_all.reindex(ret_1y.index).dropna()

    # 1. Độ biến động quy năm: std(daily_returns) * sqrt(252)
    daily_std_1y = float(ret_1y.std(ddof=1)) if len(ret_1y) >= 20 else None
    ann_vol_1y_pct = round(daily_std_1y * np.sqrt(TRADING_DAYS_PER_YEAR) * 100.0, 2) if daily_std_1y is not None else None

    # 2. Max Drawdown 1 năm và toàn bộ lịch sử (~3 năm)
    mdd_1y_pct, mdd_1y_peak, mdd_1y_trough = compute_max_drawdown_pct(stock_1y)
    mdd_3y_pct, mdd_3y_peak, mdd_3y_trough = compute_max_drawdown_pct(stock_s)

    # 3. Beta 1 năm so với VNINDEX + hệ số tương quan (Correlation)
    beta_1y = compute_beta(ret_1y, mkt_ret_1y)
    aligned_1y = pd.concat([ret_1y.rename("s"), mkt_ret_1y.rename("m")], axis=1).dropna()
    corr_1y = round(float(aligned_1y["s"].corr(aligned_1y["m"])), 2) if len(aligned_1y) >= 30 else None

    # 4. Sharpe Ratio & Sortino Ratio (1Y)
    #    - Sharpe  = (Lợi_suất_năm - Lãi_suất_phi_rủi_ro) / Độ_biến_động_năm
    #    - Sortino = tương tự Sharpe nhưng chỉ phạt độ biến động của NHỮNG NGÀY GIẢM (downside)
    sharpe_1y: Optional[float] = None
    sortino_1y: Optional[float] = None
    if len(ret_1y) >= 30 and daily_std_1y and daily_std_1y > 0:
        rf_daily = risk_free_rate / TRADING_DAYS_PER_YEAR
        excess_daily = ret_1y - rf_daily
        sharpe_1y = round(float((excess_daily.mean() / daily_std_1y) * np.sqrt(TRADING_DAYS_PER_YEAR)), 2)

        downside = excess_daily[excess_daily < 0]
        if len(downside) >= 5:
            downside_std = float(np.sqrt(np.mean(np.square(downside))))
            if downside_std > 0:
                sortino_1y = round(float((excess_daily.mean() / downside_std) * np.sqrt(TRADING_DAYS_PER_YEAR)), 2)

    # 5. Historical VaR 95% & CVaR 95%
    #    - Khung 1 ngày: tính trên toàn bộ ~798 phiên lịch sử để mẫu đuôi 5% đủ dày (~40 phiên)
    var_95_daily_pct, cvar_95_daily_pct = compute_historical_var_cvar(stock_ret_all, confidence=0.95)

    #    - Khung 1 tháng (21 phiên trượt): Close[t] / Close[t-21] - 1
    #      Dùng rolling 21-day return thực tế tốt hơn nhân sqrt(21) vì giữ được tự tương quan & chuỗi giảm sàn!
    rolling_1m_returns = stock_s.pct_change(periods=TRADING_DAYS_1M).dropna()
    var_95_monthly_pct, cvar_95_monthly_pct = compute_historical_var_cvar(rolling_1m_returns, confidence=0.95)

    beta_profile, risk_tier = classify_risk_profile(beta_1y, ann_vol_1y_pct, mdd_1y_pct)

    return {
        "annualized_volatility_pct": ann_vol_1y_pct,
        "max_drawdown_1y_pct": mdd_1y_pct,
        "max_drawdown_1y_peak_date": mdd_1y_peak,
        "max_drawdown_1y_trough_date": mdd_1y_trough,
        "max_drawdown_3y_pct": mdd_3y_pct,
        "beta_vnindex": beta_1y,
        "correlation_vnindex": corr_1y,
        "beta_profile": beta_profile,
        "risk_tier": risk_tier,
        "sharpe_1y": sharpe_1y,
        "sortino_1y": sortino_1y,
        "var_95_daily_pct": var_95_daily_pct,
        "cvar_95_daily_pct": cvar_95_daily_pct,
        "var_95_monthly_pct": var_95_monthly_pct,
        "cvar_95_monthly_pct": cvar_95_monthly_pct,
        "risk_free_rate_pct": round(risk_free_rate * 100.0, 2),
    }

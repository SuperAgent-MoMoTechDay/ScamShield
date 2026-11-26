"""PHẦN 4 — MÔ HÌNH DỰ BÁO BIẾN ĐỘNG GARCH(1,1) (Generalized AutoRegressive Conditional Heteroskedasticity).

Tại sao cần GARCH(1,1) thay vì chỉ dùng độ lệch chuẩn (Volatility) bình thường?
    - Độ lệch chuẩn bình thường giả định rủi ro mỗi ngày là NHƯ NHAU trong suốt 1 năm.
    - Thực tế thị trường chứng khoán có hiện tượng "Biến động theo cụm" (Volatility Clustering):
      Những ngày thị trường hoảng loạn rung lắc mạnh thường đi liền nhau thành từng đợt,
      và những giai đoạn đi ngang êm ả cũng kéo dài thành từng cụm.
    - GARCH(1,1) của Tim Bollerslev (1986) dự báo phương sai (rủi ro) ngày hôm nay
      dựa trên 3 thành phần:

Phương trình cốt lõi GARCH(1,1):
    sigma_t^2 = omega + alpha * epsilon_{t-1}^2 + beta * sigma_{t-1}^2

Trong đó:
    - epsilon_{t-1} = r_{t-1} - mu : Cú sốc lợi suất ngày hôm qua (tính theo % để ổn định số học).
    - sigma_{t-1}^2                : Phương sai dự báo của ngày hôm qua.
    - omega (> 0)                  : Mức phương sai nền cơ bản.
    - alpha (>= 0)                 : Độ nhạy với cú sốc MỚI hôm qua (Shock reaction).
                                     alpha cao -> cổ phiếu "giật mình" rất mạnh khi có tin xấu/sàn.
    - beta  (>= 0)                 : Độ dai dẳng của biến động (Volatility persistence).
                                     beta cao -> một khi đã rung lắc thì kéo dài nhiều tuần mới dịu lại.
    - Điều kiện ổn định (Stationarity): alpha + beta < 1
      Khi đó phương sai dài hạn hội tụ về:
          long_run_var = omega / (1 - alpha - beta)

Dự báo đa bước (Multi-step forecast cho h = 1..21 phiên tới):
    E[sigma_{T+k}^2] = long_run_var + (alpha + beta)^(k-1) * (sigma_{T+1}^2 - long_run_var)
    -> Biến động trung bình dự báo cho 21 phiên tới (1 tháng) chính là căn bậc 2 của
       trung bình E[sigma_{T+1}^2], ..., E[sigma_{T+21}^2], sau đó quy năm bằng * sqrt(252).
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize

TRADING_DAYS_PER_YEAR = 252
FORECAST_HORIZON_1M = 21


def _garch_variance_path(
    eps: np.ndarray,
    omega: float,
    alpha: float,
    beta: float,
    init_var: float,
) -> np.ndarray:
    """Tính chuỗi phương sai có điều kiện sigma_t^2 theo công thức đệ quy GARCH(1,1)."""
    n = len(eps)
    variances = np.empty(n, dtype=np.float64)
    variances[0] = init_var
    eps_sq = eps * eps
    for t in range(1, n):
        variances[t] = omega + alpha * eps_sq[t - 1] + beta * variances[t - 1]
    return variances


def _neg_log_likelihood(params: np.ndarray, eps: np.ndarray, init_var: float) -> float:
    """Hàm Negative Gaussian Log-Likelihood cần tối thiểu hóa (MLE) để tìm (omega, alpha, beta).

    Với giả định phân phối chuẩn có điều kiện: r_t | F_{t-1} ~ N(mu, sigma_t^2),
    hàm log-likelihood (bỏ hằng số -0.5 * n * ln(2*pi)) là:
        L = -0.5 * sum( ln(sigma_t^2) + epsilon_t^2 / sigma_t^2 )
    Tối đa hóa L tương đương với tối thiểu hóa (-L).

    Lưu ý kỹ thuật tối ưu:
        Nếu tham số bước ra ngoài miền khả thi, ta dùng hàm phạt bậc 2 mượt (smooth quadratic barrier)
        thay vì trả về hằng số cố định 1e12 — giúp gradient số (finite-difference) của SLSQP
        luôn chỉ hướng quay lại miền khả thi thay vì bị triệt tiêu về 0.
    """
    omega, alpha, beta = float(params[0]), float(params[1]), float(params[2])
    penalty = 0.0
    if omega <= 1e-8:
        penalty += (1e-8 - omega) ** 2
    if alpha < 0.0:
        penalty += alpha ** 2
    if beta < 0.0:
        penalty += beta ** 2
    if (alpha + beta) >= 0.995:
        penalty += (alpha + beta - 0.995) ** 2

    if penalty > 0.0:
        return float(1e6 + 1e10 * penalty)

    variances = _garch_variance_path(eps, omega, alpha, beta, init_var)
    if np.any(variances <= 1e-10) or not np.all(np.isfinite(variances)):
        min_v = float(np.nanmin(variances)) if np.any(np.isfinite(variances)) else -1.0
        return float(1e6 + 1e10 * max(1e-6, 1e-10 - min_v) ** 2)

    return float(0.5 * np.sum(np.log(variances) + (eps * eps) / variances))


def _fit_garch11_mle(log_returns_pct: np.ndarray) -> Tuple[float, float, float, float, np.ndarray, bool]:
    """Ước lượng tham số (mu, omega, alpha, beta) bằng Maximum Likelihood Estimation (MLE).

    Biên tham số thoáng & chuẩn kinh tế lượng:
        - omega in (1e-8, 5 * sample_var)
        - alpha in [0.0, 0.90]  (không ép trần quá thấp làm chạm biên ở các mã biến động sốc)
        - beta  in [0.0, 0.995] (cho phép beta -> 0 trên chuỗi nhiễu trắng không có volatility clustering)
        - Ràng buộc dừng: alpha + beta <= 0.992

    Nếu tối ưu không hội tụ (hiếm gặp trên dữ liệu quá phẳng), tự động fallback về
    tham số chuẩn RiskMetrics EWMA (alpha=0.06, beta=0.92) để đảm bảo không bao giờ lỗi.
    """
    mu = float(np.mean(log_returns_pct))
    eps = log_returns_pct - mu
    sample_var = float(np.var(eps, ddof=1))
    if sample_var <= 1e-10:
        variances = np.full(len(eps), max(sample_var, 1e-6))
        return mu, 1e-6, 0.05, 0.90, variances, False

    # Đa điểm khởi tạo để tránh cực tiểu địa phương (gồm cả điểm sát nhiễu trắng alpha/beta thấp)
    init_guesses = [
        np.array([sample_var * 0.04, 0.08, 0.88], dtype=np.float64),
        np.array([sample_var * 0.15, 0.20, 0.65], dtype=np.float64),
        np.array([sample_var * 0.02, 0.05, 0.93], dtype=np.float64),
        np.array([sample_var * 0.80, 0.05, 0.15], dtype=np.float64),
    ]
    bounds = [(1e-8, sample_var * 5.0), (0.0, 0.90), (0.0, 0.995)]
    constraints = [{"type": "ineq", "fun": lambda p: 0.992 - p[1] - p[2]}]

    best_res = None
    for x0 in init_guesses:
        res = minimize(
            _neg_log_likelihood,
            x0,
            args=(eps, sample_var),
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 300, "ftol": 1e-8},
        )
        if res.success and np.isfinite(res.fun):
            if best_res is None or res.fun < best_res.fun:
                best_res = res

    if best_res is not None:
        omega, alpha, beta = [float(v) for v in best_res.x]
        variances = _garch_variance_path(eps, omega, alpha, beta, sample_var)
        return mu, omega, alpha, beta, variances, True

    # Fallback an toàn (EWMA-like stationary GARCH)
    alpha, beta = 0.06, 0.92
    omega = sample_var * (1.0 - alpha - beta)
    variances = _garch_variance_path(eps, omega, alpha, beta, sample_var)
    return mu, omega, alpha, beta, variances, False


def fit_and_forecast_garch11(
    ohlcv: pd.DataFrame,
    *,
    horizon_days: int = FORECAST_HORIZON_1M,
) -> Dict[str, Any]:
    """Khớp mô hình GARCH(1,1) trên chuỗi log-return ngày (~798 phiên) và dự báo biến động 1 ngày & 21 ngày.

    Chú thích đơn vị:
        - Nội bộ MLE dùng lợi suất log theo %: r_pct = ln(Close[t]/Close[t-1]) * 100.
        - Đầu ra volatility đều đã quy đổi chuẩn về **%/năm** (* sqrt(252)) để dễ so sánh trực tiếp
          với Annualized Volatility truyền thống.
    """
    close = ohlcv.sort_values("date")["close"].astype(float).to_numpy()
    if len(close) < 60:
        return {
            "model": "GARCH(1,1)",
            "converged": False,
            "omega": None,
            "alpha": None,
            "beta": None,
            "persistence": None,
            "current_vol_ann_pct": None,
            "forecast_1d_vol_ann_pct": None,
            "forecast_21d_vol_ann_pct": None,
            "long_run_vol_ann_pct": None,
            "vol_regime_ratio": None,
            "vol_regime": "UNKNOWN",
        }

    # Log-return theo % (VD: tăng 2% -> ~1.98)
    log_ret_pct = np.diff(np.log(close)) * 100.0
    mu, omega, alpha, beta, variances, converged = _fit_garch11_mle(log_ret_pct)

    persistence = alpha + beta
    long_run_var = omega / max(1.0 - persistence, 1e-4)

    # Phương sai tại phiên cuối cùng (T) và dự báo cho phiên kế tiếp (T+1)
    last_eps = float(log_ret_pct[-1] - mu)
    last_var = float(variances[-1])
    next_1d_var = omega + alpha * (last_eps ** 2) + beta * last_var

    # Dự báo trung bình phương sai cho `horizon_days` phiên tiếp theo (mặc định 21 phiên = 1 tháng)
    # Công thức giải tích: E[var_{T+k}] = long_run_var + (alpha+beta)^(k-1) * (next_1d_var - long_run_var)
    steps = np.arange(horizon_days, dtype=np.float64)
    forecast_vars = long_run_var + (persistence ** steps) * (next_1d_var - long_run_var)
    avg_horizon_var = float(np.mean(forecast_vars))

    # Quy đổi độ lệch chuẩn ngày (%) sang độ biến động năm (%): sqrt(var_daily) * sqrt(252)
    ann_scale = np.sqrt(TRADING_DAYS_PER_YEAR)
    current_vol_ann = float(np.sqrt(last_var) * ann_scale)
    forecast_1d_vol_ann = float(np.sqrt(next_1d_var) * ann_scale)
    forecast_21d_vol_ann = float(np.sqrt(avg_horizon_var) * ann_scale)
    long_run_vol_ann = float(np.sqrt(long_run_var) * ann_scale)

    # Tỷ số giữa biến động dự báo ngắn hạn vs biến động cân bằng dài hạn
    # > 1.25: Cổ phiếu đang vào pha rung lắc cao hơn bình thường (ELEVATED)
    # < 0.80: Cổ phiếu đang ở pha tích lũy/êm ả bất thường (CALM)
    vol_ratio = forecast_21d_vol_ann / long_run_vol_ann if long_run_vol_ann > 0 else 1.0
    if vol_ratio >= 1.25:
        vol_regime = "ELEVATED"
    elif vol_ratio <= 0.80:
        vol_regime = "CALM"
    else:
        vol_regime = "NORMAL"

    return {
        "model": "GARCH(1,1)",
        "converged": converged,
        "mu_daily_pct": round(mu, 5),
        "omega": round(omega, 5),
        "alpha": round(alpha, 4),
        "beta": round(beta, 4),
        "persistence": round(persistence, 4),
        "current_vol_ann_pct": round(current_vol_ann, 2),
        "forecast_1d_vol_ann_pct": round(forecast_1d_vol_ann, 2),
        "forecast_21d_vol_ann_pct": round(forecast_21d_vol_ann, 2),
        "long_run_vol_ann_pct": round(long_run_vol_ann, 2),
        "vol_regime_ratio": round(vol_ratio, 2),
        "vol_regime": vol_regime,
    }

"""PHẦN 5 — MÔ PHỎNG MONTE CARLO (5.000 Kịch bản Giá 1 Tháng) & QUY ĐỔI STRESS TEST RA VNĐ.

Ý tưởng trực quan của Monte Carlo:
    Thay vì đoán duy nhất 1 con số "tháng sau cổ phiếu sẽ có giá X" (luôn sai trong thực tế),
    Monte Carlo gieo ngẫu nhiên 5.000 đường đi giá có thể xảy ra trong 21 phiên giao dịch tới (1 tháng)
    dựa trên độ biến động (Volatility) của chính cổ phiếu đó, rồi đọc phân phối kết quả:
    - Kịch bản xấu 5% (P5 / MC VaR 95%) và trung bình đuôi xấu (MC CVaR 95%)
    - Kịch bản trung vị (P50) và kịch bản tích cực (P90)
    - Xác suất bị lỗ > 5%, lỗ > 10%, lỗ > 15% sau 1 tháng nắm giữ.

Mô hình toán học sử dụng (Fat-Tailed Geometric Brownian Motion):
    S_{t+1} = S_t * exp( (mu_daily - 0.5 * sigma_daily^2) + sigma_daily * Z_t )

    2 điểm thiết kế quan trọng để sát TTCK Việt Nam và KHÔNG gây ảo giác lạc quan:
    1. Dùng `sigma_daily` từ dự báo GARCH(1,1) 21 phiên tới (nếu có), vì nó phản ánh đúng
       chế độ rung lắc hiện tại thay vì trung bình cũ kỹ.
    2. Cú sốc ngẫu nhiên `Z_t` lấy từ **phân phối Student-t (df = 6)** đã chuẩn hóa về phương sai = 1
       (thay vì phân phối Chuẩn Gaussian), giúp mô phỏng được các phiên "đuôi dày / giảm sàn bất ngờ".
    3. Tham số `mu` (xu hướng kỳ vọng): Trong quản trị rủi ro (Risk Management), ta dùng
       **Conservative Shrunk Drift** (thu hẹp lợi suất năm quá khứ về 0 và giới hạn trong [-10%, +12%]/năm)
       để tránh bẫy cổ phiếu vừa tăng sốc +100% năm ngoái khiến Monte Carlo ảo tưởng sẽ tiếp tục tăng +100%.
    4. Dùng hạt giống ngẫu nhiên cố định theo tên mã (`zlib.crc32(symbol)`) để kết quả tái lập 100%
       giữa các lần chạy và kiểm thử tự động.
"""

from __future__ import annotations

import zlib
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252
DEFAULT_HORIZON_DAYS = 21  # 1 tháng giao dịch
DEFAULT_N_SIMULATIONS = 5000
STUDENT_T_DF = 6  # Bậc tự do df=6 tạo đuôi dày thực tế hơn phân phối Chuẩn


def _deterministic_seed(symbol: str, base_seed: int = 2026) -> int:
    """Tạo seed cố định từ mã cổ phiếu để mô phỏng tái lập (reproducible)."""
    return (base_seed + zlib.crc32(symbol.upper().encode("utf-8"))) % (2**32 - 1)


def run_monte_carlo_1m(
    symbol: str,
    ohlcv: pd.DataFrame,
    *,
    garch_forecast_vol_ann_pct: Optional[float] = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    student_t_df: int = STUDENT_T_DF,
) -> Dict[str, Any]:
    """Chạy mô phỏng Monte Carlo vector hóa (`n_simulations` x `horizon_days`) bằng NumPy.

    Trả về phân phối tỷ suất sinh lời (%) sau 1 tháng, VaR/CVaR mô phỏng và xác suất thua lỗ.
    """
    close = ohlcv.sort_values("date")["close"].astype(float)
    if len(close) < 30:
        return {
            "horizon_days": horizon_days,
            "n_simulations": n_simulations,
            "shock_distribution": f"Student-t(df={student_t_df})",
            "vol_source": "UNAVAILABLE",
            "input_vol_ann_pct": None,
            "assumed_annual_drift_pct": None,
            "p05_return_pct": None,
            "p10_return_pct": None,
            "p25_return_pct": None,
            "p50_return_pct": None,
            "p75_return_pct": None,
            "p90_return_pct": None,
            "mc_var_95_pct": None,
            "mc_cvar_95_pct": None,
            "prob_loss_gt_5pct": None,
            "prob_loss_gt_10pct": None,
            "prob_loss_gt_15pct": None,
            "prob_gain_gt_10pct": None,
        }

    # 1. Chọn độ biến động đầu vào: ưu tiên GARCH(1,1) dự báo 21 ngày tới, fallback về Vol lịch sử 1 năm
    log_ret_1y = np.diff(np.log(close.tail(TRADING_DAYS_PER_YEAR + 1).to_numpy()))
    hist_vol_ann = float(np.std(log_ret_1y, ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))

    if garch_forecast_vol_ann_pct is not None and garch_forecast_vol_ann_pct > 0:
        sigma_ann = garch_forecast_vol_ann_pct / 100.0
        vol_source = "GARCH_1_1_21D"
    else:
        sigma_ann = hist_vol_ann
        vol_source = "HISTORICAL_1Y"

    # 2. Ước lượng drift thận trọng (Shrunk Drift): thu hẹp 30% lợi suất quá khứ và kẹp trong [-10%, +12%]/năm
    raw_mu_ann = float(np.mean(log_ret_1y) * TRADING_DAYS_PER_YEAR)
    shrunk_mu_ann = float(np.clip(raw_mu_ann * 0.30, -0.10, 0.12))

    # Quy đổi về đơn vị mỗi phiên giao dịch
    dt = 1.0 / TRADING_DAYS_PER_YEAR
    mu_step = (shrunk_mu_ann - 0.5 * (sigma_ann ** 2)) * dt
    sigma_step = sigma_ann * np.sqrt(dt)

    # 3. Sinh ma trận cú sốc Student-t kích thước (n_simulations, horizon_days)
    #    Chuẩn hóa bằng sqrt((df - 2) / df) để Var(Z) == 1.0 chính xác
    rng = np.random.default_rng(_deterministic_seed(symbol))
    raw_t = rng.standard_t(df=student_t_df, size=(n_simulations, horizon_days))
    unit_scale = np.sqrt((student_t_df - 2.0) / student_t_df)
    shocks = raw_t * unit_scale

    # 4. Cộng dồn log-return qua 21 phiên -> tỷ suất sinh lời cuối tháng (%)
    daily_log_returns = mu_step + sigma_step * shocks
    total_log_returns = np.sum(daily_log_returns, axis=1)
    ending_returns = np.expm1(total_log_returns)  # exp(r) - 1

    # 5. Trích xuất các mốc phân vị, MC VaR 95%, MC CVaR 95% và xác suất lỗ
    p05, p10, p25, p50, p75, p90 = np.percentile(ending_returns, [5, 10, 25, 50, 75, 90])
    tail_5 = ending_returns[ending_returns <= p05]
    cvar_95 = float(np.mean(tail_5)) if len(tail_5) > 0 else float(p05)

    return {
        "horizon_days": horizon_days,
        "n_simulations": n_simulations,
        "shock_distribution": f"Student-t(df={student_t_df})",
        "vol_source": vol_source,
        "input_vol_ann_pct": round(sigma_ann * 100.0, 2),
        "assumed_annual_drift_pct": round(shrunk_mu_ann * 100.0, 2),
        "p05_return_pct": round(float(p05) * 100.0, 2),
        "p10_return_pct": round(float(p10) * 100.0, 2),
        "p25_return_pct": round(float(p25) * 100.0, 2),
        "p50_return_pct": round(float(p50) * 100.0, 2),
        "p75_return_pct": round(float(p75) * 100.0, 2),
        "p90_return_pct": round(float(p90) * 100.0, 2),
        "mc_var_95_pct": round(float(p05) * 100.0, 2),
        "mc_cvar_95_pct": round(cvar_95 * 100.0, 2),
        "prob_loss_gt_5pct": round(float(np.mean(ending_returns < -0.05) * 100.0), 1),
        "prob_loss_gt_10pct": round(float(np.mean(ending_returns < -0.10) * 100.0), 1),
        "prob_loss_gt_15pct": round(float(np.mean(ending_returns < -0.15) * 100.0), 1),
        "prob_gain_gt_10pct": round(float(np.mean(ending_returns > 0.10) * 100.0), 1),
    }


def stress_test_investment(quant_record: Dict[str, Any], intended_investment_vnd: float) -> Dict[str, Any]:
    """Quy đổi tức thì các chỉ số rủi ro (%) sang số tiền lỗ dự kiến bằng VNĐ thật.

    Hàm này chạy real-time (< 0.1 ms) khi người dùng kéo thanh trượt số tiền định đầu tư trên UI.
    """
    amount = max(0.0, float(intended_investment_vnd))
    risk = quant_record.get("risk") or {}
    mc = quant_record.get("monte_carlo_1m") or {}

    def _loss_vnd(pct: Optional[float]) -> Optional[int]:
        if pct is None:
            return None
        # Chỉ tính số tiền lỗ dương nếu pct âm
        return int(round(amount * abs(min(0.0, float(pct))) / 100.0))

    hist_var_vnd = _loss_vnd(risk.get("var_95_monthly_pct"))
    hist_cvar_vnd = _loss_vnd(risk.get("cvar_95_monthly_pct"))
    mc_var_vnd = _loss_vnd(mc.get("mc_var_95_pct"))
    mc_cvar_vnd = _loss_vnd(mc.get("mc_cvar_95_pct"))
    mdd_1y_vnd = _loss_vnd(risk.get("max_drawdown_1y_pct"))

    # Ngưỡng lỗ thận trọng (Conservative Monthly VaR): lấy mức xấu hơn giữa Historical VaR và Monte Carlo VaR
    var_candidates = [v for v in (hist_var_vnd, mc_var_vnd) if v is not None]
    conservative_monthly_var_vnd = max(var_candidates) if var_candidates else None

    cvar_candidates = [v for v in (hist_cvar_vnd, mc_cvar_vnd) if v is not None]
    conservative_monthly_cvar_vnd = max(cvar_candidates) if cvar_candidates else None

    return {
        "symbol": quant_record.get("symbol"),
        "intended_investment_vnd": int(round(amount)),
        "historical_monthly_var_95_loss_vnd": hist_var_vnd,
        "historical_monthly_cvar_95_loss_vnd": hist_cvar_vnd,
        "monte_carlo_monthly_var_95_loss_vnd": mc_var_vnd,
        "monte_carlo_monthly_cvar_95_loss_vnd": mc_cvar_vnd,
        "conservative_monthly_var_loss_vnd": conservative_monthly_var_vnd,
        "conservative_monthly_cvar_loss_vnd": conservative_monthly_cvar_vnd,
        "historical_worst_1y_drawdown_loss_vnd": mdd_1y_vnd,
        "prob_loss_gt_10pct_in_1m": mc.get("prob_loss_gt_10pct"),
    }

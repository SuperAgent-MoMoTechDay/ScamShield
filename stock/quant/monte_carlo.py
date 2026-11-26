"""PHẦN 5 — MÔ PHỎNG MONTE CARLO (GARCH-Path 5.000 Kịch bản 1 Tháng) & QUY ĐỔI STRESS TEST RA VNĐ.

Ý tưởng trực quan của Monte Carlo:
    Thay vì đoán duy nhất 1 con số "tháng sau cổ phiếu sẽ có giá X" (luôn sai trong thực tế),
    Monte Carlo gieo ngẫu nhiên 5.000 đường đi giá có thể xảy ra trong 21 phiên giao dịch tới (1 tháng)
    dựa trên độ biến động của chính cổ phiếu đó, rồi đọc phân phối kết quả:
    - Kịch bản xấu 5% (P5 / MC VaR 95%) và trung bình đuôi xấu (MC CVaR 95%)
    - Kịch bản trung vị (P50) và kịch bản tích cực (P90)
    - Xác suất bị lỗ > 5%, lỗ > 10%, lỗ > 15% sau 1 tháng nắm giữ.

Mô hình toán học sử dụng (Dynamic GARCH(1,1) + Student-t + Biên độ trần/sàn TTCK VN):
    Ở mỗi phiên t = 1..21 trên từng đường đi (path):
        1. Lợi suất log trước biên độ:
               r_t = (mu_arith / 252 - 0.5 * sigma_t^2) + sigma_t * Z_t
           - `mu_arith` ước lượng từ lợi suất ĐƠN (simple return) rồi thu hẹp (shrunk drift)
             -> hiệu chỉnh Itô (-0.5 * sigma_t^2) chỉ áp dụng ĐÚNG 1 LẦN (không bị trừ đúp).
           - `Z_t` lấy từ phân phối Student-t (df = 6) chuẩn hóa phương sai = 1.
        2. Áp dụng biên độ giá trần/sàn thực tế của sàn Việt Nam:
               HOSE: ±7%  |  HNX: ±10%  |  UPCOM: ±15%
               r_simple = clip(exp(r_t) - 1, -limit, +limit)
               r_t_actual = ln(1 + r_simple)
        3. Cập nhật phương sai động theo GARCH(1,1) cho phiên kế tiếp t+1:
               sigma_{t+1}^2 = omega + alpha * (epsilon_t)^2 + beta * sigma_t^2
           -> Giữ trọn hiện tượng "biến động theo cụm" & đuôi dày trên khung 21 ngày
              (khắc phục hiệu ứng Định lý Giới hạn Trung tâm CLT khi dùng sigma cố định).
        4. Seed ngẫu nhiên cố định theo mã (`zlib.crc32(symbol)`) đảm bảo tái lập 100%.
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

# Biên độ dao động giá theo ngày của 3 sàn TTCK Việt Nam
EXCHANGE_DAILY_LIMITS: Dict[str, float] = {
    "HOSE": 0.07,
    "HNX": 0.10,
    "UPCOM": 0.15,
}


def _deterministic_seed(symbol: str, base_seed: int = 2026) -> int:
    """Tạo seed cố định từ mã cổ phiếu để mô phỏng tái lập (reproducible)."""
    return (base_seed + zlib.crc32(symbol.upper().encode("utf-8"))) % (2**32 - 1)


def run_monte_carlo_1m(
    symbol: str,
    ohlcv: pd.DataFrame,
    *,
    garch_params: Optional[Dict[str, Any]] = None,
    garch_forecast_vol_ann_pct: Optional[float] = None,
    exchange: Optional[str] = None,
    horizon_days: int = DEFAULT_HORIZON_DAYS,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    student_t_df: int = STUDENT_T_DF,
) -> Dict[str, Any]:
    """Chạy mô phỏng Monte Carlo vector hóa (`n_simulations` x `horizon_days`) bằng NumPy.

    Nếu truyền `garch_params` (kết quả từ `fit_and_forecast_garch11`), mô phỏng sẽ cập nhật
    phương sai GARCH(1,1) động theo từng bước trên mỗi path để giữ đuôi dày ở khung 1 tháng.
    """
    df = ohlcv.sort_values("date") if "date" in ohlcv.columns else ohlcv
    close = df["close"].astype(float)
    daily_limit = EXCHANGE_DAILY_LIMITS.get((exchange or "").upper())

    if len(close) < 30:
        return {
            "horizon_days": horizon_days,
            "n_simulations": n_simulations,
            "simulation_mode": "UNAVAILABLE",
            "shock_distribution": f"Student-t(df={student_t_df})",
            "daily_price_limit_pct": round(daily_limit * 100.0, 1) if daily_limit else None,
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

    # 1. Ước lượng drift số học (arithmetic drift) từ lợi suất ĐƠN 1 năm -> KHÔNG bị trừ đúp -0.5*sigma^2
    #    Thu hẹp 30% và kẹp trong [-10%, +12%]/năm để quản trị rủi ro thận trọng.
    simple_ret_1y = close.tail(TRADING_DAYS_PER_YEAR + 1).pct_change().dropna().to_numpy(dtype=np.float64)
    raw_mu_arith_ann = float(np.mean(simple_ret_1y) * TRADING_DAYS_PER_YEAR)
    shrunk_mu_ann = float(np.clip(raw_mu_arith_ann * 0.30, -0.10, 0.12))
    mu_daily_arith = shrunk_mu_ann / TRADING_DAYS_PER_YEAR

    log_ret_1y = np.diff(np.log(close.tail(TRADING_DAYS_PER_YEAR + 1).to_numpy(dtype=np.float64)))
    hist_vol_ann = float(np.std(log_ret_1y, ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))

    # 2. Sinh ma trận cú sốc Student-t chuẩn hóa phương sai = 1 kích thước (n_simulations, horizon_days)
    rng = np.random.default_rng(_deterministic_seed(symbol))
    raw_t = rng.standard_t(df=student_t_df, size=(n_simulations, horizon_days))
    unit_scale = np.sqrt((student_t_df - 2.0) / student_t_df)
    shocks = raw_t * unit_scale

    # 3. Chạy đường đi giá theo 2 chế độ:
    #    - Ưu tiên: GARCH(1,1) động theo từng bước (time-varying sigma_t)
    #    - Fallback: Constant-vol GBM nếu chưa có đủ tham số GARCH
    has_garch_dynamics = (
        garch_params is not None
        and garch_params.get("omega") is not None
        and garch_params.get("alpha") is not None
        and garch_params.get("beta") is not None
        and garch_params.get("forecast_1d_vol_ann_pct") is not None
        and garch_params["forecast_1d_vol_ann_pct"] > 0
    )

    total_log_returns = np.zeros(n_simulations, dtype=np.float64)

    if has_garch_dynamics:
        omega = float(garch_params["omega"])
        alpha = float(garch_params["alpha"])
        beta = float(garch_params["beta"])
        mu_garch_pct = float(garch_params.get("mu_daily_pct") or 0.0)
        init_vol_ann_pct = float(garch_params["forecast_1d_vol_ann_pct"])
        reported_vol_ann_pct = float(garch_params.get("forecast_21d_vol_ann_pct") or init_vol_ann_pct)

        # Phương sai ngày ban đầu theo đơn vị %^2 (khớp với đơn vị ước lượng MLE của garch.py)
        var_pct = np.full(n_simulations, (init_vol_ann_pct ** 2) / TRADING_DAYS_PER_YEAR, dtype=np.float64)
        max_var_pct = ((daily_limit * 100.0) ** 2 * 4.0) if daily_limit else 400.0

        for step in range(horizon_days):
            sigma_daily = np.sqrt(var_pct) / 100.0
            # Hiệu chỉnh Itô (-0.5 * sigma_t^2) áp dụng đúng 1 lần duy nhất
            r_log = (mu_daily_arith - 0.5 * (sigma_daily ** 2)) + sigma_daily * shocks[:, step]

            if daily_limit is not None:
                r_simple = np.clip(np.expm1(r_log), -daily_limit, daily_limit)
                r_log_actual = np.log1p(r_simple)
            else:
                r_log_actual = r_log

            total_log_returns += r_log_actual

            # Cập nhật phương sai GARCH(1,1) động cho phiên tiếp theo trên từng path
            eps_pct = (r_log_actual * 100.0) - mu_garch_pct
            var_pct = np.clip(omega + alpha * (eps_pct ** 2) + beta * var_pct, 1e-6, max_var_pct)

        simulation_mode = "DYNAMIC_GARCH_1_1_PATH"
        vol_source = "GARCH_1_1_DYNAMIC"
        input_vol_ann_pct = round(reported_vol_ann_pct, 2)
    else:
        if garch_forecast_vol_ann_pct is not None and garch_forecast_vol_ann_pct > 0:
            sigma_ann = garch_forecast_vol_ann_pct / 100.0
            vol_source = "GARCH_1_1_21D"
        else:
            sigma_ann = hist_vol_ann
            vol_source = "HISTORICAL_1Y"

        sigma_daily = sigma_ann / np.sqrt(TRADING_DAYS_PER_YEAR)
        mu_step = mu_daily_arith - 0.5 * (sigma_daily ** 2)
        daily_log_returns = mu_step + sigma_daily * shocks
        if daily_limit is not None:
            daily_log_returns = np.log1p(np.clip(np.expm1(daily_log_returns), -daily_limit, daily_limit))
        total_log_returns = np.sum(daily_log_returns, axis=1)
        simulation_mode = "CONSTANT_VOL_GBM"
        input_vol_ann_pct = round(sigma_ann * 100.0, 2)

    ending_returns = np.expm1(total_log_returns)

    # 4. Trích xuất các mốc phân vị, MC VaR 95%, MC CVaR 95% và xác suất lỗ
    p05, p10, p25, p50, p75, p90 = np.percentile(ending_returns, [5, 10, 25, 50, 75, 90])
    tail_5 = ending_returns[ending_returns <= p05]
    cvar_95 = float(np.mean(tail_5)) if len(tail_5) > 0 else float(p05)

    return {
        "horizon_days": horizon_days,
        "n_simulations": n_simulations,
        "simulation_mode": simulation_mode,
        "shock_distribution": f"Student-t(df={student_t_df})",
        "daily_price_limit_pct": round(daily_limit * 100.0, 1) if daily_limit else None,
        "vol_source": vol_source,
        "input_vol_ann_pct": input_vol_ann_pct,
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

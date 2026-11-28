"""Layer 3 — Polymorphic Economic & Monte Carlo Engine (5 Archetypes, 2,000 NumPy Paths).

Triết lý cốt lõi:
    - 100% tính toán bằng Python/NumPy (`numpy.random.default_rng(seed)`), KHÔNG dùng LLM tính nhẩm.
    - Mỗi khuôn mẫu (Archetype) chạy hàm kinh tế vi mô chuyên biệt để tìm chính xác:
      `prob_loss_pct`, `p05 / p50 / p90`, `mc_var_95_loss_vnd`, `mc_cvar_95_loss_vnd`,
      `effective_hourly_wage_p50_vnd` và bộ `breaking_points` đặc thù.
    - Ma trận Chi phí Cơ hội (`build_opportunity_cost_matrix`) đặt ý tưởng cạnh Làm thêm/Gia sư,
      Cổ phiếu cơ bản VN50 (`StockAdvisor`) và Vàng/Tiết kiệm (`GoldInfo`).
"""

from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List, Optional

import numpy as np

DEFAULT_N_SIMULATIONS = 2000
STUDENT_PART_TIME_HOURLY_VND = 30_000.0
VN50_EXPECTED_ANNUAL_RETURN = 0.10
VN50_MONTHLY_VAR95_RATIO = 0.085
GOLD_SAVINGS_ANNUAL_RETURN = 0.065
GOLD_SAVINGS_MONTHLY_VAR95_RATIO = 0.035


def _stable_seed(archetype: str, sub_category_id: str, capital_vnd: float, weekly_hours: float) -> int:
    raw = f"{archetype}|{sub_category_id}|{round(capital_vnd)}|{round(weekly_hours, 1)}"
    digest = hashlib.sha256(raw.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def _summarize_paths(
    net_profits: np.ndarray,
    *,
    n_simulations: int,
    horizon_months: int,
    weekly_hours: float,
    capital_vnd: float,
    locked_capital_vnd: float,
    is_passive: bool = False,
) -> Dict[str, Any]:
    prob_loss_pct = round(float(np.mean(net_profits < 0.0) * 100.0), 1)
    p05 = float(np.percentile(net_profits, 5))
    p50 = float(np.percentile(net_profits, 50))
    p90 = float(np.percentile(net_profits, 90))

    var_95_loss = max(0.0, -p05)
    tail = net_profits[net_profits <= p05]
    cvar_95_loss = max(0.0, -float(np.mean(tail))) if tail.size > 0 else var_95_loss

    # Cap extreme tail losses at actual capital at risk + modest operational overhang
    max_plausible_loss = max(capital_vnd * 1.25, locked_capital_vnd * 1.25, 0.0)
    if max_plausible_loss > 0:
        var_95_loss = min(var_95_loss, max_plausible_loss)
        cvar_95_loss = min(cvar_95_loss, max_plausible_loss)

    total_hours = max(weekly_hours, 1.0) * 4.33 * horizon_months
    if is_passive:
        effective_hourly_p50 = round(p50 / max(min(weekly_hours, 4.0) * 4.33 * horizon_months, 4.0))
    else:
        effective_hourly_p50 = round(p50 / total_hours)

    return {
        "n_simulations": int(n_simulations),
        "horizon_months": int(horizon_months),
        "prob_loss_pct": prob_loss_pct,
        "p05_net_profit_vnd": round(p05),
        "p50_net_profit_vnd": round(p50),
        "p90_net_profit_vnd": round(p90),
        "mc_var_95_loss_vnd": round(var_95_loss),
        "mc_cvar_95_loss_vnd": round(cvar_95_loss),
        "effective_hourly_wage_p50_vnd": int(effective_hourly_p50),
        "locked_capital_vnd": round(min(max(locked_capital_vnd, 0.0), max(capital_vnd, 0.0))),
    }


def simulate_inventory_resale(
    params: Dict[str, float],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Archetype 1: Bán lẻ có ôm hàng tồn kho (Shopee / TikTok Shop / KTX / 2hand)."""
    horizon_months = 3
    ranges = benchmark.get("benchmark_ranges") or {}
    sub_id = str(benchmark.get("sub_category_id") or "fashion_tiktok_shopee")
    rng = np.random.default_rng(
        seed if seed is not None else _stable_seed("INVENTORY_RESALE", sub_id, capital_vnd, weekly_hours)
    )

    unit_cost = max(float(params.get("unit_cost_vnd", ranges.get("unit_cost_p50_vnd", 70000))), 1000.0)
    user_price = max(float(params.get("expected_price_vnd", ranges.get("market_price_p50_vnd", 115000))), 1000.0)
    monthly_units = max(float(params.get("expected_monthly_units", ranges.get("expected_monthly_units_p50", 45))), 1.0)

    platform_fee = float(ranges.get("platform_fee_pct", 14.0)) / 100.0
    ads_take = float(ranges.get("affiliate_ads_take_rate_pct", 12.0)) / 100.0
    total_take_rate = min(0.65, platform_fee + ads_take)

    ret_p10 = float(ranges.get("return_and_fail_rate_pct_p10", 5.0)) / 100.0
    ret_p50 = float(ranges.get("return_and_fail_rate_pct_p50", 10.0)) / 100.0
    ret_p90 = float(ranges.get("return_and_fail_rate_pct_p90", 18.0)) / 100.0
    return_ship_cost = float(ranges.get("return_shipping_cost_vnd", 22000.0))

    dead_p10 = float(ranges.get("dead_stock_ratio_pct_p10", 8.0)) / 100.0
    dead_p50 = float(ranges.get("dead_stock_ratio_pct_p50", 20.0)) / 100.0
    dead_p90 = float(ranges.get("dead_stock_ratio_pct_p90", 38.0)) / 100.0
    liquidation_recovery = float(ranges.get("dead_stock_liquidation_recovery_pct", 45.0)) / 100.0

    market_p10 = float(ranges.get("market_price_p10_vnd", user_price * 0.65))
    market_p50 = float(ranges.get("market_price_p50_vnd", user_price))
    market_p90 = float(ranges.get("market_price_p90_vnd", user_price * 1.5))

    # Deterministic Unit Economics
    naive_gross = user_price - unit_cost
    expected_ret_drag = (ret_p50 / max(1.0 - ret_p50, 0.10)) * return_ship_cost
    real_net_per_unit = user_price * (1.0 - total_take_rate) - unit_cost - expected_ret_drag
    real_net_margin_pct = round((real_net_per_unit / user_price) * 100.0, 1)
    net_at_market_p50 = market_p50 * (1.0 - total_take_rate) - unit_cost - expected_ret_drag

    # Breaking Points
    min_viable_price = (unit_cost + expected_ret_drag) / max(1.0 - total_take_rate, 0.10)
    unit_contrib_before_return = user_price * (1.0 - total_take_rate) - unit_cost
    if unit_contrib_before_return > 0:
        max_tolerable_return_pct = round(
            min(95.0, (unit_contrib_before_return / (unit_contrib_before_return + return_ship_cost)) * 100.0),
            1,
        )
    else:
        max_tolerable_return_pct = 0.0

    # Inventory batch funded by capital (typical student puts ~75-90% capital into stock)
    stock_budget = max(capital_vnd * 0.85, unit_cost * 5.0)
    batch_units = min(stock_budget / unit_cost, max(monthly_units * 2.2, 10.0))
    expected_dead_loss = batch_units * dead_p50 * unit_cost * (1.0 - liquidation_recovery)
    if real_net_per_unit > 0:
        min_monthly_orders = int(math.ceil(expected_dead_loss / (horizon_months * real_net_per_unit)))
    else:
        min_monthly_orders = None

    # Monte Carlo 2,000 paths
    # Realized selling price experiences downward pressure if user prices above market P50
    if user_price > market_p50:
        price_center = 0.65 * user_price + 0.35 * market_p50
    else:
        price_center = user_price
    price_std = max((market_p90 - market_p10) * 0.14, user_price * 0.07)
    price_mc = np.clip(rng.normal(price_center, price_std, n_simulations), market_p10 * 0.80, market_p90 * 1.15)

    take_rate_mc = np.clip(rng.normal(total_take_rate, 0.025, n_simulations), 0.03, 0.55)
    ret_std = max((ret_p90 - ret_p10) / 2.56, 0.02)
    ret_rate_mc = np.clip(rng.normal(ret_p50, ret_std, n_simulations), 0.01, 0.45)

    dead_std = max((dead_p90 - dead_p10) / 2.56, 0.03)
    dead_rate_mc = np.clip(rng.normal(dead_p50, dead_std, n_simulations), 0.02, 0.70)

    # Demand penalized if user prices well above market P50
    price_elasticity = min(1.15, max(0.45, (market_p50 / user_price) ** 0.75))
    effective_monthly_demand = monthly_units * price_elasticity
    # Capital turnover cap (at most 2.5x inventory turnover per month for small student stock)
    max_monthly_capacity = max((stock_budget / unit_cost) * 2.5, monthly_units)
    demand_3m_mc = np.clip(
        rng.normal(effective_monthly_demand * horizon_months, effective_monthly_demand * 0.45 * math.sqrt(horizon_months), n_simulations),
        3.0,
        max_monthly_capacity * horizon_months,
    )

    completed_units_mc = demand_3m_mc * (1.0 - ret_rate_mc)
    returned_units_mc = demand_3m_mc * ret_rate_mc
    operating_profit_mc = (
        completed_units_mc * (price_mc * (1.0 - take_rate_mc) - unit_cost)
        - returned_units_mc * return_ship_cost
    )
    dead_stock_writeoff_mc = batch_units * dead_rate_mc * unit_cost * (1.0 - liquidation_recovery)
    net_profits = operating_profit_mc - dead_stock_writeoff_mc

    mc_summary = _summarize_paths(
        net_profits,
        n_simulations=n_simulations,
        horizon_months=horizon_months,
        weekly_hours=weekly_hours,
        capital_vnd=capital_vnd,
        locked_capital_vnd=batch_units * unit_cost,
    )

    return {
        "model_type": f"INVENTORY_RESALE_MONTE_CARLO_{n_simulations}",
        "horizon_months": horizon_months,
        "deterministic_unit_economics": {
            "at_user_price_vnd": round(user_price),
            "unit_cost_vnd": round(unit_cost),
            "naive_gross_profit_per_unit_vnd": round(naive_gross),
            "real_net_profit_per_unit_vnd": round(real_net_per_unit),
            "real_net_margin_pct": real_net_margin_pct,
            "at_market_p50_price_vnd": round(market_p50),
            "net_profit_at_market_p50_vnd": round(net_at_market_p50),
            "estimated_initial_batch_units": int(round(batch_units)),
        },
        "monte_carlo_summary": mc_summary,
        "breaking_points": {
            "min_viable_selling_price_vnd": round(min_viable_price),
            "max_tolerable_return_rate_pct": max_tolerable_return_pct,
            "min_monthly_orders_to_cover_deadstock": min_monthly_orders,
        },
    }


def simulate_creator_affiliate(
    params: Dict[str, float],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Archetype 2: TikTok/Shopee Affiliate, Dropship, POD, Xây kênh nội dung số."""
    horizon_months = 3
    ranges = benchmark.get("benchmark_ranges") or {}
    sub_id = str(benchmark.get("sub_category_id") or "tiktok_shopee_affiliate")
    rng = np.random.default_rng(
        seed if seed is not None else _stable_seed("CREATOR_AFFILIATE", sub_id, capital_vnd, weekly_hours)
    )

    videos_per_month = max(float(params.get("videos_per_month", ranges.get("videos_per_month_p50", 24))), 4.0)
    aov = max(float(params.get("avg_order_value_vnd", ranges.get("avg_order_value_p50_vnd", 145000))), 20000.0)
    monthly_prop_cost = max(float(params.get("monthly_prop_sample_cost_vnd", ranges.get("monthly_prop_sample_cost_vnd", 600000))), 0.0)

    views_p50 = max(float(ranges.get("views_per_video_p50", 1400)), 100.0)
    views_p90 = max(float(ranges.get("views_per_video_p90", 12000)), views_p50 * 2.0)
    ctr_p50 = float(ranges.get("ctr_pct_p50", 2.2)) / 100.0
    cr_p50 = float(ranges.get("conversion_rate_pct_p50", 1.6)) / 100.0
    comm_p50 = float(ranges.get("commission_rate_pct_p50", 8.0)) / 100.0
    order_cancel_rate = 0.12

    # Calibrate right-skewed Log-Normal for video views: median = views_p50, p90 = views_p90
    mu_log = math.log(views_p50)
    sigma_log = max(0.45, min(2.2, math.log(views_p90 / views_p50) / 1.28155))

    # Simulate (n_simulations, horizon_months)
    consistency = np.clip(rng.normal(0.90, 0.22, (n_simulations, horizon_months)), 0.35, 1.35)
    # New channels ramp slightly from month 1 -> month 3
    ramp = np.array([0.55, 0.85, 1.15])[None, :]
    monthly_videos = np.maximum(1.0, np.round(videos_per_month * consistency))

    # Approximate sum of lognormal video views per month via lognormal channel factor * video count
    avg_views_per_video = np.exp(rng.normal(mu_log, sigma_log * 0.72, (n_simulations, horizon_months))) * ramp
    avg_views_per_video = np.clip(avg_views_per_video, 80.0, 250_000.0)
    monthly_views = monthly_videos * avg_views_per_video

    ctr_mc = np.clip(rng.normal(ctr_p50, ctr_p50 * 0.38, (n_simulations, horizon_months)), 0.002, 0.12)
    cr_mc = np.clip(rng.normal(cr_p50, cr_p50 * 0.40, (n_simulations, horizon_months)), 0.002, 0.10)
    comm_mc = np.clip(rng.normal(comm_p50, comm_p50 * 0.18, (n_simulations, horizon_months)), 0.02, 0.30)

    monthly_commission = monthly_views * ctr_mc * cr_mc * aov * comm_mc * (1.0 - order_cancel_rate)
    # Cap total 3m out-of-pocket spend at student's stated capital
    effective_monthly_cost = min(monthly_prop_cost, capital_vnd / horizon_months)
    monthly_net = monthly_commission - effective_monthly_cost
    net_profits = np.sum(monthly_net, axis=1)

    # Zero/very-low income burn months (< 300k VND gross commission)
    low_income_months_per_path = np.sum(monthly_commission < 300_000.0, axis=1)
    expected_zero_burn_months = round(float(np.mean(low_income_months_per_path)), 1)
    prob_low_first_2m_pct = round(float(np.mean(np.sum(monthly_commission[:, :2], axis=1) < 500_000.0) * 100.0), 1)

    # Breaking points relative to student part-time job parity
    target_monthly_parttime = max(weekly_hours, 4.0) * 4.33 * STUDENT_PART_TIME_HOURLY_VND
    p50_monthly_views = videos_per_month * views_p50
    denom_cr = max(p50_monthly_views * ctr_p50 * aov * comm_p50 * (1.0 - order_cancel_rate), 1.0)
    min_cr_for_parity_pct = round(min(100.0, ((target_monthly_parttime + effective_monthly_cost) / denom_cr) * 100.0), 2)

    rev_per_view_p50 = ctr_p50 * cr_p50 * aov * comm_p50 * (1.0 - order_cancel_rate)
    min_monthly_views_parity = int(round((target_monthly_parttime + effective_monthly_cost) / max(rev_per_view_p50, 0.01)))

    mc_summary = _summarize_paths(
        net_profits,
        n_simulations=n_simulations,
        horizon_months=horizon_months,
        weekly_hours=weekly_hours,
        capital_vnd=capital_vnd,
        locked_capital_vnd=effective_monthly_cost * horizon_months,
    )

    return {
        "model_type": f"CREATOR_AFFILIATE_MONTE_CARLO_{n_simulations}",
        "horizon_months": horizon_months,
        "deterministic_unit_economics": {
            "videos_per_month": int(round(videos_per_month)),
            "median_views_per_video": int(round(views_p50)),
            "avg_order_value_vnd": round(aov),
            "commission_rate_pct": round(comm_p50 * 100.0, 1),
            "expected_commission_per_order_vnd": round(aov * comm_p50 * (1.0 - order_cancel_rate)),
            "monthly_prop_sample_cost_vnd": round(effective_monthly_cost),
        },
        "monte_carlo_summary": mc_summary,
        "breaking_points": {
            "expected_zero_or_low_income_months_in_3m": expected_zero_burn_months,
            "prob_low_income_first_2_months_pct": prob_low_first_2m_pct,
            "min_conversion_rate_pct_for_parttime_parity": min_cr_for_parity_pct,
            "min_monthly_views_for_parttime_parity": min_monthly_views_parity,
        },
    }


def simulate_micro_offline_fnb(
    params: Dict[str, float],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Archetype 3: Xe cà phê/nước mía vỉa hè, quán ăn sáng cổng trường, photobooth/sublease."""
    horizon_months = 3
    ranges = benchmark.get("benchmark_ranges") or {}
    sub_id = str(benchmark.get("sub_category_id") or "takeaway_coffee_tea_cart")
    rng = np.random.default_rng(
        seed if seed is not None else _stable_seed("MICRO_OFFLINE_FNB", sub_id, capital_vnd, weekly_hours)
    )

    unit_cost = max(float(params.get("unit_cost_vnd", ranges.get("unit_cost_p50_vnd", 7500))), 500.0)
    price = max(float(params.get("expected_price_vnd", ranges.get("market_price_p50_vnd", 18000))), 1000.0)
    daily_cust_p50 = max(float(params.get("expected_daily_customers", ranges.get("expected_daily_customers_p50", 38))), 1.0)
    monthly_rent = max(float(params.get("monthly_fixed_rent_vnd", ranges.get("monthly_fixed_rent_p50_vnd", 2000000))), 0.0)
    sunk_capex = max(float(params.get("sunk_equipment_capex_vnd", ranges.get("sunk_equipment_capex_p50_vnd", 9000000))), 0.0)

    active_days_p50 = float(ranges.get("active_selling_days_per_month_p50", 22))
    spoilage_p50 = float(ranges.get("daily_spoilage_pct_p50", 8.0)) / 100.0
    liq_loss_pct = float(ranges.get("equipment_liquidation_loss_pct", 70.0)) / 100.0
    cust_p10 = float(ranges.get("expected_daily_customers_p10", daily_cust_p50 * 0.45))
    cust_p90 = float(ranges.get("expected_daily_customers_p90", daily_cust_p50 * 1.9))

    unit_margin = price - unit_cost
    # 3-month amortized depreciation of sunk capex loss (if operated for 6 months -> 50% of liquidation loss in 3m)
    sunk_loss_full = sunk_capex * liq_loss_pct
    monthly_capex_amort = sunk_loss_full / 6.0

    # Daily breakeven cups/orders
    effective_margin_per_unit = unit_margin - unit_cost * spoilage_p50
    if effective_margin_per_unit > 0:
        daily_breakeven = (monthly_rent + monthly_capex_amort) / (max(active_days_p50, 1.0) * effective_margin_per_unit)
        min_daily_revenue = daily_breakeven * price
    else:
        daily_breakeven = None
        min_daily_revenue = None

    # Liquidation loss if student exits after 2 months under low-case traffic (P10)
    low_monthly_gross = max(0.0, active_days_p50 * 0.85 * cust_p10 * effective_margin_per_unit)
    exit_2m_operating_deficit = 2.0 * max(0.0, monthly_rent - low_monthly_gross)
    liquidation_loss_2m = sunk_loss_full + exit_2m_operating_deficit

    # Monte Carlo 2,000 paths across 3 months
    # Student hours constraint: if weekly_hours < 20, active selling days are modestly tighter
    hours_factor = min(1.05, max(0.60, weekly_hours / 22.0))
    days_mc = np.clip(
        rng.normal(active_days_p50 * hours_factor, 3.2, (n_simulations, horizon_months)),
        8.0,
        28.0,
    )
    cust_std = max((cust_p90 - cust_p10) / 2.56, daily_cust_p50 * 0.25)
    cust_mc = np.clip(
        rng.normal(daily_cust_p50, cust_std, (n_simulations, horizon_months)),
        2.0,
        cust_p90 * 1.35,
    )
    spoilage_mc = np.clip(
        rng.normal(spoilage_p50, max(spoilage_p50 * 0.4, 0.02), (n_simulations, horizon_months)),
        0.01,
        0.30,
    )
    # Occasional urban-order / weather shock month (12% chance of -35% traffic)
    shock_mc = np.where(rng.random((n_simulations, horizon_months)) < 0.12, 0.65, 1.0)

    monthly_gross = days_mc * (cust_mc * shock_mc * (price - unit_cost) - cust_mc * unit_cost * spoilage_mc)
    operating_3m = np.sum(monthly_gross - monthly_rent, axis=1)
    # If operating profit is weak/negative, liquidation loss of sunk equipment hits harder
    net_profits = operating_3m - np.where(operating_3m < 0.0, sunk_loss_full, sunk_loss_full * 0.50)

    mc_summary = _summarize_paths(
        net_profits,
        n_simulations=n_simulations,
        horizon_months=horizon_months,
        weekly_hours=weekly_hours,
        capital_vnd=capital_vnd,
        locked_capital_vnd=min(capital_vnd, sunk_capex + monthly_rent * 2.0),
    )

    return {
        "model_type": f"MICRO_OFFLINE_FNB_MONTE_CARLO_{n_simulations}",
        "horizon_months": horizon_months,
        "deterministic_unit_economics": {
            "expected_price_vnd": round(price),
            "unit_cost_vnd": round(unit_cost),
            "gross_margin_per_unit_vnd": round(unit_margin),
            "gross_margin_pct": round((unit_margin / price) * 100.0, 1),
            "monthly_fixed_rent_vnd": round(monthly_rent),
            "sunk_equipment_capex_vnd": round(sunk_capex),
            "expected_daily_customers": int(round(daily_cust_p50)),
        },
        "monte_carlo_summary": mc_summary,
        "breaking_points": {
            "daily_breakeven_cups_or_orders": round(daily_breakeven, 1) if daily_breakeven is not None else None,
            "min_daily_revenue_vnd": round(min_daily_revenue) if min_daily_revenue is not None else None,
            "liquidation_loss_if_exit_2m_vnd": round(liquidation_loss_2m),
        },
    }


def simulate_passive_pool_crypto(
    params: Dict[str, float],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Archetype 4: Góp vốn thụ động bạn bè/người thân, tự trade Crypto/Forex, hoặc Quỹ ETF VN30."""
    ranges = benchmark.get("benchmark_ranges") or {}
    sub_id = str(benchmark.get("sub_category_id") or "friends_family_shop_equity")
    horizon_months = int(ranges.get("horizon_months", 6))
    rng = np.random.default_rng(
        seed if seed is not None else _stable_seed("PASSIVE_POOL_CRYPTO", sub_id, capital_vnd, weekly_hours)
    )

    mu_m = float(params.get("expected_monthly_return_pct", ranges.get("expected_monthly_return_pct_p50", 1.5))) / 100.0
    sigma_m = float(ranges.get("monthly_return_volatility_pct", 8.5)) / 100.0
    haircut_prob = float(ranges.get("illiquidity_or_dispute_haircut_prob_pct", 15.0)) / 100.0
    haircut_sev = float(ranges.get("illiquidity_haircut_severity_pct", 45.0)) / 100.0
    risk_profile = str(ranges.get("risk_profile") or "ILLIQUID_PRIVATE_EQUITY")

    if sub_id == "crypto_forex_self_trade":
        # Heavy-tailed Student-t(df=5) scaled to sigma_m
        t_draws = rng.standard_t(df=5, size=(n_simulations, horizon_months)) * (sigma_m / math.sqrt(5.0 / 3.0))
        monthly_returns = np.clip(mu_m + t_draws, -0.75, 1.50)
    else:
        monthly_returns = np.clip(rng.normal(mu_m, sigma_m, (n_simulations, horizon_months)), -0.55, 0.60)

    wealth_paths = capital_vnd * np.cumprod(1.0 + monthly_returns, axis=1)
    ending_wealth = wealth_paths[:, -1]

    # Discrete illiquidity/dispute/platform-risk haircut event
    haircut_triggered = rng.random(n_simulations) < haircut_prob
    haircut_factor = np.where(haircut_triggered, 1.0 - haircut_sev, 1.0)
    final_wealth = ending_wealth * haircut_factor
    net_profits = final_wealth - capital_vnd

    # Max drawdown across paths
    running_peaks = np.maximum.accumulate(
        np.concatenate([np.full((n_simulations, 1), capital_vnd), wealth_paths], axis=1),
        axis=1,
    )[:, 1:]
    drawdowns = (running_peaks - wealth_paths) / np.maximum(running_peaks, 1.0)
    max_dd_p95_pct = round(float(np.percentile(np.max(drawdowns, axis=1), 95) * 100.0), 1)

    mc_summary = _summarize_paths(
        net_profits,
        n_simulations=n_simulations,
        horizon_months=horizon_months,
        weekly_hours=weekly_hours,
        capital_vnd=capital_vnd,
        locked_capital_vnd=capital_vnd if sub_id == "friends_family_shop_equity" else capital_vnd * 0.5,
        is_passive=True,
    )

    p50_monthly_profit = mc_summary["p50_net_profit_vnd"] / max(horizon_months, 1)
    if p50_monthly_profit > 0:
        recovery_months = round(capital_vnd / p50_monthly_profit, 1)
    else:
        recovery_months = None

    return {
        "model_type": f"PASSIVE_POOL_CRYPTO_MONTE_CARLO_{n_simulations}",
        "horizon_months": horizon_months,
        "deterministic_unit_economics": {
            "capital_committed_vnd": round(capital_vnd),
            "risk_profile": risk_profile,
            "expected_monthly_return_pct": round(mu_m * 100.0, 2),
            "monthly_volatility_pct": round(sigma_m * 100.0, 1),
            "illiquidity_or_dispute_risk_pct": round(haircut_prob * 100.0, 1),
        },
        "monte_carlo_summary": mc_summary,
        "breaking_points": {
            "var_95_drawdown_loss_vnd": mc_summary["mc_var_95_loss_vnd"],
            "max_drawdown_p95_pct": max_dd_p95_pct,
            "estimated_capital_recovery_months": recovery_months,
        },
    }


def simulate_tool_skill_invest(
    params: Dict[str, float],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Archetype 5: Mua máy ảnh chụp kỷ yếu / nâng cấp laptop freelance / khóa học nghề."""
    ranges = benchmark.get("benchmark_ranges") or {}
    sub_id = str(benchmark.get("sub_category_id") or "freelance_gear_equipment")
    horizon_months = int(ranges.get("horizon_months", 6))
    rng = np.random.default_rng(
        seed if seed is not None else _stable_seed("TOOL_SKILL_INVEST", sub_id, capital_vnd, weekly_hours)
    )

    jobs_p50 = max(float(params.get("jobs_per_month", ranges.get("jobs_per_month_p50", 4.0))), 0.5)
    job_fee = max(float(params.get("job_fee_vnd", ranges.get("job_fee_p50_vnd", 750000))), 50000.0)
    capex = max(float(params.get("sunk_equipment_capex_vnd", capital_vnd)), 0.0)

    var_cost = float(ranges.get("variable_cost_per_job_vnd", 120000))
    jobs_p10 = float(ranges.get("jobs_per_month_p10", jobs_p50 * 0.35))
    jobs_p90 = float(ranges.get("jobs_per_month_p90", jobs_p50 * 2.1))
    low_season = float(ranges.get("seasonality_low_factor", 0.55))
    peak_season = float(ranges.get("seasonality_peak_factor", 1.35))
    salvage_pct = float(ranges.get("resale_salvage_pct", 58.0)) / 100.0

    net_per_job = max(job_fee - var_cost, 1.0)
    # 6-month seasonal profile (newbie ramp in month 1-2, alternating low/peak)
    season_profile = np.array([0.45, 0.75, low_season, 1.0, peak_season, 0.90])[:horizon_months]
    avg_season = float(np.mean(season_profile))

    jobs_std = max((jobs_p90 - jobs_p10) / 2.56, jobs_p50 * 0.35)
    base_jobs_mc = np.clip(
        rng.normal(jobs_p50, jobs_std, (n_simulations, horizon_months)),
        0.0,
        jobs_p90 * 1.4,
    )
    hours_cap = max(1.0, weekly_hours * 4.33 / 6.0)  # ~6h per freelance gig incl. editing/commute
    monthly_jobs_mc = np.minimum(base_jobs_mc * season_profile[None, :], hours_cap)

    fee_mc = np.clip(rng.normal(job_fee, job_fee * 0.22, (n_simulations, horizon_months)), job_fee * 0.45, job_fee * 1.75)
    earnings_6m = np.sum(monthly_jobs_mc * np.maximum(fee_mc - var_cost, 0.0), axis=1)

    salvage_mc = capex * np.clip(rng.normal(salvage_pct, 0.08 if salvage_pct > 0 else 0.0, n_simulations), 0.0, 0.85)
    net_capital_burned = capex - salvage_mc
    net_profits = earnings_6m - net_capital_burned

    # Breaking points (cash payback on full upfront outlay, and economic payback net of salvage)
    cash_payback_jobs = int(math.ceil(capex / net_per_job)) if capex > 0 else 0
    economic_payback_jobs = int(math.ceil((capex * (1.0 - salvage_pct)) / net_per_job)) if capex > 0 else 0
    payback_months_p50 = round(cash_payback_jobs / max(jobs_p50 * avg_season, 0.2), 1)
    min_jobs_6m = round(cash_payback_jobs / max(horizon_months, 1), 1)

    mc_summary = _summarize_paths(
        net_profits,
        n_simulations=n_simulations,
        horizon_months=horizon_months,
        weekly_hours=weekly_hours,
        capital_vnd=capital_vnd,
        locked_capital_vnd=capex,
    )

    return {
        "model_type": f"TOOL_SKILL_INVEST_MONTE_CARLO_{n_simulations}",
        "horizon_months": horizon_months,
        "deterministic_unit_economics": {
            "upfront_outlay_vnd": round(capex),
            "estimated_resale_salvage_vnd": round(capex * salvage_pct),
            "net_sunk_cost_vnd": round(capex * (1.0 - salvage_pct)),
            "expected_job_fee_vnd": round(job_fee),
            "variable_cost_per_job_vnd": round(var_cost),
            "net_profit_per_job_vnd": round(net_per_job),
            "expected_jobs_per_month": round(jobs_p50, 1),
        },
        "monte_carlo_summary": mc_summary,
        "breaking_points": {
            "payback_jobs_count": cash_payback_jobs,
            "economic_payback_jobs_after_salvage": economic_payback_jobs,
            "payback_months_p50": payback_months_p50,
            "min_monthly_jobs_for_6m_payback": min_jobs_6m,
        },
    }


def run_polymorphic_simulation(
    archetype: str,
    params: Dict[str, float],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    n_simulations: int = DEFAULT_N_SIMULATIONS,
    seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Dispatch to the exact polymorphic economic & Monte Carlo simulator for the archetype."""
    dispatch = {
        "INVENTORY_RESALE": simulate_inventory_resale,
        "CREATOR_AFFILIATE": simulate_creator_affiliate,
        "MICRO_OFFLINE_FNB": simulate_micro_offline_fnb,
        "PASSIVE_POOL_CRYPTO": simulate_passive_pool_crypto,
        "TOOL_SKILL_INVEST": simulate_tool_skill_invest,
    }
    sim_fn = dispatch.get(archetype, simulate_inventory_resale)
    return sim_fn(
        params=params,
        benchmark=benchmark,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        n_simulations=n_simulations,
        seed=seed,
    )


def build_opportunity_cost_matrix(
    sim_result: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
    *,
    archetype: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Compare P50 monthly return and VaR 95% loss against Part-time job, VN50 Stock, and Gold/Savings."""
    mc = sim_result.get("monte_carlo_summary") or {}
    horizon = max(int(mc.get("horizon_months", sim_result.get("horizon_months", 3))), 1)
    p50_monthly = round(float(mc.get("p50_net_profit_vnd", 0.0)) / horizon)
    var95_loss = round(float(mc.get("mc_var_95_loss_vnd", 0.0)))

    monthly_hours = round(max(weekly_hours, 0.0) * 4.0)
    is_passive = archetype == "PASSIVE_POOL_CRYPTO"
    venture_hours = min(monthly_hours, 4) if is_passive else monthly_hours

    part_time_hours = monthly_hours if monthly_hours > 0 else 40
    part_time_monthly = round(part_time_hours * STUDENT_PART_TIME_HOURLY_VND)

    vn50_monthly_return = round(capital_vnd * (VN50_EXPECTED_ANNUAL_RETURN / 12.0))
    vn50_var95 = round(capital_vnd * VN50_MONTHLY_VAR95_RATIO)

    gold_monthly_return = round(capital_vnd * (GOLD_SAVINGS_ANNUAL_RETURN / 12.0))
    gold_var95 = round(capital_vnd * GOLD_SAVINGS_MONTHLY_VAR95_RATIO)

    return [
        {
            "option": "Phương án đang xét (Kịch bản trung vị P50)",
            "monthly_return_vnd": p50_monthly,
            "var_95_loss_vnd": var95_loss,
            "hours_per_month": venture_hours,
        },
        {
            "option": f"Làm thêm / Gia sư sinh viên ({part_time_hours}h/tháng @ 30k/h)",
            "monthly_return_vnd": part_time_monthly,
            "var_95_loss_vnd": 0,
            "hours_per_month": part_time_hours,
        },
        {
            "option": "Phân bổ vào Cổ phiếu cơ bản VN50 (StockAdvisor ~10%/năm)",
            "monthly_return_vnd": vn50_monthly_return,
            "var_95_loss_vnd": vn50_var95,
            "hours_per_month": 2,
        },
        {
            "option": "Giữ Vàng / Tiết kiệm kỳ hạn (GoldInfo ~6,5%/năm)",
            "monthly_return_vnd": gold_monthly_return,
            "var_95_loss_vnd": gold_var95,
            "hours_per_month": 1,
        },
    ]

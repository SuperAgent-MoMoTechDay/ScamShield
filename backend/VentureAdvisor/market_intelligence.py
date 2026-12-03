"""Layer 2 — Hybrid Market Intelligence (Tier 1 Curated Benchmarks + Conditional Tier 2 WebSearch).

Thiết kế hiệu năng & trung thực dữ liệu:
    - Tier 1 (`data/vn_venture_benchmarks.json`): Nguồn số học duy nhất cho phân phối P10/P50/P90,
      biểu phí sàn 2025-2026 và chi phí chìm -> 0% ảo giác số liệu.
    - Parameter Imputation: Ưu tiên `user_overrides` > `extracted_financial_slots` (Layer 1 LLM) > P50 Tier 1.
    - Tier 2 (`WebSearch`): Chính sách thông minh theo xác nhận của người dùng:
      * Mặc định CHỈ gọi `WebSearch.verify_company()` khi Layer 1 phát hiện có tên đối tác/công ty/thương hiệu
        cụ thể (`counterparty_name`) để giữ tổng latency ở mức tối ưu cho các ý tưởng tự làm.
      * Hỗ trợ cờ tùy chọn `enable_market_web_search=True` để quét thêm tín hiệu thoái trào/phốt ngành.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.web_search import WebSearch

logger = logging.getLogger("backend.VentureAdvisor.market_intelligence")

BENCHMARKS_PATH = Path(__file__).resolve().parent / "data" / "vn_venture_benchmarks.json"
DEFAULT_WEBSEARCH_TIMEOUT_S = 8.0


@lru_cache(maxsize=1)
def load_venture_benchmarks() -> Dict[str, Any]:
    return json.loads(BENCHMARKS_PATH.read_text(encoding="utf-8"))


def list_all_benchmarks() -> Dict[str, Any]:
    """Return full Tier 1 benchmark catalog grouped cleanly for GET /api/market/other/benchmarks."""
    data = load_venture_benchmarks()
    benchmarks = data.get("benchmarks") or {}
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for item in benchmarks.values():
        arch = item["archetype"]
        grouped.setdefault(arch, []).append(
            {
                "sub_category_id": item["sub_category_id"],
                "sub_category_label": item["sub_category_label"],
                "lifecycle_status": item["lifecycle_status"],
                "crowding_score": item["crowding_score"],
                "min_viable_capex_vnd": item["min_viable_capex_vnd"],
                "benchmark_ranges": item["benchmark_ranges"],
            }
        )
    return {
        "metadata": data.get("metadata") or {},
        "total_categories": len(benchmarks),
        "by_archetype": grouped,
    }


def get_category_benchmark(
    sub_category_id: Optional[str],
    archetype: str,
    *,
    allow_default_fallback: bool = True,
) -> Optional[Dict[str, Any]]:
    """Look up Tier 1 benchmark record for `(sub_category_id, archetype)`.

    Never forces `fashion_tiktok_shopee` when `sub_category_id == "unknown"` or
    when `allow_default_fallback=False`.
    """
    if isinstance(sub_category_id, str) and sub_category_id.strip().lower() == "unknown":
        return None

    data = load_venture_benchmarks()
    benchmarks: Dict[str, Dict[str, Any]] = data.get("benchmarks") or {}
    if sub_category_id and sub_category_id in benchmarks:
        record = benchmarks[sub_category_id]
        if record.get("archetype") == archetype:
            return record

    if not allow_default_fallback:
        return None

    defaults: Dict[str, str] = data.get("default_by_archetype") or {}
    default_id = defaults.get(archetype)
    if default_id and default_id in benchmarks:
        return benchmarks[default_id]

    for record in benchmarks.values():
        if record.get("archetype") == archetype:
            return record
    return next(iter(benchmarks.values()))


def _valid_positive_num(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(float(value)) and float(value) > 0:
        return float(value)
    return None


def _valid_non_negative_num(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and math.isfinite(float(value)) and float(value) >= 0:
        return float(value)
    return None


def _resolve_param(
    key: str,
    *,
    user_overrides: Dict[str, Any],
    extracted_slots: Dict[str, Any],
    default_value: float,
    default_desc: str,
    assumed_parameters: List[str],
    allow_zero: bool = False,
) -> float:
    validator = _valid_non_negative_num if allow_zero else _valid_positive_num
    ov = validator(user_overrides.get(key))
    if ov is not None:
        return ov
    sl = validator(extracted_slots.get(key))
    if sl is not None:
        return sl
    assumed_parameters.append(f"{key} ({default_desc})")
    return float(default_value)


def _format_vnd_short(amount: float) -> str:
    if amount >= 1_000_000:
        val = amount / 1_000_000.0
        return f"{val:.1f}tr ₫" if val % 1 else f"{int(val)}tr ₫"
    if amount >= 1_000:
        return f"{int(round(amount / 1_000.0))}k ₫"
    return f"{int(round(amount))} ₫"


def impute_missing_parameters(
    user_overrides: Optional[Dict[str, Any]],
    extracted_slots: Optional[Dict[str, Any]],
    benchmark: Dict[str, Any],
    capital_vnd: float,
    weekly_hours: float,
) -> Tuple[Dict[str, float], List[str]]:
    """Merge `user_overrides` > `extracted_slots` > Tier 1 P50 benchmark values transparently."""
    overrides = user_overrides if isinstance(user_overrides, dict) else {}
    slots = extracted_slots if isinstance(extracted_slots, dict) else {}
    ranges: Dict[str, Any] = benchmark.get("benchmark_ranges") or {}
    archetype = str(benchmark.get("archetype") or "INVENTORY_RESALE")
    assumed: List[str] = []
    params: Dict[str, float] = {}

    if archetype == "INVENTORY_RESALE":
        unit_cost_default = float(ranges.get("unit_cost_p50_vnd", 70000))
        price_default = float(ranges.get("market_price_p50_vnd", 115000))
        units_default = float(ranges.get("expected_monthly_units_p50", 45))

        params["unit_cost_vnd"] = _resolve_param(
            "unit_cost_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=unit_cost_default,
            default_desc=f"nội suy P50 = {_format_vnd_short(unit_cost_default)}/sp",
            assumed_parameters=assumed,
        )
        params["expected_price_vnd"] = _resolve_param(
            "expected_price_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=price_default,
            default_desc=f"nội suy P50 = {_format_vnd_short(price_default)}/sp",
            assumed_parameters=assumed,
        )
        params["expected_monthly_units"] = _resolve_param(
            "expected_monthly_units",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=units_default,
            default_desc=f"nội suy P50 = {int(round(units_default))} đơn/tháng",
            assumed_parameters=assumed,
        )

    elif archetype == "MICRO_OFFLINE_FNB":
        unit_cost_default = float(ranges.get("unit_cost_p50_vnd", 7500))
        price_default = float(ranges.get("market_price_p50_vnd", 18000))
        daily_cust_default = float(ranges.get("expected_daily_customers_p50", 38))
        rent_default = float(ranges.get("monthly_fixed_rent_p50_vnd", 2000000))
        capex_default = min(float(ranges.get("sunk_equipment_capex_p50_vnd", 9000000)), max(capital_vnd * 0.70, 500000.0))

        params["unit_cost_vnd"] = _resolve_param(
            "unit_cost_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=unit_cost_default,
            default_desc=f"nội suy P50 = {_format_vnd_short(unit_cost_default)}/ly-suất",
            assumed_parameters=assumed,
        )
        params["expected_price_vnd"] = _resolve_param(
            "expected_price_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=price_default,
            default_desc=f"nội suy P50 = {_format_vnd_short(price_default)}/ly-suất",
            assumed_parameters=assumed,
        )
        params["expected_daily_customers"] = _resolve_param(
            "expected_daily_customers",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=daily_cust_default,
            default_desc=f"nội suy P50 = {int(round(daily_cust_default))} khách/ngày",
            assumed_parameters=assumed,
        )
        params["monthly_fixed_rent_vnd"] = _resolve_param(
            "monthly_fixed_rent_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=rent_default,
            default_desc=f"nội suy P50 = {_format_vnd_short(rent_default)}/tháng",
            assumed_parameters=assumed,
            allow_zero=True,
        )
        params["sunk_equipment_capex_vnd"] = _resolve_param(
            "sunk_equipment_capex_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=capex_default,
            default_desc=f"nội suy = {_format_vnd_short(capex_default)} chi phí thiết bị chìm",
            assumed_parameters=assumed,
            allow_zero=True,
        )

    elif archetype == "CREATOR_AFFILIATE":
        # Scale expected videos gently with student weekly_hours
        base_videos = float(ranges.get("videos_per_month_p50", 24))
        scaled_videos = max(8.0, min(45.0, round(base_videos * (max(weekly_hours, 4.0) / 16.0))))
        aov_default = float(ranges.get("avg_order_value_p50_vnd", 145000))
        prop_default = min(float(ranges.get("monthly_prop_sample_cost_vnd", 600000)), max(capital_vnd / 3.0, 150000.0))

        params["videos_per_month"] = _resolve_param(
            "expected_monthly_units",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=scaled_videos,
            default_desc=f"nội suy theo quỹ giờ = {int(round(scaled_videos))} video/tháng",
            assumed_parameters=assumed,
        )
        params["avg_order_value_vnd"] = _resolve_param(
            "expected_price_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=aov_default,
            default_desc=f"nội suy P50 AOV = {_format_vnd_short(aov_default)}/đơn",
            assumed_parameters=assumed,
        )
        params["monthly_prop_sample_cost_vnd"] = _resolve_param(
            "unit_cost_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=prop_default,
            default_desc=f"nội suy chi phí mẫu/đạo cụ = {_format_vnd_short(prop_default)}/tháng",
            assumed_parameters=assumed,
            allow_zero=True,
        )

    elif archetype == "PASSIVE_POOL_CRYPTO":
        ret_default = float(ranges.get("expected_monthly_return_pct_p50", 1.5))
        params["expected_monthly_return_pct"] = _resolve_param(
            "promised_return_pct_per_month",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=ret_default,
            default_desc=f"nội suy P50 thị trường = {ret_default:.2f}%/tháng",
            assumed_parameters=assumed,
            allow_zero=True,
        )

    elif archetype == "TOOL_SKILL_INVEST":
        jobs_default = float(ranges.get("jobs_per_month_p50", 4.0))
        fee_default = float(ranges.get("job_fee_p50_vnd", 750000))
        capex_default = max(capital_vnd, 1_000_000.0)

        params["jobs_per_month"] = _resolve_param(
            "expected_monthly_units",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=jobs_default,
            default_desc=f"nội suy P50 = {jobs_default:.1f} job/tháng",
            assumed_parameters=assumed,
        )
        params["job_fee_vnd"] = _resolve_param(
            "expected_price_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=fee_default,
            default_desc=f"nội suy P50 đơn giá newbie = {_format_vnd_short(fee_default)}/job",
            assumed_parameters=assumed,
        )
        params["sunk_equipment_capex_vnd"] = _resolve_param(
            "sunk_equipment_capex_vnd",
            user_overrides=overrides,
            extracted_slots=slots,
            default_value=capex_default,
            default_desc=f"tính theo vốn đầu tư thiết bị/học phí = {_format_vnd_short(capex_default)}",
            assumed_parameters=assumed,
        )

    return params, assumed


async def fetch_live_market_signals(
    sub_category_label: Optional[str],
    counterparty_name: Optional[str],
    web_search: Optional[WebSearch],
    *,
    include_web_signals: bool = True,
    enable_market_web_search: bool = False,
    timeout_s: float = DEFAULT_WEBSEARCH_TIMEOUT_S,
) -> Dict[str, Any]:
    """Smart Conditional Tier 2 WebSearch.

    - By default (`include_web_signals=True, enable_market_web_search=False`), ONLY calls
      `WebSearch.verify_company()` when `counterparty_name` is present.
    - When `enable_market_web_search=True`, also runs a concise market-trend/scam-alert query in parallel.
    - Always falls back gracefully to Tier 1 on timeout or error.
    """
    counterparty_verification: Optional[Dict[str, Any]] = None
    live_market_summary: Optional[str] = None
    used_live_web = False

    if not include_web_signals or web_search is None:
        return {
            "data_tier_used": "TIER1_CURATED_BENCHMARK",
            "counterparty_verification": None,
            "live_market_summary": None,
        }

    tasks: Dict[str, Any] = {}
    if counterparty_name:
        tasks["verify"] = asyncio.wait_for(
            web_search.verify_company(company_name=counterparty_name),
            timeout=timeout_s,
        )

    if enable_market_web_search and sub_category_label:
        query = (
            f"Tại Việt Nam năm 2025-2026, hãy tóm tắt ngắn gọn trong 3 gạch đầu dòng các rủi ro mới nhất "
            f"(thoái trào, thanh lý, phí sàn/thuế mới hoặc cảnh báo lừa đảo) đối với mô hình sinh viên: "
            f"{sub_category_label}. Không bịa số liệu, trả lời bằng tiếng Việt súc tích."
        )
        tasks["market"] = asyncio.wait_for(
            web_search.search_query(query),
            timeout=timeout_s,
        )

    if not tasks:
        return {
            "data_tier_used": "TIER1_CURATED_BENCHMARK",
            "counterparty_verification": None,
            "live_market_summary": None,
        }

    keys = list(tasks.keys())
    results = await asyncio.gather(*(tasks[k] for k in keys), return_exceptions=True)

    for key, res in zip(keys, results):
        if isinstance(res, Exception):
            logger.warning("Tier 2 WebSearch task '%s' failed/timed out: %s", key, res)
            continue
        if key == "verify" and isinstance(res, dict):
            counterparty_verification = res
            used_live_web = True
        elif key == "market" and isinstance(res, str) and res.strip():
            live_market_summary = res.strip()[:1200]
            used_live_web = True

    tier_label = (
        "TIER1_CURATED_BENCHMARK + TIER2_LIVE_SIGNAL"
        if used_live_web
        else "TIER1_CURATED_BENCHMARK"
    )
    return {
        "data_tier_used": tier_label,
        "counterparty_verification": counterparty_verification,
        "live_market_summary": live_market_summary,
    }

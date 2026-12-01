"""Daily buy/sell history published by PNJ, normalized to VND per luong."""

import asyncio
import json
import os
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

HISTORY_URL = "https://edge-api.pnj.io/ecom-frontend/v1/get-gold-price-history"
PRODUCTS = {
    "sjc": ("Vàng miếng SJC", "TPHCM", "SJC"),
    "pnj-ring": ("Nhẫn trơn PNJ 9999", "Giá vàng nữ trang", "Nhẫn Trơn PNJ 999.9"),
}
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
CACHE_FILE = Path(__file__).resolve().parent / "data" / "pnj_history_cache.json"
TODAY_TTL_SECONDS = 1800
PAST_TTL_SECONDS = 6 * 3600
MAX_CACHED_DAYS = 820

_CACHE: dict[str, tuple[float, list[dict]]] = {}
_DISK_CACHE: dict[str, list[dict]] = {}
_DISK_LOADED = False
_LOCK = asyncio.Semaphore(8)


def _load_disk_cache() -> None:
    global _DISK_LOADED
    if _DISK_LOADED:
        return
    _DISK_LOADED = True
    if not CACHE_FILE.exists():
        return
    try:
        raw = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        days = raw.get("days") if isinstance(raw, dict) else None
        if isinstance(days, dict):
            for day, rows in days.items():
                if isinstance(day, str) and isinstance(rows, list) and rows:
                    _DISK_CACHE[day] = rows
    except (OSError, json.JSONDecodeError, ValueError):
        return


def _save_disk_cache() -> None:
    if not _DISK_CACHE:
        return
    try:
        sorted_days = sorted(_DISK_CACHE.keys())
        if len(sorted_days) > MAX_CACHED_DAYS:
            for old_day in sorted_days[:-MAX_CACHED_DAYS]:
                _DISK_CACHE.pop(old_day, None)
            sorted_days = sorted_days[-MAX_CACHED_DAYS:]
        payload = {
            "schema_version": 1,
            "updated_at": datetime.now(VN_TZ).isoformat(),
            "days": {day: _DISK_CACHE[day] for day in sorted_days},
        }
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = CACHE_FILE.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_path, CACHE_FILE)
    except OSError:
        # Read-only environment or disk permission limit: keep operating with RAM cache.
        return


def normalize_quotes(payload: dict, day: str) -> list[dict]:
    locations = payload["locations"]
    result = []
    for code, (_, location, name) in PRODUCTS.items():
        matches = [
            quote
            for area in locations if area["name"] == location
            for product in area["gold_type"] if product["name"] == name
            for quote in product["data"]
        ]
        if not matches:
            continue
        latest = max(matches, key=lambda row: datetime.strptime(row["updated_at"], "%d/%m/%Y %H:%M:%S"))
        observed = datetime.strptime(latest["updated_at"], "%d/%m/%Y %H:%M:%S")
        buy = int(Decimal(str(latest["gia_mua"]).replace(".", "")) * 1000)
        sell = int(Decimal(str(latest["gia_ban"]).replace(".", "")) * 1000)
        if observed.date().isoformat() != day or not 0 < buy <= sell:
            raise ValueError("Invalid PNJ daily quote")
        result.append({
            "product": code, "date": day, "buy": buy, "sell": sell,
            "quoted_at": observed.replace(tzinfo=VN_TZ).isoformat(),
        })
    return result


async def _daily_quotes(
    client: httpx.AsyncClient,
    day: str,
    today_iso: str,
) -> tuple[list[dict], bool]:
    """Fetch a single day's quotes using disk cache for settled past days and TTL for today.

    Returns (rows, updated_disk_flag).
    """
    is_today = day >= today_iso
    now = time.monotonic()

    if not is_today:
        disk_rows = _DISK_CACHE.get(day)
        if disk_rows:
            return disk_rows, False

    cached = _CACHE.get(day)
    if cached and now < cached[0]:
        return cached[1], False

    async with _LOCK:
        now = time.monotonic()
        cached = _CACHE.get(day)
        if cached and now < cached[0]:
            return cached[1], False

        try:
            response = await client.get(HISTORY_URL, params={"date": day.replace("-", "")})
            response.raise_for_status()
            rows = normalize_quotes(response.json(), day)
        except Exception:
            fallback = _DISK_CACHE.get(day)
            if fallback:
                return fallback, False
            raise

        ttl = TODAY_TTL_SECONDS if is_today else PAST_TTL_SECONDS
        if len(_CACHE) >= MAX_CACHED_DAYS:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[day] = (time.monotonic() + ttl, rows)

        updated_disk = False
        if rows and _DISK_CACHE.get(day) != rows:
            _DISK_CACHE[day] = rows
            updated_disk = True
        return rows, updated_disk


async def get_gold_history(product: str, days: int) -> dict:
    if product not in PRODUCTS:
        raise ValueError(f"Unsupported gold product: {product}")
    _load_disk_cache()
    today = datetime.now(VN_TZ).date()
    today_iso = today.isoformat()
    dates = [(today - timedelta(days=offset)).isoformat() for offset in range(days, -1, -1)]

    # Fast path: if every past day is on disk and today's RAM TTL is warm, avoid creating httpx client.
    need_fetch = any(
        (day >= today_iso and not (_CACHE.get(day) and time.monotonic() < _CACHE[day][0]))
        or (day < today_iso and day not in _DISK_CACHE and not (_CACHE.get(day) and time.monotonic() < _CACHE[day][0]))
        for day in dates
    )

    updated_any = False
    if not need_fetch:
        results: list[tuple[list[dict], bool] | BaseException] = [
            (_CACHE[day][1] if (day >= today_iso or day not in _DISK_CACHE) else _DISK_CACHE[day], False)
            for day in dates
        ]
    else:
        async with httpx.AsyncClient(timeout=15) as client:
            results = await asyncio.gather(
                *(_daily_quotes(client, day, today_iso) for day in dates),
                return_exceptions=True,
            )

    points: list[dict] = []
    failures = 0
    for result in results:
        if isinstance(result, BaseException):
            failures += 1
            continue
        rows, updated = result
        if updated:
            updated_any = True
        for row in rows:
            if row["product"] == product:
                points.append(row)

    if updated_any:
        _save_disk_cache()

    if len(points) < 2:
        raise ValueError("Chưa có đủ lịch sử giá cho khoảng thời gian này. Vui lòng thử lại.")
    return {
        "product": product,
        "name": PRODUCTS[product][0],
        "source": "PNJ",
        "source_url": "https://giavang.pnj.com.vn/",
        "currency": "VND",
        "weight_unit": "lượng",
        "points": points,
        "requested_start": dates[0],
        "requested_end": dates[-1],
        "missing_days": len(dates) - len(points),
        "failed_days": failures,
    }

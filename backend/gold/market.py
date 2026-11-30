"""Daily buy/sell history published by PNJ, normalized to VND per luong."""

import asyncio
import time
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx

HISTORY_URL = "https://edge-api.pnj.io/ecom-frontend/v1/get-gold-price-history"
PRODUCTS = {
    "sjc": ("Vàng miếng SJC", "TPHCM", "SJC"),
    "pnj-ring": ("Nhẫn trơn PNJ 9999", "Giá vàng nữ trang", "Nhẫn Trơn PNJ 999.9"),
}
_CACHE: dict[str, tuple[float, list[dict]]] = {}
_LOCK = asyncio.Semaphore(4)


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
            "quoted_at": observed.replace(tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
        })
    return result


async def _daily_quotes(client: httpx.AsyncClient, day: str) -> list[dict]:
    async with _LOCK:
        cached = _CACHE.get(day)
        if cached and time.monotonic() < cached[0]:
            return cached[1]
        response = await client.get(HISTORY_URL, params={"date": day.replace("-", "")})
        response.raise_for_status()
        rows = normalize_quotes(response.json(), day)
        if len(_CACHE) >= 800:
            _CACHE.pop(next(iter(_CACHE)))
        _CACHE[day] = (time.monotonic() + 3600, rows)
        return rows


async def get_gold_history(product: str, days: int) -> dict:
    today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    dates = [(today - timedelta(days=offset)).isoformat() for offset in range(days, -1, -1)]
    async with httpx.AsyncClient(timeout=15) as client:
        results = await asyncio.gather(
            *(_daily_quotes(client, day) for day in dates), return_exceptions=True
        )
    points = [
        row for result in results if isinstance(result, list)
        for row in result if row["product"] == product
    ]
    failures = sum(isinstance(result, Exception) for result in results)
    if len(points) < 2:
        raise ValueError("Chưa có đủ lịch sử giá cho khoảng thời gian này. Vui lòng thử lại.")
    return {
        "product": product, "name": PRODUCTS[product][0],
        "source": "PNJ", "source_url": "https://giavang.pnj.com.vn/",
        "currency": "VND", "weight_unit": "lượng", "points": points,
        "requested_start": dates[0], "requested_end": dates[-1],
        "missing_days": len(dates) - len(points), "failed_days": failures,
    }

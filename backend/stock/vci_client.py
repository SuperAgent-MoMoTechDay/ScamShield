"""Structured financial API client for Vietcap (VCI) with DNSE OHLCV fallback."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

ICT_TZ = timezone(timedelta(hours=7))

VCI_TRADING_BASE = "https://trading.vietcap.com.vn"
VCI_IQ_BASE = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
DNSE_OHLC_BASE = "https://services.entrade.com.vn/chart-api/v2/ohlcs"

_COMMON_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class StructuredMarketClient:
    """HTTP client fetching structured OHLCV & financial statements from Vietcap (VCI)."""

    def __init__(
        self,
        timeout: float = 20.0,
        max_retries: int = 3,
        request_delay_s: float = 0.12,
    ) -> None:
        self.max_retries = max_retries
        self.request_delay_s = request_delay_s
        self._vci_trading_headers = {
            "User-Agent": _COMMON_UA,
            "Accept": "application/json, text/plain, */*",
            "Referer": "https://trading.vietcap.com.vn/",
            "Origin": "https://trading.vietcap.com.vn",
            "Content-Type": "application/json",
        }
        self._vci_iq_headers = {
            "User-Agent": _COMMON_UA,
            "Accept": "application/json",
            "Referer": "https://iq.vietcap.com.vn/",
            "Origin": "https://iq.vietcap.com.vn",
        }
        self._client = httpx.Client(timeout=timeout, follow_redirects=True)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "StructuredMarketClient":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def _request_json(
        self,
        method: str,
        url: str,
        *,
        headers: Dict[str, str],
        json_body: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Any:
        last_err: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                if self.request_delay_s > 0:
                    time.sleep(self.request_delay_s)
                resp = self._client.request(
                    method,
                    url,
                    headers=headers,
                    json=json_body,
                    params=params,
                )
                resp.raise_for_status()
                return resp.json()
            except Exception as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(0.8 * attempt)
        raise RuntimeError(f"Request failed after {self.max_retries} attempts: {url} ({last_err})")

    def fetch_ohlcv(
        self,
        symbol: str,
        *,
        count_back: int = 800,
        include_intraday: bool = False,
    ) -> List[Dict[str, Any]]:
        """Fetch daily adjusted OHLCV bars from VCI Trading API (with DNSE fallback).

        Returns a list of dicts sorted ascending by `date` (`YYYY-MM-DD`):
        `[{"symbol", "date", "open", "high", "low", "close", "volume"}, ...]`.
        """
        now_ict = datetime.now(ICT_TZ)
        to_ts = int(now_ict.timestamp())

        rows = self._fetch_ohlcv_vci(symbol, to_ts=to_ts, count_back=count_back)
        if not rows:
            rows = self._fetch_ohlcv_dnse(symbol, years=3)

        # Exclude partial intraday session if Vietnam market is still open (before 15:05 ICT).
        if not include_intraday and now_ict.hour < 15:
            today_str = now_ict.strftime("%Y-%m-%d")
            rows = [r for r in rows if r["date"] != today_str]

        # Deduplicate by date keeping last entry and sort ascending.
        by_date = {r["date"]: r for r in rows}
        return [by_date[d] for d in sorted(by_date)]

    def _fetch_ohlcv_vci(
        self,
        symbol: str,
        *,
        to_ts: int,
        count_back: int,
    ) -> List[Dict[str, Any]]:
        payload = {
            "timeFrame": "ONE_DAY",
            "symbols": [symbol],
            "to": to_ts,
            "countBack": count_back,
        }
        data = self._request_json(
            "POST",
            f"{VCI_TRADING_BASE}/api/chart/OHLCChart/gap-chart",
            headers=self._vci_trading_headers,
            json_body=payload,
        )
        if not isinstance(data, list) or not data:
            return []
        series = data[0]
        timestamps = series.get("t") or []
        opens = series.get("o") or []
        highs = series.get("h") or []
        lows = series.get("l") or []
        closes = series.get("c") or []
        volumes = series.get("v") or []
        n = min(len(timestamps), len(opens), len(highs), len(lows), len(closes), len(volumes))

        rows: List[Dict[str, Any]] = []
        for i in range(n):
            dt_str = datetime.fromtimestamp(int(timestamps[i]), tz=ICT_TZ).strftime("%Y-%m-%d")
            o, h, l, c = float(opens[i]), float(highs[i]), float(lows[i]), float(closes[i])
            v = int(round(float(volumes[i])))
            if c <= 0:
                continue
            hi = max(o, h, l, c)
            lo = min(o, h, l, c)
            rows.append(
                {
                    "symbol": symbol,
                    "date": dt_str,
                    "open": round(o, 2),
                    "high": round(hi, 2),
                    "low": round(lo, 2),
                    "close": round(c, 2),
                    "volume": max(v, 0),
                }
            )
        return rows

    def _fetch_ohlcv_dnse(self, symbol: str, *, years: int = 3) -> List[Dict[str, Any]]:
        now_ict = datetime.now(ICT_TZ)
        from_ts = int((now_ict - timedelta(days=365 * years + 45)).timestamp())
        to_ts = int((now_ict + timedelta(days=1)).timestamp())
        kind = "index" if symbol == "VNINDEX" else "stock"
        scale = 1.0 if symbol == "VNINDEX" else 1000.0  # DNSE quotes stocks in thousand VND
        data = self._request_json(
            "GET",
            f"{DNSE_OHLC_BASE}/{kind}",
            headers={"User-Agent": _COMMON_UA, "Accept": "application/json"},
            params={"from": from_ts, "to": to_ts, "symbol": symbol, "resolution": "1D"},
        )
        timestamps = data.get("t") or []
        opens = data.get("o") or []
        highs = data.get("h") or []
        lows = data.get("l") or []
        closes = data.get("c") or []
        volumes = data.get("v") or []
        n = min(len(timestamps), len(opens), len(highs), len(lows), len(closes), len(volumes))

        rows: List[Dict[str, Any]] = []
        for i in range(n):
            dt_str = datetime.fromtimestamp(int(timestamps[i]), tz=ICT_TZ).strftime("%Y-%m-%d")
            o = float(opens[i]) * scale
            h = float(highs[i]) * scale
            l = float(lows[i]) * scale
            c = float(closes[i]) * scale
            if c <= 0:
                continue
            rows.append(
                {
                    "symbol": symbol,
                    "date": dt_str,
                    "open": round(o, 2),
                    "high": round(max(o, h, l, c), 2),
                    "low": round(min(o, h, l, c), 2),
                    "close": round(c, 2),
                    "volume": max(int(round(float(volumes[i]))), 0),
                }
            )
        return rows

    def fetch_company_overview(self, symbol: str) -> Dict[str, Any]:
        payload = self._request_json(
            "GET",
            f"{VCI_IQ_BASE}/company/{symbol}",
            headers=self._vci_iq_headers,
        )
        return payload.get("data") or {}

    def fetch_statistics_financial(self, symbol: str) -> List[Dict[str, Any]]:
        payload = self._request_json(
            "GET",
            f"{VCI_IQ_BASE}/company/{symbol}/statistics-financial",
            headers=self._vci_iq_headers,
        )
        return payload.get("data") or []

    def fetch_financial_statement(self, symbol: str, section: str) -> Dict[str, List[Dict[str, Any]]]:
        """Fetch INCOME_STATEMENT, BALANCE_SHEET, or CASH_FLOW."""
        payload = self._request_json(
            "GET",
            f"{VCI_IQ_BASE}/company/{symbol}/financial-statement",
            headers=self._vci_iq_headers,
            params={"section": section},
        )
        return payload.get("data") or {"years": [], "quarters": []}

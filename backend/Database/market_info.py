import asyncio
import os
import re
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import httpx

from backend.DataContract.data_contracts import GoldInfo, StockInfo
from backend.web_search import WebSearch

from .user_account import FirebaseError

VIETNAM_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")


class MarketInfo:
    def __init__(
        self,
        project_id: str | None = None,
        search: WebSearch | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.project_id = project_id or os.getenv("FIREBASE_PROJECT_ID")
        if not self.project_id:
            raise ValueError("Missing FIREBASE_PROJECT_ID")
        self.search = search
        self.timeout = timeout
        self.credentials = None
        self.documents_url = (
            "https://firestore.googleapis.com/v1/projects/"
            f"{self.project_id}/databases/(default)/documents"
        )

    async def _headers(self, method: str, url: str) -> dict:
        # IAM credentials keep shared market data writable only by the backend.
        try:
            import google.auth
            from google.auth.transport.requests import Request
        except ImportError:
            raise FirebaseError("Install backend requirements: google-auth[requests] is required") from None

        def authorize():
            if self.credentials is None:
                self.credentials, _ = google.auth.default(
                    scopes=["https://www.googleapis.com/auth/datastore"]
                )
            headers = {}
            self.credentials.before_request(Request(), method, url, headers)
            return headers

        try:
            return await asyncio.to_thread(authorize)
        except google.auth.exceptions.GoogleAuthError:
            raise FirebaseError(
                "Backend Google credentials unavailable; configure Application Default "
                "Credentials with Firestore access for this project"
            ) from None

    async def _request(self, client: httpx.AsyncClient, method: str, url: str, **kwargs) -> httpx.Response:
        headers = await self._headers(method, url)
        try:
            return await client.request(method, url, headers=headers, **kwargs)
        except httpx.RequestError:
            raise FirebaseError("Firestore request failed; check connectivity") from None

    @staticmethod
    def _check_response(response: httpx.Response) -> dict:
        data = response.json()
        if response.is_error:
            raise FirebaseError(data.get("error", {}).get("message", "Firestore request failed"))
        return data

    async def _get_or_fetch(
        self,
        collection: str,
        document_id: str,
        day: date,
        stock_name: str | None = None,
        exchange: str | None = None,
    ) -> dict:
        url = f"{self.documents_url}/{collection}/{document_id}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await self._request(client, "GET", url)
            if response.status_code != 404:
                return self._check_response(response)["fields"]

            search = self.search or WebSearch()
            if stock_name is None:
                content = await search.search()
                info_field = "gold_info"
            else:
                content = await search.search_with_input(f"{exchange}:{stock_name}")
                info_field = "stock_info"
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Search returned empty market information; nothing was saved")

            fields = {
                info_field: {"stringValue": content},
                "date": {"stringValue": day.isoformat()},
                "updated_at": {"timestampValue": datetime.now(timezone.utc).isoformat()},
            }
            if stock_name is not None:
                fields["stock_name"] = {"stringValue": stock_name}

            response = await self._request(
                client,
                "POST",
                f"{self.documents_url}/{collection}",
                params={"documentId": document_id},
                json={"fields": fields},
            )
            if response.status_code == 409:
                # Another request filled this day's cache first. Preserve its result.
                response = await self._request(client, "GET", url)
            return self._check_response(response)["fields"]

    @staticmethod
    def _validate_stock_and_exchange(stock_name: str, exchange: str) -> tuple[str, str]:
        clean_stock = stock_name.strip().upper()
        clean_exchange = exchange.strip().upper()
        if not all(re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,29}", value) for value in (clean_stock, clean_exchange)):
            raise ValueError("Invalid stock symbol or exchange")
        return clean_stock, clean_exchange

    async def get_cached_stock_info(
        self,
        stock_name: str,
        exchange: str = "HOSE",
        *,
        day: date | None = None,
    ) -> StockInfo | None:
        """Read today's cached StockInfo from Firestore without triggering WebSearch."""
        clean_stock, clean_exchange = self._validate_stock_and_exchange(stock_name, exchange)
        target_day = day or datetime.now(VIETNAM_TIMEZONE).date()
        document_id = f"{clean_exchange}_{clean_stock}_{target_day.isoformat()}"
        url = f"{self.documents_url}/StockInfo/{document_id}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await self._request(client, "GET", url)
            if response.status_code == 404:
                return None
            fields = self._check_response(response)["fields"]
        return StockInfo(
            stock_name=fields["stock_name"]["stringValue"],
            stock_info=fields["stock_info"]["stringValue"],
            date=date.fromisoformat(fields["date"]["stringValue"]),
        )

    async def save_stock_info(
        self,
        stock_name: str,
        stock_info: str,
        exchange: str = "HOSE",
        *,
        day: date | None = None,
    ) -> StockInfo:
        """Persist today's StockInfo into Firestore (safe on 409 concurrent insert)."""
        clean_stock, clean_exchange = self._validate_stock_and_exchange(stock_name, exchange)
        if not isinstance(stock_info, str) or not stock_info.strip():
            raise ValueError("Search returned empty market information; nothing was saved")
        target_day = day or datetime.now(VIETNAM_TIMEZONE).date()
        document_id = f"{clean_exchange}_{clean_stock}_{target_day.isoformat()}"
        url = f"{self.documents_url}/StockInfo/{document_id}"
        fields = {
            "stock_name": {"stringValue": clean_stock},
            "stock_info": {"stringValue": stock_info},
            "date": {"stringValue": target_day.isoformat()},
            "updated_at": {"timestampValue": datetime.now(timezone.utc).isoformat()},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await self._request(
                client,
                "POST",
                f"{self.documents_url}/StockInfo",
                params={"documentId": document_id},
                json={"fields": fields},
            )
            if response.status_code == 409:
                response = await self._request(client, "GET", url)
            saved = self._check_response(response)["fields"]
        return StockInfo(
            stock_name=saved["stock_name"]["stringValue"],
            stock_info=saved["stock_info"]["stringValue"],
            date=date.fromisoformat(saved["date"]["stringValue"]),
        )

    async def get_stock_info(self, stock_name: str, exchange: str = "HOSE") -> StockInfo:
        stock_name, exchange = self._validate_stock_and_exchange(stock_name, exchange)
        day = datetime.now(VIETNAM_TIMEZONE).date()
        fields = await self._get_or_fetch(
            "StockInfo", f"{exchange}_{stock_name}_{day.isoformat()}", day, stock_name, exchange
        )
        return StockInfo(
            stock_name=fields["stock_name"]["stringValue"],
            stock_info=fields["stock_info"]["stringValue"],
            date=date.fromisoformat(fields["date"]["stringValue"]),
        )

    async def get_gold_info(self) -> GoldInfo:
        day = datetime.now(VIETNAM_TIMEZONE).date()
        fields = await self._get_or_fetch("GoldInfo", day.isoformat(), day)
        return GoldInfo(gold_info=fields["gold_info"]["stringValue"])

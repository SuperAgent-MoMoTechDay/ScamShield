"""User-scoped VentureAdvisor history accessed with Firebase ID tokens."""

import re
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import uuid4

import httpx

from .user_account import FirebaseError, UserAccount


class VentureConversations:
    def __init__(self, accounts: UserAccount) -> None:
        self.accounts = accounts

    async def _collection_url(self, client: httpx.AsyncClient, id_token: str) -> str:
        if not id_token.strip():
            raise FirebaseError("INVALID_ID_TOKEN")
        uid = await self.accounts._lookup_uid(client, id_token)
        return f"{self.accounts.documents_url}/{quote(uid, safe='')}/VentureConversations"

    @staticmethod
    def _document_id(value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
            raise ValueError("Invalid document ID")
        return value

    @classmethod
    def _decode_value(cls, value: dict):
        if "integerValue" in value:
            return int(value["integerValue"])
        if "mapValue" in value:
            return {
                key: cls._decode_value(item)
                for key, item in value["mapValue"].get("fields", {}).items()
            }
        if "arrayValue" in value:
            return [cls._decode_value(item) for item in value["arrayValue"].get("values", [])]
        for key in ("stringValue", "timestampValue", "doubleValue", "booleanValue", "nullValue"):
            if key in value:
                return value[key]
        raise FirebaseError("Unsupported Firestore history field type")

    @classmethod
    def _decode_document(cls, document: dict) -> dict:
        return {
            **{key: cls._decode_value(value) for key, value in document.get("fields", {}).items()},
            "id": document["name"].rsplit("/", 1)[-1],
        }

    async def create_conversation(self, id_token: str, title: str) -> dict:
        title = title.strip()
        if not 1 <= len(title) <= 200:
            raise ValueError("Title must contain 1 to 200 characters")
        timestamp = datetime.now(timezone.utc).isoformat()
        fields = {
            "title": {"stringValue": title},
            "created_at": {"timestampValue": timestamp},
            "updated_at": {"timestampValue": timestamp},
            "last_message_preview": {"stringValue": ""},
            "latest_analysis_id": {"nullValue": None},
            "active_analysis_id": {"nullValue": None},
            "archived": {"booleanValue": False},
            "schema_version": {"integerValue": "1"},
        }
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            url = await self._collection_url(client, id_token)
            document = await self.accounts._request(
                client, "POST", url,
                params={"documentId": uuid4().hex},
                headers={"Authorization": f"Bearer {id_token}"},
                json={"fields": fields},
            )
        return self._decode_document(document)

    async def _list_documents(
        self, client: httpx.AsyncClient, url: str, id_token: str,
        *, limit: int, page_token: str | None, order_by: str,
    ) -> dict:
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100")
        params = {"pageSize": limit, "orderBy": order_by}
        if page_token:
            params["pageToken"] = page_token
        data = await self.accounts._request(
            client, "GET", url, params=params,
            headers={"Authorization": f"Bearer {id_token}"},
        )
        return {
            "items": [self._decode_document(item) for item in data.get("documents", [])],
            "next_page_token": data.get("nextPageToken") or None,
        }

    async def list_conversations(
        self, id_token: str, *, limit: int = 20, page_token: str | None = None,
    ) -> dict:
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            url = await self._collection_url(client, id_token)
            return await self._list_documents(
                client, url, id_token, limit=limit, page_token=page_token,
                order_by="updated_at desc, __name__ desc",
            )

    async def list_messages(
        self, id_token: str, conversation_id: str,
        *, limit: int = 20, page_token: str | None = None,
    ) -> dict:
        conversation_id = self._document_id(conversation_id)
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            collection = await self._collection_url(client, id_token)
            url = f"{collection}/{conversation_id}"
            # An absent parent must return 404 rather than an empty history.
            await self.accounts._request(
                client, "GET", url, headers={"Authorization": f"Bearer {id_token}"},
            )
            return await self._list_documents(
                client, f"{url}/Messages", id_token, limit=limit, page_token=page_token,
                order_by="created_at asc, __name__ asc",
            )

    async def get_analysis(
        self, id_token: str, conversation_id: str, analysis_id: str,
    ) -> dict:
        conversation_id = self._document_id(conversation_id)
        analysis_id = self._document_id(analysis_id)
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            collection = await self._collection_url(client, id_token)
            url = f"{collection}/{conversation_id}"
            headers = {"Authorization": f"Bearer {id_token}"}
            await self.accounts._request(client, "GET", url, headers=headers)
            document = await self.accounts._request(
                client, "GET", f"{url}/Analyses/{analysis_id}", headers=headers,
            )
        return self._decode_document(document)

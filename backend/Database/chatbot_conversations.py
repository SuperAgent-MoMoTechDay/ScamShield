"""User-scoped Chatbot history accessed with Firebase ID tokens + IAM backend writes."""

from __future__ import annotations

import asyncio
import copy
import json
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from .user_account import FirebaseError, UserAccount

MAX_SNAPSHOT_BYTES = 180_000


class ChatbotConversations:
    def __init__(self, accounts: UserAccount) -> None:
        self.accounts = accounts
        self._iam_credentials = None

    async def _lookup_uid(self, client: httpx.AsyncClient, id_token: str) -> str:
        if not id_token.strip():
            raise FirebaseError("INVALID_ID_TOKEN")
        return await self.accounts._lookup_uid(client, id_token)

    async def _collection_url(self, client: httpx.AsyncClient, id_token: str) -> str:
        uid = await self._lookup_uid(client, id_token)
        return f"{self.accounts.documents_url}/{quote(uid, safe='')}/ChatbotConversations"

    async def _iam_headers(self, method: str, url: str) -> dict[str, str]:
        try:
            import google.auth
            from google.auth.transport.requests import Request
        except ImportError:
            raise FirebaseError(
                "Install backend requirements: google-auth[requests] is required"
            ) from None

        def authorize() -> dict[str, str]:
            if self._iam_credentials is None:
                self._iam_credentials, _ = google.auth.default(
                    scopes=["https://www.googleapis.com/auth/datastore"]
                )
            headers: dict[str, str] = {}
            self._iam_credentials.before_request(Request(), method, url, headers)
            return headers

        try:
            return await asyncio.to_thread(authorize)
        except google.auth.exceptions.GoogleAuthError:
            raise FirebaseError(
                "Backend Google credentials unavailable; configure Application Default "
                "Credentials with Firestore access for this project"
            ) from None

    async def _iam_request(
        self, client: httpx.AsyncClient, method: str, url: str, **kwargs
    ) -> dict:
        headers = await self._iam_headers(method, url)
        extra_headers = kwargs.pop("headers", None)
        if extra_headers:
            headers = {**headers, **extra_headers}
        return await self.accounts._request(client, method, url, headers=headers, **kwargs)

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
    def _encode_value(cls, value: Any) -> dict:
        if value is None:
            return {"nullValue": None}
        if isinstance(value, bool):
            return {"booleanValue": value}
        if isinstance(value, int):
            return {"integerValue": str(value)}
        if isinstance(value, float):
            if not math.isfinite(value):
                return {"nullValue": None}
            return {"doubleValue": value}
        if isinstance(value, datetime):
            utc_value = (
                value.replace(tzinfo=timezone.utc)
                if value.tzinfo is None
                else value.astimezone(timezone.utc)
            )
            return {"timestampValue": utc_value.isoformat()}
        if isinstance(value, str):
            return {"stringValue": value}
        if isinstance(value, (list, tuple)):
            encoded_items = []
            for item in value:
                if isinstance(item, (list, tuple)):
                    encoded_items.append(
                        cls._encode_value({f"v{idx}": elem for idx, elem in enumerate(item)})
                    )
                else:
                    encoded_items.append(cls._encode_value(item))
            return {"arrayValue": {"values": encoded_items}}
        if isinstance(value, dict):
            return {
                "mapValue": {
                    "fields": {str(k): cls._encode_value(v) for k, v in value.items()}
                }
            }
        return {"stringValue": str(value)}

    @classmethod
    def _encode_fields(cls, mapping: dict[str, Any]) -> dict[str, dict]:
        return {str(key): cls._encode_value(val) for key, val in mapping.items()}

    @classmethod
    def _decode_document(cls, document: dict) -> dict:
        return {
            **{key: cls._decode_value(value) for key, value in document.get("fields", {}).items()},
            "id": document["name"].rsplit("/", 1)[-1],
        }

    @staticmethod
    def build_conversation_title(
        user_message: str,
        *,
        context_title: str | None = None,
        fallback_title: str | None = None,
    ) -> str:
        if fallback_title and fallback_title.strip():
            return " ".join(fallback_title.strip().split())[:200]
        if context_title and context_title.strip():
            return " ".join(f"Hỏi AI — {context_title.strip()}".split())[:200]
        compact = " ".join(user_message.strip().split())
        if not compact:
            return "Cuộc trò chuyện AI mới"
        return (compact[:90] + ("..." if len(compact) > 90 else ""))[:200]

    @staticmethod
    def _sanitize_context_snapshot(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
        if not isinstance(snapshot, dict):
            return None
        candidate = copy.deepcopy(snapshot)
        try:
            raw_size = len(json.dumps(candidate, ensure_ascii=False).encode("utf-8"))
        except (TypeError, ValueError):
            return None
        if raw_size <= MAX_SNAPSHOT_BYTES:
            return candidate
        # If the snapshot is unusually large, keep a compact summary map so Firestore write succeeds.
        compact: dict[str, Any] = {}
        for key in ("verdict", "risk_score", "risk", "document", "verification_checklist", "summary"):
            if key in candidate:
                compact[key] = candidate[key]
        try:
            if len(json.dumps(compact, ensure_ascii=False).encode("utf-8")) <= MAX_SNAPSHOT_BYTES:
                return compact
        except (TypeError, ValueError):
            pass
        return None

    async def create_conversation(
        self,
        id_token: str,
        title: str,
        *,
        context_module: str | None = None,
        context_conversation_id: str | None = None,
        context_analysis_id: str | None = None,
        context_title: str | None = None,
        context_verdict: str | None = None,
        context_risk_score: float | None = None,
        context_summary: str | None = None,
    ) -> dict:
        title = title.strip()
        if not 1 <= len(title) <= 200:
            raise ValueError("Title must contain 1 to 200 characters")
        timestamp = datetime.now(timezone.utc)
        fields = self._encode_fields(
            {
                "title": title,
                "created_at": timestamp,
                "updated_at": timestamp,
                "last_message_preview": "",
                "context_module": context_module,
                "context_conversation_id": context_conversation_id,
                "context_analysis_id": context_analysis_id,
                "context_title": context_title,
                "context_verdict": context_verdict,
                "context_risk_score": context_risk_score,
                "context_summary": context_summary,
                "archived": False,
                "schema_version": 1,
            }
        )
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            url = await self._collection_url(client, id_token)
            document = await self.accounts._request(
                client,
                "POST",
                url,
                params={"documentId": uuid4().hex},
                headers={"Authorization": f"Bearer {id_token}"},
                json={"fields": fields},
            )
        return self._decode_document(document)

    async def get_conversation(self, id_token: str, conversation_id: str) -> dict:
        conversation_id = self._document_id(conversation_id)
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            collection = await self._collection_url(client, id_token)
            document = await self.accounts._request(
                client,
                "GET",
                f"{collection}/{conversation_id}",
                headers={"Authorization": f"Bearer {id_token}"},
            )
        return self._decode_document(document)

    async def update_conversation_context(
        self,
        id_token: str,
        conversation_id: str,
        *,
        context_module: str | None,
        context_conversation_id: str | None = None,
        context_analysis_id: str | None = None,
        context_title: str | None = None,
        context_verdict: str | None = None,
        context_risk_score: float | None = None,
        context_summary: str | None = None,
        context_snapshot: dict[str, Any] | None = None,
    ) -> dict:
        conversation_id = self._document_id(conversation_id)
        now = datetime.now(timezone.utc)
        sanitized_snapshot = self._sanitize_context_snapshot(context_snapshot)

        payload_map = {
            "updated_at": now,
            "context_module": context_module,
            "context_conversation_id": context_conversation_id,
            "context_analysis_id": context_analysis_id,
            "context_title": context_title,
            "context_verdict": context_verdict,
            "context_risk_score": context_risk_score,
            "context_summary": context_summary,
            "context_snapshot": sanitized_snapshot,
        }
        patch_fields = self._encode_fields(payload_map)
        update_mask = [("updateMask.fieldPaths", key) for key in payload_map.keys()]

        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            uid = await self._lookup_uid(client, id_token)
            conv_url = (
                f"{self.accounts.documents_url}/{quote(uid, safe='')}"
                f"/ChatbotConversations/{conversation_id}"
            )
            await self._iam_request(client, "GET", conv_url)
            document = await self._iam_request(
                client,
                "PATCH",
                conv_url,
                params=update_mask,
                json={"fields": patch_fields},
            )
        return self._decode_document(document)

    async def save_chat_turn(
        self,
        id_token: str,
        *,
        user_message: str,
        assistant_reply: str,
        intent: str,
        suggested_modules: list[dict[str, Any]] | None = None,
        follow_up_questions: list[str] | None = None,
        conversation_id: str | None = None,
        create_conversation_if_missing: bool = False,
        conversation_title: str | None = None,
        context_module: str | None = None,
        context_conversation_id: str | None = None,
        context_analysis_id: str | None = None,
        context_title: str | None = None,
        context_verdict: str | None = None,
        context_risk_score: float | None = None,
        context_summary: str | None = None,
        context_snapshot: dict[str, Any] | None = None,
        request_id: str | None = None,
        created_at: datetime | None = None,
    ) -> dict:
        """Persist a completed user + assistant chat turn via IAM strictly scoped to verified UID."""
        conv_id = self._document_id(conversation_id) if conversation_id else uuid4().hex
        req_id = request_id or uuid4().hex
        user_msg_id = uuid4().hex
        assistant_msg_id = uuid4().hex

        user_ts = created_at or datetime.now(timezone.utc)
        if user_ts.tzinfo is None:
            user_ts = user_ts.replace(tzinfo=timezone.utc)
        else:
            user_ts = user_ts.astimezone(timezone.utc)

        completed_ts = datetime.now(timezone.utc)
        if completed_ts <= user_ts:
            completed_ts = user_ts + timedelta(milliseconds=1)

        sanitized_snapshot = self._sanitize_context_snapshot(context_snapshot)
        preview = " ".join(assistant_reply.replace("#", "").replace("*", "").split())[:200]

        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            uid = await self._lookup_uid(client, id_token)
            user_doc_url = f"{self.accounts.documents_url}/{quote(uid, safe='')}"
            collection_url = f"{user_doc_url}/ChatbotConversations"
            conv_url = f"{collection_url}/{conv_id}"

            should_create = create_conversation_if_missing
            if not should_create:
                try:
                    await self._iam_request(client, "GET", conv_url)
                except FirebaseError as exc:
                    if str(exc).startswith("NOT_FOUND"):
                        should_create = True
                    else:
                        raise

            if should_create:
                await self._iam_request(client, "GET", user_doc_url)
                title = self.build_conversation_title(
                    user_message,
                    context_title=context_title,
                    fallback_title=conversation_title,
                )
                initial_fields = self._encode_fields(
                    {
                        "title": title,
                        "created_at": user_ts,
                        "updated_at": user_ts,
                        "last_message_preview": "",
                        "context_module": context_module,
                        "context_conversation_id": context_conversation_id,
                        "context_analysis_id": context_analysis_id,
                        "context_title": context_title,
                        "context_verdict": context_verdict,
                        "context_risk_score": context_risk_score,
                        "context_summary": context_summary,
                        "context_snapshot": sanitized_snapshot,
                        "archived": False,
                        "schema_version": 1,
                    }
                )
                await self._iam_request(
                    client,
                    "POST",
                    collection_url,
                    params={"documentId": conv_id},
                    json={"fields": initial_fields},
                )

            # 1. Write user message
            user_msg_fields = self._encode_fields(
                {
                    "role": "user",
                    "content": user_message,
                    "intent": intent,
                    "suggested_modules": [],
                    "follow_up_questions": [],
                    "reply_to_message_id": None,
                    "request_id": req_id,
                    "created_at": user_ts,
                }
            )
            await self._iam_request(
                client,
                "POST",
                f"{conv_url}/Messages",
                params={"documentId": user_msg_id},
                json={"fields": user_msg_fields},
            )

            # 2. Write assistant message
            assistant_msg_fields = self._encode_fields(
                {
                    "role": "assistant",
                    "content": assistant_reply,
                    "intent": intent,
                    "suggested_modules": list(suggested_modules or []),
                    "follow_up_questions": list(follow_up_questions or []),
                    "reply_to_message_id": user_msg_id,
                    "request_id": req_id,
                    "created_at": completed_ts,
                }
            )
            await self._iam_request(
                client,
                "POST",
                f"{conv_url}/Messages",
                params={"documentId": assistant_msg_id},
                json={"fields": assistant_msg_fields},
            )

            # 3. Patch conversation metadata last
            patch_map: dict[str, Any] = {
                "updated_at": completed_ts,
                "last_message_preview": preview,
            }
            if context_module is not None:
                patch_map["context_module"] = context_module
                patch_map["context_conversation_id"] = context_conversation_id
                patch_map["context_analysis_id"] = context_analysis_id
                patch_map["context_title"] = context_title
                patch_map["context_verdict"] = context_verdict
                patch_map["context_risk_score"] = context_risk_score
                patch_map["context_summary"] = context_summary
                if sanitized_snapshot is not None:
                    patch_map["context_snapshot"] = sanitized_snapshot

            patch_fields = self._encode_fields(patch_map)
            update_mask = [("updateMask.fieldPaths", key) for key in patch_map.keys()]
            await self._iam_request(
                client,
                "PATCH",
                conv_url,
                params=update_mask,
                json={"fields": patch_fields},
            )

        return {
            "conversation_id": conv_id,
            "user_message_id": user_msg_id,
            "assistant_message_id": assistant_msg_id,
            "request_id": req_id,
        }

    async def _list_documents(
        self,
        client: httpx.AsyncClient,
        url: str,
        id_token: str,
        *,
        limit: int,
        page_token: str | None,
        order_by: str,
    ) -> dict:
        if not 1 <= limit <= 100:
            raise ValueError("Limit must be between 1 and 100")
        params: dict[str, Any] = {"pageSize": limit, "orderBy": order_by}
        if page_token:
            params["pageToken"] = page_token
        data = await self.accounts._request(
            client,
            "GET",
            url,
            params=params,
            headers={"Authorization": f"Bearer {id_token}"},
        )
        return {
            "items": [self._decode_document(item) for item in data.get("documents", [])],
            "next_page_token": data.get("nextPageToken") or None,
        }

    async def list_conversations(
        self,
        id_token: str,
        *,
        limit: int = 20,
        page_token: str | None = None,
    ) -> dict:
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            url = await self._collection_url(client, id_token)
            return await self._list_documents(
                client,
                url,
                id_token,
                limit=limit,
                page_token=page_token,
                order_by="updated_at desc, __name__ desc",
            )

    async def list_messages(
        self,
        id_token: str,
        conversation_id: str,
        *,
        limit: int = 50,
        page_token: str | None = None,
    ) -> dict:
        conversation_id = self._document_id(conversation_id)
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            collection = await self._collection_url(client, id_token)
            url = f"{collection}/{conversation_id}"
            headers = {"Authorization": f"Bearer {id_token}"}
            await self.accounts._request(client, "GET", url, headers=headers)
            return await self._list_documents(
                client,
                f"{url}/Messages",
                id_token,
                limit=limit,
                page_token=page_token,
                order_by="created_at asc, __name__ asc",
            )

    async def get_recent_messages(
        self,
        id_token: str,
        conversation_id: str,
        *,
        limit: int = 10,
    ) -> list[dict]:
        """Fetch up to `limit` most recent messages in chronological order for sliding-window memory."""
        conversation_id = self._document_id(conversation_id)
        clamped_limit = max(1, min(100, limit))
        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            collection = await self._collection_url(client, id_token)
            url = f"{collection}/{conversation_id}"
            headers = {"Authorization": f"Bearer {id_token}"}
            await self.accounts._request(client, "GET", url, headers=headers)
            data = await self._list_documents(
                client,
                f"{url}/Messages",
                id_token,
                limit=clamped_limit,
                page_token=None,
                order_by="created_at desc, __name__ desc",
            )
        items = list(data.get("items") or [])
        items.reverse()
        return items

"""User-scoped Fraud Detection history accessed with Firebase ID tokens."""

import asyncio
import copy
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx

from .user_account import FirebaseError, UserAccount

_DOC_TYPE_TITLES = {
    "investment_contract": "HĐ đầu tư",
    "employment_contract": "HĐ lao động",
    "rental_contract": "HĐ thuê nhà",
    "real_estate": "Hồ sơ BĐS",
}

_VERDICT_LABELS = {
    "SAFE": "Mức rủi ro thấp",
    "MEDIUM": "Cần kiểm tra bổ sung",
    "HIGH": "Rủi ro cao",
    "CRITICAL": "Rủi ro nghiêm trọng",
}


class FraudConversations:
    def __init__(self, accounts: UserAccount) -> None:
        self.accounts = accounts
        self._iam_credentials = None

    async def _lookup_uid(self, client: httpx.AsyncClient, id_token: str) -> str:
        if not id_token.strip():
            raise FirebaseError("INVALID_ID_TOKEN")
        return await self.accounts._lookup_uid(client, id_token)

    async def _collection_url(self, client: httpx.AsyncClient, id_token: str) -> str:
        uid = await self._lookup_uid(client, id_token)
        return f"{self.accounts.documents_url}/{quote(uid, safe='')}/FraudConversations"

    async def _iam_headers(self, method: str, url: str) -> dict[str, str]:
        # IAM credentials allow backend-only writes to Messages, Analyses, and conversation metadata
        # while Firestore security rules keep those collections read-only for client tokens.
        try:
            import google.auth
            from google.auth.transport.requests import Request
        except ImportError:
            raise FirebaseError("Install backend requirements: google-auth[requests] is required") from None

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
                # Firestore REST API forbids arrayValue directly inside arrayValue.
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
    def _prepare_result_for_storage(cls, result: dict, document_type: str) -> dict:
        prepared = copy.deepcopy(result)
        if document_type == "real_estate":
            property_info = prepared.get("document", {}).get("property_info")
            if isinstance(property_info, dict):
                coordinates = property_info.get("coordinates_vn2000")
                if isinstance(coordinates, list):
                    converted = []
                    for point in coordinates:
                        if isinstance(point, dict) and "x" in point and "y" in point:
                            converted.append({"x": float(point["x"]), "y": float(point["y"])})
                        elif (
                            isinstance(point, (list, tuple))
                            and len(point) >= 2
                            and isinstance(point[0], (int, float))
                            and isinstance(point[1], (int, float))
                        ):
                            converted.append({"x": float(point[0]), "y": float(point[1])})
                    property_info["coordinates_vn2000"] = converted
        return prepared

    @staticmethod
    def build_conversation_title(
        document_type: str,
        report: dict,
        attachments: list[dict] | None = None,
        fallback_title: str | None = None,
    ) -> str:
        if fallback_title and fallback_title.strip():
            return " ".join(fallback_title.strip().split())[:200]

        prefix = _DOC_TYPE_TITLES.get(document_type, "Kiểm tra gian lận")
        document = report.get("document") if isinstance(report.get("document"), dict) else {}

        subject = ""
        if document_type == "investment_contract":
            parties = document.get("parties") if isinstance(document.get("parties"), dict) else {}
            contract = document.get("contract") if isinstance(document.get("contract"), dict) else {}
            subject = (
                str(parties.get("counterparty_name") or "").strip()
                or str(contract.get("contract_type") or "").strip()
            )
        elif document_type == "employment_contract":
            parties = document.get("parties") if isinstance(document.get("parties"), dict) else {}
            contract = document.get("contract") if isinstance(document.get("contract"), dict) else {}
            subject = (
                str(parties.get("employer_name") or "").strip()
                or str(parties.get("job_title") or "").strip()
                or str(contract.get("contract_type") or "").strip()
            )
        elif document_type == "rental_contract":
            parties_prop = (
                document.get("parties_and_property")
                if isinstance(document.get("parties_and_property"), dict)
                else {}
            )
            subject = (
                str(parties_prop.get("property_address") or "").strip()
                or str(parties_prop.get("landlord_name") or "").strip()
            )
        elif document_type == "real_estate":
            prop = document.get("property_info") if isinstance(document.get("property_info"), dict) else {}
            subject = str(prop.get("address") or "").strip()

        if not subject and attachments:
            raw_name = str(attachments[0].get("filename") or "").strip()
            subject = re.sub(r"\.[^.]+$", "", raw_name).strip()

        if not subject:
            subject = "Kiểm tra rủi ro hợp đồng"

        return " ".join(f"{prefix} — {subject}".split())[:200]

    @staticmethod
    def build_analysis_summary(report: dict, document_type: str) -> str:
        risk = report.get("risk") if isinstance(report.get("risk"), dict) else {}
        verdict = str(risk.get("verdict") or "MEDIUM")
        verdict_label = _VERDICT_LABELS.get(verdict, verdict)
        score = risk.get("risk_score", 0)
        rules_count = len(risk.get("triggered_rules") or [])
        doc_label = _DOC_TYPE_TITLES.get(document_type, "Hợp đồng")
        return (
            f"Kết quả rà soát {doc_label}: {verdict_label} (điểm rủi ro {score}/100) · "
            f"{rules_count} quy tắc kích hoạt."
        )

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

    async def save_analysis_record(
        self,
        id_token: str,
        report: dict,
        *,
        operation: str,
        document_type: str,
        include_web: bool,
        verification_origin: str,
        user_message_type: str,
        user_content: str,
        attachments: list[dict] | None = None,
        conversation_id: str | None = None,
        create_conversation_if_missing: bool = False,
        conversation_title: str | None = None,
        analysis_id: str | None = None,
        request_id: str | None = None,
        created_at: datetime | None = None,
    ) -> dict:
        """Persist user input message, completed fraud analysis report, and assistant summary via IAM.

        Always verifies the Firebase ID token first so writes are strictly scoped to the verified UID.
        """
        conv_id = self._document_id(conversation_id) if conversation_id else uuid4().hex
        aid = self._document_id(analysis_id) if analysis_id else uuid4().hex
        req_id = request_id or uuid4().hex
        user_msg_id = uuid4().hex
        assistant_msg_id = uuid4().hex

        user_ts = created_at or datetime.now(timezone.utc)
        if user_ts.tzinfo is None:
            user_ts = user_ts.replace(tzinfo=timezone.utc)
        else:
            user_ts = user_ts.astimezone(timezone.utc)

        completed_ts = datetime.now(timezone.utc)
        if completed_ts < user_ts:
            completed_ts = user_ts
        assistant_ts = (
            completed_ts
            if completed_ts > user_ts
            else user_ts + timedelta(milliseconds=1)
        )

        normalized_attachments = [
            {
                "attachment_id": str(item.get("attachment_id") or uuid4().hex),
                "filename": str(item.get("filename") or f"file-{idx + 1}"),
                "content_type": str(item.get("content_type") or "application/octet-stream"),
                "size_bytes": max(0, int(item.get("size_bytes") or 0)),
                "order": int(item.get("order", idx)),
                "storage_path": item.get("storage_path"),
            }
            for idx, item in enumerate(attachments or [])
        ]

        assistant_content = self.build_analysis_summary(report, document_type)
        storage_report = {
            "document": report.get("document") if isinstance(report.get("document"), dict) else {},
            "risk": report.get("risk") if isinstance(report.get("risk"), dict) else {},
            "company_verification": report.get("company_verification"),
            "verification_checklist": list(report.get("verification_checklist") or []),
            "file_count": report.get("file_count"),
            "meta": report.get("meta") if isinstance(report.get("meta"), dict) else {},
        }
        prepared_result = self._prepare_result_for_storage(storage_report, document_type)

        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            uid = await self._lookup_uid(client, id_token)
            user_doc_url = f"{self.accounts.documents_url}/{quote(uid, safe='')}"
            collection_url = f"{user_doc_url}/FraudConversations"
            conv_url = f"{collection_url}/{conv_id}"

            if create_conversation_if_missing:
                await self._iam_request(client, "GET", user_doc_url)
                title = self.build_conversation_title(
                    document_type,
                    storage_report,
                    normalized_attachments,
                    fallback_title=conversation_title,
                )
                initial_conv_fields = self._encode_fields({
                    "title": title,
                    "created_at": user_ts,
                    "updated_at": user_ts,
                    "last_message_preview": "",
                    "latest_analysis_id": None,
                    "active_analysis_id": None,
                    "archived": False,
                    "schema_version": 1,
                })
                await self._iam_request(
                    client, "POST", collection_url,
                    params={"documentId": conv_id},
                    json={"fields": initial_conv_fields},
                )
            else:
                await self._iam_request(client, "GET", conv_url)

            # 1. Write user message
            user_msg_fields = self._encode_fields({
                "role": "user",
                "type": user_message_type,
                "content": user_content,
                "attachments": normalized_attachments,
                "analysis_ids": [],
                "reply_to_message_id": None,
                "request_id": req_id,
                "status": "completed",
                "created_at": user_ts,
            })
            await self._iam_request(
                client, "POST", f"{conv_url}/Messages",
                params={"documentId": user_msg_id},
                json={"fields": user_msg_fields},
            )

            # 2. Write completed analysis document (before updating parent pointers)
            analysis_fields = self._encode_fields({
                "source_message_id": user_msg_id,
                "request_id": req_id,
                "operation": operation,
                "document_type": document_type,
                "status": "completed",
                "include_web": include_web,
                "verification_origin": verification_origin,
                "created_at": user_ts,
                "completed_at": completed_ts,
                "result": prepared_result,
                "error": None,
                "schema_version": 1,
            })
            await self._iam_request(
                client, "POST", f"{conv_url}/Analyses",
                params={"documentId": aid},
                json={"fields": analysis_fields},
            )

            # 3. Write assistant analysis_result message referencing the analysis ID
            assistant_msg_fields = self._encode_fields({
                "role": "assistant",
                "type": "analysis_result",
                "content": assistant_content,
                "attachments": [],
                "analysis_ids": [aid],
                "reply_to_message_id": user_msg_id,
                "request_id": req_id,
                "status": "completed",
                "created_at": assistant_ts,
            })
            await self._iam_request(
                client, "POST", f"{conv_url}/Messages",
                params={"documentId": assistant_msg_id},
                json={"fields": assistant_msg_fields},
            )

            # 4. Update conversation metadata pointers last so readers never see dangling IDs
            patch_fields = self._encode_fields({
                "updated_at": assistant_ts,
                "last_message_preview": assistant_content[:200],
                "latest_analysis_id": aid,
                "active_analysis_id": aid,
            })
            await self._iam_request(
                client, "PATCH", conv_url,
                params=[
                    ("updateMask.fieldPaths", "updated_at"),
                    ("updateMask.fieldPaths", "last_message_preview"),
                    ("updateMask.fieldPaths", "latest_analysis_id"),
                    ("updateMask.fieldPaths", "active_analysis_id"),
                ],
                json={"fields": patch_fields},
            )

        return {
            "conversation_id": conv_id,
            "analysis_id": aid,
            "user_message_id": user_msg_id,
            "assistant_message_id": assistant_msg_id,
            "request_id": req_id,
        }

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
            # Distinguish a missing conversation from an existing empty history.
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
        analysis = self._decode_document(document)
        result = analysis.get("result")
        if result and analysis.get("document_type") == "real_estate":
            property_info = result.get("document", {}).get("property_info", {})
            coordinates = property_info.get("coordinates_vn2000")
            if coordinates:
                # The evaluate endpoint uses the same coordinate pairs as Real Estate.
                property_info["coordinates_vn2000"] = [[point["x"], point["y"]] for point in coordinates]
        return analysis

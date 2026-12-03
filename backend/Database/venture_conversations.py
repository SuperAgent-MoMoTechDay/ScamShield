"""User-scoped VentureAdvisor history accessed with Firebase ID tokens."""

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

_VERDICT_LABELS = {
    "SCAM_BLOCK": "Cảnh báo đỏ — Ngắt mạch lừa đảo",
    "HIGH_RISK_AVOID": "Rủi ro cao — Nên tránh",
    "CAUTION_MICRO_TEST": "Thận trọng — Chỉ nên thử nhỏ",
    "VIABLE_WITH_GUARDRAILS": "Khả thi có điều kiện kiểm soát",
    "INSUFFICIENT_DATA": "Cần thêm dữ liệu đầu vào",
}

_CASHFLOW_SOURCES = {"request", "saved_profile", "none"}


def _format_vnd(amount: Any) -> str:
    try:
        value = int(round(float(amount)))
    except (TypeError, ValueError):
        return "0 ₫"
    return f"{value:,}".replace(",", ".") + " ₫"


class VentureConversations:
    def __init__(self, accounts: UserAccount) -> None:
        self.accounts = accounts
        self._iam_credentials = None

    async def _lookup_uid(self, client: httpx.AsyncClient, id_token: str) -> str:
        if not id_token.strip():
            raise FirebaseError("INVALID_ID_TOKEN")
        return await self.accounts._lookup_uid(client, id_token)

    async def _collection_url(self, client: httpx.AsyncClient, id_token: str) -> str:
        uid = await self._lookup_uid(client, id_token)
        return f"{self.accounts.documents_url}/{quote(uid, safe='')}/VentureConversations"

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
    def _decode_document(cls, document: dict) -> dict:
        return {
            **{key: cls._decode_value(value) for key, value in document.get("fields", {}).items()},
            "id": document["name"].rsplit("/", 1)[-1],
        }

    @staticmethod
    def _normalize_report_for_storage(report: dict) -> dict:
        prepared = copy.deepcopy(report)
        raw_score = prepared.get("risk_score")
        norm_score = int(raw_score) if isinstance(raw_score, (int, float)) and not isinstance(raw_score, bool) else None
        normalized: dict[str, Any] = {
            "verdict": str(prepared.get("verdict") or "CAUTION_MICRO_TEST"),
            "risk_score": norm_score,
            "ml_classification": prepared.get("ml_classification")
            if isinstance(prepared.get("ml_classification"), dict)
            else {},
            "forensic_analysis": prepared.get("forensic_analysis")
            if isinstance(prepared.get("forensic_analysis"), dict)
            else {},
            "market_intelligence": prepared.get("market_intelligence")
            if isinstance(prepared.get("market_intelligence"), dict)
            else {},
            "polymorphic_simulation": prepared.get("polymorphic_simulation")
            if isinstance(prepared.get("polymorphic_simulation"), dict)
            else None,
            "opportunity_cost_comparison": list(prepared.get("opportunity_cost_comparison") or []),
            "cashflow_stress_test": prepared.get("cashflow_stress_test")
            if isinstance(prepared.get("cashflow_stress_test"), dict)
            else {},
            "triggered_rules": list(prepared.get("triggered_rules") or []),
            "validation_playbook": prepared.get("validation_playbook")
            if isinstance(prepared.get("validation_playbook"), dict)
            else {},
            "ecosystem_links": prepared.get("ecosystem_links")
            if isinstance(prepared.get("ecosystem_links"), dict)
            else {},
            "ai_memo": prepared.get("ai_memo")
            if isinstance(prepared.get("ai_memo"), dict)
            else None,
        }
        # Preserve all 7-step structured fields so reloading never loses questions, sources, or calculations
        for extra_key in (
            "schema_version",
            "readiness_status",
            "readiness_summary",
            "idea_understanding",
            "clarification",
            "market_reference",
            "economic_analysis",
            "resource_fit",
            "decision_summary",
            "validation_experiment",
            "diagnostics",
        ):
            if extra_key in prepared:
                normalized[extra_key] = prepared[extra_key]
        return normalized

    @staticmethod
    def build_conversation_title(
        idea_text: str,
        report: dict,
        fallback_title: str | None = None,
    ) -> str:
        if fallback_title and fallback_title.strip():
            return " ".join(fallback_title.strip().split())[:200]

        cls = report.get("ml_classification") if isinstance(report.get("ml_classification"), dict) else {}
        sub_id = str(cls.get("sub_category_id") or "").strip().lower()
        sub_label = "" if sub_id == "unknown" else str(cls.get("sub_category_label") or "").strip()
        if not sub_label and report.get("verdict") == "SCAM_BLOCK":
            sub_label = str(cls.get("scam_scheme_label") or "").strip()

        understanding = report.get("idea_understanding") if isinstance(report.get("idea_understanding"), dict) else {}
        product_val = str((understanding.get("product") or {}).get("value") or "").strip() if isinstance(understanding.get("product"), dict) else ""

        compact_idea = " ".join((idea_text or "").strip().split())
        if sub_label and compact_idea:
            snippet = compact_idea[:48] + ("..." if len(compact_idea) > 48 else "")
            return f"{sub_label}: {snippet}"[:200]
        if product_val and compact_idea:
            snippet = compact_idea[:56] + ("..." if len(compact_idea) > 56 else "")
            return f"{product_val.capitalize()}: {snippet}"[:200]
        if sub_label:
            return sub_label[:200]
        if compact_idea:
            return (compact_idea[:72] + ("..." if len(compact_idea) > 72 else ""))[:200]
        return "Hội thoại tư vấn kinh doanh mới"

    @staticmethod
    def build_user_message_content(input_snapshot: dict) -> str:
        idea = " ".join(str(input_snapshot.get("idea_text") or "").strip().split())
        if len(idea) > 360:
            idea = idea[:357] + "..."
        capital = input_snapshot.get("capital_vnd")
        hours = input_snapshot.get("weekly_hours")
        parts: list[str] = []
        if capital is not None:
            parts.append(f"Vốn {_format_vnd(capital)}")
        if hours is not None:
            hours_str = f"{hours:g}" if isinstance(hours, (int, float)) else str(hours)
            parts.append(f"{hours_str} giờ/tuần")
        if idea and parts:
            return f"{idea} ({' · '.join(parts)})"
        return idea or "Phân tích ý tưởng đầu tư / kinh doanh sinh viên."

    @staticmethod
    def build_analysis_summary(report: dict) -> str:
        verdict = str(report.get("verdict") or "CAUTION_MICRO_TEST")
        verdict_label = _VERDICT_LABELS.get(verdict, verdict)
        score = report.get("risk_score")
        rules_count = len(report.get("triggered_rules") or [])
        playbook = report.get("validation_playbook") if isinstance(report.get("validation_playbook"), dict) else {}

        score_part = f" (điểm rủi ro {score}/100)" if isinstance(score, (int, float)) else ""

        if verdict == "SCAM_BLOCK":
            return (
                f"Kết quả thẩm định: {verdict_label}{score_part} · "
                f"{rules_count} cảnh báo · Ngân sách thử nghiệm bị khóa về 0 ₫."
            )

        max_test = playbook.get("max_test_budget_vnd")
        mc = (
            (report.get("polymorphic_simulation") or {}).get("monte_carlo_summary")
            if isinstance(report.get("polymorphic_simulation"), dict)
            else None
        )
        details: list[str] = [f"{rules_count} cảnh báo"]
        if isinstance(mc, dict) and mc.get("prob_loss_pct") is not None:
            details.append(f"xác suất lỗ {mc['prob_loss_pct']}%")
        else:
            cm = (
                ((report.get("economic_analysis") or {}).get("unit_economics") or {}).get(
                    "contribution_margin_per_unit_vnd"
                )
                if isinstance(report.get("economic_analysis"), dict)
                else None
            )
            if cm is not None:
                details.append(f"lãi đóng góp {_format_vnd(cm)}/đơn")
        if max_test is not None:
            details.append(f"ngân sách thử tối đa {_format_vnd(max_test)}")
        return f"Kết quả thẩm định: {verdict_label}{score_part} · {' · '.join(details)}."

    @staticmethod
    def build_memo_summary(memo: dict) -> str:
        headline = " ".join(str(memo.get("headline") or "").strip().split())
        if headline:
            return f"Bản phản biện Devil's Advocate: {headline}"[:300]
        return "Đã tạo bản phản biện Devil's Advocate cho kịch bản phân tích."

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
        input_snapshot: dict,
        cashflow_snapshot: dict | None = None,
        cashflow_source: str = "none",
        conversation_id: str | None = None,
        create_conversation_if_missing: bool = False,
        conversation_title: str | None = None,
        parent_analysis_id: str | None = None,
        analysis_id: str | None = None,
        request_id: str | None = None,
        execution_meta: dict | None = None,
        created_at: datetime | None = None,
    ) -> dict:
        """Persist user idea message, completed VentureAdvisor report, and assistant summary via IAM.

        Always verifies the Firebase ID token first so writes are strictly scoped to the verified UID.
        """
        conv_id = self._document_id(conversation_id) if conversation_id else uuid4().hex
        aid = self._document_id(analysis_id) if analysis_id else uuid4().hex
        parent_aid = self._document_id(parent_analysis_id) if parent_analysis_id else None
        req_id = request_id or uuid4().hex
        if analysis_id and request_id:
            import hashlib
            user_msg_id = hashlib.sha256(f"{conv_id}:{aid}:user".encode("utf-8")).hexdigest()[:32]
            assistant_msg_id = hashlib.sha256(f"{conv_id}:{aid}:assistant".encode("utf-8")).hexdigest()[:32]
        else:
            user_msg_id = uuid4().hex
            assistant_msg_id = uuid4().hex

        resolved_cf_source = cashflow_source if cashflow_source in _CASHFLOW_SOURCES else "none"
        stored_cf = copy.deepcopy(cashflow_snapshot) if isinstance(cashflow_snapshot, dict) else None
        if stored_cf is None:
            resolved_cf_source = "none"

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

        prepared_result = self._normalize_report_for_storage(report)
        has_memo = isinstance(prepared_result.get("ai_memo"), dict)
        user_content = self.build_user_message_content(input_snapshot)
        assistant_content = self.build_analysis_summary(prepared_result)

        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            uid = await self._lookup_uid(client, id_token)
            user_doc_url = f"{self.accounts.documents_url}/{quote(uid, safe='')}"
            collection_url = f"{user_doc_url}/VentureConversations"
            conv_url = f"{collection_url}/{conv_id}"

            if create_conversation_if_missing:
                # Ensure the UserAccount document exists before creating a conversation under it.
                await self._iam_request(client, "GET", user_doc_url)
                title = self.build_conversation_title(
                    str(input_snapshot.get("idea_text") or ""),
                    prepared_result,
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
                # An absent or other-user conversation must fail before writing children.
                await self._iam_request(client, "GET", conv_url)

            # 1. Write user text message (idempotent when retrying with same request/analysis ID)
            user_msg_fields = self._encode_fields({
                "role": "user",
                "type": "text",
                "content": user_content,
                "analysis_ids": [],
                "reply_to_message_id": None,
                "request_id": req_id,
                "status": "completed",
                "created_at": user_ts,
            })
            try:
                await self._iam_request(
                    client, "POST", f"{conv_url}/Messages",
                    params={"documentId": user_msg_id},
                    json={"fields": user_msg_fields},
                )
            except FirebaseError as exc:
                if str(exc).startswith("ALREADY_EXISTS"):
                    return {
                        "conversation_id": conv_id,
                        "analysis_id": aid,
                        "user_message_id": user_msg_id,
                        "assistant_message_id": assistant_msg_id,
                        "request_id": req_id,
                        "deduplicated": True,
                    }
                raise

            # 2. Write completed analysis document (idempotent on retry with same analysis_id)
            analysis_fields = self._encode_fields({
                "source_message_id": user_msg_id,
                "request_id": req_id,
                "parent_analysis_id": parent_aid,
                "status": "completed",
                "input_snapshot": copy.deepcopy(input_snapshot),
                "cashflow_snapshot": stored_cf,
                "cashflow_source": resolved_cf_source,
                "created_at": user_ts,
                "completed_at": completed_ts,
                "result": prepared_result,
                "error": None,
                "memo_status": "completed" if has_memo else "not_requested",
                "memo_generated_at": completed_ts if has_memo else None,
                "execution_meta": copy.deepcopy(execution_meta) if isinstance(execution_meta, dict) else {},
                "schema_version": int(prepared_result.get("schema_version") or 1),
            })
            try:
                await self._iam_request(
                    client, "POST", f"{conv_url}/Analyses",
                    params={"documentId": aid},
                    json={"fields": analysis_fields},
                )
            except FirebaseError as exc:
                if str(exc).startswith("ALREADY_EXISTS"):
                    return {
                        "conversation_id": conv_id,
                        "analysis_id": aid,
                        "user_message_id": user_msg_id,
                        "assistant_message_id": assistant_msg_id,
                        "request_id": req_id,
                        "deduplicated": True,
                    }
                raise

            # 3. Write assistant analysis_result message referencing the analysis ID
            assistant_msg_fields = self._encode_fields({
                "role": "assistant",
                "type": "analysis_result",
                "content": assistant_content,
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

    async def save_memo_record(
        self,
        id_token: str,
        *,
        conversation_id: str,
        analysis_id: str,
        memo: dict,
        request_id: str | None = None,
        generated_at: datetime | None = None,
        retry_delays: tuple[float, ...] = (0.4, 0.8, 1.5),
    ) -> dict:
        """Attach a generated Devil's Advocate memo to an existing saved VentureAnalysis via IAM."""
        conv_id = self._document_id(conversation_id)
        aid = self._document_id(analysis_id)
        req_id = request_id or uuid4().hex
        memo_msg_id = uuid4().hex

        memo_ts = generated_at or datetime.now(timezone.utc)
        if memo_ts.tzinfo is None:
            memo_ts = memo_ts.replace(tzinfo=timezone.utc)
        else:
            memo_ts = memo_ts.astimezone(timezone.utc)

        memo_copy = copy.deepcopy(memo)
        memo_content = self.build_memo_summary(memo_copy)

        async with httpx.AsyncClient(timeout=self.accounts.timeout) as client:
            uid = await self._lookup_uid(client, id_token)
            conv_url = f"{self.accounts.documents_url}/{quote(uid, safe='')}/VentureConversations/{conv_id}"
            analysis_url = f"{conv_url}/Analyses/{aid}"

            # Retry briefly on NOT_FOUND in case /memo fired immediately after /analyze background write.
            existing_doc: dict | None = None
            attempts = (0.0, *retry_delays)
            for idx, delay in enumerate(attempts):
                if delay > 0:
                    await asyncio.sleep(delay)
                try:
                    existing_doc = await self._iam_request(client, "GET", analysis_url)
                    break
                except FirebaseError as exc:
                    is_not_found = str(exc).startswith("NOT_FOUND")
                    if is_not_found and idx < len(attempts) - 1:
                        continue
                    raise

            assert existing_doc is not None
            existing = self._decode_document(existing_doc)
            existing_result = existing.get("result")
            if not isinstance(existing_result, dict):
                raise ValueError("Cannot attach memo to an analysis without a completed result")

            already_same_memo = (
                existing.get("memo_status") == "completed"
                and existing_result.get("ai_memo") == memo_copy
            )

            updated_result = {**existing_result, "ai_memo": memo_copy}
            analysis_patch = self._encode_fields({
                "result": updated_result,
                "memo_status": "completed",
                "memo_generated_at": memo_ts,
            })
            await self._iam_request(
                client, "PATCH", analysis_url,
                params=[
                    ("updateMask.fieldPaths", "result"),
                    ("updateMask.fieldPaths", "memo_status"),
                    ("updateMask.fieldPaths", "memo_generated_at"),
                ],
                json={"fields": analysis_patch},
            )

            created_message_id: str | None = None
            if not already_same_memo:
                memo_msg_fields = self._encode_fields({
                    "role": "assistant",
                    "type": "memo_result",
                    "content": memo_content,
                    "analysis_ids": [aid],
                    "reply_to_message_id": existing.get("source_message_id"),
                    "request_id": req_id,
                    "status": "completed",
                    "created_at": memo_ts,
                })
                await self._iam_request(
                    client, "POST", f"{conv_url}/Messages",
                    params={"documentId": memo_msg_id},
                    json={"fields": memo_msg_fields},
                )
                created_message_id = memo_msg_id

                conv_patch = self._encode_fields({
                    "updated_at": memo_ts,
                    "last_message_preview": memo_content[:200],
                })
                await self._iam_request(
                    client, "PATCH", conv_url,
                    params=[
                        ("updateMask.fieldPaths", "updated_at"),
                        ("updateMask.fieldPaths", "last_message_preview"),
                    ],
                    json={"fields": conv_patch},
                )

        return {
            "conversation_id": conv_id,
            "analysis_id": aid,
            "memo_message_id": created_message_id,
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

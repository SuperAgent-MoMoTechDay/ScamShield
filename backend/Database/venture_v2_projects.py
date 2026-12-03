"""Firestore REST repository. Every mutation can carry an updateTime precondition."""
import asyncio
import copy
import json
from urllib.parse import quote
import httpx
from backend.VentureAdvisor_V2.errors import V2Error
from .user_account import FirebaseError, UserAccount
from .venture_conversations import VentureConversations


class Projects:
    def __init__(self, accounts: UserAccount):
        self.accounts = accounts
        self.transport = VentureConversations(accounts)
        self.root = accounts.documents_url.rsplit("/UserAccount", 1)[0]
        self.name_root = self.root.split("/v1/", 1)[1]
        self._client: httpx.AsyncClient | None = None
        self._client_loop = None

    def _http(self) -> httpx.AsyncClient:
        loop = asyncio.get_running_loop()
        if self._client is None or self._client.is_closed or self._client_loop is not loop:
            self._client = httpx.AsyncClient(timeout=self.accounts.timeout)
            self._client_loop = loop
        return self._client

    @staticmethod
    def ident(value):
        if not isinstance(value, str):
            raise V2Error("invalid_id", "Mã định danh không hợp lệ.", 422)
        try:
            return VentureConversations._document_id(value)
        except ValueError:
            raise V2Error("invalid_id", "Mã định danh không hợp lệ.", 422) from None

    def project_path(self, uid, project):
        return f"UserAccount/{self.ident(uid)}/VentureV2Projects/{self.ident(project)}"

    async def uid(self, token):
        return await self.accounts._lookup_uid(self._http(), token)

    async def request(self, method, suffix, **kwargs):
        try:
            return await self.transport._iam_request(self._http(), method, f"{self.root}{suffix}", **kwargs)
        except FirebaseError as exc:
            message = str(exc)
            code = message.split(":", 1)[0]
            if code == "NOT_FOUND":
                raise V2Error("not_found", "Không tìm thấy dữ liệu.", 404) from None
            if code == "FAILED_PRECONDITION" and "index" in message.lower():
                raise V2Error(
                    "storage_index_missing",
                    "Thiếu Firestore index cho truy vấn V2. Cần triển khai firestore.venture-v2.indexes.json.",
                    503,
                ) from None
            if code in ("FAILED_PRECONDITION", "ABORTED", "ALREADY_EXISTS"):
                raise V2Error(
                    "version_conflict",
                    "Dữ liệu đã thay đổi. Tải lại trước khi lưu.",
                    409) from None
            raise V2Error(
                "storage_unavailable",
                "Không thể đọc hoặc lưu Firebase. Thử lại sau.",
                503,
                True) from None

    @staticmethod
    def decode(document):
        return {**VentureConversations._decode_document(document), "_update_time": document["updateTime"]}

    async def get(self, path, optional=False):
        try:
            return self.decode(await self.request("GET", "/" + path))
        except V2Error as exc:
            if optional and exc.status == 404:
                return None
            raise

    async def get_many(self, paths):
        unique = list(dict.fromkeys(paths))
        if not unique:
            return {}
        found = {}
        for i in range(0, len(unique), 100):
            batch = unique[i:i + 100]
            names = [f"{self.name_root}/{path}" for path in batch]
            rows = await self.request("POST", ":batchGet", json={"documents": names})
            prefix = self.name_root + "/"
            for row in rows:
                if "found" in row:
                    doc = row["found"]
                    rel = doc["name"][len(prefix):] if doc["name"].startswith(prefix) else doc["name"]
                    found[rel] = self.decode(doc)
        return found

    async def project(self, uid, pid):
        return await self.get(self.project_path(uid, pid))

    async def experiment(self, uid, pid, eid):
        await self.project(uid, pid)
        return await self.get(self.project_path(uid, pid) + f"/Experiments/{self.ident(eid)}")

    async def list(self, path, limit=30, cursor=None, order="created_at desc, __name__ desc", filters=None):
        params = {"pageSize": min(100, max(1, limit)), "orderBy": order}
        if cursor:
            params["pageToken"] = cursor
        data = await self.request("GET", "/" + path, params=params)
        return {"items": [self.decode(d) for d in data.get("documents", [])],
                "next_cursor": data.get("nextPageToken")}

    async def query(self, collection, filters, limit=20):
        clauses = [{"fieldFilter": {"field": {"fieldPath": field}, "op": op,
                                    "value": VentureConversations._encode_value(value)}} for field, op, value in filters]
        query = {"from": [{"collectionId": collection}], "limit": limit}
        if clauses:
            query["where"] = clauses[0] if len(clauses) == 1 else {"compositeFilter": {
                "op": "AND", "filters": clauses}}
        rows = await self.request("POST", ":runQuery", json={"structuredQuery": query})
        return [self.decode(row["document"]) for row in rows if "document" in row]

    def write(self, path, value, previous=None, create=False):
        clean = {k: v for k, v in value.items() if k not in ("id", "_update_time")}
        if len(json.dumps(clean, ensure_ascii=False).encode()) > 700_000:
            raise V2Error("document_too_large", "Dữ liệu vượt giới hạn lưu trữ; hãy thu gọn nội dung.", 413)
        write = {
            "update": {
                "name": self.name_root +
                "/" +
                path,
                "fields": VentureConversations._encode_fields(clean)}}
        if create:
            write["currentDocument"] = {"exists": False}
        elif previous:
            write["currentDocument"] = {"updateTime": previous["_update_time"]}
        return write

    def remove_staging(self, path):
        # Only generated import staging is removed; user files and evidence are untouched.
        return {"delete": self.name_root + "/" + path}

    async def commit(self, writes):
        if len(writes) > 450:
            raise V2Error("batch_too_large", "Quá nhiều dữ liệu trong một lượt lưu.")
        await self.request("POST", ":commit", json={"writes": writes})

    async def put(self, path, value, previous=None, create=False):
        await self.commit([self.write(path, value, previous, create)])
        return await self.get(path)


def public(value):
    if isinstance(value, dict):
        return {k: public(v) for k, v in value.items() if not k.startswith(
            "_") and k not in ("owner_uid", "lease_token", "token_hash")}
    if isinstance(value, list):
        return [public(v) for v in value]
    return value

import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from backend.VentureAdvisor_V2.config import settings
from backend.VentureAdvisor_V2.errors import V2Error

TERMINAL = {"succeeded", "failed", "cancelled", "timed_out"}


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Jobs:
    def __init__(self, repo):
        self.repo = repo

    async def enqueue(self, uid, pid, kind, payload, key):
        if not key or len(key) > 200:
            raise V2Error("idempotency_required", "Cần Idempotency-Key cho tác vụ.")
        config = settings()
        project = await self.repo.project(uid, pid)
        identity = digest([uid, pid, kind, key])
        path = "VentureV2Jobs/" + identity
        existing = await self.repo.get(path, optional=True)
        payload_hash = digest({k: v for k, v in payload.items() if k not in (
            "cashflow_captured_at", "evidence_cutoff")})
        if existing:
            if existing["payload_hash"] != payload_hash:
                raise V2Error("idempotency_conflict", "Cùng mã yêu cầu nhưng dữ liệu khác.", 409)
            return existing
        if payload.get("input_revision", project["input_revision"]) != project["input_revision"]:
            raise V2Error("input_changed", "Đầu vào vừa thay đổi; tải lại trước khi nghiên cứu.", 409)
        guard_path = f"VentureV2Limits/{uid}"
        guard = await self.repo.get(guard_path, optional=True)
        active = list((guard or {}).get("active_jobs", []))
        active_jobs = [await self.repo.get("VentureV2Jobs/" + j, optional=True) for j in active]
        active = [j["id"] for j in active_jobs if j and j["state"] not in TERMINAL]
        today = now()[:10]
        count = guard.get("daily_count", 0) if guard and guard.get("day") == today else 0
        if len(active) >= config.max_active or count >= config.max_daily:
            raise V2Error(
                "job_quota",
                "Đã đạt giới hạn tác vụ; chờ tác vụ hiện tại hoặc quay lại ngày mai.",
                429)
        job = {"owner_uid": uid, "project_id": pid, "type": kind, "payload": payload,
               "payload_hash": payload_hash, "input_revision": project["input_revision"],
               "state": "queued", "stage": "received", "attempt": 0, "next_attempt_at": now(),
               "lease_until": None, "lease_token": None, "result_ref": None, "error_code": None,
               "created_at": now(), "updated_at": now(), "checkpoint": {}}
        new_guard = {"active_jobs": active + [identity], "day": today, "daily_count": count + 1}
        await self.repo.commit([self.repo.write(path, job, create=True),
                                self.repo.write(guard_path, new_guard, guard, create=guard is None),
                                self.repo.write(self.repo.project_path(uid, pid), {**project, "active_job_id": identity, "updated_at": now()}, project)])
        return {**job, "id": identity}

    async def owned(self, uid, jid):
        job = await self.repo.get("VentureV2Jobs/" + self.repo.ident(jid))
        if job["owner_uid"] != uid:
            raise V2Error("not_found", "Không tìm thấy tác vụ.", 404)
        return job

    async def cancel(self, uid, jid):
        job = await self.owned(uid, jid)
        if job["state"] not in TERMINAL:
            job = await self.repo.put("VentureV2Jobs/" + jid,
                                      {**job, "state": "cancelled" if job["state"] == "queued" else "cancel_requested", "updated_at": now()}, job)
        return job

    async def claim(self):
        cutoff = now()
        # Single-field state filters rely on Firestore's automatic single-field index,
        # so the worker runs out-of-the-box without requiring manual composite index deploys.
        running = await self.repo.query("VentureV2Jobs", [("state", "EQUAL", "running")], limit=50)
        cancelling = await self.repo.query("VentureV2Jobs", [("state", "EQUAL", "cancel_requested")], limit=50)
        expired = [j for j in running + cancelling if j.get("lease_until") and j["lease_until"] < cutoff]
        for job in expired:
            if job["state"] == "cancel_requested":
                state = "cancelled"
                err_code, err_msg = None, None
            elif job.get("provider_inflight"):
                state = "failed"
                err_code = "provider_outcome_unknown"
                err_msg = "Tác vụ bị gián đoạn khi đang chờ nhà cung cấp AI. Vui lòng chủ động thử lại."
            elif job.get("attempt", 0) >= 2:
                state = "failed"
                err_code = "worker_interrupted"
                err_msg = "Tác vụ bị gián đoạn quá số lần thử lại. Vui lòng chủ động thử lại."
            else:
                state = "queued"
                err_code, err_msg = None, None
            try:
                await self.repo.put(
                    "VentureV2Jobs/" + job["id"],
                    {
                        **job,
                        "state": state,
                        "error_code": err_code,
                        "error_message": err_msg,
                        "retryable": False,
                        "provider_inflight": False,
                        "next_attempt_at": now(),
                        "updated_at": now(),
                    },
                    job,
                )
            except V2Error as exc:
                if exc.status != 409:
                    raise
        claim_cutoff = now()
        queued = await self.repo.query("VentureV2Jobs", [("state", "EQUAL", "queued")], limit=50)
        candidates = [j for j in queued if not j.get("next_attempt_at") or j["next_attempt_at"] <= claim_cutoff]
        candidates.sort(key=lambda item: (item.get("created_at", ""), item.get("id", "")))
        for job in candidates:
            token = uuid4().hex
            try:
                return await self.repo.put("VentureV2Jobs/" + job["id"], {**job, "state": "running", "lease_token": token,
                                                                          "lease_until": (datetime.now(timezone.utc) + timedelta(seconds=90)).isoformat(),
                                                                          "attempt": job["attempt"] + 1, "updated_at": now()}, job)
            except V2Error as exc:
                if exc.status != 409:
                    raise
        return None

    async def update(self, job, **changes):
        current = await self.repo.get("VentureV2Jobs/" + job["id"])
        if current.get("lease_token") != job.get(
                "lease_token") or current["state"] != "running" or current.get("lease_until", "") < now():
            raise V2Error("lease_lost", "Tác vụ đã bị hủy hoặc chuyển worker.", 409)
        return await self.repo.put("VentureV2Jobs/" + job["id"], {**current, **changes, "updated_at": now(),
                                                                  "lease_until": (datetime.now(timezone.utc) + timedelta(seconds=90)).isoformat()}, current)

    async def finish(self, job, writes, result_ref):
        current = await self.repo.get("VentureV2Jobs/" + job["id"])
        if current.get(
                "lease_token") != job["lease_token"] or current["state"] != "running" or current["lease_until"] < now():
            raise V2Error("lease_lost", "Tác vụ đã bị hủy hoặc chuyển worker.", 409)
        await self.repo.commit(writes + [self.repo.write("VentureV2Jobs/" + job["id"],
                                                         {**current, "state": "succeeded", "stage": "persisted", "result_ref": result_ref,
                                                          "provider_inflight": False, "updated_at": now()}, current)])

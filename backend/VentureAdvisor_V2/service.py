import copy
import hashlib
import secrets
from datetime import datetime, timezone
from uuid import uuid4
from pydantic import BaseModel, Field
from backend.Database.venture_v2_jobs import Jobs, digest, now
from .calculations import calculate, budget_limit
from .errors import V2Error
from .imports import fingerprint, normalize_rows, parse_table
from .schemas import Artifacts, CheckInInput, CostInput, ExperimentInput, FormInput, Input, ObservationInput, OrderInput, ReviewOutput
from .tracking import metrics


def effective_cashflow(project: dict):
    inp = project.get("current_input") or {}
    if inp.get("personal_cashflow") is not None:
        return inp["personal_cashflow"]
    if inp.get("use_saved_cashflow"):
        return project.get("cashflow_snapshot")
    return None


def version(current, expected):
    if expected != current.get("version", 1):
        raise V2Error("version_conflict", "Có phiên bản mới hơn. Tải lại dữ liệu trước khi lưu.", 409)


class Service:
    def __init__(self, repo):
        self.repo, self.jobs = repo, Jobs(repo)

    def pp(self, uid, pid):
        return self.repo.project_path(uid, pid)

    def ep(self, uid, pid, eid):
        return self.pp(uid, pid) + "/Experiments/" + self.repo.ident(eid)

    async def create_project(self, uid, payload, key):
        if payload.get("source_project_id"):
            await self.repo.project(uid, payload["source_project_id"])
        if not key:
            raise V2Error("idempotency_required", "Cần mã yêu cầu.")
        pid = digest([uid, "project", key])[:32]
        path = self.pp(uid, pid)
        existing = await self.repo.get(path, optional=True)
        payload_hash = digest(payload)
        if existing:
            if existing.get("request_hash") != payload_hash:
                raise V2Error("idempotency_conflict", "Mã yêu cầu đã dùng với dữ liệu khác.", 409)
            return existing
        return await self.repo.put(path, {**payload, "status": "draft", "archived": False, "version": 1,
                                          "input_revision": 1, "latest_report_id": None, "active_experiment_id": None, "active_job_id": None,
                                          "created_at": now(), "updated_at": now(), "schema_version": 2, "request_hash": payload_hash}, create=True)

    async def patch_project(self, uid, pid, payload):
        p = await self.repo.project(uid, pid)
        version(p, payload["expected_version"])
        allowed = {k: v for k, v in payload.items() if k in ("title", "current_input", "archived")}
        if "current_input" in allowed:
            allowed["current_input"] = Input.model_validate(allowed["current_input"]).model_dump()
            allowed["input_revision"] = p["input_revision"] + 1
        return await self.repo.put(self.pp(uid, pid), {**p, **allowed, "version": p["version"] + 1, "updated_at": now()}, p)

    async def create_experiment(self, uid, pid, payload, key):
        p = await self.repo.project(uid, pid)
        if p.get("archived"):
            raise V2Error("project_archived", "Khôi phục dự án trước khi tạo phép thử.", 409)
        if payload.get("report_id"):
            await self.repo.get(self.pp(uid, pid) + "/ResearchReports/" + self.repo.ident(payload["report_id"]))
        limits = budget_limit(p["current_input"], effective_cashflow(p))
        if payload["budget_cap"] > limits["capital_cap_vnd"] or payload["time_cap"] > p["current_input"]["weekly_hours"]:
            raise V2Error("constraint_exceeded", "Ngân sách hoặc giờ phép thử vượt giới hạn dự án.")
        if not key:
            raise V2Error("idempotency_required", "Cần mã yêu cầu.")
        eid = digest([uid, pid, "experiment", key])[:32]
        path = self.ep(uid, pid, eid)
        old = await self.repo.get(path, optional=True)
        if old:
            if old["request_hash"] != digest(payload):
                raise V2Error("idempotency_conflict", "Mã yêu cầu đã dùng.", 409)
            return old
        value = {**payload, "version": 1, "active_plan_version": 0, "active_plan_id": None,
                 "status": "draft", "created_at": now(), "updated_at": now(), "request_hash": digest(payload)}
        await self.repo.commit([self.repo.write(path, value, create=True), self.repo.write(self.pp(uid, pid),
                                                                                           {**p, "active_experiment_id": eid, "updated_at": now()}, p)])
        return {**value, "id": eid}

    async def new_plan(self, uid, pid, eid, artifacts, expected, reason, *, proposal=None):
        e = await self.repo.experiment(uid, pid, eid)
        if expected != e["active_plan_version"]:
            raise V2Error("version_conflict", "Kế hoạch hiện tại đã đổi. Đọc lại trước khi áp dụng.", 409)
        artifacts = Artifacts.model_validate(artifacts).model_dump()
        if e.get("active_plan_id"):
            current_tasks = await self.all_items(self.ep(uid, pid, eid) + "/Tasks")
            by_title = {t["title"]: t for t in current_tasks if t.get(
                "plan_version_id") == e["active_plan_id"]}
            for task in artifacts["tasks"]:
                prior = by_title.get(task["title"])
                if prior:
                    task.update(
                        status=prior["status"],
                        blocker=prior.get("blocker"),
                        evidence_refs=prior.get(
                            "evidence_refs",
                            []))
        pending_minutes = sum(t["estimated_minutes"] for t in artifacts["tasks"] if t["status"] != "done")
        if pending_minutes > e["time_cap"] * 60:
            raise V2Error("task_time_cap", "Tổng thời gian các việc chưa hoàn thành vượt quỹ giờ phép thử.")
        costs = CostInput.model_validate(artifacts["costs"])
        result = calculate(costs)
        if costs.weekly_hours is not None and costs.weekly_hours > e["time_cap"]:
            raise V2Error("time_cap", "Bảng chi phí vượt quỹ giờ của phép thử.")
        if result["capital_required_vnd"] is not None and result["capital_required_vnd"] > e["budget_cap"]:
            raise V2Error("budget_cap", "Lịch thu chi vượt ngân sách phép thử.")
        vid = uuid4().hex
        plan = {"experiment_id": eid, "version": expected + 1, "previous_version_id": e.get("active_plan_id"),
                "artifacts": artifacts, "calculation": result, "change_reason": reason, "origin": "review" if proposal else "user",
                "constraints": {"budget_cap": e["budget_cap"], "time_cap": e["time_cap"]}, "created_at": now(), "updated_at": now()}
        writes = self.plan_writes(uid, pid, eid, e, vid, plan)
        if proposal:
            path, review = proposal
            writes.append(
                self.repo.write(
                    path, {
                        **review, "status": "applied", "applied_plan_id": vid, "applied_at": now()}, review))
        await self.repo.commit(writes)
        return {**plan, "id": vid}

    def plan_writes(self, uid, pid, eid, e, vid, plan):
        ep = self.ep(uid, pid, eid)
        writes = [self.repo.write(ep + "/PlanVersions/" + vid, plan, create=True),
                  self.repo.write(ep, {**e, "active_plan_version": plan["version"], "active_plan_id": vid,
                                       "version": e["version"] + 1, "updated_at": now()}, e)]
        for index, task in enumerate(plan["artifacts"]["tasks"]):
            tid = f"{vid}_{index}"
            writes.append(self.repo.write(ep + "/Tasks/" + tid, {**task, "plan_version_id": vid, "version": 1,
                                                                 "experiment_id": eid, "created_at": now(), "updated_at": now()}, create=True))
        return writes

    async def add_observation(self, uid, pid, eid, candidate, key, supersedes=None):
        e = await self.repo.experiment(uid, pid, eid)
        if not key:
            raise V2Error("idempotency_required", "Cần mã yêu cầu.")
        if candidate.get("source_type") == "public_form":
            raise V2Error("reserved_source", "Nguồn public_form chỉ do hệ thống tạo.")
        if candidate.get("supersedes_id") and not supersedes:
            raise V2Error("correction_required", "Sửa dữ liệu qua endpoint corrections.")
        oid = digest([eid, "correction" if supersedes else "observation", key])[:40]
        path = self.ep(uid, pid, eid) + "/Observations/" + oid
        if supersedes:
            candidate = {**candidate, "supersedes_id": self.repo.ident(supersedes)}
        existing = await self.repo.get(path, optional=True)
        if existing:
            if existing.get("request_hash") != digest(candidate):
                raise V2Error("idempotency_conflict", "Cùng mã yêu cầu nhưng dữ liệu khác.", 409)
            return existing
        original = None
        if supersedes:
            original = await self.repo.get(self.ep(uid, pid, eid) + "/Observations/" + supersedes)
            if original.get("superseded_by"):
                raise V2Error("already_corrected", "Dòng này đã được sửa; chỉnh phiên bản mới nhất.", 409)
        identity = fingerprint(candidate)
        guard_path = self.ep(uid, pid, eid) + "/EvidenceKeys/" + identity
        guard = await self.repo.get(guard_path, optional=True)
        if guard:
            if not supersedes:
                prior = await self.repo.get(self.ep(uid, pid, eid) + "/Observations/" + guard["observation_id"])
                comparable = ("kind", "value", "unit", "period", "source_ref", "cohort")
                if any(prior.get(k) != candidate.get(k) for k in comparable):
                    raise V2Error("duplicate_evidence", "Nguồn này đã có số liệu khác; dùng sửa có lịch sử.", 409)
                return prior
            if guard["observation_id"] != supersedes:
                raise V2Error("duplicate_evidence", "Khóa bằng chứng đã thuộc về một dòng dữ liệu khác.", 409)
        value = {**candidate, "request_hash": digest(candidate), "experiment_id": eid,
                 "plan_version_id": e.get("active_plan_id"), "created_at": now()}
        writes = [self.repo.write(path, value, create=True),
                  self.repo.write(guard_path, {"observation_id": oid, "created_at": now()}, guard, create=guard is None)]
        if original:
            writes.append(self.repo.write(self.ep(uid, pid, eid) + "/Observations/" + supersedes,
                                          {**original, "superseded_by": oid}, original))
        await self.repo.commit(writes)
        return {**value, "id": oid}

    async def add_order(self, uid, pid, eid, payload, key, public_offer=None, extra_writes=None):
        e = await self.repo.experiment(uid, pid, eid)
        oid = digest([eid, payload["source_ref"]])[:40]
        path = self.ep(uid, pid, eid) + "/Orders/" + oid
        old = await self.repo.get(path, optional=True)
        if old:
            if old.get("request_hash") != digest(payload):
                raise V2Error("duplicate_order", "Mã đơn đã tồn tại với nội dung khác.", 409)
            return old
        contact_id = uuid4().hex
        clean = {k: v for k, v in payload.items() if k not in ("contact", "delivery")}
        value = {**clean, "experiment_id": eid, "offer_version": public_offer or e["active_plan_version"],
                 "status": "pending", "payment_status": "unpaid", "amount_received_vnd": 0, "refund_vnd": 0,
                 "contact_ref": contact_id, "version": 1, "created_at": now(), "updated_at": now(), "request_hash": digest(payload),
                 "total_vnd": sum(i["quantity"] * i["unit_price_vnd"] for i in payload["items"])}
        writes = [self.repo.write(path, value, create=True), self.repo.write(self.ep(uid, pid, eid) + "/Contacts/" + contact_id,
                                                                             {"contact": payload.get("contact", ""), "delivery": payload.get("delivery", ""), "created_at": now()}, create=True)]
        await self.repo.commit(writes + (extra_writes or []))
        return {**value, "id": oid}

    async def patch_order(self, uid, pid, eid, oid, payload):
        await self.repo.experiment(uid, pid, eid)
        path = self.ep(uid, pid, eid) + "/Orders/" + self.repo.ident(oid)
        o = await self.repo.get(path)
        version(o, payload.pop("expected_version"))
        net = payload["amount_received_vnd"] - payload["refund_vnd"]
        payment = "refunded" if payload["refund_vnd"] and not net else (
            "paid" if net >= o["total_vnd"] and o["total_vnd"] > 0 else (
                "partial" if net > 0 else "unpaid"))
        return await self.repo.put(path, {**o, **payload, "payment_status": payment, "version": o["version"] + 1, "updated_at": now()}, o)

    async def all_items(self, path):
        items, cursor = [], None
        while True:
            page = await self.repo.list(path, limit=100, cursor=cursor)
            items.extend(page["items"])
            cursor = page.get("next_cursor")
            if not cursor:
                return items
            if len(items) >= 10000:
                raise V2Error("evidence_too_large", "Hãy chọn kỳ/phép thử nhỏ hơn để đánh giá.", 413)

    async def evidence(self, uid, pid, eid):
        await self.repo.experiment(uid, pid, eid)
        ep = self.ep(uid, pid, eid)
        obs = await self.all_items(ep + "/Observations")
        orders = await self.all_items(ep + "/Orders")
        return obs, orders, metrics(obs, orders)

    async def preview_import(self, uid, pid, eid, data, filename):
        await self.repo.experiment(uid, pid, eid)
        headers, rows = parse_table(data, filename)
        iid = hashlib.sha256(data).hexdigest()[:40]
        path = self.ep(uid, pid, eid) + "/Imports/" + iid
        existing = await self.repo.get(path, optional=True)
        if existing:
            return existing
        chunks = [rows[i:i + 100] for i in range(0, len(rows), 100)]
        # Chunks are bounded below Firestore document and atomic-write limits.
        for i, chunk in enumerate(chunks):
            await self.repo.put(path + f"/Rows/{i:04d}", {"rows": chunk, "created_at": now()})
        return await self.repo.put(path, {"headers": headers, "row_count": len(rows), "chunks": len(chunks),
                                          "source_type": "xlsx" if filename.lower().endswith(".xlsx") else "csv", "state": "preview", "mapping": {},
                                          "committed_chunks": 0, "imported": 0, "created_at": now(), "updated_at": now()}, create=True)

    async def map_import(self, uid, pid, eid, iid, mapping):
        await self.repo.experiment(uid, pid, eid)
        path = self.ep(uid, pid, eid) + "/Imports/" + self.repo.ident(iid)
        imp = await self.repo.get(path)
        if imp["state"] != "preview":
            raise V2Error("import_started", "Import đã bắt đầu; mapping được giữ cố định.", 409)
        if not set(mapping.values()) <= set(imp["headers"]):
            raise V2Error("invalid_mapping", "Có cột không tồn tại.")
        valid, invalid, duplicates, sample = 0, 0, 0, []
        seen = {}
        ep = self.ep(uid, pid, eid)
        for index in range(imp["chunks"]):
            chunk = await self.repo.get(path + f"/Rows/{index:04d}")
            candidates = normalize_rows(chunk["rows"], mapping, imp["source_type"])
            guard_paths = [ep + "/EvidenceKeys/" + row["fingerprint"] for row in candidates if row.get("fingerprint")]
            guards = await self.repo.get_many(guard_paths)
            obs_paths = [ep + "/Observations/" + g["observation_id"] for g in guards.values() if g.get("observation_id")]
            prior_obs = await self.repo.get_many(obs_paths)
            for row in candidates:
                if row.get("fingerprint"):
                    oid = row["fingerprint"][:40]
                    prior = guards.get(ep + "/EvidenceKeys/" + row["fingerprint"])
                    previous = prior_obs.get(ep + "/Observations/" + prior["observation_id"]) if prior else seen.get(oid)
                    if previous and row["candidate"] and previous["value"] != row["candidate"]["value"]:
                        row["errors"] = ["Nguồn đã có số liệu khác; dùng sửa có lịch sử."]
                        row["candidate"] = None
                        row["duplicate"] = False
                    else:
                        row["duplicate"] = row["duplicate"] or oid in seen or prior is not None
                    if row["candidate"]:
                        seen[oid] = row["candidate"]
                invalid += bool(row["errors"])
                duplicates += bool(row["duplicate"])
                valid += bool(row["candidate"]) and not row["duplicate"]
            await self.repo.put(path + f"/Candidates/{index:04d}", {"rows": candidates, "created_at": now()})
            if len(sample) < 100:
                sample.extend(candidates[:100 - len(sample)])
        return await self.repo.put(path, {**imp, "mapping": mapping, "preview": sample, "valid_count": valid,
                                          "error_count": invalid, "duplicate_count": duplicates, "mapped": True, "updated_at": now()}, imp)

    async def commit_import(self, uid, pid, eid, iid, skip_errors):
        e = await self.repo.experiment(uid, pid, eid)
        path = self.ep(uid, pid, eid) + "/Imports/" + self.repo.ident(iid)
        imp = await self.repo.get(path)
        if imp["state"] == "committed":
            return imp
        if not imp.get("mapped"):
            raise V2Error("mapping_required", "Kiểm tra mapping và preview trước khi lưu.")
        if imp.get("error_count") and not skip_errors:
            raise V2Error("import_errors", "Có dòng lỗi; chọn bỏ qua dòng lỗi hoặc sửa tệp.")
        if imp["state"] == "preview":
            imp = await self.repo.put(path, {**imp, "state": "committing", "plan_version_id": e.get("active_plan_id")}, imp)
        ep = self.ep(uid, pid, eid)
        for index in range(imp["committed_chunks"], imp["chunks"]):
            rows = (await self.repo.get(path + f"/Candidates/{index:04d}"))["rows"]
            check_paths = []
            for row in rows:
                if row["candidate"] and not row["duplicate"]:
                    oid = row["fingerprint"][:40]
                    check_paths.append(ep + "/EvidenceKeys/" + row["fingerprint"])
                    check_paths.append(ep + "/Observations/" + oid)
            existing_docs = await self.repo.get_many(check_paths)
            writes, count, seen = [], 0, set()
            for row in rows:
                if not row["candidate"] or row["duplicate"]:
                    continue
                oid = row["fingerprint"][:40]
                target = ep + "/Observations/" + oid
                evidence_key_path = ep + "/EvidenceKeys/" + row["fingerprint"]
                if oid in seen or evidence_key_path in existing_docs or target in existing_docs:
                    continue
                seen.add(oid)
                writes.append(self.repo.write(target, {**row["candidate"], "plan_version_id": imp["plan_version_id"],
                                                       "import_id": iid, "created_at": now()}, create=True))
                writes.append(
                    self.repo.write(
                        evidence_key_path, {
                            "observation_id": oid, "created_at": now()}, create=True))
                count += 1
            updated = {**imp, "committed_chunks": index + 1, "imported": imp["imported"] + count,
                       "state": "committed" if index + 1 == imp["chunks"] else "committing", "updated_at": now()}
            if updated["state"] == "committed":
                for chunk_index in range(imp["chunks"]):
                    writes.append(self.repo.remove_staging(path + f"/Rows/{chunk_index:04d}"))
                    writes.append(self.repo.remove_staging(path + f"/Candidates/{chunk_index:04d}"))
            await self.repo.commit(writes + [self.repo.write(path, updated, imp)])
            imp = await self.repo.get(path)
        return imp

    async def apply_review(self, uid, pid, eid, rid, expected, edits=None):
        ep = self.ep(uid, pid, eid)
        e = await self.repo.experiment(uid, pid, eid)
        review_path = ep + "/Reviews/" + self.repo.ident(rid)
        review = await self.repo.get(review_path)
        if review["status"] != "proposed" or review["based_on_plan_version"] != expected:
            raise V2Error("stale_review", "Đề xuất đã được áp dụng hoặc dựa trên kế hoạch cũ.", 409)
        if review.get("based_on_experiment_version") is not None and review["based_on_experiment_version"] != e["version"]:
            raise V2Error("stale_review", "Phép thử đã đổi sau lần đánh giá; tạo review mới trước khi áp dụng.", 409)
        if any(b == "changed_idea" for b in review.get("blocker_codes", [])):
            raise V2Error(
                "new_project_required",
                "Ý tưởng mới cần dự án mới; giữ nguyên phép thử hiện tại.",
                409)
        plan = await self.repo.get(ep + "/PlanVersions/" + self.repo.ident(e["active_plan_id"])) if e.get("active_plan_id") else None
        artifacts = copy.deepcopy(plan["artifacts"]) if plan else {
            "sales_copy": e.get("offer", ""), "order_form": {}, "costs": {"unit": "đơn", "period": "week"},
            "metrics": e.get("metric_definitions") or ["Ghi riêng tiếp cận, đặt hàng và thanh toán"],
            "tasks": review["next_steps"]}
        for change in review["proposed_changes"]:
            artifacts[change["field"]] = change["value"]
        if not any(c["field"] == "tasks" for c in review["proposed_changes"]):
            artifacts["tasks"] = review["next_steps"]
        if edits is not None:
            artifacts = Artifacts.model_validate(edits).model_dump()
        validated = Artifacts.model_validate(artifacts)
        available_cap = min(e["time_cap"], review.get("available_hours_cap", e["time_cap"]))
        if sum(t.estimated_minutes for t in validated.tasks if t.status != "done") > available_cap * 60:
            raise V2Error("review_time_cap", "Kế hoạch điều chỉnh vượt quỹ giờ thực tế của lần cập nhật.")
        return await self.new_plan(uid, pid, eid, artifacts, expected, "Áp dụng review " + rid, proposal=(review_path, review))

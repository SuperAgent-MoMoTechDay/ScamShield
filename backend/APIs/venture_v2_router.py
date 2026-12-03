from typing import Annotated, Any, Literal
from uuid import uuid4
import httpx
from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, Response, UploadFile, HTTPException
from pydantic import Field, ValidationError
from backend.Database.user_account import FirebaseError
from backend.Database.venture_v2_projects import Projects, public
from backend.Database.venture_v2_jobs import now
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.service import Service, version
from backend.VentureAdvisor_V2.schemas import (Model, Input, CreateProject, ExperimentInput, PlanInput, TaskInput,
                                               CostInput, ObservationInput, OrderInput, OrderPatch, CheckInInput, FormInput, Artifacts, Cashflow)
from backend.VentureAdvisor_V2.calculations import calculate
from backend.VentureAdvisor_V2.imports import safe_csv
from .database_router import get_bearer_token, get_user_account

router = APIRouter(prefix="/api/venture-v2", tags=["Venture V2"])
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")]
Key = Annotated[str | None, Header(alias="Idempotency-Key", max_length=200)]


class ProjectPatch(Model):
    expected_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=160)
    current_input: Input | None = None
    archived: bool | None = None


class ExperimentPatch(Model):
    expected_version: int = Field(ge=1)
    status: Literal["draft", "active", "completed", "stopped"] | None = None
    hypothesis: str | None = Field(default=None, min_length=5, max_length=2000)
    success_rule: str | None = Field(default=None, max_length=2000)
    stop_rule: str | None = Field(default=None, max_length=2000)
    end_at: str | None = None


class TaskPatch(TaskInput):
    expected_version: int = Field(ge=1)


class Expected(Model):
    expected_version: int = Field(ge=0)


class Apply(Expected):
    artifacts: Artifacts | None = None


class ReviewRequest(Model):
    checkin_id: Id


class Notes(Model):
    notes: str = Field(min_length=1, max_length=12000)


class Mapping(Model):
    mapping: dict[str, str] = Field(max_length=10)


class ImportCommit(Model):
    skip_errors: bool = False


class FormPatch(FormInput):
    expected_version: int = Field(ge=1)


_projects_cache: dict[int, Projects] = {}


async def repository() -> Projects:
    try:
        accounts = get_user_account()
    except (ValueError, HTTPException):
        raise V2Error("firebase_not_configured", "Chưa cấu hình Firebase cho mô-đun Tư vấn khởi nghiệp.", 503) from None
    key = id(accounts)
    cached = _projects_cache.get(key)
    if cached is None or cached.accounts is not accounts:
        cached = Projects(accounts)
        _projects_cache.clear()
        _projects_cache[key] = cached
    return cached


def _job_projection(j: dict) -> dict:
    return public({k: j.get(k) for k in ("id", "project_id", "type", "state", "stage", "input_revision",
                  "attempt", "result_ref", "error_code", "error_message", "retryable", "created_at", "updated_at")})


async def v2_token(authorization: Annotated[str | None, Header()] = None):
    if not authorization or not authorization.startswith("Bearer ") or not authorization[7:].strip():
        raise V2Error("authentication_required", "Đăng nhập để tiếp tục dự án.", 401)
    return authorization[7:].strip()


async def context(response: Response, token=Depends(v2_token), repo=Depends(repository)):
    response.headers["Cache-Control"] = "no-store"
    try:
        uid = await repo.uid(token)
    except FirebaseError:
        raise V2Error(
            "authentication_required",
            "Phiên đăng nhập không hợp lệ; vui lòng đăng nhập lại.",
            401) from None
    return uid, Service(repo), token


def job_response(job, request):
    wakeup = getattr(request.app.state, "venture_v2_wakeup", None)
    if wakeup is not None:
        wakeup.set()
    return {"job_id": job["id"], "project_id": job["project_id"],
            "state": job["state"], "type": job["type"], "status_url": "/api/venture-v2/jobs/" + job["id"]}


@router.post("/projects", status_code=201)
async def create_project(payload: CreateProject, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.create_project(uid, payload.model_dump(), idempotency_key))


@router.get("/projects")
async def projects(limit: int = Query(20, ge=1, le=100), cursor: str | None = Query(
        None, max_length=8192), archived: bool | None = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    collection = f"UserAccount/{svc.repo.ident(uid)}/VentureV2Projects"
    if archived is None:
        return public(await svc.repo.list(collection, limit, cursor, "updated_at desc, __name__ desc"))
    matched, next_cursor = [], cursor
    for _ in range(10):
        page = await svc.repo.list(collection, limit, next_cursor, "updated_at desc, __name__ desc")
        matched.extend(p for p in page["items"] if p.get("archived", False) == archived)
        next_cursor = page.get("next_cursor")
        if len(matched) >= limit or not next_cursor:
            break
    return public({"items": matched[:limit], "next_cursor": next_cursor})


@router.get("/projects/{pid}")
async def project(pid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.repo.project(uid, pid))


@router.patch("/projects/{pid}")
async def patch_project(pid: Id, payload: ProjectPatch, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.patch_project(uid, pid, payload.model_dump(exclude_none=True)))


@router.post("/projects/{pid}/research", status_code=202)
async def research(pid: Id, request: Request, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, token = ctx
    p = await svc.repo.project(uid, pid)
    if p.get("archived"):
        raise V2Error("project_archived", "Khôi phục dự án trước khi nghiên cứu.", 409)
    inp = p["current_input"]
    cashflow = inp.get("personal_cashflow")
    if inp.get("use_saved_cashflow"):
        try:
            profile = await svc.repo.accounts.get_personal_cashflow(token)
            cashflow = profile.get("personal_cashflow")
        except FirebaseError:
            raise V2Error(
                "cashflow_unavailable",
                "Không đọc được dòng tiền. Thử lại hoặc bỏ chọn dùng dòng tiền đã lưu.",
                503,
                True) from None
        if cashflow is None:
            raise V2Error("cashflow_missing", "Chưa có hồ sơ dòng tiền. Bỏ chọn sử dụng hồ sơ để tiếp tục.")
    if cashflow is not None:
        try:
            cashflow = Cashflow.model_validate(cashflow).model_dump()
        except ValidationError:
            raise V2Error(
                "cashflow_incomplete",
                "Dòng tiền thiếu trường hoặc không hợp lệ; cập nhật hồ sơ hoặc bỏ chọn dùng hồ sơ.") from None
    payload = {
        "input_revision": p["input_revision"],
        "input_snapshot": inp,
        "cashflow_snapshot": cashflow,
        "cashflow_captured_at": now() if cashflow else None}
    return job_response(await svc.jobs.enqueue(uid, pid, "research", payload, idempotency_key), request)


@router.get("/jobs/{jid}")
async def job(jid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    return _job_projection(await svc.jobs.owned(uid, jid))


@router.post("/jobs/{jid}/cancel")
async def cancel(jid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    return _job_projection(await svc.jobs.cancel(uid, jid))


@router.get("/projects/{pid}/reports")
async def reports(pid: Id, limit: int = Query(20, ge=1, le=100),
                  cursor: str | None = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    page = await svc.repo.list(svc.pp(uid, pid) + "/ResearchReports", limit, cursor)
    page["items"] = [{k: r.get(k) for k in ("id", "headline", "created_at",
                                            "input_revision", "quality_status")} for r in page["items"]]
    return public(page)


@router.get("/projects/{pid}/reports/{rid}")
async def report(pid: Id, rid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    r = await svc.repo.get(svc.pp(uid, pid) + "/ResearchReports/" + rid)
    return public(r)


@router.get("/projects/{pid}/reports/{rid}/sources")
async def sources(pid: Id, rid: Id, limit: int = Query(30, ge=1, le=100),
                  cursor: str | None = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    path = svc.pp(uid, pid) + "/ResearchReports/" + rid
    await svc.repo.get(path)
    return public(await svc.repo.list(path + "/Sources", limit, cursor, "__name__ asc"))


@router.post("/projects/{pid}/experiments", status_code=201)
async def create_experiment(pid: Id, payload: ExperimentInput,
                            idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.create_experiment(uid, pid, payload.model_dump(), idempotency_key))


@router.get("/projects/{pid}/experiments")
async def experiments(pid: Id, limit: int = Query(20, ge=1, le=100),
                      cursor: str | None = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    return public(await svc.repo.list(svc.pp(uid, pid) + "/Experiments", limit, cursor))


@router.get("/projects/{pid}/experiments/{eid}")
async def experiment(pid: Id, eid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.repo.experiment(uid, pid, eid))


@router.patch("/projects/{pid}/experiments/{eid}")
async def patch_experiment(pid: Id, eid: Id, payload: ExperimentPatch, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    version(e, payload.expected_version)
    return public(await svc.repo.put(svc.ep(uid, pid, eid), {**e, **payload.model_dump(exclude_none=True, exclude={"expected_version"}),
                                                             "version": e["version"] + 1, "updated_at": now()}, e))


@router.post("/projects/{pid}/experiments/{eid}/kit", status_code=202)
async def kit(pid: Id, eid: Id, request: Request, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    ep = svc.ep(uid, pid, eid)
    current_plan = await svc.repo.get(ep + "/PlanVersions/" + svc.repo.ident(e["active_plan_id"])) if e.get("active_plan_id") else None
    tasks = [t for t in await svc.all_items(ep + "/Tasks") if t.get("plan_version_id") == e.get("active_plan_id")]
    return job_response(await svc.jobs.enqueue(uid, pid, "kit", {"experiment_id": eid, "based_on_plan_version": e["active_plan_version"],
                                                               "experiment_snapshot": public(e), "plan_snapshot": public(current_plan),
                                                               "task_snapshot": public(tasks)}, idempotency_key), request)


@router.get("/projects/{pid}/experiments/{eid}/plans/{vid}")
async def plan(pid: Id, eid: Id, vid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return public(await svc.repo.get(svc.ep(uid, pid, eid) + "/PlanVersions/" + vid))


@router.post("/projects/{pid}/experiments/{eid}/plans", status_code=201)
async def save_plan(pid: Id, eid: Id, payload: PlanInput, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.new_plan(uid, pid, eid, payload.artifacts.model_dump(), payload.expected_version, payload.change_reason))


@router.post("/projects/{pid}/experiments/{eid}/cost-preview")
async def cost_preview(pid: Id, eid: Id, payload: CostInput, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return calculate(payload)


@router.post("/projects/{pid}/experiments/{eid}/tasks", status_code=201)
async def create_task(pid: Id, eid: Id, payload: TaskInput, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    return public(await svc.repo.put(svc.ep(uid, pid, eid) + "/Tasks/" + uuid4().hex, {**payload.model_dump(),
                                                                                       "experiment_id": eid, "plan_version_id": e.get("active_plan_id"), "version": 1, "created_at": now(), "updated_at": now()}, create=True))


@router.patch("/projects/{pid}/experiments/{eid}/tasks/{tid}")
async def patch_task(pid: Id, eid: Id, tid: Id, payload: TaskPatch, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    path = svc.ep(uid, pid, eid) + "/Tasks/" + tid
    task = await svc.repo.get(path)
    version(task, payload.expected_version)
    return public(await svc.repo.put(path, {**task, **payload.model_dump(exclude={"expected_version"}), "version": task["version"] + 1, "updated_at": now()}, task))


@router.post("/projects/{pid}/experiments/{eid}/observations", status_code=201)
async def observation(pid: Id, eid: Id, payload: ObservationInput,
                      idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    if not idempotency_key:
        raise V2Error("idempotency_required", "Cần mã yêu cầu.")
    return public(await svc.add_observation(uid, pid, eid, payload.model_dump(), idempotency_key))


@router.post("/projects/{pid}/experiments/{eid}/observations/{oid}/corrections", status_code=201)
async def correction(pid: Id, eid: Id, oid: Id, payload: ObservationInput,
                     idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    if not idempotency_key:
        raise V2Error("idempotency_required", "Cần mã yêu cầu.")
    return public(await svc.add_observation(uid, pid, eid, payload.model_dump(), idempotency_key, supersedes=oid))


@router.post("/projects/{pid}/experiments/{eid}/orders", status_code=201)
async def order(pid: Id, eid: Id, payload: OrderInput, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    if not idempotency_key:
        raise V2Error("idempotency_required", "Cần mã yêu cầu.")
    return public(await svc.add_order(uid, pid, eid, payload.model_dump(), idempotency_key))


@router.patch("/projects/{pid}/experiments/{eid}/orders/{oid}")
async def patch_order(pid: Id, eid: Id, oid: Id, payload: OrderPatch, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.patch_order(uid, pid, eid, oid, payload.model_dump()))


@router.get("/projects/{pid}/experiments/{eid}/orders/{oid}/contact")
async def order_contact(pid: Id, eid: Id, oid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    order = await svc.repo.get(svc.ep(uid, pid, eid) + "/Orders/" + oid)
    return public(await svc.repo.get(svc.ep(uid, pid, eid) + "/Contacts/" + svc.repo.ident(order["contact_ref"])))


@router.get("/projects/{pid}/experiments/{eid}/metrics")
async def get_metrics(pid: Id, eid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    return (await svc.evidence(uid, pid, eid))[2]


@router.post("/projects/{pid}/experiments/{eid}/imports", status_code=201)
async def upload(pid: Id, eid: Id, file: UploadFile = File(...), ctx=Depends(context)):
    uid, svc, _ = ctx
    data = await file.read(5 * 1024 * 1024 + 1)
    await file.close()
    return public(await svc.preview_import(uid, pid, eid, data, file.filename or ""))


@router.get("/projects/{pid}/experiments/{eid}/imports/{iid}")
async def get_import(pid: Id, eid: Id, iid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return public(await svc.repo.get(svc.ep(uid, pid, eid) + "/Imports/" + iid))


@router.post("/projects/{pid}/experiments/{eid}/imports/{iid}/mapping")
async def map_import(pid: Id, eid: Id, iid: Id, payload: Mapping, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.map_import(uid, pid, eid, iid, payload.mapping))


@router.post("/projects/{pid}/experiments/{eid}/imports/{iid}/commit")
async def commit_import(pid: Id, eid: Id, iid: Id, payload: ImportCommit, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.commit_import(uid, pid, eid, iid, payload.skip_errors))


@router.post("/projects/{pid}/experiments/{eid}/note-extractions", status_code=202)
async def notes(pid: Id, eid: Id, payload: Notes, request: Request, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return job_response(await svc.jobs.enqueue(uid, pid, "notes", {"experiment_id": eid, "notes": payload.notes}, idempotency_key), request)


@router.get("/projects/{pid}/experiments/{eid}/note-extractions/{nid}")
async def note_preview(pid: Id, eid: Id, nid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return public(await svc.repo.get(svc.ep(uid, pid, eid) + "/NoteExtractions/" + nid))


@router.post("/projects/{pid}/experiments/{eid}/checkins", status_code=201)
async def checkin(pid: Id, eid: Id, payload: CheckInInput, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    from backend.Database.venture_v2_jobs import digest
    if not idempotency_key:
        raise V2Error("idempotency_required", "Cần mã yêu cầu.")
    if payload.observation_ids:
        ep = svc.ep(uid, pid, eid)
        paths = [ep + "/Observations/" + svc.repo.ident(oid) for oid in payload.observation_ids]
        found = await svc.repo.get_many(paths)
        if len(found) < len(set(paths)):
            raise V2Error("not_found", "Không tìm thấy dữ liệu.", 404)
    cid = digest([eid, "checkin", idempotency_key])[:40]
    path = svc.ep(uid, pid, eid) + "/CheckIns/" + cid
    data = payload.model_dump()
    payload_hash = digest(data)
    existing = await svc.repo.get(path, optional=True)
    if existing:
        if existing.get("request_hash") and existing["request_hash"] != payload_hash:
            raise V2Error("idempotency_conflict", "Cùng mã yêu cầu nhưng dữ liệu khác.", 409)
        return public(existing)
    return public(await svc.repo.put(path, {**data, "request_hash": payload_hash, "plan_version_id": e.get("active_plan_id"), "created_at": now()}, create=True))


@router.post("/projects/{pid}/experiments/{eid}/reviews", status_code=202)
async def review(pid: Id, eid: Id, payload: ReviewRequest, request: Request, idempotency_key: Key = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    check = await svc.repo.get(svc.ep(uid, pid, eid) + "/CheckIns/" + payload.checkin_id)
    obs, orders, totals = await svc.evidence(uid, pid, eid)
    tasks = [t for t in await svc.all_items(svc.ep(uid, pid, eid) + "/Tasks") if t.get("plan_version_id") == e.get("active_plan_id")]
    # Snapshot exact IDs and values at acceptance, not whichever evidence exists at worker execution.
    return job_response(await svc.jobs.enqueue(uid, pid, "review", {"experiment_id": eid, "experiment_snapshot": public(e),
                                                                    "task_snapshot": public(tasks), "checkin": public(check),
                                                                    "based_on_plan_version": e["active_plan_version"], "plan_id": e.get("active_plan_id"), "evidence_cutoff": now(),
                                                                    "observations": public(obs), "orders": public(orders), "metrics": totals}, idempotency_key), request)


@router.get("/projects/{pid}/experiments/{eid}/reviews/{rid}")
async def get_review(pid: Id, eid: Id, rid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return public(await svc.repo.get(svc.ep(uid, pid, eid) + "/Reviews/" + rid))


@router.post("/projects/{pid}/experiments/{eid}/reviews/{rid}/apply")
async def apply(pid: Id, eid: Id, rid: Id, payload: Apply, ctx=Depends(context)):
    uid, svc, _ = ctx
    return public(await svc.apply_review(uid, pid, eid, rid, payload.expected_version, payload.artifacts.model_dump() if payload.artifacts else None))


@router.get("/projects/{pid}/experiments/{eid}/export")
async def export(pid: Id, eid: Id, type: Literal["costs",
                 "results", "orders"] = "results", ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    if type == "costs":
        if not e.get("active_plan_id"):
            raise V2Error("no_active_plan", "Chưa có kế hoạch chi phí để xuất CSV.", 404)
        plan = await svc.repo.get(svc.ep(uid, pid, eid) + "/PlanVersions/" + svc.repo.ident(e["active_plan_id"]))
        rows = [["field", "value"]] + [[k, str(v)] for k, v in plan["artifacts"]["costs"].items()]
    else:
        items = await svc.all_items(svc.ep(uid, pid, eid) + ("/Orders" if type == "orders" else "/Observations"))
        headers = [
            "id",
            "status",
            "payment_status",
            "total_vnd",
            "amount_received_vnd",
            "refund_vnd",
            "source_ref"] if type == "orders" else [
            "id",
            "kind",
            "value",
            "unit",
            "period",
            "source_type",
            "source_ref",
            "cohort",
            "notes"]
        rows = [headers] + [[item.get(h, "") for h in headers] for item in items]
    return Response("\ufeff" + safe_csv(rows), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="venture-{type}.csv"', "Cache-Control": "no-store"})


@router.get("/projects/{pid}/experiments/{eid}/kit-drafts/{kid}")
async def kit_draft(pid: Id, eid: Id, kid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    return public(await svc.repo.get(svc.ep(uid, pid, eid) + "/KitDrafts/" + kid))


@router.get("/projects/{pid}/experiments/{eid}/{resource}")
async def list_resource(pid: Id, eid: Id, resource: Literal["plans", "tasks", "observations", "orders", "checkins", "reviews",
                        "kit-drafts", "note-extractions"], limit: int = Query(30, ge=1, le=100), cursor: str | None = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, eid)
    names = {
        "plans": "PlanVersions",
        "tasks": "Tasks",
        "observations": "Observations",
        "orders": "Orders",
        "checkins": "CheckIns",
        "reviews": "Reviews",
        "kit-drafts": "KitDrafts",
        "note-extractions": "NoteExtractions"}
    return public(await svc.repo.list(svc.ep(uid, pid, eid) + "/" + names[resource], limit, cursor))


@router.post("/projects/{pid}/experiments/{eid}/reviews/{rid}/keep")
async def keep_review(pid: Id, eid: Id, rid: Id, payload: Expected, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, eid)
    if e["active_plan_version"] != payload.expected_version:
        raise V2Error("version_conflict", "Kế hoạch đã thay đổi. Tải lại trước khi quyết định.", 409)
    path = svc.ep(uid, pid, eid) + "/Reviews/" + rid
    review = await svc.repo.get(path)
    if review["status"] != "proposed":
        raise V2Error("review_decided", "Đề xuất này đã được xử lý.", 409)
    return public(await svc.repo.put(path, {**review, "status": "kept", "decided_at": now()}, review))

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, Header, Request, Response
from backend.Database.venture_v2_projects import public
from backend.Database.venture_v2_jobs import digest, now
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.schemas import FormInput, PublicOrder
from backend.VentureAdvisor_V2.service import Service, version
from .venture_v2_router import context, repository, Id, FormPatch

router = APIRouter(prefix="/api/venture-v2", tags=["Venture V2 order forms"])


def active(form):
    if form.get("status") != "open" or (form.get("expires_at") and form["expires_at"] <= now()):
        raise V2Error("form_closed", "Biểu mẫu đã đóng hoặc hết hạn.", 410)


@router.post("/projects/{pid}/order-forms", status_code=201)
async def create_form(pid: Id, payload: FormInput, idempotency_key: Annotated[str | None, Header(
        alias="Idempotency-Key", max_length=200)] = None, ctx=Depends(context)):
    uid, svc, _ = ctx
    e = await svc.repo.experiment(uid, pid, payload.experiment_id)
    if not idempotency_key:
        raise V2Error("idempotency_required", "Cần mã yêu cầu.")
    fid = digest([uid, pid, "form", idempotency_key])[:40]
    path = svc.pp(uid, pid) + "/OrderForms/" + fid
    existing = await svc.repo.get(path, optional=True)
    if existing:
        if existing.get("request_hash") != digest(payload.model_dump()):
            raise V2Error("idempotency_conflict", "Cùng mã yêu cầu nhưng dữ liệu khác.", 409)
        return public(existing)
    return public(await svc.repo.put(path, {**payload.model_dump(), "request_hash": digest(payload.model_dump()),
                                            "status": "draft", "offer_version": e["active_plan_version"], "version": 1,
                                            "token_hash": None, "created_at": now(), "updated_at": now()}, create=True))


@router.get("/projects/{pid}/order-forms")
async def forms(pid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    return public(await svc.repo.list(svc.pp(uid, pid) + "/OrderForms"))


@router.get("/projects/{pid}/order-forms/{fid}")
async def form(pid: Id, fid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    return public(await svc.repo.get(svc.pp(uid, pid) + "/OrderForms/" + fid))


@router.patch("/projects/{pid}/order-forms/{fid}")
async def patch_form(pid: Id, fid: Id, payload: FormPatch, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.experiment(uid, pid, payload.experiment_id)
    path = svc.pp(uid, pid) + "/OrderForms/" + fid
    old = await svc.repo.get(path)
    version(old, payload.expected_version)
    if old["status"] == "open":
        raise V2Error("form_open", "Đóng form trước khi thay đổi đề nghị bán.", 409)
    return public(await svc.repo.put(path, {**old, **payload.model_dump(exclude={"expected_version"}),
                                            "version": old["version"] + 1, "offer_version": old["offer_version"] + 1, "updated_at": now()}, old))


@router.post("/projects/{pid}/order-forms/{fid}/publish")
async def publish(pid: Id, fid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    path = svc.pp(uid, pid) + "/OrderForms/" + fid
    form = await svc.repo.get(path)
    if form.get("expires_at") and form["expires_at"] <= now():
        raise V2Error("form_expired", "Cần chọn ngày hết hạn mới.")
    token = secrets.token_urlsafe(32)
    hashed = hashlib.sha256(token.encode()).hexdigest()
    writes = [svc.repo.write(path, {**form, "status": "open", "token_hash": hashed, "version": form["version"] + 1, "updated_at": now()}, form),
              svc.repo.write("VentureV2PublicForms/" + hashed, {"owner_uid": uid, "project_id": pid,
                                                                "form_id": fid, "created_at": now()}, create=True)]
    await svc.repo.commit(writes)
    return {"form_id": fid, "token": token, "path": "/venture-order/" + token, "status": "open"}


@router.post("/projects/{pid}/order-forms/{fid}/close")
async def close(pid: Id, fid: Id, ctx=Depends(context)):
    uid, svc, _ = ctx
    await svc.repo.project(uid, pid)
    path = svc.pp(uid, pid) + "/OrderForms/" + fid
    f = await svc.repo.get(path)
    return public(await svc.repo.put(path, {**f, "status": "closed", "token_hash": None, "version": f["version"] + 1, "updated_at": now()}, f))


async def public_context(token, repo):
    if not 30 <= len(token) <= 100 or any(
            c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in token):
        raise V2Error("not_found", "Không tìm thấy biểu mẫu.", 404)
    hashed = hashlib.sha256(token.encode()).hexdigest()
    index = await repo.get("VentureV2PublicForms/" + hashed)
    svc = Service(repo)
    path = svc.pp(index["owner_uid"], index["project_id"]) + "/OrderForms/" + repo.ident(index["form_id"])
    f = await repo.get(path)
    if f.get("token_hash") != hashed:
        raise V2Error("form_closed", "Liên kết đã bị thu hồi.", 410)
    active(f)
    return index, f, path, svc, hashed


@router.get("/public/order-forms/{token}")
async def public_form(token: str, response: Response, repo=Depends(repository)):
    _, f, _, _, _ = await public_context(token, repo)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return {k: f.get(k) for k in ("title", "description", "items", "require_contact",
                                  "delivery_options", "expires_at", "offer_version")}


def _client_ip(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    # Only trust X-Real-IP when arriving via the local Nginx reverse proxy.
    if host in ("127.0.0.1", "::1"):
        forwarded = (request.headers.get("x-real-ip") or "").strip()
        if forwarded:
            return forwarded[:64]
    return host


@router.post("/public/order-forms/{token}/orders", status_code=201)
async def submit(token: str, payload: PublicOrder, request: Request, response: Response, idempotency_key: Annotated[str, Header(
        alias="Idempotency-Key", min_length=8, max_length=128)], repo=Depends(repository)):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    address = _client_ip(request)
    for attempt in range(3):
        index, form, path, svc, hashed = await public_context(token, repo)
        if payload.website:
            raise V2Error("invalid_submission", "Không thể gửi biểu mẫu.")
        if form["require_contact"] and not payload.contact.strip():
            raise V2Error("contact_required", "Vui lòng điền thông tin liên hệ.")
        if payload.delivery not in form["delivery_options"]:
            raise V2Error("delivery_invalid", "Chọn cách nhận hàng trong biểu mẫu.")
        if any(not k.isdigit() or str(int(k)) != k or int(k) >= len(form["items"]) for k in payload.quantities):
            raise V2Error("item_invalid", "Mặt hàng không thuộc biểu mẫu.")
        items = [{**form["items"][int(i)], "quantity": q} for i, q in payload.quantities.items() if q > 0]
        if not items:
            raise V2Error("quantity_required", "Chọn ít nhất một sản phẩm.")
        bucket = now()[:16]
        rate_path = "VentureV2RateLimits/" + digest([hashed, address, bucket])
        rate = await repo.get(rate_path, optional=True)
        if (rate or {}).get("count", 0) >= 8:
            raise V2Error("rate_limit", "Bạn gửi quá nhiều lần. Vui lòng chờ một phút.", 429, True)
        # Check form updateTime at the same atomic commit as the order, preventing close/submit races.
        writes = [repo.write(rate_path, {"count": (rate or {}).get("count", 0) + 1, "created_at": now()}, rate, create=rate is None),
                  repo.write(path, {**form, "last_submission_at": now()}, form)]
        try:
            order = await svc.add_order(index["owner_uid"], index["project_id"], form["experiment_id"],
                                        {"items": items, "contact": payload.contact, "delivery": payload.delivery,
                                            "source_ref": "form:" + hashed[:16] + ":" + idempotency_key},
                                        idempotency_key, public_offer=form["offer_version"], extra_writes=writes)
            return {"received": True, "reference": order["id"][:12], "status": "pending",
                    "message": "Đã nhận yêu cầu đặt hàng. Chủ dự án sẽ liên hệ xác nhận; chưa xác nhận thanh toán."}
        except V2Error as exc:
            if exc.code == "version_conflict" and attempt < 2:
                continue
            raise

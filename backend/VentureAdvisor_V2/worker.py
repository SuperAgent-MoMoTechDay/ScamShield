"""V2 jobs run inside the existing API application's lifespan."""
import asyncio
import json
import logging
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pydantic import Field
from backend.Database.venture_v2_projects import public
from backend.Database.venture_v2_jobs import Jobs, now
from .config import settings
from .errors import V2Error
from .schemas import CostInput, Kit, Model, ObservationInput, ReviewOutput, TaskInput
from .calculations import budget_limit, calculate
from .providers.deepseek import research
from .providers.sol import generate
from .prompts import read_prompt
from .service import Service, effective_cashflow
from .tracking import BLOCKER_ACTIONS, effective_observations, validate_review

logger = logging.getLogger("venture_v2.worker")


class NoteOutput(Model):
    candidates: list[ObservationInput] = Field(max_length=100)
    limitations: list[str] = Field(default_factory=list)


async def run_job(repo, job):
    jobs, svc, cfg = Jobs(repo), Service(repo), settings()
    uid, pid = job["owner_uid"], job["project_id"]
    lock = asyncio.Lock()
    lease_lost = False

    async def update(**changes):
        nonlocal job
        async with lock:
            job = await jobs.update(job, **changes)

    async def execute():
        checkpoint = job.get("checkpoint", {})
        payload = job["payload"]
        rid = job["id"][:40]
        pp = svc.pp(uid, pid)
        if job["type"] == "research":
            if checkpoint.get("result"):
                result = checkpoint["result"]
            else:
                await update(provider_inflight=True)
                # Send business constraints, not account profile or cashflow details.
                inp = payload["input_snapshot"]
                limits = budget_limit(inp, payload.get("cashflow_snapshot"))
                brief = json.dumps({"idea_text": inp["idea_text"], "capital_vnd": inp["capital_vnd"],
                                    "weekly_hours": inp["weekly_hours"], "user_overrides": inp["user_overrides"],
                                    "constraints": {"capital_cap_vnd": limits["capital_cap_vnd"]}, "as_of": job["created_at"]}, ensure_ascii=False)

                async def stage(name):
                    await update(stage=name)
                result = await research(cfg, brief, stage)
                await update(provider_inflight=False, checkpoint={"result": result})
            await update(stage="calculate")
            costs = CostInput.model_validate(result.pop("costs", {}))
            result["calculation"] = calculate(costs)
            result["cost_inputs"] = costs.model_dump()
            result["constraints"] = budget_limit(
                payload["input_snapshot"], payload.get("cashflow_snapshot"))
            report_sources = result.pop("sources")
            result.update(input_snapshot=payload["input_snapshot"], cashflow_snapshot=payload.get("cashflow_snapshot"),
                          cashflow_captured_at=payload.get("cashflow_captured_at"), input_revision=job["input_revision"], created_at=now(), schema_version=2)
            await update(stage="persist")
            for attempt in range(2):
                p = await repo.project(uid, pid)
                # A changed draft retains the report's old input revision visibly.
                writes = [repo.write(pp + "/ResearchReports/" + rid, result, create=True),
                          repo.write(pp, {**p, "latest_report_id": rid, "cashflow_snapshot": payload.get("cashflow_snapshot"),
                                          "status": "researched", "updated_at": now()}, p)]
                for source in report_sources:
                    writes.append(
                        repo.write(
                            pp +
                            "/ResearchReports/" +
                            rid +
                            "/Sources/" +
                            source["id"],
                            source,
                            create=True))
                try:
                    async with lock:
                        await jobs.finish(job, writes, {"type": "report", "id": rid})
                    break
                except V2Error as exc:
                    if exc.code == "version_conflict" and attempt == 0:
                        continue
                    raise
        else:
            eid = payload["experiment_id"]
            e = await repo.experiment(uid, pid, eid)
            experiment_snapshot = payload.get("experiment_snapshot", public(e))
            ep = svc.ep(uid, pid, eid)
            if checkpoint.get("result"):
                output, meta = checkpoint["result"], checkpoint["meta"]
            else:
                await update(provider_inflight=True, stage="synthesize")
                if job["type"] == "kit":
                    p = await repo.project(uid, pid)
                    report_id = experiment_snapshot.get("report_id")
                    report = await repo.get(pp + "/ResearchReports/" + repo.ident(report_id)) if report_id else None
                    output, meta = await generate(cfg, Kit, read_prompt("validation_kit.md"),
                                                  {"experiment": experiment_snapshot, "report": public(report),
                                                   "current_plan": payload.get("plan_snapshot"), "current_tasks": payload.get("task_snapshot", []),
                                                   "reference_time": job["created_at"], "reference_timezone": "Asia/Ho_Chi_Minh",
                                                   "constraints": budget_limit(p["current_input"], effective_cashflow(p))})
                elif job["type"] == "notes":
                    output, meta = await generate(cfg, NoteOutput, read_prompt("notes_extract.md"),
                                                  {"notes": payload["notes"], "reference_time": job["created_at"], "reference_timezone": "Asia/Ho_Chi_Minh"})
                    for item in output["candidates"]:
                        item["source_type"] = "notes"
                elif job["type"] == "review":
                    observations = effective_observations(payload["observations"], payload["orders"])
                    evidence_ids = [o["id"] for o in observations +
                                    payload["orders"]] + [payload["checkin"]["id"]]
                    # PII contacts live in a separate collection and are never fetched here.
                    order_projection = [{k: o.get(k) for k in ("id",
                                                               "items",
                                                               "status",
                                                               "payment_status",
                                                               "amount_received_vnd",
                                                               "refund_vnd",
                                                               "created_at")} for o in payload["orders"]]
                    plan = await repo.get(ep + "/PlanVersions/" + repo.ident(payload["plan_id"])) if payload.get("plan_id") else None
                    output, meta = await generate(cfg, ReviewOutput, read_prompt("result_review.md") + "\n\n" + read_prompt("blocker_review.md"),
                                                  {"experiment": experiment_snapshot, "plan": public(plan), "checkin": payload["checkin"], "observations": public(observations),
                                                   "current_tasks": payload.get("task_snapshot", []), "reference_time": job["created_at"],
                                                   "reference_timezone": "Asia/Ho_Chi_Minh", "evidence_cutoff": payload["evidence_cutoff"],
                                                   "orders": order_projection, "metrics": payload["metrics"], "evidence_ids": evidence_ids, "blocker_guidance": BLOCKER_ACTIONS})
                    output = validate_review(output, evidence_ids, payload["checkin"])
                    time_cap = min(e["time_cap"], payload["checkin"]["available_hours"])
                    if sum(t["estimated_minutes"]
                           for t in output["next_steps"] if t["status"] != "done") > time_cap * 60:
                        raise V2Error(
                            "review_time_cap", "Bước tiếp theo vượt quỹ giờ thực tế đã khai.", 503)
                    for change in output["proposed_changes"]:
                        if change["field"] == "tasks":
                            tasks = [TaskInput.model_validate(t) for t in change["value"]]
                            if sum(t.estimated_minutes for t in tasks if t.status != "done") > time_cap * 60:
                                raise V2Error(
                                    "review_time_cap", "Các việc đề xuất vượt quỹ giờ thực tế đã khai.", 503)
                else:
                    raise V2Error("job_type", "Loại tác vụ không được hỗ trợ.")
                await update(provider_inflight=False, checkpoint={"result": output, "meta": meta})
            await update(stage="persist")
            if job["type"] == "kit":
                e = await repo.experiment(uid, pid, eid)
                if payload["based_on_plan_version"] != e["active_plan_version"]:
                    raise V2Error(
                        "version_conflict",
                        "Kế hoạch đã thay đổi trong lúc AI tạo bộ công cụ.",
                        409)
                # Regeneration saves an editable proposal; it never overwrites existing user work.
                proposal = {
                    **output,
                    "origin": "sol",
                    "provider_meta": meta,
                    "based_on_plan_version": e["active_plan_version"],
                    "created_at": now()}
                writes = [repo.write(ep + "/KitDrafts/" + rid, proposal, create=True)]
                ref = {"type": "kit_draft", "id": rid, "experiment_id": eid}
            elif job["type"] == "notes":
                writes = [repo.write(ep + "/NoteExtractions/" + rid,
                                     {**output, "provider_meta": meta, "created_at": now()}, create=True)]
                ref = {"type": "note_extraction", "id": rid, "experiment_id": eid}
            else:
                review = {**output, "checkin_id": payload["checkin"]["id"], "based_on_plan_version": payload["based_on_plan_version"],
                          "based_on_experiment_version": experiment_snapshot.get("version"),
                          "evidence_cutoff": payload["evidence_cutoff"], "blocker_codes": payload["checkin"]["blocker_codes"],
                          "available_hours_cap": min(e["time_cap"], payload["checkin"]["available_hours"]),
                          "provider_meta": meta, "status": "proposed", "created_at": now()}
                # Applying the proposal validates the final editable artifacts and constraints.
                writes = [repo.write(ep + "/Reviews/" + rid, review, create=True)]
                ref = {"type": "review", "id": rid, "experiment_id": eid}
            async with lock:
                await jobs.finish(job, writes, ref)

    work = asyncio.create_task(execute())

    async def heartbeat():
        nonlocal lease_lost
        while True:
            await asyncio.sleep(25)
            try:
                await update()
            except V2Error as exc:
                if exc.code == "lease_lost":
                    lease_lost = True
                    work.cancel()
                    return
                if exc.status >= 500:
                    continue
                raise

    heart = asyncio.create_task(heartbeat())
    try:
        async with asyncio.timeout(cfg.timeout):
            await work
    except asyncio.CancelledError:
        if lease_lost:
            current = await repo.get("VentureV2Jobs/" + job["id"])
            if current.get("lease_token") == job["lease_token"] and current["state"] == "cancel_requested":
                with suppress(V2Error):
                    await repo.put("VentureV2Jobs/" + job["id"], {**current, "state": "cancelled", "updated_at": now()}, current)
            return
        work.cancel()
        with suppress(asyncio.CancelledError):
            await work
        raise
    except Exception as exc:
        code = exc.code if isinstance(
            exc, V2Error) else (
            "job_timeout" if isinstance(
                exc, TimeoutError) else ("invalid_output" if isinstance(exc, ValueError) else "internal_error"))
        retryable = isinstance(exc, V2Error) and exc.retryable and job["attempt"] < 2
        if not isinstance(exc, (V2Error, TimeoutError, ValueError)):
            logger.error("Job failed with unexpected %s", type(exc).__name__)
        try:
            await update(state="queued" if retryable else ("timed_out" if isinstance(exc, TimeoutError) else "failed"),
                         error_code=code, error_message=exc.message if isinstance(
                exc, V2Error) else "Tác vụ chưa hoàn tất. Kiểm tra dữ liệu hoặc thử lại.",
                retryable=retryable, provider_inflight=False, next_attempt_at=(datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat())
        except V2Error:
            # cancel_requested is terminalized without allowing any late result commit.
            current = await repo.get("VentureV2Jobs/" + job["id"])
            if current.get("lease_token") == job["lease_token"] and current["state"] == "cancel_requested":
                with suppress(V2Error):
                    await repo.put("VentureV2Jobs/" + job["id"], {**current, "state": "cancelled", "updated_at": now()}, current)
    finally:
        if not work.done():
            work.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await work
        heart.cancel()
        with suppress(asyncio.CancelledError, V2Error):
            await heart


async def process_jobs(get_repository, wakeup, max_concurrency: int = 4):
    repo = None
    active: set[asyncio.Task] = set()

    def _on_done(task: asyncio.Task):
        active.discard(task)
        if not task.cancelled():
            exc = task.exception()
            if exc is not None:
                logger.error("Worker job task failed (%s)", type(exc).__name__)
        wakeup.set()

    try:
        while True:
            wakeup.clear()
            try:
                if repo is None:
                    repo = await get_repository()
                while len(active) < max_concurrency:
                    job = await Jobs(repo).claim()
                    if not job:
                        break
                    task = asyncio.create_task(run_job(repo, job))
                    active.add(task)
                    task.add_done_callback(_on_done)
            except Exception as exc:
                # Never print provider bodies, URLs, user input, tokens or credentials.
                detail = f": {exc.code}" if isinstance(exc, V2Error) else ""
                logger.error("Worker cycle failed (%s%s)", type(exc).__name__, detail)
            # Requests wake the local runner immediately; the timeout recovers old jobs after a restart.
            with suppress(TimeoutError):
                await asyncio.wait_for(wakeup.wait(), timeout=30)
    finally:
        for task in list(active):
            task.cancel()
        if active:
            await asyncio.gather(*active, return_exceptions=True)

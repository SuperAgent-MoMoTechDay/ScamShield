import copy
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError

from backend.APIs.app import create_app
from backend.APIs.venture_v2_router import repository
from backend.Database.venture_v2_jobs import Jobs
from backend.VentureAdvisor_V2.config import settings
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.providers.common import structured
from backend.VentureAdvisor_V2.providers.deepseek import research
from backend.VentureAdvisor_V2.schemas import Artifacts, Change, Kit, Research, ReviewOutput, SECTIONS
from backend.VentureAdvisor_V2.worker import run_job
from tests.venture_v2_support import ARTIFACTS, seeded


def review_result(evidence_id):
    return ReviewOutput.model_validate({
        "goal_comparison": "Chưa có bằng chứng thanh toán",
        "observations": [{"text": "Có hai người hỏi thêm", "evidence_refs": [evidence_id]}],
        "interpretations": [], "hypothesis_assessment": "unclear", "proposed_changes": [],
        "next_steps": [{"title": "Hỏi lý do chưa đặt, ghi câu trả lời", "estimated_minutes": 15}],
        "limitations": ["Chưa có số người độc nhất và số tiền thực nhận."],
    }).model_dump()


class OutputContracts(unittest.TestCase):
    def test_changes_reject_values_that_would_crash_business_editors(self):
        cases = {
            "sales_copy": ["không phải chuỗi"],
            "metrics": "không phải danh sách",
            "tasks": [{"title": "Việc", "estimated_minutes": -5}],
            "costs": {"price_vnd": "30000"},
            "order_form": {"items": "không phải danh sách"},
        }
        for field, value in cases.items():
            with self.subTest(field=field), self.assertRaises(ValidationError):
                Change(field=field, value=value, reason="Lý do", evidence_refs=["c1"], tradeoff="Giới hạn")

    def test_form_draft_keeps_unknown_price_and_supplies_item_quantity(self):
        data = copy.deepcopy(ARTIFACTS)
        data["order_form"] = {"title": "Buổi thử", "items": [{"name": "Buổi học"}]}
        form = Artifacts.model_validate(data).order_form
        self.assertIsNone(form["items"][0]["unit_price_vnd"])
        self.assertEqual(form["items"][0]["quantity"], 1)
        self.assertEqual(form["delivery_options"], ["Thỏa thuận sau"])

    def test_form_draft_does_not_accept_ai_created_public_token(self):
        data = copy.deepcopy(ARTIFACTS)
        data["order_form"]["token"] = "model-generated-token"
        with self.assertRaises(ValidationError):
            Artifacts.model_validate(data)

    def test_empty_cost_replacement_is_typed_by_field_not_guessed_as_form(self):
        change = Change(field="costs", value={}, reason="Chưa biết chi phí", evidence_refs=["c1"], tradeoff="Cần đo lại")
        value = change.model_dump()["value"]
        self.assertIn("price_vnd", value)
        self.assertNotIn("title", value)
        self.assertIn("CostInput", ReviewOutput.model_json_schema()["$defs"])


class ProviderContracts(unittest.IsolatedAsyncioTestCase):
    async def test_normalizer_receives_original_input_separate_from_research(self):
        brief = {"idea_text": "Dạy kèm toán", "weekly_hours": 4, "capital_vnd": 100000,
                 "user_overrides": {"expected_price_vnd": 30000},
                 "constraints": {"capital_cap_vnd": 3000}, "as_of": "2026-12-03T00:00:00+00:00"}
        output = Research.model_validate({"headline": "Cần thử", "sections": {
            name: {"summary": "Chưa đủ dữ liệu", "findings": [], "unknowns": []} for name in SECTIONS}})
        normalize = AsyncMock(return_value=(output, {}))
        with patch("backend.VentureAdvisor_V2.providers.deepseek.completion", AsyncMock(return_value=("research text", {}, {}))), \
                patch("backend.VentureAdvisor_V2.providers.deepseek.structured", normalize):
            await research(settings(), json.dumps(brief), AsyncMock())
        context = normalize.call_args.args[3]
        self.assertEqual(context["input_snapshot"], brief)
        self.assertEqual(context["research"], "research text")

    async def test_wrong_change_type_triggers_existing_one_repair_budget(self):
        valid = review_result("o1")
        invalid = copy.deepcopy(valid)
        invalid["proposed_changes"] = [{"field": "metrics", "value": "sai kiểu", "reason": "Đo rõ",
                                        "evidence_refs": ["o1"], "tradeoff": "Mẫu nhỏ"}]
        calls = []

        async def call(messages):
            calls.append(copy.deepcopy(messages))
            return json.dumps(invalid if len(calls) == 1 else valid), {}, {"request": len(calls)}

        output, meta = await structured(call, ReviewOutput, "Chỉ đánh giá dữ liệu đã cho", {"id": "o1"})
        self.assertEqual(output.hypothesis_assessment, "unclear")
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(meta["schema_attempts"]), 2)
        self.assertIn("proposed_changes", calls[1][-1]["content"])


class WorkerContexts(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo, self.svc, self.project, self.experiment = await seeded()
        self.pid, self.eid = self.project["id"], self.experiment["id"]
        self.base = f"/api/venture-v2/projects/{self.pid}/experiments/{self.eid}"
        self.ep = self.svc.ep("alice", self.pid, self.eid)
        app = create_app()
        app.dependency_overrides[repository] = lambda: self.repo
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://example.test")
        self.addAsyncCleanup(self.client.aclose)
        self.headers = {"Authorization": "Bearer alice", "Idempotency-Key": "prompt-contract"}

    async def test_kit_uses_accepted_task_progress_even_if_it_changes_while_queued(self):
        plan = await self.svc.new_plan("alice", self.pid, self.eid, ARTIFACTS, 0, "Bắt đầu")
        task = (await self.svc.all_items(self.ep + "/Tasks"))[0]
        done = await self.repo.put(self.ep + "/Tasks/" + task["id"], {**task, "status": "done"}, task)
        response = await self.client.post(self.base + "/kit", headers=self.headers, json={})
        self.assertEqual(response.status_code, 202)
        await self.repo.put(self.ep + "/Tasks/" + task["id"], {**done, "status": "doing"}, done)
        generate = AsyncMock(return_value=(Kit(artifacts=ARTIFACTS, rationale="Phép thử nhỏ").model_dump(), {}))
        with patch("backend.VentureAdvisor_V2.worker.generate", generate):
            await run_job(self.repo, await Jobs(self.repo).claim())
        context = generate.call_args.args[3]
        self.assertEqual(context["current_tasks"][0]["status"], "done")
        self.assertEqual(context["current_plan"]["id"], plan["id"])
        self.assertEqual(context["current_plan"]["artifacts"]["tasks"][0]["status"], "todo")
        self.assertIn("reference_time", context)

    async def test_review_uses_goal_snapshot_and_only_effective_evidence(self):
        original = {"kind": "inquiry", "value": 7, "unit": "người", "period": "2026-12-03",
                    "source_type": "manual", "source_ref": "survey1"}
        old = await self.svc.add_observation("alice", self.pid, self.eid, original, "old")
        corrected = await self.svc.add_observation("alice", self.pid, self.eid, {**original, "value": 2}, "fix", supersedes=old["id"])
        duplicate = await self.svc.add_observation("alice", self.pid, self.eid, {**original, "kind": "order", "value": 1,
                                                                                            "unit": "đơn", "source_ref": "order1"}, "dup")
        await self.svc.add_order("alice", self.pid, self.eid, {"items": [{"name": "Buổi học", "quantity": 1,
                                                                        "unit_price_vnd": 100}], "contact": "", "delivery": "",
                                                              "source_ref": "order1"}, "order")
        check = await self.client.post(self.base + "/checkins", headers=self.headers,
                                       json={"execution_status": "has_results", "available_hours": 2, "observation_ids": [corrected["id"]]})
        response = await self.client.post(self.base + "/reviews", headers=self.headers, json={"checkin_id": check.json()["id"]})
        self.assertEqual(response.status_code, 202)
        e = await self.repo.experiment("alice", self.pid, self.eid)
        await self.repo.put(self.ep, {**e, "hypothesis": "Mục tiêu mới sau khi nhận job", "version": e["version"] + 1}, e)
        generate = AsyncMock(return_value=(review_result(corrected["id"]), {}))
        with patch("backend.VentureAdvisor_V2.worker.generate", generate):
            await run_job(self.repo, await Jobs(self.repo).claim())
        context = generate.call_args.args[3]
        self.assertEqual(context["experiment"]["hypothesis"], self.experiment["hypothesis"])
        self.assertEqual([o["id"] for o in context["observations"]], [corrected["id"]])
        self.assertNotIn(old["id"], context["evidence_ids"])
        self.assertNotIn(duplicate["id"], context["evidence_ids"])
        self.assertIn("evidence_cutoff", context)
        self.assertEqual(context["metrics"]["order_count"], 1)
        result = await Jobs(self.repo).owned("alice", response.json()["job_id"])
        self.assertEqual(result["state"], "succeeded")
        with self.assertRaises(V2Error) as error:
            await self.svc.apply_review("alice", self.pid, self.eid, result["result_ref"]["id"], 0)
        self.assertEqual(error.exception.code, "stale_review")

    async def test_research_receives_effective_cap_without_personal_cashflow(self):
        payload = {"input_snapshot": self.project["current_input"], "cashflow_snapshot": {
            "income": 1000, "essential_spending": 1000, "repay": 0,
            "non_essential": 0, "liquidity": 5000, "invest": 0}}
        await Jobs(self.repo).enqueue("alice", self.pid, "research", payload, "research")
        report = {"headline": "Chưa đủ dữ liệu", "sections": {}, "costs": {}, "sources": []}
        provider = AsyncMock(return_value=report)
        with patch("backend.VentureAdvisor_V2.worker.research", provider):
            await run_job(self.repo, await Jobs(self.repo).claim())
        brief = json.loads(provider.call_args.args[1])
        self.assertEqual(brief["constraints"]["capital_cap_vnd"], 3000)
        self.assertNotIn("liquidity", brief)
        self.assertNotIn("personal_cashflow", brief)
        self.assertIn("as_of", brief)

    async def test_note_extraction_receives_reference_time_but_does_not_commit_evidence(self):
        job = await Jobs(self.repo).enqueue("alice", self.pid, "notes", {
            "experiment_id": self.eid, "notes": "Hôm qua có hai người hỏi thêm"}, "notes")
        generate = AsyncMock(return_value=({"candidates": [], "limitations": ["Cần xác nhận kỳ"]}, {}))
        with patch("backend.VentureAdvisor_V2.worker.generate", generate):
            await run_job(self.repo, await Jobs(self.repo).claim())
        context = generate.call_args.args[3]
        self.assertEqual(context["reference_time"], job["created_at"])
        self.assertEqual(context["reference_timezone"], "Asia/Ho_Chi_Minh")
        self.assertFalse(any("/Observations/" in path for path in self.repo.docs))

import asyncio
import copy
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from backend.APIs.app import create_app
from backend.APIs.venture_v2_router import repository
from backend.Database.venture_v2_jobs import Jobs
from backend.VentureAdvisor_V2.config import settings
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.schemas import SECTIONS
from tests.venture_v2_support import seeded


def research_result():
    return {
        "headline": "Phép thử nhỏ", "sections": {name: {"summary": "Cần kiểm chứng", "findings": [],
                                                        "unknowns": []} for name in SECTIONS},
        "costs": {}, "sources": [], "quality_status": "insufficient_sources", "provider_meta": {},
    }


class SharedConfiguration(unittest.TestCase):
    def test_only_existing_keys_are_needed(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": "synthetic-sol", "LLM_API_KEY": "synthetic-deepseek"}, clear=True):
            cfg = settings()
        self.assertEqual(cfg.sol_key, "synthetic-sol")
        self.assertEqual(cfg.deepseek_key, "synthetic-deepseek")
        self.assertEqual(cfg.sol_base, "https://codex.fosta.app/v1")
        self.assertEqual(cfg.sol_model, "gpt-6.2-sol")
        self.assertEqual(cfg.deepseek_model, "deepseek-flash")


class LifespanJobs(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo, self.svc, self.project, self.experiment = await seeded()
        self.pid, self.eid = self.project["id"], self.experiment["id"]
        self.app = create_app()
        self.app.dependency_overrides[repository] = lambda: self.repo
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="https://example.test")
        self.addAsyncCleanup(self.client.aclose)
        self.factory = AsyncMock(return_value=self.repo)
        factory_patch = patch("backend.APIs.app.venture_v2_repository", self.factory)
        factory_patch.start()
        self.addCleanup(factory_patch.stop)
        self.headers = {"Authorization": "Bearer alice", "Idempotency-Key": "lifecycle-test"}

    async def wait_state(self, jid, state):
        async with asyncio.timeout(3):
            while True:
                job = await Jobs(self.repo).owned("alice", jid)
                if job["state"] == state:
                    return job
                await asyncio.sleep(0.005)

    async def queue_research(self, key="queued-before-start"):
        return await Jobs(self.repo).enqueue("alice", self.pid, "research", {
            "input_snapshot": self.project["current_input"], "cashflow_snapshot": None}, key)

    async def test_existing_app_starts_queued_work_and_cancels_runner_on_shutdown(self):
        queued = await self.queue_research()
        provider = AsyncMock(return_value=research_result())
        with patch("backend.VentureAdvisor_V2.worker.research", provider):
            async with self.app.router.lifespan_context(self.app):
                done = await self.wait_state(queued["id"], "succeeded")
                self.assertEqual((await self.client.get("/health")).status_code, 200)
                report = await self.repo.get(self.svc.pp("alice", self.pid) + "/ResearchReports/" + done["result_ref"]["id"])
                self.assertEqual(report["headline"], "Phép thử nhỏ")
                runner = self.app.state.venture_v2_task
            self.assertTrue(runner.done())
            self.assertTrue(runner.cancelled())
        provider.assert_awaited_once()

    async def test_new_request_wakes_idle_runner_and_health_stays_responsive(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def provider(*args):
            entered.set()
            await release.wait()
            return research_result()

        with patch("backend.VentureAdvisor_V2.worker.research", provider):
            async with self.app.router.lifespan_context(self.app):
                # Let the initial empty-queue scan finish so this tests the request wakeup.
                await asyncio.sleep(0.03)
                response = await self.client.post(f"/api/venture-v2/projects/{self.pid}/research", headers=self.headers, json={})
                self.assertEqual(response.status_code, 202)
                await asyncio.wait_for(entered.wait(), timeout=3)
                health = await asyncio.wait_for(self.client.get("/health"), timeout=3)
                self.assertEqual(health.json(), {"status": "ok"})
                job = await Jobs(self.repo).owned("alice", response.json()["job_id"])
                self.assertEqual(job["state"], "running")
                release.set()
                await self.wait_state(job["id"], "succeeded")

    async def test_shutdown_and_restart_do_not_replay_unknown_paid_call(self):
        queued = await self.queue_research()
        entered = asyncio.Event()

        async def provider(*args):
            entered.set()
            await asyncio.Event().wait()

        call = AsyncMock(side_effect=provider)
        with patch("backend.VentureAdvisor_V2.worker.research", call):
            async with self.app.router.lifespan_context(self.app):
                await asyncio.wait_for(entered.wait(), timeout=3)
            running = await Jobs(self.repo).owned("alice", queued["id"])
            self.assertEqual(running["state"], "running")
            self.assertTrue(running["provider_inflight"])
            self.assertFalse(any("/ResearchReports/" in path for path in self.repo.docs))
            await self.repo.put("VentureV2Jobs/" + queued["id"], {**running, "lease_until": "2020-01-01T00:00:00+00:00"}, running)
            async with self.app.router.lifespan_context(self.app):
                failed = await self.wait_state(queued["id"], "failed")
                self.assertEqual(failed["error_code"], "provider_outcome_unknown")
        call.assert_awaited_once()

    async def test_two_api_instances_do_not_execute_the_same_job_twice(self):
        queued = await self.queue_research()
        other = create_app()
        provider = AsyncMock(side_effect=lambda *args: copy.deepcopy(research_result()))
        with patch("backend.VentureAdvisor_V2.worker.research", provider):
            async with self.app.router.lifespan_context(self.app), other.router.lifespan_context(other):
                await self.wait_state(queued["id"], "succeeded")
                await asyncio.sleep(0.03)
        provider.assert_awaited_once()
        self.assertTrue(self.app.state.venture_v2_task.done())
        self.assertTrue(other.state.venture_v2_task.done())

    async def test_storage_failure_does_not_block_other_apis_and_can_recover(self):
        self.factory.side_effect = [V2Error("firebase_not_configured", "Chưa có Firebase.", 503), self.repo]
        queued = await self.queue_research()
        provider = AsyncMock(return_value=research_result())
        with patch("backend.VentureAdvisor_V2.worker.research", provider), patch("backend.VentureAdvisor_V2.worker.logger.error"):
            async with self.app.router.lifespan_context(self.app):
                await asyncio.sleep(0.03)
                self.assertEqual((await self.client.get("/health")).status_code, 200)
                self.assertFalse(self.app.state.venture_v2_task.done())
                self.app.state.venture_v2_wakeup.set()
                await self.wait_state(queued["id"], "succeeded")
        self.assertEqual(self.factory.await_count, 2)

    async def test_all_job_endpoints_notify_the_existing_app_runner(self):
        self.app.state.venture_v2_wakeup = asyncio.Event()
        check = await self.client.post(f"/api/venture-v2/projects/{self.pid}/experiments/{self.eid}/checkins", headers=self.headers,
                                       json={"execution_status": "not_started", "available_hours": 1})
        base = f"/api/venture-v2/projects/{self.pid}/experiments/{self.eid}"
        requests = [(f"/api/venture-v2/projects/{self.pid}/research", {}), (base + "/kit", {}),
                    (base + "/note-extractions", {"notes": "Chưa có số liệu"}),
                    (base + "/reviews", {"checkin_id": check.json()["id"]})]
        for index, (path, body) in enumerate(requests):
            self.app.state.venture_v2_wakeup.clear()
            response = await self.client.post(path, headers={**self.headers, "Idempotency-Key": f"wake-{index}"}, json=body)
            self.assertEqual(response.status_code, 202, response.text)
            self.assertTrue(self.app.state.venture_v2_wakeup.is_set(), path)
            await Jobs(self.repo).cancel("alice", response.json()["job_id"])

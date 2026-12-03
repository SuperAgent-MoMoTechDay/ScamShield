import unittest
from unittest.mock import AsyncMock, patch
from backend.Database.venture_v2_jobs import Jobs, now
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.worker import run_job
from backend.VentureAdvisor_V2.schemas import Kit, CheckInInput, ReviewOutput
from tests.venture_v2_support import seeded, ARTIFACTS


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo, self.svc, self.p, self.e = await seeded()
        self.pid, self.eid = self.p['id'], self.e['id']
        self.jobs = Jobs(self.repo)
        self.ep = self.svc.ep('alice', self.pid, self.eid)

    def review(self, oid):
        return ReviewOutput.model_validate({'goal_comparison': 'Có câu hỏi, chưa có thanh toán',
                                            'observations': [{'text': 'Ba người hỏi thêm', 'evidence_refs': [oid]}],
                                            'interpretations': [{'text': 'Chưa rõ nhu cầu mua, mẫu nhỏ', 'evidence_refs': [oid]}],
                                            'hypothesis_assessment': 'unclear', 'proposed_changes': [{'field': 'sales_copy', 'value': 'Mời đặt buổi thử có giá rõ', 'reason': 'Làm rõ đề nghị', 'evidence_refs': [oid], 'tradeoff': 'Cần thêm phản hồi'}],
                                            'next_steps': [{'title': 'Hỏi lý do chưa đặt', 'estimated_minutes': 30}], 'limitations': ['Chưa có số người độc nhất và thanh toán.']}).model_dump()

    async def test_kit_plan_checkin_review_apply_and_reload(self):
        queued = await self.jobs.enqueue('alice', self.pid, 'kit', {'experiment_id': self.eid, 'based_on_plan_version': 0, 'experiment_snapshot': self.e}, 'kit')
        kit = Kit(artifacts=ARTIFACTS, rationale='Thử nhỏ').model_dump()
        with patch('backend.VentureAdvisor_V2.worker.generate', AsyncMock(return_value=(kit, {'provider': 'sol', 'requested_model': 'gpt-6.2-sol'}))):
            await run_job(self.repo, await self.jobs.claim())
        done = await Jobs(self.repo).owned('alice', queued['id'])
        draft = await self.repo.get(self.ep+'/KitDrafts/'+done['result_ref']['id'])
        self.assertEqual((await self.repo.experiment('alice', self.pid, self.eid))['active_plan_version'], 0)
        plan = await self.svc.new_plan('alice', self.pid, self.eid, draft['artifacts'], 0, 'Bắt đầu')
        obs = await self.svc.add_observation('alice', self.pid, self.eid, {'kind': 'inquiry', 'value': 3, 'unit': 'người', 'period': '2026-12-03', 'source_type': 'manual', 'source_ref': 'three', 'customer_ref': None, 'cohort': 'A', 'notes': '', 'supersedes_id': None}, 'obs')
        check = {**CheckInInput(execution_status='has_results', available_hours=2,
                                observation_ids=[obs['id']]).model_dump(), 'id': 'check1', 'created_at': now()}
        await self.repo.put(self.ep+'/CheckIns/check1', check, create=True)
        observations, orders, metrics = await self.svc.evidence('alice', self.pid, self.eid)
        queued = await self.jobs.enqueue('alice', self.pid, 'review', {'experiment_id': self.eid, 'checkin': check, 'based_on_plan_version': 1, 'plan_id': plan['id'], 'evidence_cutoff': now(), 'observations': observations, 'orders': orders, 'metrics': metrics}, 'review')
        with patch('backend.VentureAdvisor_V2.worker.generate', AsyncMock(return_value=(self.review(obs['id']), {'provider': 'sol'}))):
            await run_job(self.repo, await self.jobs.claim())
        result = await self.jobs.owned('alice', queued['id'])
        self.assertEqual(result['state'], 'succeeded')
        rid = result['result_ref']['id']
        proposal = await self.repo.get(self.ep+'/Reviews/'+rid)
        self.assertEqual(proposal['status'], 'proposed')
        applied = await self.svc.apply_review('alice', self.pid, self.eid, rid, 1)
        self.assertEqual(applied['version'], 2)
        self.assertEqual(applied['previous_version_id'], plan['id'])
        self.assertEqual(applied['artifacts']['sales_copy'], 'Mời đặt buổi thử có giá rõ')
        self.assertEqual((await self.repo.get(self.ep+'/Observations/'+obs['id']))['plan_version_id'], plan['id'])
        self.assertEqual((await self.repo.get(self.ep+'/Reviews/'+rid))['status'], 'applied')
        with self.assertRaises(V2Error):
            await self.svc.apply_review('alice', self.pid, self.eid, rid, 1)

    async def test_kit_cannot_overwrite_concurrent_user_plan(self):
        await self.jobs.enqueue('alice', self.pid, 'kit', {'experiment_id': self.eid, 'based_on_plan_version': 0}, 'kit')

        async def generate(*args):
            await self.svc.new_plan('alice', self.pid, self.eid, ARTIFACTS, 0, 'Người dùng chỉnh trong khi AI chạy')
            return Kit(artifacts=ARTIFACTS, rationale='Thử nhỏ').model_dump(), {'provider': 'sol'}
        running = await self.jobs.claim()
        with patch('backend.VentureAdvisor_V2.worker.generate', generate):
            await run_job(self.repo, running)
        failed = await self.jobs.owned('alice', running['id'])
        self.assertEqual(failed['error_code'], 'version_conflict')
        self.assertEqual((await self.repo.experiment('alice', self.pid, self.eid))['active_plan_version'], 1)

    async def test_direct_tracking_can_apply_first_plan(self):
        proposal = {
            **self.review('obs'),
            'checkin_id': 'c',
            'based_on_plan_version': 0,
            'evidence_cutoff': now(),
            'status': 'proposed',
            'created_at': now(),
            'blocker_codes': []}
        await self.repo.put(self.ep+'/Reviews/r', proposal, create=True)
        applied = await self.svc.apply_review('alice', self.pid, self.eid, 'r', 0)
        self.assertEqual(applied['version'], 1)

    async def test_review_tasks_exceeding_available_hours_fail(self):
        obs = {
            'id': 'o',
            'kind': 'inquiry',
            'value': 3,
            'unit': 'người',
            'period': 'week',
            'created_at': now()}
        check = {'id': 'c', 'execution_status': 'has_results', 'available_hours': 0, 'blocker_codes': []}
        payload = {
            'experiment_id': self.eid,
            'checkin': check,
            'based_on_plan_version': 0,
            'plan_id': None,
            'evidence_cutoff': now(),
            'observations': [obs],
            'orders': [],
            'metrics': {}}
        await self.jobs.enqueue('alice', self.pid, 'review', payload, 'review')
        running = await self.jobs.claim()
        with patch('backend.VentureAdvisor_V2.worker.generate', AsyncMock(return_value=(self.review('o'), {'provider': 'sol'}))):
            await run_job(self.repo, running)
        self.assertEqual((await self.jobs.owned('alice', running['id']))['error_code'], 'review_time_cap')

    async def test_apply_edits_cannot_exceed_checkin_time_cap(self):
        proposal = {
            **self.review('obs'),
            'checkin_id': 'c',
            'based_on_plan_version': 0,
            'evidence_cutoff': now(),
            'status': 'proposed',
            'created_at': now(),
            'blocker_codes': [],
            'available_hours_cap': 0.1}
        await self.repo.put(self.ep+'/Reviews/r', proposal, create=True)
        with self.assertRaises(V2Error) as error:
            await self.svc.apply_review('alice', self.pid, self.eid, 'r', 0, ARTIFACTS)
        self.assertEqual(error.exception.code, 'review_time_cap')

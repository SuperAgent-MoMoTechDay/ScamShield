import asyncio
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from backend.Database.venture_v2_jobs import Jobs, now
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.worker import run_job
from backend.VentureAdvisor_V2.schemas import SECTIONS
from tests.venture_v2_support import seeded


class JobsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo, self.svc, self.p, self.e = await seeded()
        self.jobs = Jobs(self.repo)

    async def enqueue(self, key='job-key', kind='research', payload=None):
        return await self.jobs.enqueue('alice', self.p['id'], kind, payload or {'input_snapshot': self.p['current_input'], 'cashflow_snapshot': None}, key)

    async def test_idempotency_and_payload_conflict(self):
        a, b = await self.enqueue(), await self.enqueue()
        self.assertEqual(a['id'], b['id'])
        with self.assertRaises(V2Error) as error:
            await self.enqueue(payload={'different': True})
        self.assertEqual(error.exception.status, 409)

    async def test_double_click_race_only_one_job(self):
        results = await asyncio.gather(self.enqueue(), self.enqueue(), return_exceptions=True)
        self.assertEqual(sum(k.startswith('VentureV2Jobs/') for k in self.repo.docs), 1)
        self.assertTrue(any(isinstance(r, dict) for r in results))

    async def test_quota(self):
        await self.enqueue('one')
        await self.enqueue('two')
        with self.assertRaises(V2Error) as error:
            await self.enqueue('three')
        self.assertEqual(error.exception.status, 429)

    async def test_job_owner_and_missing_token(self):
        j = await self.enqueue()
        with self.assertRaises(V2Error) as error:
            await self.jobs.owned('bob', j['id'])
        self.assertEqual(error.exception.status, 404)

    async def test_cancel_queued(self):
        j = await self.enqueue()
        self.assertEqual((await self.jobs.cancel('alice', j['id']))['state'], 'cancelled')
        self.assertIsNone(await self.jobs.claim())

    async def test_two_worker_claims(self):
        await self.enqueue()
        claims = await asyncio.gather(self.jobs.claim(), self.jobs.claim())
        self.assertEqual(sum(c is not None for c in claims), 1)

    async def test_late_result_after_cancel_cannot_commit(self):
        j = await self.enqueue()
        running = await self.jobs.claim()
        await self.jobs.cancel('alice', j['id'])
        with self.assertRaises(V2Error):
            await self.jobs.finish(running, [self.repo.write('Results/late', {'created_at': now()}, create=True)], {'id': 'late'})
        self.assertNotIn('Results/late', self.repo.docs)

    async def test_expired_unknown_not_replayed_under_queue_load(self):
        j = await self.enqueue()
        running = await self.jobs.claim()
        path = 'VentureV2Jobs/'+j['id']
        await self.repo.put(path, {**running, 'provider_inflight': True, 'lease_until': '2020-01-01T00:00:00+00:00'}, running)
        await self.enqueue('second')
        await self.jobs.claim()
        self.assertEqual((await self.repo.get(path))['error_code'], 'provider_outcome_unknown')

    async def test_expired_checkpoint_can_resume(self):
        j = await self.enqueue()
        running = await self.jobs.claim()
        path = 'VentureV2Jobs/'+j['id']
        await self.repo.put(path, {**running, 'provider_inflight': False, 'lease_until': '2020-01-01T00:00:00+00:00'}, running)
        resumed = await self.jobs.claim()
        self.assertEqual(resumed['attempt'], 2)

    async def test_commit_failure_does_not_mark_success(self):
        await self.enqueue()
        j = await self.jobs.claim()
        self.repo.fail_next = True
        with self.assertRaises(V2Error):
            await self.jobs.finish(j, [], {'id': 'result'})
        self.assertEqual((await self.jobs.owned('alice', j['id']))['state'], 'running')

    async def test_research_worker_persists_snapshot_and_sources(self):
        j = await self.enqueue()
        running = await self.jobs.claim()
        p = await self.repo.project('alice', self.p['id'])
        await self.svc.patch_project('alice', p['id'], {'expected_version': p['version'], 'current_input': {**p['current_input'], 'idea_text': 'Ý tưởng mới sau khi nghiên cứu đã nhận'}})

        async def research(config, brief, stage):
            await stage('research')
            await stage('normalize')
            return {'headline': 'Nghiên cứu thử', 'sections': {s: {'summary': 'Cần kiểm chứng', 'findings': [], 'unknowns': ['Thiếu giá']} for s in SECTIONS},
                    'assumptions': [], 'missing_information': ['Giá chưa rõ'], 'costs': {}, 'sources': [{'id': 's1', 'url': 'https://example.com', 'title': 'Source', 'created_at': now()}],
                    'quality_status': 'sources_need_verification', 'provider_meta': {'provider': 'deepseek'}}
        with patch('backend.VentureAdvisor_V2.worker.research', research):
            await run_job(self.repo, running)
        done = await self.jobs.owned('alice', j['id'])
        self.assertEqual(done['state'], 'succeeded')
        report = await self.repo.get(self.svc.pp('alice', p['id'])+'/ResearchReports/'+done['result_ref']['id'])
        self.assertEqual(report['input_revision'], 1)
        self.assertNotEqual(report['input_snapshot']['idea_text'], (await self.repo.project('alice', p['id']))['current_input']['idea_text'])
        self.assertEqual(len((await self.repo.list(self.svc.pp('alice', p['id'])+'/ResearchReports/'+report['id']+'/Sources'))['items']), 1)

    async def test_note_extraction_is_preview_not_evidence(self):
        payload = {'experiment_id': self.e['id'], 'notes': 'Có 3 người hỏi thêm'}
        await self.enqueue(kind='notes', payload=payload)
        running = await self.jobs.claim()
        with patch('backend.VentureAdvisor_V2.worker.generate', AsyncMock(return_value=({'candidates': [], 'limitations': ['Thiếu kỳ']}, {'provider': 'sol'}))):
            await run_job(self.repo, running)
        self.assertFalse(any('/Observations/' in k for k in self.repo.docs))
        self.assertTrue(any('/NoteExtractions/' in k for k in self.repo.docs))

    async def test_accepted_snapshot_revision_race_rejected(self):
        p = await self.repo.project('alice', self.p['id'])
        await self.svc.patch_project('alice', p['id'], {'expected_version': p['version'], 'current_input': {**p['current_input'], 'idea_text': 'Thay đổi trước enqueue'}})
        with self.assertRaises(V2Error) as error:
            await self.enqueue(payload={'input_revision': 1, 'input_snapshot': p['current_input'], 'cashflow_snapshot': None})
        self.assertEqual(error.exception.code, 'input_changed')

    async def test_expired_lease_stops_requeue_after_attempt_limit(self):
        queued = await self.enqueue(key='max-attempts')
        running = await self.jobs.claim()
        await self.repo.put('VentureV2Jobs/' + running['id'], {**running, 'attempt': 2, 'provider_inflight': False, 'lease_until': '2020-01-01T00:00:00+00:00'}, running)
        self.assertIsNone(await self.jobs.claim())
        done = await self.jobs.owned('alice', queued['id'])
        self.assertEqual(done['state'], 'failed')
        self.assertEqual(done['error_code'], 'worker_interrupted')
        self.assertTrue(done.get('error_message'))

    async def test_unexpected_runtime_error_marks_job_failed(self):
        queued = await self.enqueue(key='boom-runtime')
        running = await self.jobs.claim()
        with patch('backend.VentureAdvisor_V2.worker.research', AsyncMock(side_effect=RuntimeError('boom'))), patch('backend.VentureAdvisor_V2.worker.logger.error'):
            await run_job(self.repo, running)
        done = await self.jobs.owned('alice', queued['id'])
        self.assertEqual(done['state'], 'failed')
        self.assertEqual(done['error_code'], 'internal_error')

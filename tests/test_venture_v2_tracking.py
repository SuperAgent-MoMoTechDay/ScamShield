import unittest
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.schemas import ObservationInput, OrderInput, OrderPatch
from backend.VentureAdvisor_V2.tracking import metrics, validate_review, BLOCKER_ACTIONS
from tests.venture_v2_support import seeded, ARTIFACTS


class TrackingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo, self.svc, self.p, self.e = await seeded()
        self.pid, self.eid = self.p['id'], self.e['id']

    def obs(self, **kw):
        return ObservationInput(kind='inquiry', value=3, unit='người', period='2026-12-01', **kw).model_dump()

    async def test_observation_idempotency_conflict(self):
        a = await self.svc.add_observation('alice', self.pid, self.eid, self.obs(), 'one')
        b = await self.svc.add_observation('alice', self.pid, self.eid, self.obs(), 'one')
        self.assertEqual(a['id'], b['id'])
        with self.assertRaises(V2Error):
            await self.svc.add_observation('alice', self.pid, self.eid, {**self.obs(), 'value': 4}, 'one')

    async def test_correction_history_no_branching(self):
        a = await self.svc.add_observation('alice', self.pid, self.eid, self.obs(), 'one')
        b = await self.svc.add_observation('alice', self.pid, self.eid, {**self.obs(), 'value': 4}, 'fix', a['id'])
        with self.assertRaises(V2Error):
            await self.svc.add_observation('alice', self.pid, self.eid, {**self.obs(), 'value': 5}, 'fix2', a['id'])
        total = (await self.svc.evidence('alice', self.pid, self.eid))[2]
        self.assertEqual(sum(total['observation_totals'].values()), 4)
        self.assertEqual(b['supersedes_id'], a['id'])

    async def test_no_forged_supersession(self):
        with self.assertRaises(V2Error):
            await self.svc.add_observation('alice', self.pid, self.eid, {**self.obs(), 'supersedes_id': 'other'}, 'key')

    async def test_order_multiple_items_deposit_refund(self):
        payload = OrderInput(items=[{'name': 'A',
                                     'quantity': 2,
                                     'unit_price_vnd': 1000},
                                    {'name': 'B',
                                     'quantity': 3,
                                     'unit_price_vnd': 500}],
                             contact='private',
                             delivery='private',
                             source_ref='external-1').model_dump()
        order = await self.svc.add_order('alice', self.pid, self.eid, payload, 'key')
        self.assertEqual(order['total_vnd'], 3500)
        self.assertEqual(order['payment_status'], 'unpaid')
        self.assertNotIn('contact', order)
        updated = await self.svc.patch_order('alice', self.pid, self.eid, order['id'], {'expected_version': 1, 'status': 'confirmed', 'amount_received_vnd': 1000, 'refund_vnd': 0})
        self.assertEqual(updated['payment_status'], 'partial')
        refunded = await self.svc.patch_order('alice', self.pid, self.eid, order['id'], {'expected_version': 2, 'status': 'cancelled', 'amount_received_vnd': 1000, 'refund_vnd': 1000})
        self.assertEqual(refunded['payment_status'], 'refunded')

    async def test_stale_order_patch(self):
        payload = OrderInput(
            items=[{'name': 'A', 'quantity': 1, 'unit_price_vnd': 1000}], source_ref='one').model_dump()
        order = await self.svc.add_order('alice', self.pid, self.eid, payload, 'key')
        with self.assertRaises(V2Error):
            await self.svc.patch_order('alice', self.pid, self.eid, order['id'], {'expected_version': 0, 'status': 'confirmed', 'amount_received_vnd': 0, 'refund_vnd': 0})

    async def test_plan_history_retains_completed_tasks(self):
        first = await self.svc.new_plan('alice', self.pid, self.eid, ARTIFACTS, 0, 'Ban đầu')
        tasks = (await self.repo.list(self.svc.ep('alice', self.pid, self.eid)+'/Tasks'))['items']
        task = tasks[0]
        await self.repo.put(self.svc.ep('alice', self.pid, self.eid)+'/Tasks/'+task['id'], {**task, 'status': 'done'}, task)
        second = await self.svc.new_plan('alice', self.pid, self.eid, ARTIFACTS, 1, 'Chỉnh giá')
        self.assertEqual(second['artifacts']['tasks'][0]['status'], 'done')
        self.assertEqual(second['previous_version_id'], first['id'])
        with self.assertRaises(V2Error):
            await self.svc.new_plan('alice', self.pid, self.eid, ARTIFACTS, 1, 'Stale')

    async def test_import_preview_dedup_and_resume(self):
        body = b'kind,value,unit,period,source_ref\ninquiry,3,people,2026-12-01,a\ninquiry,3,people,2026-12-01,a\nlike,bad,people,2026-12-01,b'
        imp = await self.svc.preview_import('alice', self.pid, self.eid, body, 'x.csv')
        mapping = {k: k for k in ('kind', 'value', 'unit', 'period', 'source_ref')}
        preview = await self.svc.map_import('alice', self.pid, self.eid, imp['id'], mapping)
        self.assertEqual((preview['valid_count'], preview['duplicate_count'],
                         preview['error_count']), (1, 1, 1))
        with self.assertRaises(V2Error):
            await self.svc.commit_import('alice', self.pid, self.eid, imp['id'], False)
        done = await self.svc.commit_import('alice', self.pid, self.eid, imp['id'], True)
        again = await self.svc.commit_import('alice', self.pid, self.eid, imp['id'], True)
        self.assertEqual((done['imported'], again['imported']), (1, 1))

    def test_likes_do_not_become_orders_or_conversion(self):
        totals = metrics([{'id': 'like', 'kind': 'like', 'unit': 'người',
                         'value': 100, 'period': 'week', 'cohort': 'A'}], [])
        self.assertEqual(totals['order_count'], 0)
        self.assertEqual(totals['amount_received_vnd'], 0)
        self.assertEqual(totals['conversions'], [])

    def test_review_rejects_fabricated_refs(self):
        review = {'observations': [{'text': 'Có mua', 'evidence_refs': ['missing']}],
                  'interpretations': [], 'proposed_changes': []}
        with self.assertRaises(V2Error):
            validate_review(review, ['one'], {'execution_status': 'in_progress'})

    def test_not_started_is_not_tested(self):
        review = {
            'observations': [],
            'interpretations': [],
            'proposed_changes': [],
            'hypothesis_assessment': 'contradicted'}
        self.assertEqual(validate_review(review, [], {'execution_status': 'not_started'})[
                         'hypothesis_assessment'], 'not_tested')
        self.assertEqual(len(BLOCKER_ACTIONS), 5)

    async def test_manual_and_notes_are_deduplicated_against_csv(self):
        for source_type in ('manual', 'notes'):
            candidate = self.obs(source_type=source_type, source_ref='shared-'+source_type)
            await self.svc.add_observation('alice', self.pid, self.eid, candidate, 'key-'+source_type)
            body = f'kind,value,unit,period,source_ref\ninquiry,3,người,2026-12-01,shared-{source_type}'.encode(
            )
            imp = await self.svc.preview_import('alice', self.pid, self.eid, body, 'x.csv')
            preview = await self.svc.map_import('alice', self.pid, self.eid, imp['id'], {k: k for k in ('kind', 'value', 'unit', 'period', 'source_ref')})
            self.assertEqual(preview['duplicate_count'], 1)
            done = await self.svc.commit_import('alice', self.pid, self.eid, imp['id'], True)
            self.assertEqual(done['imported'], 0)

    async def test_same_key_correction_retry_is_idempotent(self):
        first = await self.svc.add_observation('alice', self.pid, self.eid, self.obs(), 'first')
        fix = {**self.obs(), 'value': 4}
        a = await self.svc.add_observation('alice', self.pid, self.eid, fix, 'fix', first['id'])
        b = await self.svc.add_observation('alice', self.pid, self.eid, fix, 'fix', first['id'])
        self.assertEqual(a['id'], b['id'])

    async def test_tasks_must_fit_time_cap(self):
        import copy
        artifacts = copy.deepcopy(ARTIFACTS)
        artifacts['tasks'][0]['estimated_minutes'] = 1000
        with self.assertRaises(V2Error) as error:
            await self.svc.new_plan('alice', self.pid, self.eid, artifacts, 0, 'too much')
        self.assertEqual(error.exception.code, 'task_time_cap')

    async def test_import_conflicting_evidence_is_error_not_silent_duplicate(self):
        await self.svc.add_observation('alice', self.pid, self.eid, self.obs(source_ref='same'), 'manual')
        body = 'kind,value,unit,period,source_ref\ninquiry,4,người,2026-12-01,same'.encode()
        imp = await self.svc.preview_import('alice', self.pid, self.eid, body, 'x.csv')
        preview = await self.svc.map_import('alice', self.pid, self.eid, imp['id'], {k: k for k in ('kind', 'value', 'unit', 'period', 'source_ref')})
        self.assertEqual((preview['duplicate_count'], preview['error_count'],
                         preview['valid_count']), (0, 1, 0))

    async def test_related_project_keeps_owned_source_and_old_history(self):
        from tests.venture_v2_support import INPUT
        payload={'title':'Ý tưởng mới','current_input':INPUT,'source_project_id':self.pid}
        created=await self.svc.create_project('alice',payload,'linked-project')
        self.assertEqual(created['source_project_id'],self.pid)
        self.assertNotEqual(created['id'],self.pid)
        self.assertEqual((await self.repo.project('alice',self.pid))['title'],self.p['title'])

    async def test_related_project_cannot_link_another_owner(self):
        from tests.venture_v2_support import INPUT
        with self.assertRaises(V2Error) as error:
            await self.svc.create_project('bob',{'title':'Other','current_input':INPUT,'source_project_id':self.pid},'linked-project')
        self.assertEqual(error.exception.status,404)

    async def test_correction_cannot_hijack_another_observation_key(self):
        first = await self.svc.add_observation('alice', self.pid, self.eid, self.obs(source_ref='ref-a'), 'k-a')
        await self.svc.add_observation('alice', self.pid, self.eid, self.obs(source_ref='ref-b'), 'k-b')
        with self.assertRaises(V2Error) as error:
            await self.svc.add_observation('alice', self.pid, self.eid, {**self.obs(source_ref='ref-b'), 'value': 9}, 'k-hijack', first['id'])
        self.assertEqual(error.exception.code, 'duplicate_evidence')

    async def test_experiment_respects_inline_cashflow_and_ignores_stale_snapshot(self):
        from backend.VentureAdvisor_V2.schemas import ExperimentInput, Input
        from tests.venture_v2_support import INPUT
        inline_cf = {'income': 0, 'essential_spending': 40000, 'non_essential': 0, 'repay': 0, 'liquidity': 90000, 'invest': 0}
        # liquidity 90000 - 2*40000 = 10000 cap
        p = await self.svc.create_project('alice', {'title': 'Inline CF', 'current_input': Input.model_validate({**INPUT, 'personal_cashflow': inline_cf}).model_dump()}, 'inline-cf')
        with self.assertRaises(V2Error) as error:
            await self.svc.create_experiment('alice', p['id'], ExperimentInput(hypothesis='Vượt giới hạn inline', segment='SV', budget_cap=20000, time_cap=4).model_dump(), 'exp-over')
        self.assertEqual(error.exception.code, 'constraint_exceeded')

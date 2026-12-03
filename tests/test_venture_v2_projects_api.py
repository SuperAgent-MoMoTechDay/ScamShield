import unittest
import httpx
from backend.APIs.app import create_app
from backend.APIs.venture_v2_router import repository
from tests.venture_v2_support import seeded, INPUT


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo, self.svc, self.p, self.e = await seeded()
        self.pid, self.eid = self.p['id'], self.e['id']
        self.app = create_app()
        self.app.dependency_overrides[repository] = lambda: self.repo
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='https://test')
        self.root = '/api/venture-v2'
        self.path = f'{self.root}/projects/{self.pid}/experiments/{self.eid}'
        self.headers = {'Authorization': 'Bearer alice', 'Idempotency-Key': 'test-key-123'}

    async def asyncTearDown(self): await self.client.aclose()

    async def test_auth_and_cross_owner(self):
        self.assertEqual((await self.client.get(f'{self.root}/projects/{self.pid}')).status_code, 401)
        response = await self.client.get(f'{self.root}/projects/{self.pid}', headers={'Authorization': 'Bearer bob'})
        self.assertEqual(response.status_code, 404)
        own = await self.client.get(f'{self.root}/projects/{self.pid}', headers=self.headers)
        self.assertEqual(own.headers['cache-control'], 'no-store')
        self.assertNotIn('_update_time', own.json())

    async def test_metrics_and_export_not_shadowed(self):
        metrics = await self.client.get(self.path+'/metrics', headers=self.headers)
        export = await self.client.get(self.path+'/export?type=results', headers=self.headers)
        self.assertEqual(metrics.status_code, 200)
        self.assertIn('order_count', metrics.json())
        self.assertEqual(export.status_code, 200)

    async def test_invalid_input_has_safe_error_contract(self):
        response = await self.client.post(self.root+'/projects', headers=self.headers, json={'title': 'x', 'current_input': {**INPUT, 'capital_vnd': True}})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(set(response.json()), {'code', 'message', 'request_id', 'retryable'})

    async def test_input_edit_version_conflict(self):
        response = await self.client.patch(f'{self.root}/projects/{self.pid}', headers=self.headers, json={'expected_version': 1, 'current_input': {**INPUT, 'idea_text': 'Ý tưởng mới cho dạy kèm'}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['input_revision'], 2)
        stale = await self.client.patch(f'{self.root}/projects/{self.pid}', headers=self.headers, json={'expected_version': 1, 'title': 'stale'})
        self.assertEqual(stale.status_code, 409)

    async def open_form(self):
        payload = {'experiment_id': self.eid,
                   'title': 'Đăng ký buổi học',
                   'description': 'Bản thử',
                   'items': [{'name': 'Buổi toán',
                              'quantity': 1,
                              'unit_price_vnd': 50000},
                             {'name': 'Buổi tiếng Anh',
                              'quantity': 1,
                              'unit_price_vnd': 60000}],
                   'delivery_options': ['Tại trường']}
        create = await self.client.post(f'{self.root}/projects/{self.pid}/order-forms', headers=self.headers, json=payload)
        self.assertEqual(create.status_code, 201, create.text)
        fid = create.json()['id']
        opened = await self.client.post(f'{self.root}/projects/{self.pid}/order-forms/{fid}/publish', headers=self.headers, json={})
        self.assertEqual(opened.status_code, 200, opened.text)
        return fid, opened.json()['token']

    async def test_public_form_real_order_idempotent_closed_private(self):
        fid, token = await self.open_form()
        path = f'{self.root}/public/order-forms/{token}'
        form = await self.client.get(path)
        self.assertEqual(form.status_code, 200)
        self.assertNotIn('owner_uid', form.json())
        self.assertNotIn('project_id', form.json())
        body = {'quantities': {'0': 2, '1': 1}, 'contact': 'synthetic contact', 'delivery': 'Tại trường'}
        a = await self.client.post(path+'/orders', headers={'Idempotency-Key': 'public-key-123'}, json=body)
        b = await self.client.post(path+'/orders', headers={'Idempotency-Key': 'public-key-123'}, json=body)
        self.assertEqual((a.status_code, b.status_code), (201, 201))
        self.assertEqual(a.json()['reference'], b.json()['reference'])
        orders = (await self.client.get(self.path+'/orders', headers=self.headers)).json()['items']
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]['total_vnd'], 160000)
        self.assertEqual(orders[0]['payment_status'], 'unpaid')
        await self.client.post(f'{self.root}/projects/{self.pid}/order-forms/{fid}/close', headers=self.headers, json={})
        closed = await self.client.post(path+'/orders', headers={'Idempotency-Key': 'public-key-456'}, json=body)
        self.assertEqual(closed.status_code, 410)
        self.assertEqual((await self.client.get(path+'/orders')).status_code, 405)

    async def test_public_indices_are_canonical(self):
        _, token = await self.open_form()
        response = await self.client.post(f'{self.root}/public/order-forms/{token}/orders', headers={'Idempotency-Key': 'public-key-123'}, json={'quantities': {'00': 1}, 'contact': 'x', 'delivery': 'Tại trường'})
        self.assertEqual(response.status_code, 422)

    async def test_expiry_requires_timezone(self):
        payload = {'experiment_id': self.eid, 'title': 'Test', 'items': [
            {'name': 'A', 'quantity': 1, 'unit_price_vnd': 1}], 'expires_at': '2026-12-04T00:00:00'}
        response = await self.client.post(f'{self.root}/projects/{self.pid}/order-forms', headers=self.headers, json=payload)
        self.assertEqual(response.status_code, 422)

    async def test_export_costs_without_active_plan_returns_404(self):
        response = await self.client.get(self.path + '/export?type=costs', headers=self.headers)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()['code'], 'no_active_plan')

    async def test_checkin_idempotency_conflict_rejected(self):
        first = await self.client.post(self.path + '/checkins', headers=self.headers, json={'execution_status': 'not_started', 'available_hours': 2})
        self.assertEqual(first.status_code, 201)
        conflict = await self.client.post(self.path + '/checkins', headers=self.headers, json={'execution_status': 'in_progress', 'available_hours': 2})
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()['code'], 'idempotency_conflict')

    async def test_cancel_job_returns_compact_projection(self):
        res = await self.client.post(f'{self.root}/projects/{self.pid}/research', headers=self.headers, json={})
        self.assertEqual(res.status_code, 202)
        cancelled = await self.client.post(f'{self.root}/jobs/{res.json()["job_id"]}/cancel', headers=self.headers, json={})
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()['state'], 'cancelled')
        self.assertNotIn('payload', cancelled.json())
        self.assertNotIn('checkpoint', cancelled.json())

    async def test_public_submit_sets_no_store_and_no_referrer(self):
        _, token = await self.open_form()
        body = {'quantities': {'0': 1}, 'contact': 'synthetic', 'delivery': 'Tại trường'}
        res = await self.client.post(f'{self.root}/public/order-forms/{token}/orders', headers={'Idempotency-Key': 'public-hdr-123'}, json=body)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.headers.get('cache-control'), 'no-store')
        self.assertEqual(res.headers.get('referrer-policy'), 'no-referrer')

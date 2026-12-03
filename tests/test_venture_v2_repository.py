import unittest
from unittest.mock import AsyncMock
from backend.Database.user_account import UserAccount
from backend.Database.venture_v2_projects import Projects, public
from backend.VentureAdvisor_V2.errors import V2Error


class RepositoryTests(unittest.IsolatedAsyncioTestCase):
    def repo(self):
        return Projects(UserAccount(api_key='synthetic-key', project_id='synthetic-project'))

    def test_firestore_write_preconditions_and_encoding(self):
        repo = self.repo()
        first = repo.write('UserAccount/alice/VentureV2Projects/p',
                           {'id': 'p',
                            '_update_time': 'x',
                            'capital_vnd': 100,
                            'sections': {'value': None}},
                           create=True)
        self.assertEqual(first['currentDocument'], {'exists': False})
        self.assertTrue(first['update']['name'].startswith(
            'projects/synthetic-project/databases/(default)/documents/'))
        self.assertNotIn('id', first['update']['fields'])
        self.assertNotIn('_update_time', first['update']['fields'])
        self.assertEqual(first['update']['fields']['capital_vnd'], {'integerValue': '100'})
        update = repo.write('UserAccount/alice/VentureV2Projects/p',
                            {'version': 2}, {'_update_time': '2026-12-03T00:00:00Z'})
        self.assertEqual(update['currentDocument'], {'updateTime': '2026-12-03T00:00:00Z'})

    async def test_atomic_commit_endpoint_shape(self):
        repo = self.repo()
        repo.request = AsyncMock(return_value={})
        writes = [repo.write('VentureV2Jobs/j', {'state': 'queued'}, create=True)]
        await repo.commit(writes)
        repo.request.assert_awaited_once_with('POST', ':commit', json={'writes': writes})

    async def test_queue_query_uses_composite_fields_and_limit(self):
        repo = self.repo()
        repo.request = AsyncMock(return_value=[])
        await repo.query('VentureV2Jobs', [('state', 'EQUAL', 'queued'), ('next_attempt_at', 'LESS_THAN_OR_EQUAL', '2026-12-03')], 10)
        call = repo.request.call_args
        query = call.kwargs['json']['structuredQuery']
        self.assertEqual(query['limit'], 10)
        self.assertEqual(query['where']['compositeFilter']['op'], 'AND')
        self.assertEqual(query['where']['compositeFilter']['filters'][0]
                         ['fieldFilter']['value'], {'stringValue': 'queued'})

    async def test_cursor_tiebreaker_preserved(self):
        repo = self.repo()
        repo.request = AsyncMock(return_value={'documents': [], 'nextPageToken': 'next'})
        page = await repo.list('UserAccount/alice/VentureV2Projects', 20, 'opaque', 'updated_at desc, __name__ desc')
        self.assertEqual(page['next_cursor'], 'next')
        self.assertEqual(
            repo.request.call_args.kwargs['params'], {
                'pageSize': 20, 'orderBy': 'updated_at desc, __name__ desc', 'pageToken': 'opaque'})

    def test_document_size_and_projection(self):
        with self.assertRaises(V2Error):
            self.repo().write('X/y', {'large': 'x'*700001})
        self.assertEqual(public({'_update_time': 'x',
                                 'owner_uid': 'alice',
                                 'lease_token': 'secret',
                                 'token_hash': 'hash',
                                 'id': 'safe'}),
                         {'id': 'safe'})

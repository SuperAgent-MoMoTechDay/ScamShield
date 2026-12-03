import json
import unittest
from dataclasses import replace
from unittest.mock import patch
import httpx
from backend.VentureAdvisor_V2.config import settings
from backend.VentureAdvisor_V2.errors import V2Error
from backend.VentureAdvisor_V2.providers.common import completion
from backend.VentureAdvisor_V2.providers.deepseek import source_catalog
from backend.VentureAdvisor_V2.providers.sol import generate
from backend.VentureAdvisor_V2.schemas import Kit


class Providers(unittest.IsolatedAsyncioTestCase):
    async def test_web_has_thinking_sources_and_no_json_mode(self):
        requests = []

        def handle(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={'model': 'deepseek-flash', 'id': 'request-1', 'choices': [{'finish_reason': 'stop', 'message': {
                                  'content': 'Nguồn', 'reasoning_content': 'never expose', 'annotations': []}}], 'usage': {'completion_tokens': 10}})
        original = httpx.AsyncClient
        with patch('backend.VentureAdvisor_V2.providers.common.httpx.AsyncClient', side_effect=lambda **kw: original(transport=httpx.MockTransport(handle), **kw)):
            content, message, meta = await completion('https://example.test', 'secret', 'deepseek-flash', [{'role': 'user', 'content': 'synthetic'}], settings(), web=True)
        self.assertEqual(requests[0]['thinking'], {'type': 'enabled'})
        self.assertNotIn('response_format', requests[0])
        self.assertNotIn('reasoning_content', meta)

    async def test_incomplete_error_and_filter_not_success(self):
        original = httpx.AsyncClient
        for payload in ({'error': {'message': 'secret'}}, {'choices': [{'finish_reason': 'length', 'message': {
                        'content': 'partial'}}]}, {'choices': [{'finish_reason': 'content_filter', 'message': {'content': ''}}]}):
            with patch('backend.VentureAdvisor_V2.providers.common.httpx.AsyncClient', side_effect=lambda **kw: original(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload)), **kw)):
                with self.assertRaises(V2Error):
                    await completion('https://example.test', 'secret', 'm', [], settings())

    async def test_unknown_outcome_never_auto_retry(self):
        calls = []
        def handle(request): calls.append(request); raise httpx.ReadTimeout('redacted')
        original = httpx.AsyncClient
        with patch('backend.VentureAdvisor_V2.providers.common.httpx.AsyncClient', side_effect=lambda **kw: original(transport=httpx.MockTransport(handle), **kw)):
            with self.assertRaises(V2Error) as error:
                await completion('https://example.test', 'secret', 'm', [], settings())
        self.assertEqual(error.exception.code, 'provider_outcome_unknown')
        self.assertFalse(error.exception.retryable)
        self.assertEqual(len(calls), 1)

    async def test_sol_missing_config_no_fallback(self):
        with self.assertRaises(V2Error) as error:
            await generate(replace(settings(), sol_key='', sol_model='gpt-6.2-sol'), Kit, 'test', {})
        self.assertEqual(error.exception.code, 'sol_not_configured')

    def test_sol_approved_default_is_separate(self):
        with patch.dict('os.environ', {'CHATBOT_MODEL': 'gpt-6-luna', 'CHATBOT_API_BASE_URL': 'https://unrelated.test'}, clear=False):
            self.assertEqual(settings().sol_model, 'gpt-6.2-sol')
            self.assertEqual(settings().sol_base, 'https://codex.fosta.app/v1')

    def test_sources_keep_publication_and_retrieval_roles(self):
        sources = source_catalog({'annotations': [{'type': 'url_citation', 'url_citation': {'url': 'https://example.com/a', 'title': 'A'}}],
                                  'server_tool_calls': [{'reasoning_content': 'private thinking', 'calls': [{'status': 'completed', 'sources': [{'url': 'https://example.com/a', 'published_at': '2025-01-01'}],
                                                                                                             'page': {'url': 'https://example.com/a', 'published_at': '2025-01-01'}}]}]})
        self.assertEqual(sources[0]['published_at'], '2025-01-01')
        self.assertEqual(set(sources[0]['roles']), {'cited', 'search_result', 'opened'})
        self.assertNotIn('reasoning_content', json.dumps(sources))

    def test_sources_extracts_top_level_citations_and_inline_markdown_urls(self):
        sources = source_catalog(
            {'citations': ['https://cafef.vn/bai-viet-1.chn']},
            content='Giá tham khảo tại [Shopee VN](https://shopee.vn/ao-thun) và https://vnexpress.net/tin-tuc.',
        )
        urls = {s['url']: s for s in sources}
        self.assertIn('https://cafef.vn/bai-viet-1.chn', urls)
        self.assertEqual(urls['https://shopee.vn/ao-thun']['title'], 'Shopee VN')
        self.assertIn('https://vnexpress.net/tin-tuc', urls)
        self.assertTrue(all('cited' in s['roles'] for s in sources))

    async def test_research_cost_provenance_uses_actual_input_and_sources(self):
        from unittest.mock import AsyncMock
        from backend.VentureAdvisor_V2.providers.deepseek import research
        from backend.VentureAdvisor_V2.schemas import Research, SECTIONS
        output = Research.model_validate({'headline': 'Synthetic', 'sections': {name: {'summary': 'Unknown', 'findings': [], 'unknowns': []} for name in SECTIONS},
                                          'costs': {'price_vnd': 99999, 'unit_cost_vnd': 4000, 'packaging_vnd': 500, 'reserve_vnd': 9000, 'cash_events': [{'id': 'fake', 'at': '2026-12-01T00:00:00Z', 'amount_vnd': -100}]},
                                          'cost_provenance': {'unit_cost_vnd': {'label': 'Cost', 'value': 4000, 'basis': 'web_source', 'source_ids': ['s1'], 'limitation': 'Check quote'}, 'packaging_vnd': {'label': 'Fake input', 'value': 500, 'basis': 'user_input', 'input_refs': ['invented'], 'limitation': 'Not real'}}})
        message = {'annotations': [{'type': 'url_citation', 'url_citation': {
            'url': 'https://example.com', 'title': 'Source'}}]}
        with patch('backend.VentureAdvisor_V2.providers.deepseek.completion', AsyncMock(return_value=('research', message, {}))), patch('backend.VentureAdvisor_V2.providers.deepseek.structured', AsyncMock(return_value=(output, {}))):
            result = await research(settings(), json.dumps({'weekly_hours': 4, 'user_overrides': {'expected_price_vnd': 30000}}), AsyncMock())
        self.assertEqual(result['costs']['price_vnd'], 30000)
        self.assertEqual(result['costs']['unit_cost_vnd'], 4000)
        self.assertIsNone(result['costs']['packaging_vnd'])
        self.assertEqual(result['costs']['weekly_hours'], 4)
        self.assertEqual(result['costs']['cash_events'], [])
        self.assertEqual(result['costs']['reserve_vnd'], 0)
        self.assertFalse(any('price_vnd' in msg or 'weekly_hours' in msg for msg in result['missing_information']))

    async def test_research_keeps_transparent_assumption_costs_for_calculation(self):
        from unittest.mock import AsyncMock
        from backend.VentureAdvisor_V2.providers.deepseek import research
        from backend.VentureAdvisor_V2.schemas import Research, SECTIONS
        output = Research.model_validate({
            'headline': 'Thử bán đồ chơi',
            'sections': {name: {'summary': 'S', 'findings': [], 'unknowns': []} for name in SECTIONS},
            'costs': {'packaging_vnd': 2000, 'fees_vnd': 0},
            'cost_provenance': {
                'packaging_vnd': {'label': 'Túi gói', 'value': 2000, 'basis': 'assumption', 'assumption_ids': ['a1'], 'limitation': 'Ước lượng túi nilon, cần xác minh'},
                'fees_vnd': {'label': 'Phí sàn', 'value': 0, 'basis': 'assumption', 'assumption_ids': ['a2'], 'limitation': 'Bán trực tiếp không qua sàn'},
            },
        })
        with patch('backend.VentureAdvisor_V2.providers.deepseek.completion', AsyncMock(return_value=('research', {}, {}))), \
                patch('backend.VentureAdvisor_V2.providers.deepseek.structured', AsyncMock(return_value=(output, {}))):
            result = await research(settings(), json.dumps({'weekly_hours': 6, 'user_overrides': {}}), AsyncMock())
        self.assertEqual(result['costs']['packaging_vnd'], 2000)
        self.assertEqual(result['costs']['fees_vnd'], 0)

    async def test_structured_strips_markdown_json_fences_without_retry(self):
        from backend.VentureAdvisor_V2.providers.common import structured
        from backend.VentureAdvisor_V2.schemas import Model
        class Tiny(Model):
            ok: bool
        calls = 0
        async def call(messages):
            nonlocal calls
            calls += 1
            return '```json\n{"ok": true}\n```', {}, {'requested_model': 'm'}
        parsed, _ = await structured(call, Tiny, 'sys', {})
        self.assertTrue(parsed.ok)
        self.assertEqual(calls, 1)

    async def test_research_splits_normalization_into_three_parts_on_length_truncation(self):
        from unittest.mock import AsyncMock
        from backend.VentureAdvisor_V2.providers.deepseek import research, _ResearchPartA, _ResearchPartB, _ResearchPartC
        sec = {'summary': 'Tóm tắt ngắn', 'findings': [], 'unknowns': []}
        part_a = _ResearchPartA.model_validate({
            'headline': 'Thử nhỏ trước', 'first_customers': sec, 'competition': sec,
            'sourcing': sec, 'unit_economics': sec, 'assumptions': ['a1'], 'missing_information': ['m1'],
        })
        part_b = _ResearchPartB.model_validate({
            'working_capital': sec, 'study_schedule': sec,
            'customer_acquisition': sec, 'next_experiment': sec,
        })
        part_c = _ResearchPartC.model_validate({
            'costs': {'packaging_vnd': 2000},
            'cost_provenance': {
                'packaging_vnd': {'label': 'Túi gói', 'value': 2000, 'basis': 'assumption', 'limitation': 'Cần xác minh'},
            },
        })
        structured_mock = AsyncMock(side_effect=[
            V2Error('provider_incomplete', 'length', 503),
            (part_a, {'part': 'a'}),
            (part_b, {'part': 'b'}),
            (part_c, {'part': 'c'}),
        ])
        with patch('backend.VentureAdvisor_V2.providers.deepseek.completion', AsyncMock(return_value=('research', {}, {'web': True}))), \
                patch('backend.VentureAdvisor_V2.providers.deepseek.structured', structured_mock):
            result = await research(settings(), json.dumps({'weekly_hours': 6, 'user_overrides': {}}), AsyncMock())
        self.assertEqual(result['headline'], 'Thử nhỏ trước')
        self.assertEqual(len(result['sections']), 8)
        self.assertEqual(result['costs']['packaging_vnd'], 2000)
        self.assertEqual(structured_mock.await_count, 4)

    async def test_research_normalizes_with_sol_when_configured_and_retries_http_400(self):
        from unittest.mock import AsyncMock
        from backend.VentureAdvisor_V2.providers.deepseek import research
        from backend.VentureAdvisor_V2.schemas import SECTIONS
        cfg = replace(settings(), deepseek_key='ds-key', sol_key='sol-key', sol_model='gpt-6.2-sol')
        valid_json = json.dumps({
            'headline': 'Thử bán 15 phần/ngày',
            'sections': {n: {'summary': 'Tóm tắt', 'findings': [{'label': 'Giá', 'value': 50000, 'basis': 'assumption', 'limitation': 'Ước lượng'}]} for n in SECTIONS},
        }, ensure_ascii=False)
        comp = AsyncMock(side_effect=[
            ('web research text', {}, {'requested_model': 'deepseek-flash'}),
            V2Error('provider_rejected', 'Provider từ chối yêu cầu (HTTP 400); kiểm tra model, quyền hoặc cấu hình.', 503),
            (valid_json, {}, {'requested_model': 'gpt-6.2-sol'}),
        ])
        with patch('backend.VentureAdvisor_V2.providers.deepseek.completion', comp):
            result = await research(cfg, json.dumps({'weekly_hours': 10, 'user_overrides': {}}), AsyncMock())
        self.assertEqual(result['provider_meta']['normalizer'], 'sol')
        self.assertEqual(comp.await_count, 3)
        # Call 1: DeepSeek web search
        self.assertEqual(comp.call_args_list[0].args[2], cfg.deepseek_model)
        self.assertTrue(comp.call_args_list[0].kwargs.get('web'))
        # Call 2: Sol with reasoning_effort="low" + temperature=0.1
        self.assertEqual(comp.call_args_list[1].args[2], 'gpt-6.2-sol')
        self.assertEqual(comp.call_args_list[1].kwargs['token_field'], 'max_completion_tokens')
        self.assertEqual(comp.call_args_list[1].kwargs['reasoning_effort'], 'low')
        self.assertEqual(comp.call_args_list[1].kwargs['temperature'], 0.1)
        # Call 3: Sol HTTP 400 fallback without temperature/reasoning_effort
        self.assertEqual(comp.call_args_list[2].args[2], 'gpt-6.2-sol')
        self.assertIsNone(comp.call_args_list[2].kwargs['temperature'])
        self.assertIsNone(comp.call_args_list[2].kwargs['reasoning_effort'])

    async def test_research_normalizes_with_deepseek_when_sol_key_missing(self):
        from unittest.mock import AsyncMock
        from backend.VentureAdvisor_V2.providers.deepseek import research
        from backend.VentureAdvisor_V2.schemas import SECTIONS
        cfg = replace(settings(), deepseek_key='ds-key', sol_key='')
        valid_json = json.dumps({
            'headline': 'Fallback DeepSeek',
            'sections': {n: {'summary': 'Tóm tắt'} for n in SECTIONS},
        }, ensure_ascii=False)
        comp = AsyncMock(side_effect=[
            ('web research text', {}, {'requested_model': 'deepseek-flash'}),
            (valid_json, {}, {'requested_model': 'deepseek-flash'}),
        ])
        with patch('backend.VentureAdvisor_V2.providers.deepseek.completion', comp):
            result = await research(cfg, json.dumps({'weekly_hours': 8, 'user_overrides': {}}), AsyncMock())
        self.assertEqual(result['provider_meta']['normalizer'], 'deepseek')
        self.assertEqual(comp.call_args_list[1].args[2], cfg.deepseek_model)
        self.assertEqual(comp.call_args_list[1].kwargs['temperature'], 0.1)

    async def test_structured_prunes_schema_titles_keeps_title_field_and_accepts_omitted_defaults(self):
        from backend.VentureAdvisor_V2.providers.common import structured
        from backend.VentureAdvisor_V2.schemas import Model, Finding
        class Doc(Model):
            title: str
            finding: Finding
        captured = []
        async def call(messages):
            captured.append(messages)
            return json.dumps({'title': 'Báo cáo', 'finding': {'label': 'Giá vốn', 'value': 25000, 'basis': 'assumption'}}), {}, {}
        parsed, _ = await structured(call, Doc, 'sys', {'a': 1})
        self.assertEqual(parsed.title, 'Báo cáo')
        self.assertEqual(parsed.finding.source_ids, [])
        self.assertIsNone(parsed.finding.observed_at)
        sys_prompt = captured[0][0]['content']
        schema_json = sys_prompt.split(': ', 1)[1]
        schema_obj = json.loads(schema_json)
        self.assertNotIn('title', schema_obj)
        self.assertIn('title', schema_obj['properties'])
        self.assertNotIn('title', schema_obj['properties']['title'])

    async def test_completion_json_mode_sets_temperature_and_reasoning_effort(self):
        requests = []
        def handle(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={'model': 'gpt-6.2-sol', 'id': 'r1', 'choices': [{'finish_reason': 'stop', 'message': {'content': '{}'}}], 'usage': {'completion_tokens': 5}})
        original = httpx.AsyncClient
        with patch('backend.VentureAdvisor_V2.providers.common.httpx.AsyncClient', side_effect=lambda **kw: original(transport=httpx.MockTransport(handle), **kw)):
            await completion('https://example.test', 'secret', 'gpt-6.2-sol', [{'role': 'user', 'content': 'x'}], settings(), token_field='max_completion_tokens', temperature=0.1, reasoning_effort='low')
            await completion('https://example.test', 'secret', 'gpt-6.2-sol', [{'role': 'user', 'content': 'x'}], settings(), token_field='max_completion_tokens', temperature=None, reasoning_effort=None)
        self.assertEqual(requests[0]['temperature'], 0.1)
        self.assertEqual(requests[0]['reasoning_effort'], 'low')
        self.assertEqual(requests[0]['max_completion_tokens'], settings().max_tokens)
        self.assertNotIn('temperature', requests[1])
        self.assertNotIn('reasoning_effort', requests[1])

    async def test_research_retries_web_search_without_thinking_on_length_truncation(self):
        from unittest.mock import AsyncMock
        from backend.VentureAdvisor_V2.providers.deepseek import research
        from backend.VentureAdvisor_V2.schemas import Research, SECTIONS
        output = Research.model_validate({'headline': 'OK', 'sections': {n: {'summary': 'S', 'findings': [], 'unknowns': []} for n in SECTIONS}})
        comp = AsyncMock(side_effect=[
            V2Error('provider_incomplete', 'length', 503),
            ('research fallback', {}, {'thinking': False}),
        ])
        with patch('backend.VentureAdvisor_V2.providers.deepseek.completion', comp), \
                patch('backend.VentureAdvisor_V2.providers.deepseek.structured', AsyncMock(return_value=(output, {}))):
            result = await research(settings(), json.dumps({'weekly_hours': 6, 'user_overrides': {}}), AsyncMock())
        self.assertEqual(result['headline'], 'OK')
        self.assertEqual(comp.await_count, 2)
        self.assertFalse(comp.call_args_list[1].kwargs['thinking'])

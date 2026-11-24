"""Offline regression checks for benchmark scoring and authored PDF fixtures."""
import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch

import pymupdf

from backend.document_extractor.text_extractor import TextExtractor
from backend.FraudDetection import evaluate_document
from tests.test_unified_benchmark import (
    ROOT, TYPES, field_matches, load_cases, parse_args, run_case, score_case,
)


class BenchmarkScoringTests(unittest.TestCase):
    def setUp(self):
        self.cases = load_cases(TYPES)

    def test_manifest_covers_eleven_cases_and_type_aliases(self):
        self.assertEqual(len(self.cases), 11)
        self.assertEqual({c['kind'] for c in self.cases}, set(TYPES))
        self.assertEqual(parse_args(['--types', 'employment,rental']).types,
                         {'employment_contract', 'rental_contract'})

    def test_numeric_boolean_null_and_rate_comparison(self):
        self.assertTrue(field_matches('annual_return_rate', .12, 12.0))
        self.assertFalse(field_matches('amount_vnd', 15000000, 15000001))
        self.assertFalse(field_matches('fee', 0, False))
        self.assertFalse(field_matches('flag', False, 0))
        self.assertFalse(field_matches('salary', None, 7500000))
        self.assertTrue(field_matches('salary', None, None))
        self.assertTrue(field_matches('investment.duration', '24 tháng, từ 23/11/2026 đến 23/11/2028.', '24 tháng'))

    def test_absent_field_is_not_correct_null(self):
        case = {'fields': {'compensation.base_salary_vnd': None}, 'expected_rules': [],
                'control': False, 'conflict': False, 'verdicts': ['SAFE']}
        fraud = {'triggered_rules': [], 'verdict': 'SAFE'}
        self.assertEqual(score_case(case, {}, fraud)['structured_pass'], 0)
        self.assertEqual(score_case(case, {'compensation': {'base_salary_vnd': None}}, fraud)['structured_pass'], 1)

    def test_safe_control_rejects_unexpected_rules_and_high_findings(self):
        case = next(c for c in self.cases if c['id'] == 'employment_contract/case_001')
        summary = json.loads((case['folder'] / 'expected.json').read_text())
        fraud = evaluate_document(summary)
        self.assertTrue(score_case(case, summary, fraud)['rules_ok'])
        fraud['triggered_rules'] = [{'rule_id': 'EMP-C02', 'severity': 'medium'}]
        self.assertFalse(score_case(case, summary, fraud)['rules_ok'])
        fraud['triggered_rules'] = []
        summary['risk_findings'] = [{'severity': 'high', 'description': 'False positive'}]
        self.assertTrue(score_case(case, summary, fraud)['false_alarm'])

    def test_missing_rule_and_wrong_verdict_are_independent(self):
        case = next(c for c in self.cases if c['id'] == 'employment_contract/case_002')
        summary = json.loads((case['folder'] / 'expected.json').read_text())
        fraud = evaluate_document(summary)
        fraud['triggered_rules'] = [r for r in fraud['triggered_rules'] if r['rule_id'] != 'EMP-F01']
        scored = score_case(case, summary, fraud)
        self.assertFalse(scored['rules_ok'])
        self.assertTrue(scored['verdict_ok'])
        fraud['verdict'] = 'SAFE'
        self.assertFalse(score_case(case, summary, fraud)['verdict_ok'])

    def test_conflict_requires_risk_evidence_in_addition_to_null(self):
        case = next(c for c in self.cases if c['id'] == 'rental_contract/case_003')
        summary = json.loads((case['folder'] / 'expected.json').read_text())
        fraud = evaluate_document(summary)
        self.assertTrue(score_case(case, summary, fraud)['findings_ok'])
        summary['risk_findings'] = []
        self.assertFalse(score_case(case, summary, fraud)['findings_ok'])


class BenchmarkExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_api_failure_is_recorded_with_failed_denominators(self):
        case = load_cases({'employment_contract'})[0]
        with patch('tests.test_unified_benchmark.EmploymentContractPipeline') as factory:
            factory.return_value.analyze_with_details = AsyncMock(side_effect=RuntimeError('private response'))
            with patch('tests.test_unified_benchmark.TextExtractor') as extractor:
                extractor.return_value.extract.return_value = 'Hợp đồng giả lập'
                result = await run_case(case, 'test-model', asyncio.Semaphore(1))
        self.assertEqual(result['error'], 'RuntimeError')
        self.assertEqual(result['structured_pass'], 0)
        self.assertGreater(result['structured_total'], 0)
        self.assertIsNone(result['usage'])
        self.assertFalse(result['verdict_ok'])


class ContractFixtureTests(unittest.TestCase):
    def test_six_pdf_bundles_round_trip_and_reference_rules(self):
        watermark = 'SAMPLE – HỢP ĐỒNG GIẢ LẬP – KHÔNG CÓ GIÁ TRỊ PHÁP LÝ'
        for kind in ('employment', 'rental'):
            for number in range(1, 4):
                folder = ROOT / 'tests' / f'{kind}_contracts' / f'case_{number:03}'
                with self.subTest(folder=folder):
                    expected = json.loads((folder / 'expected.json').read_text(encoding='utf-8'))
                    text = TextExtractor().extract(folder / 'contract.pdf')
                    self.assertNotIn('\ufffd', text)
                    compact = ' '.join(text.split())
                    for paragraph in (folder / 'contract.md').read_text(encoding='utf-8').split('\n\n'):
                        if paragraph.startswith(('#', '<!--', 'Số:')) or paragraph == watermark:
                            continue
                        self.assertIn(' '.join(paragraph.split()), compact)
                    with pymupdf.open(folder / 'contract.pdf') as doc:
                        self.assertIn(len(doc), (2, 3))
                        for page in doc:
                            self.assertAlmostEqual(page.rect.width, 595.28, places=1)
                            self.assertAlmostEqual(page.rect.height, 841.89, places=1)
                            self.assertEqual(page.get_text().count(watermark), 2)
                            fonts = [f for f in page.get_fonts() if 'DejaVu' in f[3]]
                            self.assertEqual(len(fonts), 2)
                            self.assertTrue(all(f[1] == 'ttf' and doc.extract_font(f[0])[3] for f in fonts))
                    fraud = evaluate_document(expected)
                    self.assertEqual({r['rule_id'] for r in fraud['triggered_rules']}, set(expected['expected_rules']))
                    self.assertIn(fraud['verdict'], expected['expected_verdicts'])


if __name__ == '__main__':
    unittest.main()

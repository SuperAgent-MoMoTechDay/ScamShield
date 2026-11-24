"""Live E2E benchmark: PNG/PDF -> LLM extraction -> production fraud rules.

Run with the project environment, e.g. python tests/test_unified_benchmark.py
--types employment rental --concurrency 2. Exit codes: 0 all checks pass,
1 completed with mismatches, 2 one or more execution errors. No API mocks.
"""
import argparse
import asyncio
from datetime import date, datetime
import json
import math
from pathlib import Path
import re
import statistics
import sys
import time
import unicodedata
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.document_extractor.ocr_llm import OCR_DEFAULT_MODEL
from backend.document_extractor.pipeline.real_estate_pipeline_llm import RealEstatePipelineLLM
from backend.document_extractor.pipeline.investment_contract_pipeline import InvestmentContractPipeline
from backend.document_extractor.pipeline.employment_contract_pipeline import EmploymentContractPipeline
from backend.document_extractor.pipeline.rental_contract_pipeline import RentalContractPipeline
from backend.document_extractor.text_extractor import TextExtractor
from backend.FraudDetection import (
    evaluate_real_estate, evaluate_investment_contract,
    evaluate_employment_contract, evaluate_rental_contract,
)
from tests.test_investment_contract_pipeline import get_ram_mb

TYPES = ('real_estate', 'investment_contract', 'employment_contract', 'rental_contract')
ALIASES = {'investment': 'investment_contract', 'employment': 'employment_contract', 'rental': 'rental_contract'}
REFERENCE_DATE = date(2026, 11, 23)
SECTION_MAP = {'contract_info': 'contract', 'parties_info': 'parties', 'investment_info': 'investment', 'return_info': 'returns'}
# Compare structured values; paraphrasable clauses are assessed by fraud rules/findings.
CORE_FIELDS = {
    'investment_contract': {
        'contract_info': ('signed_date', 'maturity_date'),
        'parties_info': ('investor_name', 'counterparty_name', 'counterparty_tax_id', 'payment_recipient_name'),
        'investment_info': ('amount_vnd', 'duration'),
        'return_info': ('return_type', 'annual_return_rate', 'guaranteed_return'),
        'risk_terms': ('principal_guaranteed',),
    },
    'employment_contract': {
        'contract': ('contract_type', 'signed_date', 'start_date', 'end_date', 'probation_days'),
        'parties': ('employer_name', 'employer_tax_id', 'employee_name', 'job_title'),
        'compensation': ('base_salary_vnd', 'probation_salary_pct', 'upfront_fee_vnd'),
        'risk_terms': ('retains_original_documents', 'notice_period_days'),
    },
    'rental_contract': {
        'contract': ('contract_type', 'signed_date', 'start_date', 'end_date', 'duration_months'),
        'parties_and_property': ('landlord_name', 'tenant_name', 'payment_recipient_name', 'property_address', 'room_or_unit_code', 'area_m2'),
        'financials': ('monthly_rent_vnd', 'deposit_vnd', 'payment_cycle_months', 'electricity_rate_vnd_per_kwh', 'water_rate_vnd', 'water_pricing_unit'),
        'risk_terms': ('notice_period_days', 'sublease_allowed'),
    },
}


def load_cases(selected):
    cases = []
    for kind in TYPES:
        if kind not in selected:
            continue
        numbers = (1, 5) if kind == 'real_estate' else ((1, 2, 5) if kind == 'investment_contract' else (1, 2, 3))
        for number in numbers:
            case_id = f'case_{number:03}'
            folder = ROOT / ('real-estate-test-dataset/cases' if kind == 'real_estate' else f'tests/{kind.replace("_contract", "")}_contracts') / case_id
            expected = json.loads((folder / ('ground_truth.json' if kind == 'real_estate' else 'expected.json')).read_text(encoding='utf-8'))
            fields = {}
            if kind == 'real_estate':
                document = expected['documents'][0]
                truth = document['expected_extraction']
                fields['document_type'] = document['document_type']
                for field in ('address', 'parcel_number', 'map_sheet_number', 'area_m2', 'residential_area_m2', 'land_use_type'):
                    fields[f'property_info.{field}'] = truth[field]
                fields['legal_info.owner_name'] = truth['owner_name']
                for actual, source in (('asking_price_vnd', 'transfer_price_vnd'), ('deposit_vnd', 'deposit_vnd'), ('payment_deadline', 'payment_deadline'), ('notarization_deadline', 'notarization_deadline')):
                    fields[f'investment_info.{actual}'] = truth[source]
                rules = ['RE-P03']
                # RE-P03 alone scores 12 (< MEDIUM=15); transactions also need ownership checks.
                verdicts = ['SAFE', 'MEDIUM'] if number == 1 else ['MEDIUM', 'HIGH']
            else:
                for section, names in CORE_FIELDS[kind].items():
                    for name in names:
                        if name not in expected[section]:
                            raise ValueError(f'Missing ground truth: {kind}/{case_id} {section}.{name}')
                        fields[f'{SECTION_MAP.get(section, section)}.{name}'] = expected[section][name]
                # Explicit absence is scored only for these unambiguous clauses.
                if kind == 'rental_contract' and number == 2:
                    fields['risk_terms.deposit_return_conditions'] = None
                if kind == 'investment_contract':
                    rules = {1: [], 2: ['IC-K05', 'IC-K06'], 5: ['IC-R04', 'IC-K02']}[number]
                    verdicts = {1: ['SAFE'], 2: ['MEDIUM', 'HIGH'], 5: ['CRITICAL']}[number]
                else:
                    rules = expected['expected_rules']
                    verdicts = expected['expected_verdicts']
            cases.append({'id': f'{kind}/{case_id}', 'kind': kind, 'folder': folder,
                          'fields': fields, 'expected_rules': rules, 'verdicts': verdicts,
                          'control': number == 1 and kind != 'real_estate',
                          'conflict': number == 3 and kind in ('employment_contract', 'rental_contract')})
    return cases


def normalized(value):
    return ' '.join(unicodedata.normalize('NFC', str(value)).casefold().split())


def field_matches(path, expected, actual):
    if expected is None or actual is None:
        return expected is actual
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual is expected
    if path.endswith('return_type'):
        aliases = {'profit_share': 'profit_sharing', 'fixed_coupon': 'fixed', 'fixed_interest': 'fixed', 'target_return': 'variable'}
        return aliases.get(actual, actual) == aliases.get(expected, expected)
    if path == 'investment.duration':
        exp_months = re.search(r'(\d+)\s*tháng', normalized(expected))
        act_months = re.search(r'(\d+)\s*tháng', normalized(actual))
        if exp_months and act_months:
            return exp_months.group(1) == act_months.group(1)
        if 'không có kỳ hạn cố định' in normalized(expected):
            return any(term in normalized(actual) for term in ('không có kỳ hạn cố định', 'không kỳ hạn', 'không xác định thời hạn', 'không có thời hạn cố định'))
    if isinstance(expected, (int, float)):
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return False
        if path.endswith('annual_return_rate'):
            return math.isclose(expected, actual, abs_tol=1e-4) or math.isclose(expected * 100, actual, abs_tol=1e-2)
        return math.isclose(expected, actual, rel_tol=0, abs_tol=1e-6)
    return normalized(expected) == normalized(actual)


def score_case(case, summary, fraud):
    mismatches = []
    for path, expected in case['fields'].items():
        actual = summary
        present = True
        for key in path.split('.'):
            if not isinstance(actual, dict) or key not in actual:
                present = False
                actual = None
                break
            actual = actual[key]
        if not present or not field_matches(path, expected, actual):
            mismatches.append(f'{path}: expected={expected!r}, actual={actual!r}')
    actual_rules = {rule['rule_id'] for rule in fraud['triggered_rules']}
    missing = sorted(set(case['expected_rules']) - actual_rules)
    # An empty reference rule list means exact emptiness, especially for SAFE controls.
    rules_ok = not missing and (bool(case['expected_rules']) or not actual_rules)
    false_alarm = case['control'] and (fraud['verdict'] in ('HIGH', 'CRITICAL') or any(r['severity'].lower() in ('high', 'critical') for r in fraud['triggered_rules']) or any(str(f.get('severity')).lower() in ('high', 'critical') for f in summary.get('risk_findings', [])))
    rules_ok = rules_ok and not false_alarm
    findings_ok = True
    if case['conflict']:
        pairs = ('12.000.000', '7.500.000') if case['kind'] == 'employment_contract' else ('8.000.000', '9.500.000')
        findings = summary.get('risk_findings') or []
        blob = normalized(json.dumps(findings, ensure_ascii=False))
        digits = ''.join(c for c in blob if c.isdigit())
        findings_ok = bool(findings) and all(''.join(c for c in value if c.isdigit()) in digits for value in pairs)
    return {'structured_pass': len(case['fields']) - len(mismatches), 'structured_total': len(case['fields']),
            'mismatches': mismatches, 'actual_rules': sorted(actual_rules), 'missing_rules': missing,
            'rules_ok': rules_ok, 'false_alarm': false_alarm, 'verdict': fraud['verdict'],
            'verdict_ok': fraud['verdict'] in case['verdicts'], 'findings_ok': findings_ok}


async def run_case(case, model, semaphore):
    async with semaphore:
        start = time.perf_counter()
        rss_before, _ = get_ram_mb()
        result = {'id': case['id'], 'kind': case['kind'], 'expected_rules': case['expected_rules'],
                  'expected_verdicts': case['verdicts'], 'usage': None, 'error': None,
                  'structured_pass': 0, 'structured_total': len(case['fields']),
                  'rules_ok': False, 'verdict_ok': False, 'findings_ok': False, 'verdict': 'ERROR',
                  'extract_s': None, 'llm_s': None}
        try:
            if case['kind'] == 'real_estate':
                paths = sorted((case['folder'] / 'images').glob('*.png'))
                if len(paths) != 3:
                    raise ValueError('Expected exactly three PNG pages')
                pipeline = RealEstatePipelineLLM(model=model)
                details = await pipeline.analyze_with_details(paths)
                result['extract_s'] = details['preprocess_latency_s']
                result['llm_s'] = details['llm_latency_s']
                evaluator = lambda value: evaluate_real_estate(value, reference_date=REFERENCE_DATE)
            else:
                pipeline_class, evaluator = {
                    'investment_contract': (InvestmentContractPipeline, lambda value: evaluate_investment_contract(value, allow_sample_ids=True)),
                    'employment_contract': (EmploymentContractPipeline, evaluate_employment_contract),
                    'rental_contract': (RentalContractPipeline, evaluate_rental_contract),
                }[case['kind']]
                pipeline = pipeline_class(model=model)
                extract_start = time.perf_counter()
                # Keep PDF parsing on the event-loop thread: PyMuPDF is not thread safe.
                text = TextExtractor().extract(case['folder'] / 'contract.pdf')
                result['extract_s'] = time.perf_counter() - extract_start
                if not text.strip():
                    raise ValueError('PDF text extraction returned empty text')
                details = await pipeline.analyze_with_details(text)
                result['llm_s'] = details['latency_s']
            result['usage'] = details.get('usage')
            result['actual_model'] = details.get('model', model)
            summary = details['summary']
            fraud = evaluator(summary)
            result.update(score_case(case, summary, fraud))
            result['summary'] = summary
            result['fraud'] = fraud
        except Exception as error:
            # HTTP exception bodies/URLs may contain credentials; report only safe diagnostics.
            status = getattr(getattr(error, 'response', None), 'status_code', None)
            result['error'] = f'{type(error).__name__}' + (f' HTTP {status}' if status else '')
            if isinstance(error, (FileNotFoundError, ValueError)):
                result['error'] += ': ' + str(error)
        result['total_s'] = time.perf_counter() - start
        result['rss_before_mb'] = rss_before
        result['rss_after_mb'], result['rss_peak_mb'] = get_ram_mb()
        print(f"{result['id']}: {result['verdict']} ({result['total_s']:.2f}s)", flush=True)
        return result


def latency_stats(values):
    if not values:
        return 'N/A'
    return f'avg={statistics.mean(values):.2f}, median={statistics.median(values):.2f}, min={min(values):.2f}, max={max(values):.2f} s'


def format_report(results, model, wall_s, rss_before, rss_after, rss_peak, concurrency):
    completed = [r for r in results if not r['error']]
    usages = [r['usage'] for r in results if r['usage'] is not None]
    prompt = sum(u.get('prompt_tokens', 0) or 0 for u in usages)
    completion = sum(u.get('completion_tokens', 0) or 0 for u in usages)
    total = sum(u.get('total_tokens', (u.get('prompt_tokens', 0) or 0) + (u.get('completion_tokens', 0) or 0)) or 0 for u in usages)
    passed = sum(r['structured_pass'] for r in results)
    count = sum(r['structured_total'] for r in results)
    lines = ['SCAMSHIELD — UNIFIED END-TO-END BENCHMARK',
             f'Time: {datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat()}',
             f'Model requested: {model}; concurrency={concurrency}; reference_date={REFERENCE_DATE}',
             f'Cases completed: {len(completed)}/{len(results)}; errors={len(results) - len(completed)}; wall={wall_s:.2f}s',
             f'Latency completed E2E: {latency_stats([r["total_s"] for r in completed])}',
             f'Latency LLM: {latency_stats([r["llm_s"] for r in results if r["llm_s"] is not None])}',
             f'Latency input extraction: {latency_stats([r["extract_s"] for r in results if r["extract_s"] is not None])}',
             f'Tokens (reported usage {len(usages)}/{len(results)}): prompt={prompt}, completion={completion}, total={total}',
             'Missing usage is unknown, not zero; failed requests may incur unreported tokens.',
             f'RAM RSS process before/after/peak: {rss_before:.2f}/{rss_after:.2f}/{rss_peak:.2f} MiB',
             'Per-case RSS is a process snapshot; concurrent cases share memory. Peak includes process lifetime.',
             f'Structured accuracy: {passed}/{count} ({100 * passed / max(count, 1):.2f}%) including failed cases',
             f'Rules match: {sum(r["rules_ok"] for r in results)}/{len(results)}; Verdict match: {sum(r["verdict_ok"] for r in results)}/{len(results)}',
             f'Conflict evidence / auxiliary checks: {sum(r["findings_ok"] for r in results)}/{len(results)}',
             '', f'{"Case":<36} {"E2E(s)":>8} {"Fields":>9} {"Rules":>6} {"Verdict":>10} {"Match":>6} {"Tokens":>8} {"RSS MiB":>9}', '-' * 110]
    for r in results:
        usage = r['usage']
        tokens = usage.get('total_tokens', (usage.get('prompt_tokens', 0) or 0) + (usage.get('completion_tokens', 0) or 0)) if usage else 'N/A'
        lines.append(f'{r["id"]:<36} {r["total_s"]:>8.2f} {str(r["structured_pass"])+"/"+str(r["structured_total"]):>9} {str(r["rules_ok"]):>6} {r["verdict"]:>10} {str(r["verdict_ok"]):>6} {str(tokens):>8} {r["rss_after_mb"]:>9.2f}')
    lines.append('\nPER TYPE')
    for kind in TYPES:
        group = [r for r in results if r['kind'] == kind]
        if group:
            n = sum(r['structured_total'] for r in group)
            p = sum(r['structured_pass'] for r in group)
            lines.append(f'{kind}: fields={p}/{n}; rules={sum(r["rules_ok"] for r in group)}/{len(group)}; verdict={sum(r["verdict_ok"] for r in group)}/{len(group)}; latency {latency_stats([r["total_s"] for r in group if not r["error"]])}')
    lines.append('\nCASE DETAILS (actual extraction and production rule output)')
    for result in results:
        lines.append(json.dumps(result, ensure_ascii=False, indent=2))
    return '\n'.join(lines) + '\n'


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--concurrency', type=int, default=2)
    parser.add_argument('--model', default=OCR_DEFAULT_MODEL)
    parser.add_argument('--types', nargs='+', default=['all'], help='all, real_estate, investment_contract, employment_contract, rental_contract; short aliases/comma lists accepted')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/unified_benchmark_report.txt')
    args = parser.parse_args(argv)
    if args.concurrency < 1:
        parser.error('--concurrency must be >= 1')
    selected = {ALIASES.get(value, value) for item in args.types for value in item.split(',')}
    if not selected <= {*TYPES, 'all'}:
        parser.error('Unknown --types value')
    args.types = set(TYPES) if 'all' in selected else selected
    return args


async def main(argv=None):
    args = parse_args(argv)
    cases = load_cases(args.types)
    semaphore = asyncio.Semaphore(args.concurrency)
    rss_before, _ = get_ram_mb()
    start = time.perf_counter()
    results = await asyncio.gather(*(run_case(case, args.model, semaphore) for case in cases))
    rss_after, rss_peak = get_ram_mb()
    report = format_report(results, args.model, time.perf_counter() - start, rss_before, rss_after, rss_peak, args.concurrency)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding='utf-8')
    print(report)
    print(f'Report saved: {args.output}')
    if any(r['error'] for r in results):
        return 2
    return 0 if all(r['structured_pass'] == r['structured_total'] and r['rules_ok'] and r['verdict_ok'] and r['findings_ok'] for r in results) else 1


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))

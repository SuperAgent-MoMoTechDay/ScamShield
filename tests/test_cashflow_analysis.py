import json
import unittest
from dataclasses import asdict, replace

from backend.DataContract.data_contracts import PersonalCashflow
from backend.cashflow_analysis import analyze_cashflow, analyze_cashflow_json, calculate_cashflow
from backend.stock.suitability import assess_stock_suitability_from_records
from tests.test_stock_suitability_and_rules import _synthetic_records


BASE = PersonalCashflow(
    income=20_000_000, essential_spending=8_000_000, non_essential=3_000_000,
    repay=2_000_000, liquidity=70_000_000, invest=20_000_000,
)


def analyze(profile=BASE, **options):
    return analyze_cashflow(profile, **{
        "income_drop_pct": 40, "expense_increase_pct": 10, "minimum_reserve_months": 3, **options,
    })


class CashflowTests(unittest.TestCase):
    def test_ordinary_case_and_json_entry_point_agree(self):
        result = analyze()
        self.assertEqual(result.financial_health.monthly_surplus, 7_000_000.0)
        self.assertEqual(result.stress_test.stressed_monthly_surplus, -2_100_000.0)
        self.assertAlmostEqual(result.stress_test.deficit_runway_months, 50_000_000 / 2_100_000)
        self.assertEqual(result.recommendation.status, "stress_deficit")
        self.assertEqual(result.recommendation.suggested_max_investment, 40_000_000.0)
        data = {**asdict(BASE), "income_drop_pct": 40, "expense_increase_pct": 10, "minimum_reserve_months": 3}
        self.assertEqual(json.loads(analyze_cashflow_json(json.dumps(data))), asdict(result))
        health, impact = calculate_cashflow(BASE)
        self.assertEqual(health, result.financial_health)
        self.assertEqual(impact, result.investment_impact)
        for obj in (health, impact):
            for key, value in asdict(obj).items():
                self.assertIs(type(value), float, key)

    def test_zero_and_absent_denominators_have_null_ratios(self):
        zero = PersonalCashflow(0, 0, 0, 0, 0, 0)
        result = analyze(zero)
        self.assertIsNone(result.financial_health.debt_to_income_ratio)
        self.assertIsNone(result.investment_impact.liquidity_allocation_ratio)
        self.assertIsNone(result.investment_impact.emergency_runway_months)
        self.assertIsNone(result.stress_test.deficit_runway_months)
        self.assertEqual(result.recommendation.status, "within_reserve_limit")
        self.assertEqual(result.recommendation.suggested_max_investment, 0.0)
        self.assertIs(type(result.recommendation.suggested_max_investment), float)
        json.dumps(asdict(result), allow_nan=False)

    def test_zero_income_and_zero_liquidity_still_analyze(self):
        result = analyze(replace(BASE, income=0, liquidity=0, invest=1))
        self.assertEqual(result.recommendation.status, "insufficient_liquidity")
        self.assertEqual(result.recommendation.reasons, [
            "insufficient_liquidity", "monthly_deficit", "below_minimum_reserve", "stress_deficit",
        ])
        self.assertIsNone(result.financial_health.debt_to_income_ratio)
        self.assertEqual(result.stress_test.deficit_runway_months, 0.0)

    def test_current_deficit_reserve_and_stress_status_precedence(self):
        result = analyze(replace(BASE, income=4_500_000))
        self.assertEqual(result.financial_health.monthly_surplus, -8_500_000.0)
        self.assertEqual(result.recommendation.status, "monthly_deficit")
        self.assertEqual(analyze(replace(BASE, liquidity=30_000_000)).recommendation.status, "below_minimum_reserve")
        boundary = analyze(replace(BASE, liquidity=50_000_000), income_drop_pct=0, expense_increase_pct=0)
        self.assertEqual(boundary.investment_impact.emergency_runway_months, 3)
        self.assertEqual(boundary.recommendation.status, "within_reserve_limit")
        self.assertIsNone(boundary.stress_test.deficit_runway_months)

    def test_zero_deficit_has_no_runway(self):
        result = analyze(replace(BASE, income=13_000_000), income_drop_pct=0, expense_increase_pct=0)
        self.assertEqual(result.stress_test.stressed_monthly_surplus, 0)
        self.assertIsNone(result.stress_test.deficit_runway_months)

    def test_integer_valued_months_are_accepted(self):
        self.assertEqual(analyze(minimum_reserve_months=6), analyze(minimum_reserve_months=6.0))
        for months in (True, "6", -1, 6.1, float("inf")):
            with self.subTest(months=months), self.assertRaises(ValueError):
                analyze(minimum_reserve_months=months)

    def test_invalid_amounts_and_overflow_raise_value_error(self):
        for value in (True, "1", -1, float("nan"), float("inf"), 10**400):
            with self.subTest(value=str(value)[:20]), self.assertRaises(ValueError):
                analyze(replace(BASE, income=value))
        profiles = [
            (replace(BASE, essential_spending=1e308, non_essential=1e308), {}),
            (replace(BASE, essential_spending=1e308, non_essential=0, repay=0), {"minimum_reserve_months": 6}),
            (replace(BASE, essential_spending=1e308, non_essential=0, repay=0), {"expense_increase_pct": 1e308}),
            (replace(BASE, income=5e-324, repay=1e308), {}),
        ]
        for profile, options in profiles:
            with self.subTest(options=options), self.assertRaises(ValueError):
                analyze(profile, **options)

    def test_decimal_money_and_decisions_before_rounding(self):
        profile = PersonalCashflow(1.5, 1, 0, 0, 20, 0)
        result = analyze(profile, income_drop_pct=0, expense_increase_pct=50)
        self.assertEqual(result.stress_test.stressed_monthly_surplus, 0.0)
        self.assertIsNone(result.stress_test.deficit_runway_months)
        self.assertIs(type(result.financial_health.monthly_income), float)
        self.assertEqual(result.financial_health.monthly_income, 2.0)
        result = analyze(replace(profile, invest=17.1), income_drop_pct=0, expense_increase_pct=0)
        self.assertEqual(result.investment_impact.remaining_liquidity, 3.0)
        self.assertEqual(result.recommendation.status, "below_minimum_reserve")
        result = analyze(replace(profile, income=0.99), income_drop_pct=0, expense_increase_pct=0)
        self.assertEqual(result.financial_health.monthly_surplus, 0.0)
        self.assertEqual(result.recommendation.status, "monthly_deficit")

    def test_stock_handles_undefined_ratios_and_non_deficit_runway(self):
        fundamentals, scorecard, quant = _synthetic_records()
        for profile in (
            PersonalCashflow(0, 0, 0, 0, 0, 0),
            replace(BASE, income=0, liquidity=0),
            replace(BASE, essential_spending=0, repay=0),
            replace(BASE, income=100_000_000, liquidity=30_000_000),
        ):
            with self.subTest(profile=profile):
                result = assess_stock_suitability_from_records(
                    fundamentals=fundamentals, scorecard=scorecard, quant=quant,
                    personal_cashflow=profile, intended_investment_vnd=profile.invest,
                )
                json.dumps(result, allow_nan=False)
                self.assertTrue(result["cashflow_checked"])
                if profile.income == 0:
                    self.assertEqual(result["suitability_status"], "BLOCKED")

    def test_stock_api_accepts_zero_income_and_returns_nullable_runway(self):
        from fastapi.testclient import TestClient
        from backend.APIs.app import create_app

        with TestClient(create_app()) as client:
            response = client.post("/api/stock/step/suitability", json={
                "symbol": "VCB",
                "personal_cashflow": asdict(PersonalCashflow(0, 0, 0, 0, 0, 0)),
                "intended_investment_vnd": 0,
                "use_saved_cashflow": False,
                "minimum_reserve_months": 6.0,
            })
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()["data"]
        self.assertEqual(result["suitability_status"], "BLOCKED")
        self.assertIsNone(result["cashflow_fit"]["post_investment_runway_months"])

    def test_stock_request_rejects_ambiguous_months(self):
        from pydantic import ValidationError
        from backend.APIs.schemas import StockSuitabilityStepRequest

        for value in (True, "6", 6.1):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                StockSuitabilityStepRequest(symbol="VCB", minimum_reserve_months=value)

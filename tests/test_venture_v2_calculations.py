import unittest
from pydantic import ValidationError
from backend.VentureAdvisor_V2.calculations import calculate, budget_limit
from backend.VentureAdvisor_V2.schemas import CostInput, Input, Research, Sections
from tests.venture_v2_support import INPUT


class Calculations(unittest.TestCase):
    def complete(self, **kwargs):
        return {"price_vnd": 10000, "unit_cost_vnd": 4000, "packaging_vnd": 500, "fees_vnd": 100,
                "shipping_vnd": 1000, "acquisition_vnd": 300, "loss_vnd": 100, "fixed_cost_vnd": 100000,
                "income_target_vnd": 100000, **kwargs}

    def test_unit_economics_round_up(self):
        c = calculate(self.complete())
        self.assertEqual((c["variable_cost_vnd"], c["contribution_vnd"],
                         c["break_even_units"], c["target_units"]), (6000, 4000, 25, 50))
        self.assertEqual(calculate(self.complete(fixed_cost_vnd=100001))["break_even_units"], 26)

    def test_negative_contribution_has_no_break_even(self):
        self.assertIsNone(calculate(self.complete(price_vnd=5000))["break_even_units"])

    def test_zero_contribution_has_no_break_even(self):
        self.assertIsNone(calculate(self.complete(price_vnd=6000))["target_units"])

    def test_missing_cost_is_unknown_not_zero(self):
        c = calculate({"price_vnd": 10000})
        self.assertIsNone(c["variable_cost_vnd"])
        self.assertIsNone(c["contribution_vnd"])

    def test_capacity_with_zero_and_insufficient_hours(self):
        base = {"weekly_hours": 8, "acquisition_hours": 2, "preparation_hours": 1, "hours_per_unit": 1.5}
        self.assertEqual(calculate(base)["weekly_capacity"], 3)
        self.assertEqual(calculate({**base, "weekly_hours": 0})["weekly_capacity"], 0)

    def test_cash_inventory_deposit_refund(self):
        c = calculate({"cash_events": [{"id": "a", "at": "2026-12-01T00:00:00Z", "amount_vnd": -1000},
                                       {"id": "b", "at": "2026-12-02T00:00:00Z", "amount_vnd": 500},
                                       {"id": "c", "at": "2026-12-03T00:00:00Z", "amount_vnd": -100}], "reserve_vnd": 200})
        self.assertEqual(c["funding_gap_vnd"], 1000)
        self.assertEqual(c["capital_required_vnd"], 1200)
        self.assertEqual(c["cash_ledger"][-1]["balance_vnd"], -600)

    def test_timezone_cash_order(self):
        c = calculate({"cash_events": [{"id": "a", "at": "2026-12-02T01:00:00+07:00", "amount_vnd": -100},
                                       {"id": "b", "at": "2026-12-01T20:00:00+00:00", "amount_vnd": 100}]})
        self.assertEqual(c["funding_gap_vnd"], 100)

    def test_naive_dates_rejected(self):
        with self.assertRaises(ValidationError):
            CostInput(cash_events=[{"id": "a", "at": "tomorrow", "amount_vnd": -100}])

    def test_strict_money_and_finite_numbers(self):
        for bad in (True, 1.1, -1, float('nan'), float('inf')):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                CostInput(price_vnd=bad)

    def test_zero_capital_and_reserve_no_double_deduction(self):
        self.assertEqual(budget_limit({**INPUT, "capital_vnd": 0}, None)["capital_cap_vnd"], 0)
        self.assertEqual(
            budget_limit(
                INPUT, {
                    "income": 0, "non_essential": 0, "essential_spending": 1000, "repay": 500, "liquidity": 10000, "invest": 5000})["capital_cap_vnd"], 7000)

    def test_input_matches_existing_minimum_and_reserve(self):
        self.assertEqual(Input.model_validate(
            {**INPUT, "idea_text": "abcde", "minimum_reserve_months": 36}).minimum_reserve_months, 36)

    def test_research_requires_eight_sections(self):
        with self.assertRaises(ValidationError):
            Research(headline="x", sections={})

    def test_cashflow_partial_is_not_confirmed_affordability(self):
        with self.assertRaises(ValidationError):
            Input.model_validate({**INPUT, 'personal_cashflow': {'liquidity': 5000}})
        with self.assertRaises(ValidationError):
            budget_limit(INPUT, {'liquidity': 5000})

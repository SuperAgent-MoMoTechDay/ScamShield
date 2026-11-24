from datetime import date
import unittest

from backend.DataContract.data_contracts import (
    ContractInfo,
    ContractInvestmentInfo,
    InvestmentContractAnalysis,
    LegalInfo,
    PartiesInfo,
    PropertyInfo,
    RealEstateDocumentAnalysis,
    ReturnInfo,
    RiskTerms,
)
from backend.FraudDetection.rules import (
    evaluate_document,
    evaluate_investment_contract,
    evaluate_real_estate,
)


def _base_real_estate(**overrides):
    doc = {
        "document_type": "land_certificate",
        "property_info": {
            "property_type": "Đất ở nông thôn",
            "address": "Thửa 134, tờ 04",
            "parcel_number": "134",
            "map_sheet_number": "04",
            "area_m2": 300,
            "residential_area_m2": 300,
            "land_use_type": "ONT",
            "land_use_expiry": "ONT: Lâu dài",
            "coordinates_vn2000": [],
        },
        "legal_info": {
            "owner_name": "Trần Mẫu Bình",
            "ownership_type": "Sử dụng riêng",
            "ownership_verified": "not_checked",
            "mortgage_status": "not_checked",
            "dispute_status": "not_checked",
            "planning_status": "not_checked",
            "transfer_eligibility": "not_checked",
        },
        "investment_info": {
            "asking_price_vnd": None,
            "deposit_vnd": None,
            "payment_deadline": None,
            "notarization_deadline": None,
            "penalty_terms": None,
        },
        "risk_findings": [],
        "missing_information": [],
    }
    for key, val in overrides.items():
        if isinstance(val, dict) and isinstance(doc.get(key), dict):
            doc[key].update(val)
        else:
            doc[key] = val
    return doc


def _base_investment_contract(**overrides):
    doc = {
        "contract": {
            "contract_type": "Hợp đồng góp vốn vào doanh nghiệp",
            "signed_date": "2026-11-23",
            "maturity_date": None,
        },
        "parties": {
            "investor_name": "Nguyễn Văn A",
            "counterparty_name": "Công ty TNHH Thiết Bị An Hòa",
            "counterparty_tax_id": "0101234567",
            "payment_recipient_name": "Công ty TNHH Thiết Bị An Hòa",
        },
        "investment": {
            "amount_vnd": 600000000,
            "purpose": "Bổ sung máy đóng gói và vốn lưu động",
            "investment_asset": "Phần vốn góp 20% vốn điều lệ",
            "duration": "Không có kỳ hạn cố định",
        },
        "returns": {
            "return_type": "profit_sharing",
            "annual_return_rate": None,
            "guaranteed_return": False,
            "payout_schedule": "Trong 30 ngày sau phê duyệt báo cáo năm",
        },
        "risk_terms": {
            "principal_guaranteed": False,
            "capital_return_conditions": "Phân chia tài sản còn lại khi giải thể",
            "early_withdrawal_conditions": "Chuyển nhượng phần vốn sau 24 tháng",
            "collateral": "Không có tài sản bảo đảm.",
            "loss_sharing_terms": "Chịu rủi ro trong phạm vi 20% vốn đã góp",
            "penalties": "Bồi thường thiệt hại thực tế",
        },
        "risk_findings": [],
        "missing_information": [],
    }
    for key, val in overrides.items():
        if isinstance(val, dict) and isinstance(doc.get(key), dict):
            doc[key].update(val)
        else:
            doc[key] = val
    return doc


class TestRealEstateRules(unittest.TestCase):
    def test_clean_land_certificate_is_safe(self):
        result = evaluate_document(_base_real_estate(), reference_date=date(2026, 11, 24))
        self.assertEqual(result["pipeline_type"], "real_estate")
        self.assertEqual(result["verdict"], "SAFE")
        self.assertEqual(result["risk_score"], 0)
        self.assertEqual(result["triggered_rules"], [])

    def test_case_001_mixed_land_dedups_llm_finding(self):
        doc = _base_real_estate(
            property_info={
                "area_m2": 360,
                "residential_area_m2": 80,
                "land_use_type": "ONT + CLN",
                "land_use_expiry": "ONT: Lâu dài; CLN: đến 31/12/2055",
            },
            risk_findings=[
                {
                    "category": "Mục đích và thời hạn sử dụng đất",
                    "severity": "medium",
                    "description": "Thửa đất có mục đích sử dụng hỗn hợp ONT và CLN.",
                    "evidence_text": "ONT + CLN",
                    "source_page": 2,
                    "requires_verification": True,
                }
            ],
        )
        result = evaluate_real_estate(doc, reference_date=date(2026, 11, 24))
        rule_ids = [r["rule_id"] for r in result["triggered_rules"]]
        self.assertEqual(rule_ids, ["RE-P03"])
        self.assertEqual(result["risk_score"], 12)
        self.assertFalse(result["llm_risk_findings"][0]["counted_in_score"])

    def test_legal_and_property_rules_and_override(self):
        doc = _base_real_estate(
            document_type="deposit_contract",
            property_info={
                "parcel_number": None,
                "area_m2": 100,
                "residential_area_m2": 120,
                "land_use_expiry": "CLN: đến 31/12/2025",
            },
            legal_info={
                "owner_name": None,
                "mortgage_status": "warning",
                "dispute_status": "unknown",
                "ownership_verified": "not_checked",
            },
            investment_info={
                "asking_price_vnd": 2000000000,
                "deposit_vnd": 800000000,
                "payment_deadline": "2026-12-10",
                "notarization_deadline": "2026-12-20",
                "penalty_terms": None,
            },
        )
        result = evaluate_real_estate(doc, reference_date=date(2026, 11, 24))
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(
            rule_ids,
            {
                "RE-L01",
                "RE-L02",
                "RE-L03",
                "RE-L04",
                "RE-P01",
                "RE-P02",
                "RE-P04",
                "RE-I03",
                "RE-I05",
                "RE-I06",
            },
        )
        self.assertEqual(result["verdict"], "CRITICAL")
        self.assertGreaterEqual(result["risk_score"], 80)

    def test_transaction_missing_money_and_deadlines_and_near_expiry(self):
        doc = _base_real_estate(
            document_type="sale_contract",
            property_info={"land_use_expiry": "CLN: đến 31/12/2029"},
            legal_info={"ownership_verified": "verified"},
            investment_info={
                "asking_price_vnd": None,
                "deposit_vnd": None,
                "payment_deadline": None,
                "notarization_deadline": None,
                "penalty_terms": "Phạt cọc gấp đôi",
            },
        )
        result = evaluate_real_estate(doc, reference_date=date(2026, 11, 24))
        by_id = {r["rule_id"]: r for r in result["triggered_rules"]}
        self.assertEqual(set(by_id.keys()), {"RE-P04", "RE-I01", "RE-I04"})
        self.assertEqual(by_id["RE-P04"]["severity"], "medium")

    def test_real_estate_dataclass_input(self):
        dc = RealEstateDocumentAnalysis(
            document_type="land_certificate",
            property_info=PropertyInfo(
                parcel_number="10",
                map_sheet_number="01",
                area_m2=200.0,
                residential_area_m2=200.0,
            ),
            legal_info=LegalInfo(owner_name="Nguyễn Văn A"),
        )
        result = evaluate_document(dc)
        self.assertEqual(result["verdict"], "SAFE")


class TestInvestmentContractRules(unittest.TestCase):
    def test_clean_capital_contribution_is_safe(self):
        result = evaluate_document(_base_investment_contract())
        self.assertEqual(result["pipeline_type"], "investment_contract")
        self.assertEqual(result["verdict"], "SAFE")
        self.assertEqual(result["risk_score"], 0)

    def test_ponzi_critical_override(self):
        doc = _base_investment_contract(
            contract={
                "contract_type": "Hợp đồng hợp tác đầu tư",
                "signed_date": "2026-11-23",
                "maturity_date": "2027-11-23",
            },
            investment={"duration": "12 tháng"},
            returns={
                "return_type": "fixed",
                "annual_return_rate": 24.0,
                "guaranteed_return": True,
                "payout_schedule": "Hàng tháng",
            },
            risk_terms={"principal_guaranteed": True},
        )
        result = evaluate_investment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertIn("IC-R01", rule_ids)
        self.assertIn("IC-K03", rule_ids)
        self.assertEqual(result["verdict"], "CRITICAL")
        self.assertGreaterEqual(result["risk_score"], 80)

    def test_case_002_asymmetric_loss_and_payout_delay(self):
        doc = _base_investment_contract(
            contract={
                "contract_type": "Thỏa thuận hợp tác kinh doanh kho",
                "signed_date": "2026-11-23",
                "maturity_date": "2028-11-23",
            },
            investment={
                "investment_asset": "Quyền hưởng 35% lợi nhuận ròng của hoạt động kho.",
                "duration": "24 tháng",
            },
            returns={
                "return_type": "profit_sharing",
                "payout_schedule": "Theo quý; có thể bị lùi tối đa 90 ngày mỗi kỳ.",
            },
            risk_terms={
                "loss_sharing_terms": "Bên góp tiền chịu 80% số lỗ và Bên vận hành chịu 20%.",
            },
        )
        result = evaluate_investment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"IC-K05", "IC-K06"})
        self.assertEqual(result["verdict"], "MEDIUM")

    def test_case_003_high_target_return_not_guaranteed(self):
        doc = _base_investment_contract(
            contract={
                "contract_type": "Hợp đồng ủy thác đầu tư danh mục",
                "signed_date": "2026-11-23",
                "maturity_date": "2027-11-23",
            },
            investment={"duration": "12 tháng"},
            returns={
                "return_type": "variable",
                "annual_return_rate": 28.0,
                "guaranteed_return": False,
                "payout_schedule": "Một lần sau thanh lý",
            },
            risk_terms={"early_withdrawal_conditions": None},
        )
        result = evaluate_investment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"IC-R03"})

    def test_case_004_pending_collateral_bond(self):
        doc = _base_investment_contract(
            contract={
                "contract_type": "Hợp đồng mua trái phiếu doanh nghiệp",
                "signed_date": "2026-11-23",
                "maturity_date": "2028-11-23",
            },
            investment={"duration": "24 tháng"},
            returns={
                "return_type": "fixed",
                "annual_return_rate": 10.5,
                "guaranteed_return": True,
                "payout_schedule": "Mỗi 6 tháng",
            },
            risk_terms={
                "principal_guaranteed": True,
                "collateral": "Quyền tài sản từ hợp đồng thuê kho, danh mục bổ sung tại Phụ lục 01.",
            },
        )
        result = evaluate_investment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"IC-K04"})

    def test_case_005_conflicting_loan_triggers_core_override(self):
        doc = _base_investment_contract(
            contract={
                "contract_type": "Hợp đồng cho doanh nghiệp vay vốn",
                "signed_date": "2026-11-23",
                "maturity_date": None,
            },
            investment={"duration": None},
            returns={
                "return_type": "fixed",
                "annual_return_rate": None,
                "guaranteed_return": True,
                "payout_schedule": "Ngày 23 hàng tháng",
            },
            risk_terms={"principal_guaranteed": True},
        )
        result = evaluate_investment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"IC-R04", "IC-K02", "IC-K03"})
        self.assertEqual(result["verdict"], "CRITICAL")
        self.assertGreaterEqual(result["risk_score"], 80)

    def test_case_006_third_party_recipient_and_missing_exit(self):
        doc = _base_investment_contract(
            contract={
                "contract_type": "Thỏa thuận đầu tư dự án",
                "signed_date": "2026-11-23",
                "maturity_date": None,
            },
            parties={
                "counterparty_name": "Công ty Cổ phần Phát Triển Bến Xanh",
                "counterparty_tax_id": "MST-SAMPLE-006",
                "payment_recipient_name": "Công ty TNHH Dịch Vụ Thu Hộ Bến",
            },
            investment={"duration": None},
            risk_terms={
                "principal_guaranteed": None,
                "capital_return_conditions": None,
                "early_withdrawal_conditions": None,
                "collateral": "Không thiết lập tài sản bảo đảm.",
            },
            risk_findings=[
                {
                    "severity": "high",
                    "description": "Thiếu hồ sơ pháp lý định danh dự án.",
                    "evidence": "Chưa kèm hồ sơ quyền sử dụng đất.",
                    "requires_verification": True,
                }
            ],
        )
        result = evaluate_investment_contract(doc, allow_sample_ids=True)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"IC-P03", "IC-K07"})
        self.assertEqual(result["verdict"], "HIGH")
        self.assertEqual(result["risk_score"], 62)

    def test_invalid_party_dates_amount_and_dataclass(self):
        dc = InvestmentContractAnalysis(
            contract=ContractInfo(
                contract_type="Hợp đồng vay",
                signed_date="2026-11-23",
                maturity_date="2026-10-01",
            ),
            parties=PartiesInfo(
                investor_name=None,
                counterparty_name="Công ty X",
                counterparty_tax_id="12345",
                payment_recipient_name="Công ty X",
            ),
            investment=ContractInvestmentInfo(amount_vnd=0, duration="12 tháng"),
            returns=ReturnInfo(
                return_type="unknown",
                annual_return_rate=17.0,
                guaranteed_return=True,
                payout_schedule=None,
            ),
            risk_terms=RiskTerms(principal_guaranteed=False),
        )
        result = evaluate_document(dc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(
            rule_ids,
            {"IC-P01", "IC-P02", "IC-R02", "IC-R05", "IC-K01", "IC-K07", "IC-K08"},
        )


if __name__ == "__main__":
    unittest.main()

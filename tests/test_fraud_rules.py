from datetime import date
import unittest

from backend.DataContract.data_contracts import (
    CompensationAndFeeInfo,
    ContractInfo,
    ContractInvestmentInfo,
    EmploymentContractAnalysis,
    EmploymentContractInfo,
    EmploymentPartiesInfo,
    EmploymentRiskTerms,
    InvestmentContractAnalysis,
    LegalInfo,
    PartiesInfo,
    PropertyInfo,
    RealEstateDocumentAnalysis,
    RentalContractAnalysis,
    RentalContractInfo,
    RentalFinancialInfo,
    RentalPartiesAndPropertyInfo,
    RentalRiskTerms,
    ReturnInfo,
    RiskTerms,
)
from backend.FraudDetection.rules import (
    evaluate_document,
    evaluate_employment_contract,
    evaluate_investment_contract,
    evaluate_real_estate,
    evaluate_rental_contract,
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


def _base_employment_contract(**overrides):
    doc = {
        "contract": {
            "contract_type": "Hợp đồng lao động",
            "signed_date": "2026-11-23",
            "start_date": "2026-12-01",
            "end_date": "2027-12-01",
            "probation_days": 60,
        },
        "parties": {
            "employer_name": "Công ty TNHH Công Nghệ Minh Quang",
            "employer_tax_id": "0109876543",
            "employee_name": "Nguyễn Thị B",
            "job_title": "Nhân viên kinh doanh",
            "work_location": "Quận 1, TP.HCM",
        },
        "compensation": {
            "base_salary_vnd": 12000000,
            "probation_salary_pct": 85.0,
            "payment_schedule": "Ngày 05 hàng tháng",
            "kpi_or_commission_terms": "Thưởng 3% doanh số vượt chỉ tiêu",
            "upfront_fee_vnd": 0,
            "upfront_fee_purpose": None,
        },
        "risk_terms": {
            "retains_original_documents": False,
            "training_repayment_clause": None,
            "early_termination_penalty": None,
            "notice_period_days": 30,
            "non_compete_terms": None,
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


def _base_rental_contract(**overrides):
    doc = {
        "contract": {
            "contract_type": "Hợp đồng thuê phòng trọ",
            "signed_date": "2026-11-23",
            "start_date": "2026-12-01",
            "end_date": "2027-12-01",
            "duration_months": 12,
        },
        "parties_and_property": {
            "landlord_name": "Trần Văn C",
            "tenant_name": "Lê Thị D",
            "payment_recipient_name": "Trần Văn C",
            "property_address": "Số 18 ngõ 45 Cầu Giấy, Hà Nội",
            "room_or_unit_code": "P302",
            "area_m2": 25.0,
            "landlord_ownership_proof": "GCN QSH nhà ở số AB123456",
        },
        "financials": {
            "monthly_rent_vnd": 4000000,
            "deposit_vnd": 4000000,
            "payment_cycle_months": 1,
            "electricity_rate_vnd_per_kwh": 3800,
            "water_rate_vnd": 100000,
            "water_pricing_unit": "per_person",
            "other_service_fees": "Internet 100.000đ/tháng",
            "rent_increase_terms": "Cố định trong suốt 12 tháng",
        },
        "risk_terms": {
            "deposit_return_conditions": "Hoàn trả 100% tiền cọc trong 7 ngày sau khi bàn giao phòng",
            "early_termination_penalty": "Báo trước 30 ngày để nhận lại tiền cọc",
            "notice_period_days": 30,
            "unilateral_eviction_terms": None,
            "repair_responsibility": "Chủ nhà chịu chi phí sửa chữa hư hỏng kết cấu",
            "sublease_allowed": False,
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


class TestEmploymentContractRules(unittest.TestCase):
    def test_clean_employment_contract_is_safe(self):
        result = evaluate_document(_base_employment_contract())
        self.assertEqual(result["pipeline_type"], "employment_contract")
        self.assertEqual(result["verdict"], "SAFE")
        self.assertEqual(result["risk_score"], 0)
        self.assertEqual(result["triggered_rules"], [])

    def test_upfront_fee_triggers_critical_override_and_dedup(self):
        doc = _base_employment_contract(
            compensation={
                "upfront_fee_vnd": 1500000,
                "upfront_fee_purpose": "Phí đồng phục và kích hoạt tài khoản nhận việc",
            },
            risk_findings=[
                {
                    "severity": "high",
                    "description": "Yêu cầu ứng viên nộp tiền trước cho phí đồng phục và kích hoạt.",
                    "evidence": "Đóng trước 1.500.000 VNĐ",
                    "requires_verification": True,
                }
            ],
        )
        result = evaluate_employment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"EMP-F01"})
        self.assertEqual(result["verdict"], "CRITICAL")
        self.assertGreaterEqual(result["risk_score"], 80)
        self.assertFalse(result["llm_risk_findings"][0]["counted_in_score"])

    def test_retain_original_documents_and_harsh_termination_penalty(self):
        doc = _base_employment_contract(
            parties={"employer_name": None},
            risk_terms={
                "retains_original_documents": True,
                "early_termination_penalty": "Nghỉ việc trước hạn bị phạt tiền 10.000.000 VNĐ và tịch thu toàn bộ lương.",
            },
        )
        result = evaluate_employment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"EMP-L01", "EMP-R01", "EMP-P01"})
        self.assertEqual(result["verdict"], "CRITICAL")

    def test_conflicting_salary_null_and_probation_violations(self):
        doc = _base_employment_contract(
            contract={"probation_days": 90},
            compensation={
                "base_salary_vnd": None,
                "probation_salary_pct": 70.0,
            },
            risk_findings=[
                {
                    "severity": "high",
                    "description": "Mâu thuẫn mức lương cơ bản giữa Điều 2 (8 triệu) và Điều 5 (5 triệu).",
                    "evidence": "Điều 2: 8.000.000đ; Điều 5: 5.000.000đ",
                    "requires_verification": False,
                }
            ],
        )
        result = evaluate_employment_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"EMP-C01", "EMP-C02", "EMP-L02"})
        self.assertEqual(result["verdict"], "HIGH")
        self.assertFalse(result["llm_risk_findings"][0]["counted_in_score"])

    def test_employment_dataclass_input(self):
        dc = EmploymentContractAnalysis(
            contract=EmploymentContractInfo(
                contract_type="Hợp đồng cộng tác viên",
                probation_days=30,
            ),
            parties=EmploymentPartiesInfo(
                employer_name="Công ty ABC",
                employee_name="Nguyễn Văn E",
            ),
            compensation=CompensationAndFeeInfo(
                base_salary_vnd=0,
                probation_salary_pct=85.0,
                upfront_fee_vnd=500000,
                upfront_fee_purpose="Cọc nhận hàng gia công",
            ),
            risk_terms=EmploymentRiskTerms(retains_original_documents=True),
        )
        result = evaluate_document(dc)
        self.assertEqual(result["pipeline_type"], "employment_contract")
        by_id = {r["rule_id"]: r for r in result["triggered_rules"]}
        self.assertEqual(set(by_id.keys()), {"EMP-F01", "EMP-L01", "EMP-C01"})
        self.assertEqual(by_id["EMP-C01"]["severity"], "medium")
        self.assertEqual(result["verdict"], "CRITICAL")

    def test_internship_zero_base_salary_is_medium_while_full_time_is_high(self):
        intern_doc = _base_employment_contract(
            contract={"contract_type": "Thỏa thuận thực tập"},
            compensation={"base_salary_vnd": 0},
        )
        intern_res = evaluate_employment_contract(intern_doc)
        self.assertEqual(len(intern_res["triggered_rules"]), 1)
        self.assertEqual(intern_res["triggered_rules"][0]["rule_id"], "EMP-C01")
        self.assertEqual(intern_res["triggered_rules"][0]["severity"], "medium")
        self.assertEqual(intern_res["risk_score"], 12)
        self.assertEqual(intern_res["verdict"], "SAFE")

        labor_doc = _base_employment_contract(
            contract={"contract_type": "Hợp đồng lao động"},
            compensation={"base_salary_vnd": 0},
        )
        labor_res = evaluate_employment_contract(labor_doc)
        self.assertEqual(labor_res["triggered_rules"][0]["severity"], "high")
        self.assertEqual(labor_res["risk_score"], 25)
        self.assertEqual(labor_res["verdict"], "MEDIUM")


class TestRentalContractRules(unittest.TestCase):
    def test_clean_rental_contract_is_safe(self):
        result = evaluate_document(_base_rental_contract())
        self.assertEqual(result["pipeline_type"], "rental_contract")
        self.assertEqual(result["verdict"], "SAFE")
        self.assertEqual(result["risk_score"], 0)
        self.assertEqual(result["triggered_rules"], [])

    def test_high_deposit_and_excessive_electricity_rate(self):
        doc = _base_rental_contract(
            financials={
                "monthly_rent_vnd": 3000000,
                "deposit_vnd": 12000000,
                "electricity_rate_vnd_per_kwh": 5500,
            },
            risk_terms={"deposit_return_conditions": None},
            risk_findings=[
                {
                    "severity": "medium",
                    "description": "Giá điện 5.500đ/kWh cao bất thường.",
                    "evidence": "Điện 5.500đ/kWh",
                    "requires_verification": False,
                }
            ],
        )
        result = evaluate_rental_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"RNT-F02", "RNT-F03", "RNT-R01"})
        self.assertEqual(result["verdict"], "HIGH")
        self.assertFalse(result["llm_risk_findings"][0]["counted_in_score"])

    def test_conflicting_rent_third_party_recipient_and_unilateral_eviction(self):
        doc = _base_rental_contract(
            parties_and_property={
                "landlord_name": "Ông Nguyễn Văn X",
                "tenant_name": None,
                "payment_recipient_name": "Bà Trần Thị Y",
            },
            financials={
                "monthly_rent_vnd": None,
                "deposit_vnd": 5000000,
                "electricity_rate_vnd_per_kwh": None,
            },
            risk_terms={
                "unilateral_eviction_terms": "Chủ nhà có quyền đơn phương lấy lại phòng bất cứ lúc nào mà không bồi thường cọc.",
            },
        )
        result = evaluate_rental_contract(doc)
        rule_ids = {r["rule_id"] for r in result["triggered_rules"]}
        self.assertEqual(rule_ids, {"RNT-P01", "RNT-P02", "RNT-F01", "RNT-F03", "RNT-R02"})
        self.assertEqual(result["verdict"], "CRITICAL")

    def test_rental_dataclass_input(self):
        dc = RentalContractAnalysis(
            contract=RentalContractInfo(
                contract_type="Hợp đồng thuê căn hộ",
                duration_months=12,
            ),
            parties_and_property=RentalPartiesAndPropertyInfo(
                landlord_name="Chủ nhà A",
                tenant_name="Người thuê B",
                payment_recipient_name="Chủ nhà A",
                property_address="Quận 7, TP.HCM",
            ),
            financials=RentalFinancialInfo(
                monthly_rent_vnd=8000000,
                deposit_vnd=8000000,
                electricity_rate_vnd_per_kwh=3500,
                water_pricing_unit="per_m3",
            ),
            risk_terms=RentalRiskTerms(
                deposit_return_conditions="Trả đủ cọc sau khi thanh toán hết điện nước",
            ),
        )
        result = evaluate_document(dc)
        self.assertEqual(result["pipeline_type"], "rental_contract")
        self.assertEqual(result["verdict"], "SAFE")


class TestBalancedHighOverride(unittest.TestCase):
    def test_single_missing_info_high_stays_medium(self):
        doc = _base_investment_contract(parties={"counterparty_tax_id": None})
        result = evaluate_investment_contract(doc)
        self.assertEqual([r["rule_id"] for r in result["triggered_rules"]], ["IC-P02"])
        self.assertEqual(result["risk_score"], 25)
        self.assertEqual(result["verdict"], "MEDIUM")

    def test_single_llm_high_finding_stays_medium(self):
        doc = _base_employment_contract(
            risk_findings=[
                {
                    "severity": "high",
                    "description": "Điều khoản thưởng KPI chưa lượng hóa cụ thể.",
                    "evidence": "Thưởng theo đánh giá nội bộ.",
                    "requires_verification": True,
                }
            ]
        )
        result = evaluate_employment_contract(doc)
        self.assertEqual(result["triggered_rules"], [])
        self.assertEqual(result["risk_score"], 25)
        self.assertEqual(result["verdict"], "MEDIUM")

    def test_single_direct_red_flag_escalates_to_high(self):
        emp_doc = _base_employment_contract(risk_terms={"retains_original_documents": True})
        emp_res = evaluate_employment_contract(emp_doc)
        self.assertEqual([r["rule_id"] for r in emp_res["triggered_rules"]], ["EMP-L01"])
        self.assertEqual(emp_res["risk_score"], 40)
        self.assertEqual(emp_res["verdict"], "HIGH")

        rent_doc = _base_rental_contract(
            parties_and_property={"payment_recipient_name": "Bên Thứ Ba Thu Hộ"}
        )
        rent_res = evaluate_rental_contract(rent_doc)
        self.assertEqual([r["rule_id"] for r in rent_res["triggered_rules"]], ["RNT-P02"])
        self.assertEqual(rent_res["risk_score"], 40)
        self.assertEqual(rent_res["verdict"], "HIGH")

        inv_doc = _base_investment_contract(
            parties={"payment_recipient_name": "Cá Nhân Nhận Hộ"}
        )
        inv_res = evaluate_investment_contract(inv_doc)
        self.assertEqual([r["rule_id"] for r in inv_res["triggered_rules"]], ["IC-P03"])
        self.assertEqual(inv_res["risk_score"], 40)
        self.assertEqual(inv_res["verdict"], "HIGH")


if __name__ == "__main__":
    unittest.main()

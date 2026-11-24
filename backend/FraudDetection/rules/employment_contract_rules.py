import re
from typing import Any

from .common import (
    TriggeredRule,
    contains_any_keyword,
    is_blank,
    load_rule_config,
    normalize_text,
    to_dict,
)

_FINE_AMOUNT_PATTERN = re.compile(
    r"(?<!không\s)phạt\s+(?:tiền|vi\s+phạm|hợp\s+đồng|\d)"
)
_SAFE_CLAUSE_VALUES = {
    "không có",
    "không áp dụng",
    "theo quy định pháp luật",
    "theo bộ luật lao động",
    "theo quy định bộ luật lao động",
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _has_harsh_penalty_clause(text: Any, keywords: list[str]) -> bool:
    norm = normalize_text(text)
    if not norm or norm in _SAFE_CLAUSE_VALUES:
        return False
    if norm.startswith("không phạt") or norm.startswith("không thu phạt"):
        return False
    if contains_any_keyword(norm, keywords):
        return True
    return bool(_FINE_AMOUNT_PATTERN.search(norm))


def run_employment_contract_rules(
    analysis: Any,
    config: dict[str, Any] | None = None,
) -> list[TriggeredRule]:
    data = to_dict(analysis)
    cfg = (config or load_rule_config())["employment_contract"]

    contract = data.get("contract") if isinstance(data.get("contract"), dict) else {}
    parties = data.get("parties") if isinstance(data.get("parties"), dict) else {}
    compensation = (
        data.get("compensation") if isinstance(data.get("compensation"), dict) else {}
    )
    risk_terms = data.get("risk_terms") if isinstance(data.get("risk_terms"), dict) else {}

    triggered: list[TriggeredRule] = []

    # EMP-F01 (CRITICAL): Upfront fee requested from worker/applicant
    upfront_fee = compensation.get("upfront_fee_vnd")
    if _is_number(upfront_fee) and upfront_fee > 0:
        purpose = compensation.get("upfront_fee_purpose")
        purpose_note = f" (lý do: {purpose})" if not is_blank(purpose) else ""
        evidence_fields = ["compensation.upfront_fee_vnd"]
        if not is_blank(purpose):
            evidence_fields.append("compensation.upfront_fee_purpose")
        triggered.append(
            TriggeredRule(
                rule_id="EMP-F01",
                severity="critical",
                title="Dấu hiệu lừa đảo tuyển dụng yêu cầu đóng tiền trước",
                detail=(
                    f"Hợp đồng yêu cầu người lao động nộp trước {int(upfront_fee):,} VNĐ"
                    f"{purpose_note} (cọc nhận việc, phí đồng phục, phí đào tạo hoặc kích hoạt)."
                ),
                evidence_fields=evidence_fields,
                verification_item=(
                    "Cảnh báo đỏ: không chuyển tiền cọc/phí tuyển dụng trước khi đi làm; "
                    "xác minh pháp nhân và phản ánh của nhân viên cũ về đơn vị tuyển dụng."
                ),
            )
        )

    # EMP-L01 (HIGH): Employer retains original personal documents
    if risk_terms.get("retains_original_documents") is True:
        triggered.append(
            TriggeredRule(
                rule_id="EMP-L01",
                severity="high",
                title="Yêu cầu giữ bản gốc giấy tờ tùy thân hoặc văn bằng",
                detail=(
                    "Công ty yêu cầu giữ bản gốc giấy tờ tùy thân/bằng cấp "
                    "(vi phạm Điều 17 Bộ luật Lao động)."
                ),
                evidence_fields=["risk_terms.retains_original_documents"],
                verification_item=(
                    "Từ chối giao bản gốc CCCD/bằng tốt nghiệp; chỉ cung cấp bản sao chứng thực khi cần."
                ),
            )
        )

    # EMP-C01 (HIGH / MEDIUM): Missing, conflicting (null), or <= 0 base salary
    base_salary = compensation.get("base_salary_vnd")
    if not _is_number(base_salary) or base_salary <= 0:
        contract_type = contract.get("contract_type")
        flexible_keywords: list[str] = cfg.get("flexible_salary_contract_keywords", [])
        is_flexible_contract = (
            _is_number(base_salary)
            and base_salary == 0
            and contains_any_keyword(contract_type, flexible_keywords)
        )
        severity = "medium" if is_flexible_contract else "high"
        evidence_fields = ["compensation.base_salary_vnd"]
        if is_flexible_contract and not is_blank(contract_type):
            evidence_fields.insert(0, "contract.contract_type")
        if not is_blank(compensation.get("kpi_or_commission_terms")):
            evidence_fields.append("compensation.kpi_or_commission_terms")
        detail = (
            f"Hợp đồng '{contract_type}' ghi nhận lương cứng bằng 0 VNĐ "
            "(thu nhập phụ thuộc hoàn toàn vào phụ cấp/KPI/hoa hồng)."
            if is_flexible_contract
            else (
                f"Giá trị lương cơ bản không hợp lệ hoặc bị bỏ trống (base_salary_vnd={base_salary}); "
                "có thể do điều khoản lương mâu thuẫn nhau hoặc chỉ trả theo KPI/hoa hồng."
            )
        )
        triggered.append(
            TriggeredRule(
                rule_id="EMP-C01",
                severity=severity,
                title="Không quy định lương cơ bản rõ ràng hoặc có mâu thuẫn mức lương",
                detail=detail,
                evidence_fields=evidence_fields,
                verification_item=(
                    "Yêu cầu ghi rõ một mức lương cơ bản cố định, điều kiện hưởng và cách tính KPI bằng văn bản."
                ),
            )
        )

    # EMP-C02 (MEDIUM): Probation salary < 85%
    probation_pct = compensation.get("probation_salary_pct")
    min_probation_pct = float(cfg["min_probation_salary_pct"])
    if _is_number(probation_pct) and probation_pct < min_probation_pct:
        triggered.append(
            TriggeredRule(
                rule_id="EMP-C02",
                severity="medium",
                title="Lương thử việc thấp hơn mức tối thiểu theo quy định",
                detail=(
                    f"Tỷ lệ lương thử việc là {probation_pct:g}%, thấp hơn mức tối thiểu "
                    f"{min_probation_pct:g}% theo Bộ luật Lao động."
                ),
                evidence_fields=["compensation.probation_salary_pct"],
                verification_item=(
                    "Đề nghị điều chỉnh mức lương thử việc tối thiểu 85% lương chính thức."
                ),
            )
        )

    # EMP-L02 (MEDIUM): Probation period > 60 days
    probation_days = contract.get("probation_days")
    if probation_days is None:
        probation_days = contract.get("probation_Days")
    max_probation_days = int(cfg["max_probation_days"])
    if _is_number(probation_days) and probation_days > max_probation_days:
        triggered.append(
            TriggeredRule(
                rule_id="EMP-L02",
                severity="medium",
                title="Thời gian thử việc vượt quá giới hạn quy định",
                detail=(
                    f"Thời gian thử việc ghi nhận {int(probation_days)} ngày "
                    f"(vượt quá ngưỡng {max_probation_days} ngày theo quy định thông thường)."
                ),
                evidence_fields=["contract.probation_days"],
                verification_item=(
                    "Đối chiếu chức danh công việc với giới hạn thời gian thử việc theo Bộ luật Lao động."
                ),
            )
        )

    # EMP-R01 (HIGH): Monetary fine or salary confiscation upon resignation
    penalty_keywords: list[str] = cfg["harsh_penalty_keywords"]
    matched_penalty_fields: list[str] = []
    for field_name in ("training_repayment_clause", "early_termination_penalty"):
        if _has_harsh_penalty_clause(risk_terms.get(field_name), penalty_keywords):
            matched_penalty_fields.append(f"risk_terms.{field_name}")
    if matched_penalty_fields:
        triggered.append(
            TriggeredRule(
                rule_id="EMP-R01",
                severity="high",
                title="Điều khoản phạt tiền mặt hoặc giam/tịch thu lương khi nghỉ việc",
                detail=(
                    "Phát hiện điều khoản phạt tiền hoặc giữ/tịch thu lương bất lợi khi chấm dứt hợp đồng tại: "
                    + ", ".join(matched_penalty_fields)
                    + "."
                ),
                evidence_fields=matched_penalty_fields,
                verification_item=(
                    "Yêu cầu loại bỏ điều khoản phạt tiền/tịch thu lương trái luật trước khi ký kết."
                ),
            )
        )

    # EMP-P01 (HIGH): Missing employer_name or employee_name
    missing_parties = [
        f for f in ("employer_name", "employee_name") if is_blank(parties.get(f))
    ]
    if missing_parties:
        triggered.append(
            TriggeredRule(
                rule_id="EMP-P01",
                severity="high",
                title="Thiếu thông tin định danh các bên trong hợp đồng lao động",
                detail=(
                    "Không xác định được thông tin định danh tại: "
                    + ", ".join(missing_parties)
                    + "."
                ),
                evidence_fields=[f"parties.{f}" for f in missing_parties],
                verification_item=(
                    "Yêu cầu ghi đầy đủ tên pháp nhân, mã số thuế bên tuyển dụng và thông tin người lao động."
                ),
            )
        )

    return triggered

from typing import Any

from .common import (
    TriggeredRule,
    contains_any_keyword,
    is_blank,
    load_rule_config,
    normalize_text,
    to_dict,
)

_SAFE_EVICTION_VALUES = {
    "không có",
    "không áp dụng",
    "không được đơn phương chấm dứt nếu người thuê không vi phạm",
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _has_unfair_eviction_clause(text: Any, keywords: list[str]) -> bool:
    norm = normalize_text(text)
    if not norm or norm in _SAFE_EVICTION_VALUES:
        return False
    if norm.startswith("không được đơn phương") or norm.startswith("không có quyền tự ý"):
        return False
    return contains_any_keyword(norm, keywords)


def run_rental_contract_rules(
    analysis: Any,
    config: dict[str, Any] | None = None,
) -> list[TriggeredRule]:
    data = to_dict(analysis)
    cfg = (config or load_rule_config())["rental_contract"]

    parties_prop = (
        data.get("parties_and_property")
        if isinstance(data.get("parties_and_property"), dict)
        else {}
    )
    financials = (
        data.get("financials") if isinstance(data.get("financials"), dict) else {}
    )
    risk_terms = data.get("risk_terms") if isinstance(data.get("risk_terms"), dict) else {}

    triggered: list[TriggeredRule] = []

    # RNT-P01 (HIGH): Missing landlord_name, tenant_name, or property_address
    missing_identity = [
        f
        for f in ("landlord_name", "tenant_name", "property_address")
        if is_blank(parties_prop.get(f))
    ]
    if missing_identity:
        triggered.append(
            TriggeredRule(
                rule_id="RNT-P01",
                severity="high",
                title="Thiếu thông tin định danh chủ nhà, người thuê hoặc địa chỉ thuê",
                detail=(
                    "Hợp đồng thuê thiếu thông tin cốt lõi tại: "
                    + ", ".join(missing_identity)
                    + "."
                ),
                evidence_fields=[f"parties_and_property.{f}" for f in missing_identity],
                verification_item=(
                    "Bổ sung đầy đủ họ tên, CCCD chủ nhà/người thuê và địa chỉ chính xác của phòng/nhà thuê."
                ),
            )
        )

    # RNT-P02 (HIGH): Payment recipient differs from landlord
    landlord_name = parties_prop.get("landlord_name")
    recipient_name = parties_prop.get("payment_recipient_name")
    if (
        not is_blank(landlord_name)
        and not is_blank(recipient_name)
        and normalize_text(landlord_name) != normalize_text(recipient_name)
    ):
        triggered.append(
            TriggeredRule(
                rule_id="RNT-P02",
                severity="high",
                title="Bên nhận tiền cọc/tiền thuê khác với chủ nhà đứng tên hợp đồng",
                detail=(
                    f"Chủ nhà trên hợp đồng là '{landlord_name}' nhưng tiền được yêu cầu chuyển cho "
                    f"'{recipient_name}'."
                ),
                evidence_fields=[
                    "parties_and_property.landlord_name",
                    "parties_and_property.payment_recipient_name",
                ],
                verification_item=(
                    "Kiểm tra giấy tờ chứng minh quyền sở hữu của chủ nhà và văn bản ủy quyền nhận tiền hợp lệ."
                ),
            )
        )

    # RNT-F01 (HIGH): Missing or invalid monthly_rent_vnd / deposit_vnd
    monthly_rent = financials.get("monthly_rent_vnd")
    deposit = financials.get("deposit_vnd")
    invalid_rent = not _is_number(monthly_rent) or monthly_rent <= 0
    invalid_deposit = not _is_number(deposit) or deposit < 0
    if invalid_rent or invalid_deposit:
        evidence_fields: list[str] = []
        if invalid_rent:
            evidence_fields.append("financials.monthly_rent_vnd")
        if invalid_deposit:
            evidence_fields.append("financials.deposit_vnd")
        triggered.append(
            TriggeredRule(
                rule_id="RNT-F01",
                severity="high",
                title="Thiếu hoặc mâu thuẫn giá thuê hàng tháng và tiền đặt cọc",
                detail=(
                    f"Số liệu thuê/cọc không rõ ràng hoặc bất hợp lệ: "
                    f"monthly_rent_vnd={monthly_rent}, deposit_vnd={deposit}."
                ),
                evidence_fields=evidence_fields,
                verification_item=(
                    "Thống nhất và ghi rõ bằng số, bằng chữ giá thuê hàng tháng và số tiền đặt cọc trong hợp đồng."
                ),
            )
        )
    else:
        # RNT-F02 (HIGH): Deposit exceeds 3 months of rent
        max_deposit_months = float(cfg["max_deposit_months"])
        if deposit > monthly_rent * max_deposit_months:
            ratio = deposit / monthly_rent
            triggered.append(
                TriggeredRule(
                    rule_id="RNT-F02",
                    severity="high",
                    title="Tiền đặt cọc cao bất thường so với tiền thuê hàng tháng",
                    detail=(
                        f"Tiền đặt cọc ({int(deposit):,} VNĐ) tương đương {ratio:.1f} tháng tiền thuê "
                        f"(vượt ngưỡng {max_deposit_months:g} tháng), tiềm ẩn rủi ro chiếm dụng cọc."
                    ),
                    evidence_fields=[
                        "financials.monthly_rent_vnd",
                        "financials.deposit_vnd",
                    ],
                    verification_item=(
                        "Đàm phán giảm tiền cọc về mức phổ biến (1–2 tháng tiền thuê) và xác minh chủ sở hữu thật."
                    ),
                )
            )

    # RNT-F03 (MEDIUM): Missing or excessive electricity rate (> 4,500 VND/kWh)
    elec_rate = financials.get("electricity_rate_vnd_per_kwh")
    max_elec_rate = int(cfg["max_electricity_rate_vnd_per_kwh"])
    if not _is_number(elec_rate) or elec_rate <= 0 or elec_rate > max_elec_rate:
        detail = (
            "Hợp đồng không ghi rõ đơn giá điện theo kWh."
            if not _is_number(elec_rate) or elec_rate <= 0
            else f"Đơn giá điện {int(elec_rate):,} đ/kWh cao hơn ngưỡng hợp lý ({max_elec_rate:,} đ/kWh)."
        )
        triggered.append(
            TriggeredRule(
                rule_id="RNT-F03",
                severity="medium",
                title="Giá điện không ghi rõ hoặc thu quá cao",
                detail=detail,
                evidence_fields=["financials.electricity_rate_vnd_per_kwh"],
                verification_item=(
                    "Chốt rõ đơn giá điện (ưu tiên theo biểu giá nhà nước hoặc <= 4.000đ/kWh) và cách chốt công tơ."
                ),
            )
        )

    # RNT-R01 (MEDIUM): Missing deposit return conditions
    if is_blank(risk_terms.get("deposit_return_conditions")):
        triggered.append(
            TriggeredRule(
                rule_id="RNT-R01",
                severity="medium",
                title="Thiếu điều kiện và thời hạn hoàn trả tiền cọc",
                detail=(
                    "Hợp đồng không quy định rõ điều kiện, thời hạn hoàn trả tiền đặt cọc khi kết thúc hợp đồng."
                ),
                evidence_fields=["risk_terms.deposit_return_conditions"],
                verification_item=(
                    "Bổ sung điều khoản cam kết thời hạn hoàn trả 100% tiền cọc khi bàn giao phòng đúng hạn."
                ),
            )
        )

    # RNT-R02 (HIGH): Unfair unilateral eviction terms
    eviction_terms = risk_terms.get("unilateral_eviction_terms")
    if _has_unfair_eviction_clause(eviction_terms, cfg["unilateral_eviction_keywords"]):
        triggered.append(
            TriggeredRule(
                rule_id="RNT-R02",
                severity="high",
                title="Chủ nhà có quyền đơn phương lấy lại phòng bất lợi cho người thuê",
                detail=(
                    f"Điều khoản chấm dứt đơn phương tiềm ẩn rủi ro mất cọc hoặc bị đuổi đột ngột: "
                    f"'{eviction_terms}'."
                ),
                evidence_fields=["risk_terms.unilateral_eviction_terms"],
                verification_item=(
                    "Yêu cầu bổ sung thời gian báo trước tối thiểu 30 ngày và nghĩa vụ bồi thường cọc nếu chủ nhà hủy ngang."
                ),
            )
        )

    return triggered

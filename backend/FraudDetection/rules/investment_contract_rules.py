import re
from typing import Any

from .common import (
    TriggeredRule,
    contains_any_keyword,
    is_blank,
    load_rule_config,
    normalize_text,
    parse_iso_date,
    to_dict,
)

_TAX_ID_PATTERN = re.compile(r"^\d{10}(?:-\d{3})?$|^\d{13}$")
_PCT_PATTERN = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_PROFIT_PCT_PATTERN = re.compile(
    r"(?:hưởng|nhận|chia|phân bổ|tỷ lệ)[^%.;]{0,30}?(\d+(?:[.,]\d+)?)\s*%\s*(?:lợi nhuận|doanh thu)"
)
_LOSS_PCT_PATTERN = re.compile(
    r"(?:chịu|gánh)[^%.;]{0,30}?(\d+(?:[.,]\d+)?)\s*%\s*(?:số\s*)?lỗ"
)


def _is_valid_tax_id(tax_id: Any, valid_lengths: list[int], allow_sample_ids: bool) -> bool:
    if not isinstance(tax_id, str) or not tax_id.strip():
        return False
    cleaned = tax_id.strip()
    if allow_sample_ids and cleaned.upper().startswith("MST-SAMPLE-"):
        return True
    if _TAX_ID_PATTERN.fullmatch(cleaned):
        digits_only = cleaned.replace("-", "")
        return len(digits_only) in valid_lengths
    return False


def _parse_pct(raw: str) -> float:
    return float(raw.replace(",", "."))


def _detect_asymmetric_loss_ratio(
    investment_asset: Any,
    purpose: Any,
    loss_sharing_terms: Any,
) -> tuple[float, float] | None:
    loss_norm = normalize_text(loss_sharing_terms)
    if not loss_norm:
        return None

    loss_match = _LOSS_PCT_PATTERN.search(loss_norm)
    if not loss_match:
        return None
    loss_pct = _parse_pct(loss_match.group(1))

    profit_sources = " ; ".join(
        normalize_text(x) for x in (investment_asset, purpose, loss_sharing_terms) if x
    )
    profit_match = _PROFIT_PCT_PATTERN.search(profit_sources)
    if profit_match:
        profit_pct = _parse_pct(profit_match.group(1))
    else:
        # Fallback: first percentage mentioned in investment_asset if it talks about profit
        asset_norm = normalize_text(investment_asset)
        if "lợi nhuận" not in asset_norm and "doanh thu" not in asset_norm:
            return None
        fallback = _PCT_PATTERN.search(asset_norm)
        if not fallback:
            return None
        profit_pct = _parse_pct(fallback.group(1))

    if loss_pct > profit_pct:
        return profit_pct, loss_pct
    return None


def run_investment_contract_rules(
    analysis: Any,
    config: dict[str, Any] | None = None,
    *,
    allow_sample_ids: bool = False,
) -> list[TriggeredRule]:
    data = to_dict(analysis)
    cfg = (config or load_rule_config())["investment_contract"]

    contract = data.get("contract") if isinstance(data.get("contract"), dict) else {}
    parties = data.get("parties") if isinstance(data.get("parties"), dict) else {}
    investment = data.get("investment") if isinstance(data.get("investment"), dict) else {}
    returns = data.get("returns") if isinstance(data.get("returns"), dict) else {}
    risk_terms = data.get("risk_terms") if isinstance(data.get("risk_terms"), dict) else {}

    triggered: list[TriggeredRule] = []

    # IC-P01: Missing investor or counterparty identity
    missing_parties = [
        f for f in ("investor_name", "counterparty_name") if is_blank(parties.get(f))
    ]
    if missing_parties:
        triggered.append(
            TriggeredRule(
                rule_id="IC-P01",
                severity="high",
                title="Thiếu thông tin định danh các bên ký hợp đồng",
                detail="Không xác định được chủ thể tại: " + ", ".join(missing_parties) + ".",
                evidence_fields=[f"parties.{f}" for f in missing_parties],
                verification_item="Yêu cầu cung cấp đầy đủ pháp danh, CCCD/ĐKKD của các bên tham gia hợp đồng.",
            )
        )

    # IC-P02: Missing or invalid counterparty tax ID
    tax_id = parties.get("counterparty_tax_id")
    if not _is_valid_tax_id(tax_id, cfg["tax_id_valid_lengths"], allow_sample_ids):
        detail = (
            "Thiếu mã số thuế của bên nhận đầu tư."
            if is_blank(tax_id)
            else f"Mã số thuế '{tax_id}' không đúng định dạng chuẩn (10 hoặc 13 chữ số)."
        )
        triggered.append(
            TriggeredRule(
                rule_id="IC-P02",
                severity="high",
                title="Thiếu hoặc sai định dạng mã số thuế pháp nhân đối tác",
                detail=detail,
                evidence_fields=["parties.counterparty_tax_id"],
                verification_item="Tra cứu mã số thuế và tình trạng hoạt động của doanh nghiệp trên Cổng thông tin quốc gia.",
            )
        )

    # IC-P03: Payment recipient differs from counterparty
    counterparty = parties.get("counterparty_name")
    recipient = parties.get("payment_recipient_name")
    if (
        not is_blank(counterparty)
        and not is_blank(recipient)
        and normalize_text(counterparty) != normalize_text(recipient)
    ):
        triggered.append(
            TriggeredRule(
                rule_id="IC-P03",
                severity="high",
                title="Bên nhận thanh toán khác với pháp nhân ký hợp đồng",
                detail=(
                    f"Hợp đồng ký với '{counterparty}' nhưng tiền được chỉ định chuyển cho "
                    f"'{recipient}'."
                ),
                evidence_fields=["parties.counterparty_name", "parties.payment_recipient_name"],
                verification_item=(
                    "Yêu cầu văn bản ủy quyền thu hộ hợp lệ và làm rõ trách nhiệm pháp lý nếu chuyển tiền qua bên thứ ba."
                ),
            )
        )

    # Return rules (IC-R01 to IC-R05)
    return_type = returns.get("return_type") or "unknown"
    annual_rate = returns.get("annual_return_rate")
    guaranteed_return = returns.get("guaranteed_return")
    principal_guaranteed = risk_terms.get("principal_guaranteed")
    payout_schedule = returns.get("payout_schedule")

    ponzi_pct = float(cfg["ponzi_rate_threshold_pct"])
    high_fixed_pct = float(cfg["high_fixed_rate_threshold_pct"])
    high_target_pct = float(cfg["high_target_rate_threshold_pct"])

    # IC-R01: Ponzi signal (>= 20%/year + guaranteed return or principal)
    if (
        isinstance(annual_rate, (int, float))
        and annual_rate >= ponzi_pct
        and (guaranteed_return is True or principal_guaranteed is True)
    ):
        triggered.append(
            TriggeredRule(
                rule_id="IC-R01",
                severity="critical",
                title="Dấu hiệu cam kết lợi nhuận cao bất thường (nguy cơ Ponzi)",
                detail=(
                    f"Lãi suất {annual_rate}%/năm (>= {ponzi_pct}%/năm) đi kèm cam kết "
                    f"trả lãi ({guaranteed_return}) hoặc bảo toàn vốn ({principal_guaranteed})."
                ),
                evidence_fields=[
                    "returns.annual_return_rate",
                    "returns.guaranteed_return",
                    "risk_terms.principal_guaranteed",
                ],
                verification_item=(
                    "Cảnh báo đỏ: kiểm chứng mô hình kinh doanh, báo cáo tài chính kiểm toán và giấy phép huy động vốn."
                ),
            )
        )
    # IC-R02: High guaranteed fixed rate (15% - <20%)
    elif (
        isinstance(annual_rate, (int, float))
        and high_fixed_pct <= annual_rate < ponzi_pct
        and guaranteed_return is True
    ):
        triggered.append(
            TriggeredRule(
                rule_id="IC-R02",
                severity="high",
                title="Cam kết lãi suất cố định cao hơn mặt bằng thị trường",
                detail=(
                    f"Hợp đồng cam kết mức lãi {annual_rate}%/năm "
                    f"(từ {high_fixed_pct}% đến dưới {ponzi_pct}%/năm)."
                ),
                evidence_fields=["returns.annual_return_rate", "returns.guaranteed_return"],
                verification_item=(
                    "Yêu cầu báo cáo tài chính và bảng dự báo dòng tiền để thẩm định năng lực trả nợ của đối tác."
                ),
            )
        )
    # IC-R03: High non-guaranteed target return (>= 24%)
    elif (
        isinstance(annual_rate, (int, float))
        and annual_rate >= high_target_pct
        and guaranteed_return is False
    ):
        triggered.append(
            TriggeredRule(
                rule_id="IC-R03",
                severity="medium",
                title="Tỷ suất lợi nhuận mục tiêu rất cao nhưng không cam kết",
                detail=(
                    f"Hợp đồng nêu mục tiêu {annual_rate}%/năm (>= {high_target_pct}%/năm) "
                    "nhưng không có nghĩa vụ bảo đảm lợi nhuận."
                ),
                evidence_fields=["returns.annual_return_rate", "returns.guaranteed_return"],
                verification_item=(
                    "Yêu cầu làm rõ chiến lược phân bổ tài sản, giới hạn đòn bẩy và cơ sở định lượng cho mức mục tiêu."
                ),
            )
        )

    # IC-R04: Fixed/guaranteed return but annual_return_rate is null (conflict/omission)
    if (return_type == "fixed" or guaranteed_return is True) and annual_rate is None:
        triggered.append(
            TriggeredRule(
                rule_id="IC-R04",
                severity="high",
                title="Hợp đồng lãi cố định nhưng không xác định được mức lãi suất",
                detail=(
                    "return_type='fixed' hoặc guaranteed_return=true nhưng annual_return_rate là null "
                    "(thường do hai điều khoản ghi lãi suất mâu thuẫn nhau)."
                ),
                evidence_fields=[
                    "returns.return_type",
                    "returns.guaranteed_return",
                    "returns.annual_return_rate",
                ],
                verification_item="Rà soát toàn bộ các điều khoản về lãi suất và lập phụ lục chốt một mức lãi duy nhất.",
            )
        )

    # IC-R05: Unknown return type or missing payout schedule
    missing_return_info: list[str] = []
    if return_type == "unknown":
        missing_return_info.append("returns.return_type")
    if is_blank(payout_schedule):
        missing_return_info.append("returns.payout_schedule")
    if missing_return_info:
        triggered.append(
            TriggeredRule(
                rule_id="IC-R05",
                severity="medium",
                title="Không rõ cơ chế sinh lời hoặc lịch chi trả",
                detail=(
                    "Thiếu thông tin cốt lõi về chi trả lợi nhuận tại: "
                    + ", ".join(missing_return_info)
                    + "."
                ),
                evidence_fields=missing_return_info,
                verification_item="Bổ sung rõ công thức tính lợi nhuận và lịch ngày chi trả cụ thể.",
            )
        )

    # Risk & Term rules (IC-K01 to IC-K08)
    signed_date = parse_iso_date(contract.get("signed_date"))
    maturity_date = parse_iso_date(contract.get("maturity_date"))

    # IC-K01: maturity_date <= signed_date
    if signed_date is not None and maturity_date is not None and maturity_date <= signed_date:
        triggered.append(
            TriggeredRule(
                rule_id="IC-K01",
                severity="high",
                title="Ngày đáo hạn nhỏ hơn hoặc bằng ngày ký hợp đồng",
                detail=(
                    f"Lỗi logic thời gian: signed_date={signed_date.isoformat()}, "
                    f"maturity_date={maturity_date.isoformat()}."
                ),
                evidence_fields=["contract.signed_date", "contract.maturity_date"],
                verification_item="Kiểm tra và chỉnh sửa lại ngày ký, kỳ hạn và ngày đáo hạn trên hợp đồng.",
            )
        )

    # IC-K02: Fixed-term contract missing maturity_date or duration
    contract_type = contract.get("contract_type")
    expects_term = return_type == "fixed" or contains_any_keyword(
        contract_type, cfg["term_expected_contract_keywords"]
    )
    missing_term_fields: list[str] = []
    if is_blank(contract.get("maturity_date")):
        missing_term_fields.append("contract.maturity_date")
    if is_blank(investment.get("duration")):
        missing_term_fields.append("investment.duration")
    if expects_term and missing_term_fields:
        triggered.append(
            TriggeredRule(
                rule_id="IC-K02",
                severity="high",
                title="Thiếu hoặc mâu thuẫn kỳ hạn và ngày đáo hạn",
                detail=(
                    f"Hợp đồng '{contract_type}' thuộc nhóm cần kỳ hạn rõ ràng nhưng bị trống tại: "
                    + ", ".join(missing_term_fields)
                    + " (có thể do điều khoản kỳ hạn mâu thuẫn nhau)."
                ),
                evidence_fields=["contract.contract_type", *missing_term_fields],
                verification_item="Thống nhất lại kỳ hạn đầu tư và ngày đáo hạn cụ thể bằng văn bản/phụ lục.",
            )
        )

    # IC-K03 & IC-K04: Collateral checks
    collateral = risk_terms.get("collateral")
    has_no_collateral = is_blank(collateral) or contains_any_keyword(
        collateral, cfg["no_collateral_keywords"]
    )
    if principal_guaranteed is True and has_no_collateral:
        triggered.append(
            TriggeredRule(
                rule_id="IC-K03",
                severity="medium",
                title="Cam kết bảo toàn vốn gốc nhưng không có tài sản bảo đảm",
                detail=(
                    "Hợp đồng ghi nhận nghĩa vụ hoàn trả đủ gốc (principal_guaranteed=true) "
                    "nhưng không có tài sản bảo đảm đi kèm."
                ),
                evidence_fields=["risk_terms.principal_guaranteed", "risk_terms.collateral"],
                verification_item=(
                    "Đánh giá năng lực thanh toán thực tế của đối tác thông qua báo cáo tài chính và lịch sử tín dụng."
                ),
            )
        )
    elif not has_no_collateral and contains_any_keyword(
        collateral, cfg["pending_collateral_keywords"]
    ):
        triggered.append(
            TriggeredRule(
                rule_id="IC-K04",
                severity="medium",
                title="Tài sản bảo đảm chưa được định danh hoặc chưa hoàn thiện hồ sơ",
                detail=f"Điều khoản tài sản bảo đảm còn ở trạng thái chờ bổ sung: '{collateral}'.",
                evidence_fields=["risk_terms.collateral"],
                verification_item=(
                    "Yêu cầu cung cấp phụ lục danh mục tài sản bảo đảm, chứng thư định giá và xác nhận đăng ký giao dịch bảo đảm."
                ),
            )
        )

    # IC-K05: Asymmetric loss sharing (% loss > % profit)
    asym = _detect_asymmetric_loss_ratio(
        investment.get("investment_asset"),
        investment.get("purpose"),
        risk_terms.get("loss_sharing_terms"),
    )
    if asym is not None:
        profit_pct, loss_pct = asym
        triggered.append(
            TriggeredRule(
                rule_id="IC-K05",
                severity="medium",
                title="Phân bổ lợi nhuận và rủi ro thua lỗ bất cân xứng",
                detail=(
                    f"Nhà đầu tư chỉ hưởng {profit_pct:g}% lợi nhuận nhưng phải gánh tới "
                    f"{loss_pct:g}% số lỗ."
                ),
                evidence_fields=["investment.investment_asset", "risk_terms.loss_sharing_terms"],
                verification_item="Đàm phán lại tỷ lệ chia sẻ rủi ro tương xứng với tỷ lệ hưởng lợi nhuận.",
            )
        )

    # IC-K06: Unilateral payout delay clause
    if contains_any_keyword(payout_schedule, cfg["unilateral_delay_keywords"]):
        triggered.append(
            TriggeredRule(
                rule_id="IC-K06",
                severity="medium",
                title="Đối tác có quyền đơn phương lùi lịch chi trả",
                detail=f"Điều khoản lịch chi trả cho phép trì hoãn/lùi ngày thanh toán: '{payout_schedule}'.",
                evidence_fields=["returns.payout_schedule"],
                verification_item="Yêu cầu bỏ quyền đơn phương lùi lịch chi hoặc áp dụng lãi phạt chậm trả tương ứng.",
            )
        )

    # IC-K07: Missing both capital return and early withdrawal conditions
    if is_blank(risk_terms.get("capital_return_conditions")) and is_blank(
        risk_terms.get("early_withdrawal_conditions")
    ):
        triggered.append(
            TriggeredRule(
                rule_id="IC-K07",
                severity="medium",
                title="Thiếu cả cơ chế hoàn vốn lẫn điều kiện rút vốn trước hạn",
                detail=(
                    "Cả capital_return_conditions và early_withdrawal_conditions đều để trống, "
                    "tiềm ẩn rủi ro chôn vốn."
                ),
                evidence_fields=[
                    "risk_terms.capital_return_conditions",
                    "risk_terms.early_withdrawal_conditions",
                ],
                verification_item="Bổ sung rõ cơ chế hoàn vốn cuối kỳ và điều kiện rút vốn/chuyển nhượng trước hạn.",
            )
        )

    # IC-K08: Missing or invalid investment amount
    amount_vnd = investment.get("amount_vnd")
    if not isinstance(amount_vnd, (int, float)) or amount_vnd <= 0:
        triggered.append(
            TriggeredRule(
                rule_id="IC-K08",
                severity="high",
                title="Thiếu hoặc sai giá trị khoản đầu tư",
                detail=f"Giá trị khoản đầu tư không hợp lệ: amount_vnd={amount_vnd}.",
                evidence_fields=["investment.amount_vnd"],
                verification_item="Xác nhận chính xác số tiền đầu tư/góp vốn bằng số và bằng chữ trong hợp đồng.",
            )
        )

    return triggered

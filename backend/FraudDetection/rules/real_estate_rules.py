from datetime import date
import re
from typing import Any

from .common import (
    TriggeredRule,
    is_blank,
    load_rule_config,
    normalize_text,
    parse_iso_date,
    to_dict,
)

_DMY_PATTERN = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_YMD_PATTERN = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_MY_PATTERN = re.compile(r"\b(\d{1,2})/(\d{4})\b")
_YEAR_HINT_PATTERN = re.compile(r"(?:đến|hết|năm)\s*(?:ngày\s*)?(\d{4})\b")


def _extract_expiry_dates(text: Any) -> list[date]:
    if not isinstance(text, str) or not text.strip():
        return []

    found: list[date] = []
    matched_spans: list[tuple[int, int]] = []

    for match in _DMY_PATTERN.finditer(text):
        day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            found.append(date(year, month, day))
            matched_spans.append(match.span())
        except ValueError:
            continue

    for match in _YMD_PATTERN.finditer(text):
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        try:
            found.append(date(year, month, day))
            matched_spans.append(match.span())
        except ValueError:
            continue

    def _overlaps(span: tuple[int, int]) -> bool:
        return any(not (span[1] <= s[0] or span[0] >= s[1]) for s in matched_spans)

    for match in _MY_PATTERN.finditer(text):
        if _overlaps(match.span()):
            continue
        month, year = int(match.group(1)), int(match.group(2))
        if 1 <= month <= 12:
            found.append(date(year, month, 1))
            matched_spans.append(match.span())

    norm = normalize_text(text)
    if not found:
        for match in _YEAR_HINT_PATTERN.finditer(norm):
            year = int(match.group(1))
            if 1900 <= year <= 2200:
                found.append(date(year, 12, 31))

    return found


def run_real_estate_rules(
    analysis: Any,
    config: dict[str, Any] | None = None,
    reference_date: date | None = None,
) -> list[TriggeredRule]:
    data = to_dict(analysis)
    cfg = (config or load_rule_config())["real_estate"]
    today = reference_date or date.today()

    doc_type = data.get("document_type") or "other"
    prop = data.get("property_info") if isinstance(data.get("property_info"), dict) else {}
    legal = data.get("legal_info") if isinstance(data.get("legal_info"), dict) else {}
    inv = data.get("investment_info") if isinstance(data.get("investment_info"), dict) else {}

    triggered: list[TriggeredRule] = []
    status_fields: list[str] = cfg["legal_status_fields"]

    # RE-L01: Legal status warning
    warning_fields = [f for f in status_fields if legal.get(f) == "warning"]
    if warning_fields:
        triggered.append(
            TriggeredRule(
                rule_id="RE-L01",
                severity="high",
                title="Phát hiện cảnh báo pháp lý trên bất động sản",
                detail=(
                    "Hồ sơ ghi nhận trạng thái 'warning' tại: "
                    + ", ".join(warning_fields)
                    + "."
                ),
                evidence_fields=[f"legal_info.{f}" for f in warning_fields],
                verification_item=(
                    "Kiểm tra trực tiếp tình trạng thế chấp, tranh chấp, kê biên và quy hoạch "
                    "tại Văn phòng Đăng ký đất đai."
                ),
            )
        )

    # RE-L02: Legal status unknown (conflicting or unverified claim)
    unknown_fields = [f for f in status_fields if legal.get(f) == "unknown"]
    if unknown_fields:
        triggered.append(
            TriggeredRule(
                rule_id="RE-L02",
                severity="high",
                title="Trạng thái pháp lý không rõ ràng hoặc có mâu thuẫn",
                detail=(
                    "Các trường pháp lý có giá trị 'unknown' (thiếu căn cứ hoặc mâu thuẫn giữa các trang): "
                    + ", ".join(unknown_fields)
                    + "."
                ),
                evidence_fields=[f"legal_info.{f}" for f in unknown_fields],
                verification_item=(
                    "Đối chiếu bản gốc Giấy chứng nhận và trích lục pháp lý để làm rõ các mục đang mâu thuẫn."
                ),
            )
        )

    # RE-L03: Missing owner_name on core property/transaction documents
    if doc_type in cfg["owner_required_doc_types"] and is_blank(legal.get("owner_name")):
        triggered.append(
            TriggeredRule(
                rule_id="RE-L03",
                severity="high",
                title="Thiếu hoặc mâu thuẫn thông tin chủ sở hữu",
                detail=(
                    f"Tài liệu loại '{doc_type}' không xác định được owner_name "
                    "(thiếu thông tin hoặc lệch tên chủ giữa các tài liệu)."
                ),
                evidence_fields=["document_type", "legal_info.owner_name"],
                verification_item=(
                    "Xác minh CCCD của bên bán và đối chiếu trùng khớp tên chủ sử dụng trên bản gốc GCN."
                ),
            )
        )

    # RE-L04: Transaction without verified ownership
    if doc_type in cfg["transaction_doc_types"] and legal.get("ownership_verified") == "not_checked":
        triggered.append(
            TriggeredRule(
                rule_id="RE-L04",
                severity="medium",
                title="Giao dịch chưa xác minh chủ sở hữu thực tế",
                detail=(
                    f"Hồ sơ giao dịch '{doc_type}' có ownership_verified = 'not_checked', "
                    "chưa đối chiếu quyền sở hữu với cơ quan chức năng."
                ),
                evidence_fields=["document_type", "legal_info.ownership_verified"],
                verification_item=(
                    "Kiểm tra bản gốc GCN và xác nhận quyền định đoạt/ủy quyền hợp pháp trước khi giao tiền cọc."
                ),
            )
        )

    # RE-P01: Missing core parcel identification
    missing_core_prop = [
        f for f in ("parcel_number", "map_sheet_number", "area_m2") if is_blank(prop.get(f))
    ]
    if doc_type != "other" and missing_core_prop:
        triggered.append(
            TriggeredRule(
                rule_id="RE-P01",
                severity="high",
                title="Thiếu hoặc mâu thuẫn thông tin định danh thửa đất",
                detail=(
                    "Thiếu các trường định danh cốt lõi của bất động sản: "
                    + ", ".join(missing_core_prop)
                    + "."
                ),
                evidence_fields=[f"property_info.{f}" for f in missing_core_prop],
                verification_item=(
                    "Đối chiếu lại số thửa, tờ bản đồ và diện tích giữa Sổ đỏ và hợp đồng giao dịch."
                ),
            )
        )

    # RE-P02: Invalid area values
    area_m2 = prop.get("area_m2")
    residential_area_m2 = prop.get("residential_area_m2")
    area_invalid = (
        (isinstance(area_m2, (int, float)) and area_m2 <= 0)
        or (isinstance(residential_area_m2, (int, float)) and residential_area_m2 < 0)
        or (
            isinstance(area_m2, (int, float))
            and isinstance(residential_area_m2, (int, float))
            and residential_area_m2 > area_m2
        )
    )
    if area_invalid:
        triggered.append(
            TriggeredRule(
                rule_id="RE-P02",
                severity="high",
                title="Số liệu diện tích bất động sản không hợp lệ",
                detail=(
                    f"Diện tích bất hợp lý: area_m2={area_m2}, "
                    f"residential_area_m2={residential_area_m2}."
                ),
                evidence_fields=["property_info.area_m2", "property_info.residential_area_m2"],
                verification_item="Kiểm tra lại thông số diện tích tổng và diện tích đất ở trên bản gốc GCN.",
            )
        )

    # RE-P03: Low residential area ratio (mixed agricultural/non-residential land)
    if (
        isinstance(area_m2, (int, float))
        and area_m2 > 0
        and isinstance(residential_area_m2, (int, float))
        and 0 <= residential_area_m2 <= area_m2
    ):
        ratio = residential_area_m2 / area_m2
        min_ratio = float(cfg["min_residential_ratio"])
        if ratio < min_ratio:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-P03",
                    severity="medium",
                    title="Tỷ lệ đất ở thấp trong tổng diện tích thửa đất",
                    detail=(
                        f"Đất ở chỉ chiếm {ratio * 100:.1f}% ({residential_area_m2}/{area_m2} m²), "
                        f"dưới ngưỡng {min_ratio * 100:.0f}%. Phần lớn là đất nông nghiệp/có thời hạn."
                    ),
                    evidence_fields=[
                        "property_info.area_m2",
                        "property_info.residential_area_m2",
                        "property_info.land_use_type",
                    ],
                    verification_item=(
                        "Kiểm tra giới hạn mật độ xây dựng và điều kiện chuyển mục đích sử dụng sang đất ở."
                    ),
                )
            )

    # RE-P04: Expired or near-expiry land use term
    expiry_dates = _extract_expiry_dates(prop.get("land_use_expiry"))
    if expiry_dates:
        earliest_expiry = min(expiry_dates)
        days_left = (earliest_expiry - today).days
        warning_days = int(cfg["land_expiry_warning_years"]) * 365
        if days_left < 0:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-P04",
                    severity="high",
                    title="Đất đã hết thời hạn sử dụng",
                    detail=(
                        f"Thời hạn sử dụng đất ({earliest_expiry.isoformat()}) đã quá hạn "
                        f"so với ngày kiểm tra ({today.isoformat()})."
                    ),
                    evidence_fields=["property_info.land_use_expiry"],
                    verification_item="Yêu cầu làm thủ tục gia hạn thời hạn sử dụng đất trước khi giao dịch.",
                )
            )
        elif days_left < warning_days:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-P04",
                    severity="medium",
                    title="Đất sắp hết thời hạn sử dụng",
                    detail=(
                        f"Thời hạn sử dụng đất đến {earliest_expiry.isoformat()} "
                        f"(còn dưới {cfg['land_expiry_warning_years']} năm)."
                    ),
                    evidence_fields=["property_info.land_use_expiry"],
                    verification_item="Kiểm tra điều kiện và chi phí gia hạn quyền sử dụng đất.",
                )
            )

    # Transaction-specific rules (RE-I01 to RE-I06)
    if doc_type in cfg["transaction_doc_types"]:
        asking_price = inv.get("asking_price_vnd")
        deposit = inv.get("deposit_vnd")

        # RE-I01: Missing price or deposit
        missing_money = [
            f for f in ("asking_price_vnd", "deposit_vnd") if inv.get(f) is None
        ]
        if missing_money:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-I01",
                    severity="high",
                    title="Thiếu giá chuyển nhượng hoặc số tiền đặt cọc",
                    detail=(
                        f"Hợp đồng '{doc_type}' không ghi rõ: " + ", ".join(missing_money) + "."
                    ),
                    evidence_fields=[f"investment_info.{f}" for f in missing_money],
                    verification_item="Yêu cầu bổ sung rõ tổng giá chuyển nhượng và số tiền cọc vào hợp đồng.",
                )
            )

        # RE-I02: Invalid price/deposit amounts
        money_invalid = (
            (isinstance(asking_price, (int, float)) and asking_price <= 0)
            or (isinstance(deposit, (int, float)) and deposit < 0)
            or (
                isinstance(asking_price, (int, float))
                and isinstance(deposit, (int, float))
                and asking_price > 0
                and deposit > asking_price
            )
        )
        if money_invalid:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-I02",
                    severity="high",
                    title="Giá bán hoặc tiền đặt cọc bất hợp lệ",
                    detail=(
                        f"Số liệu tài chính sai lệch: asking_price_vnd={asking_price}, "
                        f"deposit_vnd={deposit}."
                    ),
                    evidence_fields=[
                        "investment_info.asking_price_vnd",
                        "investment_info.deposit_vnd",
                    ],
                    verification_item="Kiểm tra lại tổng giá trị giao dịch và số tiền đặt cọc trên hợp đồng.",
                )
            )
        elif (
            isinstance(asking_price, (int, float))
            and isinstance(deposit, (int, float))
            and asking_price > 0
        ):
            # RE-I03: Deposit ratio > 30%
            deposit_ratio = deposit / asking_price
            max_deposit_ratio = float(cfg["max_deposit_ratio"])
            if deposit_ratio > max_deposit_ratio:
                triggered.append(
                    TriggeredRule(
                        rule_id="RE-I03",
                        severity="high",
                        title="Tỷ lệ đặt cọc quá cao so với tổng giá trị giao dịch",
                        detail=(
                            f"Tiền cọc chiếm {deposit_ratio * 100:.1f}% tổng giá bán "
                            f"(vượt ngưỡng an toàn {max_deposit_ratio * 100:.0f}%)."
                        ),
                        evidence_fields=[
                            "investment_info.asking_price_vnd",
                            "investment_info.deposit_vnd",
                        ],
                        verification_item=(
                            "Đàm phán giảm tỷ lệ đặt cọc về mức an toàn (5%–15%) hoặc công chứng hợp đồng đặt cọc."
                        ),
                    )
                )

        # RE-I04: Missing payment or notarization deadline
        missing_deadlines = [
            f
            for f in ("payment_deadline", "notarization_deadline")
            if is_blank(inv.get(f))
        ]
        if missing_deadlines:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-I04",
                    severity="medium",
                    title="Thiếu mốc thời hạn thanh toán hoặc công chứng",
                    detail=(
                        "Hợp đồng chưa chốt thời hạn tại: " + ", ".join(missing_deadlines) + "."
                    ),
                    evidence_fields=[f"investment_info.{f}" for f in missing_deadlines],
                    verification_item="Ghi rõ ngày thanh toán và hạn chót ký công chứng chuyển nhượng.",
                )
            )

        # RE-I05: Payment deadline before notarization deadline
        pay_date = parse_iso_date(inv.get("payment_deadline"))
        notary_date = parse_iso_date(inv.get("notarization_deadline"))
        if pay_date is not None and notary_date is not None and pay_date < notary_date:
            triggered.append(
                TriggeredRule(
                    rule_id="RE-I05",
                    severity="high",
                    title="Yêu cầu thanh toán hết tiền trước ngày ký công chứng",
                    detail=(
                        f"Hạn thanh toán ({pay_date.isoformat()}) sớm hơn hạn công chứng "
                        f"({notary_date.isoformat()}), tiềm ẩn rủi ro mất vốn."
                    ),
                    evidence_fields=[
                        "investment_info.payment_deadline",
                        "investment_info.notarization_deadline",
                    ],
                    verification_item="Điều chỉnh điều khoản để chỉ thanh toán phần còn lại tại thời điểm ký công chứng.",
                )
            )

        # RE-I06: Missing penalty terms
        if is_blank(inv.get("penalty_terms")):
            triggered.append(
                TriggeredRule(
                    rule_id="RE-I06",
                    severity="medium",
                    title="Thiếu điều khoản phạt cọc và xử lý vi phạm",
                    detail="Hợp đồng giao dịch không có quy định phạt cọc hoặc bồi thường khi vi phạm.",
                    evidence_fields=["investment_info.penalty_terms"],
                    verification_item="Bổ sung điều khoản phạt cọc cân xứng cho cả bên mua và bên bán.",
                )
            )

    return triggered

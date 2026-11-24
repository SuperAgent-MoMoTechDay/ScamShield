from typing import Any

from .common import TriggeredRule, is_blank, normalize_text, to_dict

_COMPANY_KEYWORDS = (
    "công ty",
    "cty",
    "tnhh",
    "cổ phần",
    "doanh nghiệp",
    "tập đoàn",
    "hợp tác xã",
    "ngân hàng",
    "quỹ đầu tư",
    "group",
    "holdings",
    "jsc",
    "ltd",
    "corp",
    "company",
    "co.,",
)


def is_company_like_name(name: Any) -> bool:
    norm = normalize_text(name)
    if not norm:
        return False
    if any(kw in norm for kw in _COMPANY_KEYWORDS):
        return True
    tokens = norm.split()
    return "cp" in tokens


def extract_company_entity(
    analysis: Any, pipeline_type: str
) -> tuple[str | None, str | None]:
    """Extract (company_name, tax_id) to verify externally via WebSearch."""
    data = to_dict(analysis)

    if pipeline_type == "investment_contract":
        parties = data.get("parties") if isinstance(data.get("parties"), dict) else {}
        name = parties.get("counterparty_name")
        tax_id = parties.get("counterparty_tax_id")
        return (
            str(name).strip() if not is_blank(name) else None,
            str(tax_id).strip() if not is_blank(tax_id) else None,
        )

    if pipeline_type == "employment_contract":
        parties = data.get("parties") if isinstance(data.get("parties"), dict) else {}
        name = parties.get("employer_name")
        tax_id = parties.get("employer_tax_id")
        return (
            str(name).strip() if not is_blank(name) else None,
            str(tax_id).strip() if not is_blank(tax_id) else None,
        )

    if pipeline_type == "rental_contract":
        parties_prop = (
            data.get("parties_and_property")
            if isinstance(data.get("parties_and_property"), dict)
            else {}
        )
        landlord = parties_prop.get("landlord_name")
        if is_company_like_name(landlord):
            return str(landlord).strip(), None
        recipient = parties_prop.get("payment_recipient_name")
        if is_company_like_name(recipient):
            return str(recipient).strip(), None
        return None, None

    if pipeline_type == "real_estate":
        legal = data.get("legal_info") if isinstance(data.get("legal_info"), dict) else {}
        owner = legal.get("owner_name")
        if not is_blank(owner) and (
            data.get("document_type") == "project_document" or is_company_like_name(owner)
        ):
            return str(owner).strip(), None
        return None, None

    return None, None


def run_external_verification_rules(
    verification: dict[str, Any] | None,
) -> list[TriggeredRule]:
    """Convert WebSearch.verify_company() output into deterministic TriggeredRule items."""
    if not isinstance(verification, dict):
        return []

    company_name = verification.get("company_name") or "(không rõ tên)"
    tax_id = verification.get("tax_id")
    exists_status = str(verification.get("exists_status") or "unknown").strip().lower()
    tax_id_matches = verification.get("tax_id_matches_name")
    company_status = verification.get("company_status")
    scam_alert_level = str(verification.get("scam_alert_level") or "none").strip().lower()
    scam_alerts = verification.get("scam_alerts") or []
    summary = str(verification.get("summary") or "").strip()

    triggered: list[TriggeredRule] = []

    # EXT-E01 (HIGH): Tax ID does not match company name
    if exists_status == "mismatch" or tax_id_matches is False:
        detail = (
            f"Tra cứu web cho thấy MST '{tax_id}' không khớp với doanh nghiệp '{company_name}'."
            if tax_id
            else f"Thông tin pháp nhân của '{company_name}' có sự sai lệch giữa tên và mã số thuế."
        )
        if summary:
            detail = f"{detail} ({summary})"
        triggered.append(
            TriggeredRule(
                rule_id="EXT-E01",
                severity="high",
                title="Mã số thuế không khớp với tên doanh nghiệp trên hợp đồng",
                detail=detail,
                evidence_fields=["company_verification.exists_status", "company_verification.tax_id_matches_name"],
                verification_item=(
                    "Đối chiếu trực tiếp Giấy chứng nhận ĐKKD bản gốc và tra cứu lại trên Cổng thông tin quốc gia về đăng ký doanh nghiệp."
                ),
            )
        )
    # EXT-E02 (HIGH): Company dissolved / suspended / tax code closed
    elif exists_status == "inactive":
        status_note = f" (trạng thái: {company_status})" if company_status else ""
        triggered.append(
            TriggeredRule(
                rule_id="EXT-E02",
                severity="high",
                title="Doanh nghiệp đã ngừng hoạt động, giải thể hoặc đóng mã số thuế",
                detail=f"Kết quả tra cứu cho thấy '{company_name}' không còn hoạt động hợp pháp{status_note}.",
                evidence_fields=["company_verification.exists_status", "company_verification.company_status"],
                verification_item=(
                    "Tuyệt đối không ký kết hoặc chuyển tiền cho pháp nhân đã giải thể/đóng mã số thuế."
                ),
            )
        )
    # EXT-E03 (MEDIUM): Company / Tax ID not found on public registries
    elif exists_status == "not_found":
        target = f"'{company_name}' (MST: {tax_id})" if tax_id else f"'{company_name}'"
        triggered.append(
            TriggeredRule(
                rule_id="EXT-E03",
                severity="medium",
                title="Không tìm thấy thông tin doanh nghiệp hoặc mã số thuế trên nguồn công khai",
                detail=f"Tra cứu web không tìm thấy hồ sơ đăng ký doanh nghiệp cho {target}.",
                evidence_fields=["company_verification.exists_status"],
                verification_item=(
                    "Yêu cầu đối tác cung cấp bản sao Giấy chứng nhận ĐKKD và tự kiểm tra trực tiếp trên dangkykinhdoanh.gov.vn."
                ),
            )
        )

    # EXT-S01 (CRITICAL): High-confidence scam / fraud alert from press or authorities
    if scam_alert_level == "high":
        alerts_text = "; ".join(str(a).strip() for a in scam_alerts if str(a).strip())
        detail = (
            f"Phát hiện cảnh báo lừa đảo/vi phạm nghiêm trọng liên quan đến '{company_name}': {alerts_text}"
            if alerts_text
            else f"Phát hiện cảnh báo lừa đảo/vi phạm nghiêm trọng từ báo chí hoặc cơ quan chức năng đối với '{company_name}'."
        )
        triggered.append(
            TriggeredRule(
                rule_id="EXT-S01",
                severity="critical",
                title="Phát hiện cảnh báo lừa đảo nghiêm trọng đối với doanh nghiệp",
                detail=detail,
                evidence_fields=["company_verification.scam_alert_level", "company_verification.scam_alerts"],
                verification_item=(
                    "Cảnh báo đỏ: tạm dừng giao dịch ngay lập tức và kiểm tra các nguồn tin cảnh báo chính thống đã trích dẫn."
                ),
            )
        )
    # EXT-S02 (HIGH): Community complaints / negative scam warnings
    elif scam_alert_level == "warning":
        alerts_text = "; ".join(str(a).strip() for a in scam_alerts if str(a).strip())
        detail = (
            f"Ghi nhận phản ánh tiêu cực/tranh chấp liên quan đến '{company_name}': {alerts_text}"
            if alerts_text
            else f"Ghi nhận phản ánh tiêu cực hoặc nghi vấn lừa đảo liên quan đến '{company_name}' trên Internet."
        )
        triggered.append(
            TriggeredRule(
                rule_id="EXT-S02",
                severity="high",
                title="Doanh nghiệp có phản ánh tiêu cực hoặc nghi vấn tranh chấp trên mạng",
                detail=detail,
                evidence_fields=["company_verification.scam_alert_level", "company_verification.scam_alerts"],
                verification_item=(
                    "Tìm hiểu kỹ các phản ánh của khách hàng/nhân viên cũ và thẩm định uy tín pháp nhân trước khi chuyển tiền."
                ),
            )
        )

    return triggered

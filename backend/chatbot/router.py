"""Function 1: Lightweight Vietnamese module intent router + templated responses.

Fast, deterministic (<1ms, zero API cost) keyword/pattern classifier that detects
which ScamShield module best matches the user's question and returns UI-ready
module suggestion cards and templated Markdown guidance.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Literal

ModuleId = Literal["fraud", "real-estate", "venture", "cashflow", "stock", "gold"]


@dataclass(frozen=True)
class ModuleDescriptor:
    id: ModuleId
    title: str
    short_label: str
    description: str
    route: str
    cta_label: str
    available_in_ui: bool
    input_hint: str
    template_highlights: tuple[str, ...]


@dataclass
class ModuleSuggestion:
    module: ModuleId
    title: str
    short_label: str
    description: str
    route: str
    cta_label: str
    available_in_ui: bool
    confidence: float
    reason: str
    prefill: str | None = None
    matched_signals: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "module": self.module,
            "title": self.title,
            "short_label": self.short_label,
            "description": self.description,
            "route": self.route,
            "cta_label": self.cta_label,
            "available_in_ui": self.available_in_ui,
            "confidence": round(self.confidence, 2),
            "reason": self.reason,
            "prefill": self.prefill,
        }


@dataclass
class RoutingResult:
    matched: bool
    primary: ModuleSuggestion | None
    suggestions: list[ModuleSuggestion]
    reply_markdown: str
    follow_up_questions: list[str]


MODULE_CATALOG: dict[ModuleId, ModuleDescriptor] = {
    "fraud": ModuleDescriptor(
        id="fraud",
        title="Kiểm tra hợp đồng & Cảnh báo lừa đảo",
        short_label="Kiểm tra hợp đồng",
        description=(
            "Tải lên PDF/DOCX/ảnh hoặc dán nội dung hợp đồng đầu tư, lao động, thuê nhà "
            "để rà soát điều khoản rủi ro và tra cứu pháp nhân doanh nghiệp."
        ),
        route="/fraud-detection",
        cta_label="Mở Kiểm tra hợp đồng",
        available_in_ui=True,
        input_hint="Tải tệp hợp đồng (PDF, DOCX, ảnh) hoặc dán đoạn điều khoản cần kiểm tra.",
        template_highlights=(
            "Phát hiện điều khoản **lãi suất cam kết bất thường**, phạt rút vốn nặng, giữ bản gốc CCCD/bằng cấp hoặc thu phí nhận việc.",
            "Tự động đối chiếu **mã số thuế & tình trạng hoạt động doanh nghiệp** kèm cảnh báo lừa đảo công khai.",
            "Xuất báo cáo điểm rủi ro và danh mục **việc cần xác minh trước khi ký**.",
        ),
    ),
    "real-estate": ModuleDescriptor(
        id="real-estate",
        title="Thẩm định Bất động sản",
        short_label="Thẩm định BĐS",
        description=(
            "Đọc sổ đỏ/sổ hồng, hợp đồng đặt cọc hoặc mua bán nhà đất, kiểm tra 5 nhóm "
            "pháp lý và đối chiếu nguồn quy hoạch công khai."
        ),
        route="/real-estate",
        cta_label="Mở Thẩm định BĐS",
        available_in_ui=True,
        input_hint="Tải ảnh chụp hoặc PDF sổ đỏ, hợp đồng đặt cọc/mua bán nhà đất (tối đa 12 trang).",
        template_highlights=(
            "Trích xuất thông tin **thửa đất, tờ bản đồ, diện tích, mục đích sử dụng và tọa độ VN2000**.",
            "Rà soát 5 nhóm pháp lý: **chủ sở hữu, thế chấp, tranh chấp, quy hoạch và điều kiện chuyển nhượng**.",
            "Tra cứu quyết định quy hoạch & pháp nhân dự án trên nguồn công khai.",
        ),
    ),
    "venture": ModuleDescriptor(
        id="venture",
        title="Tư vấn khởi nghiệp & Ý tưởng đầu tư",
        short_label="Tư vấn khởi nghiệp",
        description=(
            "Kiểm chứng ý tưởng kinh doanh/đầu tư vốn nhỏ bằng mô phỏng Monte Carlo, "
            "tính điểm hòa vốn và ngắt mạch sớm bẫy CTV/đa cấp/Ponzi."
        ),
        route="/venture-advisor",
        cta_label="Mở Tư vấn khởi nghiệp",
        available_in_ui=True,
        input_hint="Mô tả ý tưởng kinh doanh, số vốn dự kiến (VNĐ) và số giờ dành ra mỗi tuần.",
        template_highlights=(
            "Phân loại mô hình kinh doanh và **ngắt mạch cảnh báo sớm** với kèo CTV nạp đơn, đa cấp, lãi suất ảo.",
            "Chạy **mô phỏng Monte Carlo** xác suất hòa vốn, điểm gãy (breaking points) và biên lợi nhuận thực tế.",
            "Đề xuất **ngân sách thử nghiệm tối đa** phù hợp với dòng tiền cá nhân.",
        ),
    ),
    "cashflow": ModuleDescriptor(
        id="cashflow",
        title="Hồ sơ Dòng tiền cá nhân",
        short_label="Dòng tiền cá nhân",
        description=(
            "Thiết lập 6 chỉ số thu nhập, chi tiêu, trả nợ và thanh khoản để tính quỹ "
            "dự phòng 6 tháng và hạn mức đầu tư an toàn."
        ),
        route="action:cashflow",
        cta_label="Mở Hồ sơ dòng tiền",
        available_in_ui=True,
        input_hint="Nhập 6 chỉ số cơ bản: thu nhập, chi thiết yếu, chi không thiết yếu, trả nợ, thanh khoản và số tiền dự định đầu tư.",
        template_highlights=(
            "Tính ngay **số tháng quỹ dự phòng** sau khi giải ngân và **hạn mức đầu tư an toàn gợi ý**.",
            "Đo tỷ lệ trả nợ trên thu nhập (**DTI**) và chạy **kịch bản căng thẳng** khi thu nhập giảm.",
            "Tự động liên kết dữ liệu dòng tiền sang các phân hệ thẩm định khác.",
        ),
    ),
    "stock": ModuleDescriptor(
        id="stock",
        title="Phân tích Cổ phiếu VN50",
        short_label="Cổ phiếu VN50",
        description=(
            "Đánh giá định lượng rủi ro (Quant Lite), chấm điểm sức khỏe cơ bản 4 trụ cột "
            "từ BCTC và kiểm tra độ phù hợp với dòng tiền cá nhân."
        ),
        route="/stock",
        cta_label="Mở Phân tích cổ phiếu",
        available_in_ui=True,
        input_hint="Chọn mã cổ phiếu VN50, nhập số tiền dự định mua và bật khiên dòng tiền để xem đánh giá chi tiết.",
        template_highlights=(
            "Phân tích định lượng xu hướng, biến động GARCH, CVaR và chấm điểm BCTC 4 trụ cột cho 50 mã VN50.",
            "Kiểm tra **khiên dòng tiền cá nhân** trước khi xuống tiền theo lô chẵn 100 cổ phiếu.",
        ),
    ),
    "gold": ModuleDescriptor(
        id="gold",
        title="Phân tích định lượng Vàng",
        short_label="Thị trường Vàng",
        description=(
            "Phân tích biến động chuỗi giá vàng lịch sử, chênh lệch mua–bán, dự báo GARCH, "
            "mô phỏng Monte Carlo và ước lượng rủi ro VaR/CVaR."
        ),
        route="/gold",
        cta_label="Mở Thị trường vàng",
        available_in_ui=True,
        input_hint="Chọn sản phẩm vàng (SJC, vàng nhẫn...), số tiền dự định mua và thời gian nắm giữ để đánh giá rủi ro.",
        template_highlights=(
            "Đo **chênh lệch mua–bán (spread)**, mức tăng để hòa vốn và xác suất lỗ sau chênh lệch.",
            "Tính toán rủi ro sụt giảm **VaR/CVaR** và tác động lên quỹ dự phòng cá nhân.",
        ),
    ),
}

# Weighted keyword patterns (accent-stripped lowercase matching)
_MODULE_SIGNALS: dict[ModuleId, list[tuple[str, float, str]]] = {
    "real-estate": [
        (r"\bso do\b|\bso hong\b|\bgcn\b|\bgiay chung nhan quyen su dung dat\b", 0.55, "sổ đỏ / giấy chứng nhận quyền sử dụng đất"),
        (r"\bbat dong san\b|\bbds\b|\bnha dat\b|\bmua dat\b|\bmua nha\b|\bdat nen\b|\bchung cu\b", 0.45, "giao dịch bất động sản / nhà đất"),
        (r"\bthua dat\b|\bto ban do\b|\bvn2000\b|\bdat tho cu\b|\bdat nong nghiep\b", 0.50, "thông tin thửa đất / bản đồ"),
        (r"\bquy hoach\b|\btranh chap dat\b|\bthe chap\b|\bchuyen nhuong\b|\bdat coc (?:mua )?(?:nha|dat|bds|can ho)\b", 0.45, "pháp lý / quy hoạch bất động sản"),
        (r"\btham dinh (?:bds|bat dong san|nha|dat|ho so dat)\b", 0.60, "nhu cầu thẩm định hồ sơ BĐS"),
    ],
    "fraud": [
        (r"\bhop dong\b|\bhd lao dong\b|\bhd thue\b|\bhd dau tu\b|\bhd gop von\b", 0.45, "kiểm tra hợp đồng"),
        (r"\bthue nha\b|\bthue phong\b|\bphong tro\b|\bchu tro\b|\bdat coc thue\b", 0.48, "hợp đồng thuê nhà / phòng trọ"),
        (r"\blao dong\b|\bthu viec\b|\btuyen dung\b|\bgiu cccd\b|\bgiu bang\b|\bphi nhan viec\b|\bphi dong phuc\b", 0.50, "hợp đồng lao động / tuyển dụng"),
        (r"\blua dao\b|\bscam\b|\bcanh bao\b|\bdau hieu lua\b|\bbay lua\b|\blai suat cam ket\b|\blai co dinh\b", 0.42, "cảnh báo lừa đảo / điều khoản bất thường"),
        (r"\bma so thue\b|\bmst\b|\bphap nhan\b|\btra cuu cong ty\b|\bxac minh doanh nghiep\b|\bgop von\b", 0.40, "xác minh doanh nghiệp / hợp đồng góp vốn"),
    ],
    "venture": [
        (r"\bkhoi nghiep\b|\by tuong kinh doanh\b|\bmo quan\b|\bban hang\b|\bkinh doanh\b|\bmo tiem\b", 0.50, "ý tưởng khởi nghiệp / kinh doanh"),
        (r"\bxe ca phe\b|\btra sua\b|\bf&b\b|\btiktok shop\b|\bshopee\b|\baffiliate\b|\bdropship\b|\bfreelance\b", 0.50, "mô hình kinh doanh nhỏ / TMĐT"),
        (r"\bctv\b|\blam nhiem vu\b|\bnap tien\b|\bhoan don\b|\bda cap\b|\bponzi\b|\bnhuong quyen\b", 0.52, "kiểm tra mô hình kiếm tiền / bẫy CTV"),
        (r"\bvon \d+|\b\d+\s*(?:trieu|tr)\b.*(?:kinh doanh|dau tu|mo|ban|lam|nhap hang)", 0.48, "kế hoạch đầu tư theo vốn & thời gian"),
        (r"\bmonte carlo\b|\bhoa von\b|\bngan sach thu\b|\bkiem chung y tuong\b", 0.45, "mô phỏng & kiểm chứng phương án"),
    ],
    "cashflow": [
        (r"\bdong tien\b|\bquy du phong\b|\bdu phong 6 thang\b|\bdti\b|\bthanh khoan\b", 0.58, "quản lý dòng tiền & quỹ dự phòng 6 tháng"),
        (r"\bhan muc dau tu\b|\bthu nhap\b.*\bchi tieu\b|\bchi thiet yeu\b|\bty le tra no\b", 0.52, "tính toán hạn mức đầu tư an toàn"),
        (r"\bquan ly tai chinh ca nhan\b|\bcan doi thu chi\b|\bso tien nen dau tu\b", 0.48, "cân đối tài chính cá nhân"),
    ],
    "stock": [
        (r"\bco phieu\b|\bchung khoan\b|\bvn50\b|\bhose\b|\bvnindex\b|\bbctc\b|\bbao cao tai chinh\b", 0.55, "phân tích cổ phiếu / chứng khoán"),
        (r"\b(?:mua|xem|phan tich|danh gia)\s+(?:ma\s+)?(?:vcb|fpt|hpg|vic|vnm|mwg|mbb|tcb|ssi|acb|bid|ctg|vpb|fpt|msn|gas|pnj|ree)\b", 0.60, "phân tích mã cổ phiếu VN50"),
    ],
    "gold": [
        (r"\bgia vang\b|\bvang sjc\b|\bvang nhan\b|\bdau tu vang\b|\bmua vang\b|\bxau\b|\bvang 9999\b", 0.58, "phân tích định lượng giá vàng"),
    ],
}

# Threshold above which lightweight deterministic router answers immediately
LIGHTWEIGHT_CONFIDENCE_THRESHOLD = 0.45


def _strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFD", text)
    without_marks = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_marks.lower()).strip()


def _extract_prefill(module: ModuleId, original_message: str) -> str | None:
    cleaned = original_message.strip()
    if len(cleaned) < 12:
        return None
    if module in ("venture", "fraud"):
        return cleaned[:1000]
    return None


def build_template_reply(
    primary: ModuleSuggestion,
    secondary: list[ModuleSuggestion],
) -> str:
    """Build a crisp, UI-friendly Markdown template reply for a detected module."""
    descriptor = MODULE_CATALOG[primary.module]
    lines: list[str] = [
        f"### Đề xuất phân hệ phù hợp: **{descriptor.title}**",
        "",
        f"Dựa trên câu hỏi của bạn (liên quan đến <u>{primary.reason}</u>), "
        f"phân hệ =={descriptor.short_label}== sẽ hỗ trợ chính xác nhất.",
        "",
        "**Phân hệ này giúp bạn:**",
    ]
    for bullet in descriptor.template_highlights:
        lines.append(f"- {bullet}")

    lines.append("")
    if descriptor.available_in_ui:
        lines.append(
            f"> [!TIP] **Bước tiếp theo:** Nhấn nút **{descriptor.cta_label}** bên dưới để mở công cụ. "
            f"{descriptor.input_hint} Sau khi có báo cáo, nhấn **Hỏi AI** để quay lại đây hỏi sâu hơn từng chi tiết!"
        )
    else:
        lines.append(
            f"> [!NOTE] {descriptor.input_hint}"
        )

    if secondary:
        other_names = ", ".join(f"**{item.short_label}**" for item in secondary)
        lines.append("")
        lines.append(f"Ngoài ra, bạn cũng có thể kết hợp thêm phân hệ liên quan: {other_names}.")

    return "\n".join(lines)


def build_module_overview_reply() -> str:
    """Fallback overview when no specific module is clearly detected and LLM is unavailable."""
    return (
        "### Trợ lý AI ScamShield có thể hỗ trợ bạn hai việc chính\n\n"
        "1. **Chọn đúng phân hệ kiểm tra** theo nhu cầu của bạn:\n"
        "   - **Kiểm tra hợp đồng**: Rà soát hợp đồng đầu tư, lao động, thuê nhà & xác minh doanh nghiệp.\n"
        "   - **Thẩm định BĐS**: Đọc sổ đỏ, hợp đồng đặt cọc, 5 nhóm pháp lý & quy hoạch.\n"
        "   - **Tư vấn khởi nghiệp**: Kiểm chứng ý tưởng kinh doanh vốn nhỏ, mô phỏng Monte Carlo & chặn bẫy CTV/đa cấp.\n"
        "   - **Dòng tiền cá nhân**: Tính quỹ dự phòng 6 tháng và hạn mức đầu tư an toàn.\n"
        "2. **Giải đáp chi tiết báo cáo đã phân tích**: <u>Chỉ phân tích dựa trên dữ liệu có sẵn trong báo cáo</u>.\n\n"
        "> [!TIP] Hãy mô tả cụ thể tình huống bạn đang gặp (ví dụ: *\"Mình muốn kiểm tra hợp đồng thuê nhà\"* hoặc *\"Mở xe cà phê vốn 10 triệu có ổn không?\"*), hoặc nhấn **Nhập báo cáo** để hỏi trực tiếp về một báo cáo đã có."
    )


def detect_module_intent(message: str) -> RoutingResult:
    """Run lightweight keyword/regex intent detection across ScamShield modules."""
    normalized = _strip_accents(message)
    if not normalized:
        return RoutingResult(
            matched=False,
            primary=None,
            suggestions=[],
            reply_markdown=build_module_overview_reply(),
            follow_up_questions=[
                "Tôi muốn kiểm tra hợp đồng thuê nhà có rủi ro không",
                "Tôi cần thẩm định sổ đỏ trước khi đặt cọc mua đất",
                "Tôi định mở xe cà phê vốn 10 triệu, nên kiểm tra gì?",
            ],
        )

    scored: list[ModuleSuggestion] = []
    for module_id, patterns in _MODULE_SIGNALS.items():
        total_score = 0.0
        reasons: list[str] = []
        matched_signals: list[str] = []
        for pattern, weight, reason in patterns:
            if re.search(pattern, normalized):
                total_score += weight
                if reason not in reasons:
                    reasons.append(reason)
                matched_signals.append(reason)

        if total_score <= 0:
            continue

        # Smooth cap into [0, 0.98]
        confidence = min(0.98, 0.35 + total_score * 0.65) if total_score >= 0.4 else total_score
        descriptor = MODULE_CATALOG[module_id]
        scored.append(
            ModuleSuggestion(
                module=module_id,
                title=descriptor.title,
                short_label=descriptor.short_label,
                description=descriptor.description,
                route=descriptor.route,
                cta_label=descriptor.cta_label,
                available_in_ui=descriptor.available_in_ui,
                confidence=confidence,
                reason=reasons[0],
                prefill=_extract_prefill(module_id, message),
                matched_signals=matched_signals,
            )
        )

    scored.sort(key=lambda item: item.confidence, reverse=True)

    if not scored or scored[0].confidence < LIGHTWEIGHT_CONFIDENCE_THRESHOLD:
        return RoutingResult(
            matched=False,
            primary=None,
            suggestions=[],
            reply_markdown=build_module_overview_reply(),
            follow_up_questions=[
                "Kiểm tra hợp đồng đầu tư có dấu hiệu lừa đảo không?",
                "Kiểm tra pháp lý sổ đỏ và quy hoạch ở đâu?",
                "Đánh giá ý tưởng kinh doanh nhỏ của sinh viên",
            ],
        )

    primary = scored[0]
    secondary = [
        item
        for item in scored[1:3]
        if item.confidence >= LIGHTWEIGHT_CONFIDENCE_THRESHOLD
    ]
    suggestions = [primary, *secondary]

    reply_markdown = build_template_reply(primary, secondary)

    follow_ups_by_module: dict[ModuleId, list[str]] = {
        "fraud": [
            "Hợp đồng loại nào có thể tải lên để kiểm tra?",
            "Làm sao biết doanh nghiệp ký hợp đồng có uy tín không?",
        ],
        "real-estate": [
            "Cần chuẩn bị giấy tờ gì khi thẩm định BĐS?",
            "5 nhóm pháp lý BĐS gồm những tiêu chí nào?",
        ],
        "venture": [
            "Tôi cần nhập thông tin gì để mô phỏng ý tưởng khởi nghiệp?",
            "Phân hệ khởi nghiệp kiểm tra dấu hiệu lừa đảo như thế nào?",
        ],
        "cashflow": [
            "Quy tắc quỹ dự phòng 6 tháng hoạt động ra sao?",
            "Tỷ lệ trả nợ DTI bao nhiêu thì được xem là an toàn?",
        ],
        "stock": [
            "Tôi có thể thiết lập dòng tiền cá nhân trước khi đầu tư cổ phiếu không?",
        ],
        "gold": [
            "Tôi muốn kiểm tra hạn mức đầu tư an toàn theo dòng tiền cá nhân",
        ],
    }

    return RoutingResult(
        matched=True,
        primary=primary,
        suggestions=suggestions,
        reply_markdown=reply_markdown,
        follow_up_questions=follow_ups_by_module.get(primary.module, []),
    )


def build_suggestion_for_module(
    module_id: ModuleId,
    *,
    confidence: float,
    reason: str,
    original_message: str,
) -> ModuleSuggestion:
    descriptor = MODULE_CATALOG[module_id]
    return ModuleSuggestion(
        module=module_id,
        title=descriptor.title,
        short_label=descriptor.short_label,
        description=descriptor.description,
        route=descriptor.route,
        cta_label=descriptor.cta_label,
        available_in_ui=descriptor.available_in_ui,
        confidence=max(0.0, min(1.0, confidence)),
        reason=reason.strip() or descriptor.description,
        prefill=_extract_prefill(module_id, original_message),
    )

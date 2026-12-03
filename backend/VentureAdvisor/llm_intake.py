"""Layer 1 — Structured LLM Intake, Forensic Deconstructor & Hard Python Guardrails.

Kiến trúc thực thi:
    1. System Prompt cố định (`prompts/venture_intake_prompt.md`) kèm ví dụ đối chứng tinh tuyển
       để tận dụng Prefix Prompt Caching và tránh nhiễu truy xuất.
    2. Primary LLM: `gpt-6-luna` (`OCR_API_BASE_URL` + `OPENAI_API_KEY`, `reasoning_effort="low"`, `temperature=0.0`).
    3. Fallback #1: `deepseek-flash` (`DEEPSEEK_API_URL` + `LLM_API_KEY`, `temperature=0.0`).
    4. Fallback #2 (Offline): Pure Python Keyword/Regex + Hard Python Guardrails (<1ms, 0 ML dependency).
    5. Chốt chặn hậu kiểm bằng Python (`validate_and_enforce_intake_guardrails`): tuyệt đối không để LLM
       bị prompt injection hoặc cho qua kèo lừa đảo (lãi ảo >=15%/tháng, nạp tiền hoàn đơn, MLM, khóa học bao đầu ra).
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from dotenv import load_dotenv

from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.document_extractor.summarize import DEEPSEEK_API_URL, DEEPSEEK_MODEL

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger("backend.VentureAdvisor.llm_intake")

DEFAULT_PRIMARY_TIMEOUT_S = 20.0
DEFAULT_FALLBACK_TIMEOUT_S = 12.0
DEFAULT_INTAKE_TEMPERATURE = 0.0
DEFAULT_INTAKE_REASONING_EFFORT: Optional[str] = "low"

SCAM_BLOCK_THRESHOLD = 0.70
SCAM_WARN_THRESHOLD = 0.40

LEGIT_ARCHETYPES: Tuple[str, ...] = (
    "INVENTORY_RESALE",
    "MICRO_OFFLINE_FNB",
    "CREATOR_AFFILIATE",
    "PASSIVE_POOL_CRYPTO",
    "TOOL_SKILL_INVEST",
)

SCAM_LABELS: Tuple[str, ...] = (
    "SCAM_MLM_PYRAMID",
    "SCAM_PONZI_HIGH_YIELD",
    "SCAM_FAKE_FRANCHISE_COURSE",
    "SCAM_TASK_CTV",
)

VALID_LABELS: Tuple[str, ...] = LEGIT_ARCHETYPES + SCAM_LABELS

ARCHETYPE_LABELS_VI: Dict[str, str] = {
    "INVENTORY_RESALE": "Kinh doanh sản phẩm (tự làm / bán lại / theo đơn)",
    "MICRO_OFFLINE_FNB": "Kinh doanh mặt bằng nhỏ / Xe F&B vỉa hè & cổng trường",
    "CREATOR_AFFILIATE": "Affiliate / Dropship / Xây kênh nội dung số",
    "PASSIVE_POOL_CRYPTO": "Góp vốn thụ động / Tích sản ETF / Crypto tự giao dịch",
    "TOOL_SKILL_INVEST": "Đầu tư thiết bị làm Freelance / Khóa học kỹ năng nghề",
}

SCAM_SCHEME_LABELS_VI: Dict[str, str] = {
    "SCAM_MLM_PYRAMID": "Đa cấp ôm hàng / Tuyển tuyến dưới hưởng hoa hồng nhánh",
    "SCAM_PONZI_HIGH_YIELD": "Huy động vốn / Ủy thác lãi suất cố định phi thực tế (Ponzi)",
    "SCAM_FAKE_FRANCHISE_COURSE": "Nhượng quyền 0đ ép cọc / Khóa học làm giàu bao đầu ra ảo",
    "SCAM_TASK_CTV": "Tuyển CTV làm nhiệm vụ / Nạp tiền hoàn đơn & thanh toán đơn hộ",
    "NONE": "Không phát hiện mô hình lừa đảo",
}

VALID_SUB_CATEGORIES_BY_ARCHETYPE: Dict[str, Tuple[str, ...]] = {
    "INVENTORY_RESALE": (
        "fashion_tiktok_shopee",
        "cosmetics_skincare_resale",
        "secondhand_vintage_thrift",
        "snacks_dorm_seasonal_resale",
    ),
    "MICRO_OFFLINE_FNB": (
        "takeaway_coffee_tea_cart",
        "street_food_breakfast_stall",
        "micro_offline_service_sublease",
    ),
    "CREATOR_AFFILIATE": (
        "tiktok_shopee_affiliate",
        "dropship_pod_ecommerce",
        "content_channel_monetization",
    ),
    "PASSIVE_POOL_CRYPTO": (
        "friends_family_shop_equity",
        "crypto_forex_self_trade",
        "etf_fund_p2p_passive",
    ),
    "TOOL_SKILL_INVEST": (
        "freelance_gear_equipment",
        "vocational_skill_course",
    ),
}

ALL_VALID_SUB_CATEGORIES = {
    sub for subs in VALID_SUB_CATEGORIES_BY_ARCHETYPE.values() for sub in subs
}

SUB_CATEGORY_TO_ARCHETYPE: Dict[str, str] = {
    sub: arch for arch, subs in VALID_SUB_CATEGORIES_BY_ARCHETYPE.items() for sub in subs
}

DEFAULT_SUB_CATEGORY_BY_ARCHETYPE: Dict[str, str] = {
    arch: subs[0] for arch, subs in VALID_SUB_CATEGORIES_BY_ARCHETYPE.items()
}

FINANCIAL_SLOT_KEYS: Tuple[str, ...] = (
    "unit_cost_vnd",
    "expected_price_vnd",
    "expected_monthly_units",
    "expected_daily_customers",
    "monthly_fixed_rent_vnd",
    "sunk_equipment_capex_vnd",
    "promised_return_pct_per_month",
    "mandatory_deposit_or_topup_vnd",
    "material_cost_per_unit_vnd",
    "waste_rate_pct",
    "production_minutes_per_unit",
    "minutes_per_order",
    "owner_hourly_rate_vnd",
    "packaging_cost_per_unit_vnd",
    "inbound_shipping_per_unit_vnd",
    "outbound_shipping_per_unit_vnd",
    "selling_fee_pct",
    "marketing_cost_per_unit_vnd",
    "return_rate_pct",
    "return_handling_cost_vnd",
    "initial_batch_units",
    "payout_delay_days",
)

_GENERIC_NON_COUNTERPARTIES = {
    "tiktok",
    "tiktok shop",
    "shopee",
    "lazada",
    "facebook",
    "instagram",
    "zalo",
    "youtube",
    "grab",
    "shopeefood",
    "ktx",
    "ban than",
    "chi gai",
    "anh trai",
    "gia dinh",
    "nguoi quen",
    "quang chau",
}

_PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "venture_intake_prompt.md"
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
_KNOWN_TOP_KEYS = (
    "predicted_label",
    "confidence",
    "scam_probability",
    "scam_scheme_type",
    "sub_category_id",
    "is_partnership_or_rental",
    "counterparty_name",
    "extracted_financial_slots",
    "forensic_analysis",
)
_MISSING_LIST_CLOSE_RE = re.compile(
    r'("\s*),\s*"(' + "|".join(_KNOWN_TOP_KEYS) + r')"\s*:'
)

# ---------------------------------------------------------------------------
# Vietnamese text normalization & regex helpers
# ---------------------------------------------------------------------------


def normalize_vn_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    norm = unicodedata.normalize("NFC", text).strip().lower()
    return " ".join(norm.split())


def strip_vn_accents(text: str) -> str:
    norm = normalize_vn_text(text)
    if not norm:
        return ""
    decomposed = unicodedata.normalize("NFD", norm)
    without_marks = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    without_marks = without_marks.replace("đ", "d").replace("Đ", "d")
    return " ".join(without_marks.split())


@lru_cache(maxsize=1)
def load_intake_system_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _repair_missing_array_brackets(text: str) -> str:
    parts: List[str] = []
    last_idx = 0
    open_brackets = 0

    for match in _MISSING_LIST_CLOSE_RE.finditer(text):
        seg = text[last_idx : match.start()]
        open_brackets += seg.count("[") - seg.count("]")
        parts.append(seg)
        if open_brackets > 0:
            parts.append(f'{match.group(1)}],"{match.group(2)}":')
            open_brackets -= 1
        else:
            parts.append(match.group(0))
        last_idx = match.end()

    tail = text[last_idx:]
    open_brackets += tail.count("[") - tail.count("]")
    if open_brackets > 0:
        tail = re.sub(r'("\s*)\}\s*$', lambda m: f'{m.group(1)}{"]" * open_brackets}}}', tail)
    parts.append(tail)
    return "".join(parts)


def _extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    text = raw_text.strip()
    if not text:
        return None
    candidates: List[str] = [text]

    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        candidates.append(fence_match.group(1).strip())

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start : end + 1])

    for cand in candidates:
        for attempt in (cand, _repair_missing_array_brackets(cand)):
            try:
                parsed = json.loads(attempt)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
    return None


def _clean_text(value: Any, fallback: str = "") -> str:
    if not isinstance(value, str):
        return fallback
    cleaned = " ".join(value.strip().split())
    return cleaned if cleaned else fallback


def _clean_str_list(value: Any, *, max_items: int = 4) -> List[str]:
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        text = _clean_text(str(item) if item is not None else "")
        if text and text not in out:
            out.append(text)
        if len(out) >= max_items:
            break
    return out


def _coerce_non_negative_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        return fval if math.isfinite(fval) and fval >= 0 else None
    if isinstance(value, str):
        parsed = parse_vn_amount_to_vnd(value)
        if parsed is not None:
            return parsed
        try:
            cleaned = value.strip().replace(",", "").replace("%", "")
            fval = float(cleaned)
            return fval if math.isfinite(fval) and fval >= 0 else None
        except ValueError:
            return None
    return None


def _clamp_prob(value: Any, default: float) -> float:
    fval = _coerce_non_negative_float(value)
    if fval is None:
        return default
    if fval > 1.0 and fval <= 100.0:
        fval = fval / 100.0
    return round(min(1.0, max(0.0, fval)), 4)


# ---------------------------------------------------------------------------
# Vietnamese money & rate parsing (used by guardrails and offline fallback)
# ---------------------------------------------------------------------------

_VN_AMOUNT_RE = re.compile(
    r"(?<!\w)(\d+(?:[.,]\d+)?)\s*(tr(?:ieu)?|cu|k|nghin|ngan|dong|vnd)\s*(\d{1,2})?(?!\w)",
    re.IGNORECASE,
)

_DAILY_PCT_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*%\s*(?:/|moi\s+|hang\s+)?(?:ngay|day)\b",
    re.IGNORECASE,
)
_WEEKLY_PCT_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*%\s*(?:/|moi\s+|hang\s+)?(?:tuan|week)\b",
    re.IGNORECASE,
)
_MONTHLY_PCT_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*%\s*(?:/|moi\s+|hang\s+)?(?:thang|month)\b",
    re.IGNORECASE,
)


def parse_vn_amount_to_vnd(fragment: str) -> Optional[float]:
    ascii_frag = strip_vn_accents(fragment)
    m = _VN_AMOUNT_RE.search(ascii_frag)
    if not m:
        return None
    base_str = m.group(1).replace(",", ".")
    unit = m.group(2).lower()
    trailing = m.group(3)
    try:
        base = float(base_str)
    except ValueError:
        return None

    if unit in {"tr", "trieu", "cu"}:
        val = base * 1_000_000.0
        if trailing and "." not in base_str:
            # e.g., "1tr5" -> 1_500_000, "1tr25" -> 1_250_000
            val += float(trailing) * (10 ** (6 - len(trailing)))
        return val
    if unit in {"k", "nghin", "ngan"}:
        val = base * 1_000.0
        if trailing and "." not in base_str:
            val += float(trailing) * (10 ** (3 - len(trailing)))
        return val
    if unit in {"dong", "vnd"}:
        return base
    return None


def _detect_promised_monthly_yield_pct(ascii_text: str) -> Tuple[Optional[float], Optional[str]]:
    """Detect unrealistic fixed promised yields expressed per day, week, or month."""
    # Ignore percentage mentions that are clearly platform fees, discounts, or commission rates without yield context
    yield_context = any(
        kw in ascii_text
        for kw in (
            "lai",
            "loi nhuan",
            "thu nhap",
            "cam ket",
            "uy thac",
            "co dinh",
            "bao lo",
            "hoan von",
            "chia lai",
            "sinh loi",
            "tien ve",
            "dau tu",
        )
    )
    if not yield_context:
        return None, None

    m = _DAILY_PCT_RE.search(ascii_text)
    if m:
        daily = float(m.group(1).replace(",", "."))
        return round(daily * 30.0, 2), m.group(0)

    m = _WEEKLY_PCT_RE.search(ascii_text)
    if m:
        weekly = float(m.group(1).replace(",", "."))
        return round(weekly * 4.33, 2), m.group(0)

    m = _MONTHLY_PCT_RE.search(ascii_text)
    if m:
        monthly = float(m.group(1).replace(",", "."))
        return round(monthly, 2), m.group(0)

    # Check fixed-money monthly payout pattern: "bo 10tr moi thang thu ve 2.2tr"
    invest_return_re = re.search(
        r"(?:bo|gop|nap|dau tu|uy thac)\s+(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*).*?"
        r"(?:moi thang|hang thang|thang)\s+(?:thu ve|nhan|lai|co dinh|ve)\s+(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)",
        ascii_text,
    )
    if invest_return_re:
        inv = parse_vn_amount_to_vnd(invest_return_re.group(1))
        ret = parse_vn_amount_to_vnd(invest_return_re.group(2))
        if inv and ret and inv > 0:
            pct = round((ret / inv) * 100.0, 2)
            return pct, invest_return_re.group(0)

    return None, None


# ---------------------------------------------------------------------------
# Output dataclass
# ---------------------------------------------------------------------------


@dataclass
class VentureIntakeResult:
    predicted_label: str
    archetype: Optional[str]
    archetype_label: Optional[str]
    confidence: float
    scam_probability: float
    scam_scheme_type: str
    is_scam_blocked: bool
    is_scam_warning: bool
    sub_category_id: Optional[str]
    is_partnership_or_rental: bool
    counterparty_name: Optional[str]
    extracted_financial_slots: Dict[str, Optional[float]] = field(default_factory=dict)
    evidence_quotes: List[str] = field(default_factory=list)
    trap_mechanism_explanation: Optional[str] = None
    hidden_cost_warnings: List[str] = field(default_factory=list)
    custom_field_checks: List[str] = field(default_factory=list)
    guardrail_overrides: List[str] = field(default_factory=list)
    intake_source: str = "llm_primary_gpt"
    idea_understanding: Dict[str, Any] = field(default_factory=dict)
    intake_timings_ms: Dict[str, float] = field(default_factory=dict)
    intake_provider_calls: int = 0

    def to_classification_dict(self, sub_category_label: Optional[str] = None) -> Dict[str, Any]:
        return {
            "predicted_label": self.predicted_label,
            "archetype": self.archetype,
            "archetype_label": self.archetype_label,
            "confidence": self.confidence,
            "scam_scheme_type": self.scam_scheme_type,
            "scam_scheme_label": SCAM_SCHEME_LABELS_VI.get(
                self.scam_scheme_type, SCAM_SCHEME_LABELS_VI["NONE"]
            ),
            "scam_probability": self.scam_probability,
            "is_scam_blocked": self.is_scam_blocked,
            "is_scam_warning": self.is_scam_warning,
            "sub_category_id": self.sub_category_id,
            "sub_category_label": sub_category_label,
            "is_partnership_or_rental": self.is_partnership_or_rental,
            "counterparty_name": self.counterparty_name,
            "intake_source": self.intake_source,
            "guardrail_overrides": list(self.guardrail_overrides),
        }

    def to_forensic_dict(self) -> Dict[str, Any]:
        return {
            "evidence_quotes": list(self.evidence_quotes),
            "trap_mechanism_explanation": self.trap_mechanism_explanation,
            "hidden_cost_warnings": list(self.hidden_cost_warnings),
            "custom_field_checks": list(self.custom_field_checks),
            "extracted_financial_slots": dict(self.extracted_financial_slots),
        }


# ---------------------------------------------------------------------------
# Deterministic Post-Validation & Hard Python Guardrails
# ---------------------------------------------------------------------------

_TASK_SCAM_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?:thanh toan|xu ly|chot)\s+don\s*(?:ho|ao|treo)", re.IGNORECASE),
        "Dấu hiệu lừa đảo thanh toán/xử lý đơn hàng hộ hoặc đơn hàng treo",
    ),
    (
        re.compile(
            r"(?:nap|chuyen khoan|dong)\s+(?:them\s+)?(?:\d+(?:[.,]\d+)?\s*(?:tr|trieu|cu|k)\d*|\btien\b).*?"
            r"(?:don hang|hoan don|nhiem vu|rut von|rut tien|mo khoa|ma don)",
            re.IGNORECASE,
        ),
        "Yêu cầu nạp tiền trước để nhận đơn hàng, làm nhiệm vụ hoặc mở khóa rút vốn",
    ),
    (
        re.compile(
            r"(?:nhiem vu|tha tim|tuong tac|ctv|dropship).*?(?:nap|chuyen)\s+(?:tien|\d+\s*(?:tr|cu|k))",
            re.IGNORECASE,
        ),
        "Mô hình tuyển CTV/nhiệm vụ online bắt nạp tiền vào app",
    ),
)

_MLM_SCAM_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?:tuyen|keo|moi)\s+(?:them\s+)?(?:\d+\s+)?(?:ban|nguoi|tuyen duoi|f1|nhanh).*?(?:hoa hong|he thong|nhanh|team)", re.IGNORECASE),
        "Cấu trúc hưởng hoa hồng từ việc tuyển tuyến dưới/xây hệ thống",
    ),
    (
        re.compile(r"xay\s+\d+\s*chan|hoa hong\s+(?:nhanh|he thong|da cap|tuyen duoi)", re.IGNORECASE),
        "Dấu hiệu chia tầng hoa hồng đa cấp theo nhánh",
    ),
    (
        re.compile(r"(?:nhap|mua|om)\s+goi\s+(?:\d+\s*(?:tr|trieu|cu)|dai ly).*?(?:len cap|len dai ly|tuyen|hoa hong)", re.IGNORECASE),
        "Bắt đóng tiền mua gói đại lý phân cấp để hưởng quyền tuyển dụng",
    ),
)

_FAKE_FRANCHISE_COURSE_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"nhuong quyen\s+0\s*(?:d|dong).*?(?:mua may|ky quy|coc|nguyen lieu|goi)", re.IGNORECASE),
        "Nhượng quyền '0 đồng' nhưng ẩn phí ép mua máy/ký quỹ/nguyên liệu giá cao",
    ),
    (
        re.compile(
            r"(?:khoa hoc|dien gia|zoom|mentor).*?(?:cam ket\s+(?:thu nhap|\d+\s*(?:tr|trieu|cu))|bao dau ra|hoan von 100%|vay app)",
            re.IGNORECASE,
        ),
        "Khóa học làm giàu cam kết thu nhập/bao đầu ra hoặc hối vay app đóng cọc",
    ),
)

_PONZI_GUARANTEE_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"(?:bao lo|hoan von 100%|bao ve von|cam ket lai co dinh|khong can lam gi cung co tien)", re.IGNORECASE),
        "Cam kết bảo toàn vốn/bao lỗ hoặc lãi cố định bất thường",
    ),
)

_LEGIT_ETF_SAVINGS_RE = re.compile(
    r"\b(?:etf|vn30|chung chi quy|quy mo|tiet kiem ngan hang|so tiet kiem|trai phieu chinh phu)\b",
    re.IGNORECASE,
)

_PARTNERSHIP_RENTAL_RE = re.compile(
    r"\b(?:gop von|hop tac|chia lai|cung ban|voi ban|nhuong quyen|thue mat bang|thue cho|thue phong|thue quan|cho thue lai|sublease|ky quy|dat coc)\b",
    re.IGNORECASE,
)


def _match_first_pattern(
    patterns: Tuple[Tuple[re.Pattern[str], str], ...], ascii_text: str
) -> Optional[Tuple[str, str]]:
    for pattern, reason in patterns:
        m = pattern.search(ascii_text)
        if m:
            return m.group(0).strip(), reason
    return None


def _clean_counterparty_name(value: Any) -> Optional[str]:
    text = _clean_text(value)
    if not text:
        return None
    if strip_vn_accents(text) in _GENERIC_NON_COUNTERPARTIES:
        return None
    if len(text) < 2 or len(text) > 100:
        return None
    return text


_SUB_CATEGORY_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "fashion_tiktok_shopee": (
        "ao thun", "quan ao", "thoi trang", "vay dam", "ao khoac", "ao so mi",
        "giay dep", "tui xach", "do lot", "local brand", "quan jean",
    ),
    "cosmetics_skincare_resale": (
        "my pham", "son moi", "skincare", "sua rua mat", "kem chong nang", "nuoc hoa", "serum",
    ),
    "secondhand_vintage_thrift": (
        "2hand", "secondhand", "do si", "hang thung", "vintage", "thrift",
    ),
    "snacks_dorm_seasonal_resale": (
        "an vat", "hoa le", "hoa hong", "8/3", "20/10", "banh trang", "do kho", "gau bong",
    ),
    "takeaway_coffee_tea_cart": (
        "ca phe", "cafe", "tra sua", "tra dao", "nuoc mia", "xe day", "mang di", "takeaway", "sua dau nanh", "rau cau",
    ),
    "street_food_breakfast_stall": (
        "an sang", "banh mi", "xoi", "bun", "pho", "quan an", "com tam", "xien ban",
    ),
    "micro_offline_service_sublease": (
        "photobooth", "thue phong", "cho thue lai", "sublease", "homestay", "tiem giat", "bida",
    ),
    "tiktok_shopee_affiliate": (
        "affiliate", "gio hang", "review", "koc", "kol", "livestream",
    ),
    "dropship_pod_ecommerce": (
        "dropship", "pod", "print on demand", "in ao",
    ),
    "content_channel_monetization": (
        "youtube", "xay kenh", "fanpage", "tiktoker", "booking", "adsense", "content",
    ),
    "friends_family_shop_equity": (
        "ban than", "chi gai", "anh trai", "gia dinh", "nguoi quen", "gop vao", "tiem cua", "quan cua", "shop cua",
    ),
    "crypto_forex_self_trade": (
        "crypto", "coin", "bitcoin", "btc", "eth", "futures", "forex", "trade", "trading", "binance",
    ),
    "etf_fund_p2p_passive": (
        "etf", "vn30", "chung chi quy", "quy mo", "tich san", "tiet kiem", "trai phieu",
    ),
    "freelance_gear_equipment": (
        "may anh", "camera", "ky yeu", "laptop", "pc", "ban phim", "ipad", "thiet bi", "freelance", "quay dung",
    ),
    "vocational_skill_course": (
        "khoa hoc", "hoc nghe", "ielts", "toeic", "chung chi", "ngoai ngu", "lap trinh", "design", "spa", "pha che",
    ),
}

_FASHION_LEAK_TERMS = (
    "xuong may",
    "lech size",
    "le size",
    "thoi trang",
    "quan ao",
    "ao thun",
    "fashion_tiktok_shopee",
)

_SALES_CHANNEL_LABELS_VI: Dict[str, str] = {
    "offline_direct": "Bán trực tiếp ngoài đời",
    "online_marketplace": "Bán trên sàn TMĐT",
    "social_online": "Bán qua mạng xã hội / nhóm chat",
    "hybrid": "Bán kết hợp (trực tiếp + online)",
    "unknown": "Chưa xác định",
}

_MONETIZATION_LABELS_VI: Dict[str, str] = {
    "retail_inventory": "Bán sản phẩm làm/nhập sẵn",
    "retail_preorder": "Bán sản phẩm theo đơn đặt trước (pre-order)",
    "retail_hybrid": "Bán lẻ kết hợp tồn kho và đặt trước",
    "MICRO_OFFLINE_FNB": "Bán đồ ăn/đồ uống hoặc dịch vụ tại điểm bán nhỏ",
    "CREATOR_AFFILIATE": "Tiếp thị liên kết / Hoa hồng nội dung",
    "PASSIVE_POOL_CRYPTO": "Góp vốn / Đầu tư tài chính",
    "TOOL_SKILL_INVEST": "Đầu tư thiết bị / Kỹ năng làm dịch vụ",
    "unknown": "Chưa xác định",
}


def _keyword_matches_word_boundary(kw: str, ascii_text: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", ascii_text))


def _infer_sub_category_from_text(ascii_text: str, archetype: str) -> str:
    """Infer sub_category_id from explicit keywords; returns 'unknown' when unmatched (never forces fashion)."""
    candidates = VALID_SUB_CATEGORIES_BY_ARCHETYPE.get(archetype, ())
    best_sub = "unknown"
    best_hits = 0
    for sub in candidates:
        hits = sum(1 for kw in _SUB_CATEGORY_KEYWORDS.get(sub, ()) if _keyword_matches_word_boundary(kw, ascii_text))
        if hits > best_hits:
            best_hits = hits
            best_sub = sub
    return best_sub


def _is_sub_category_compatible_with_understanding(
    sub_category_id: str,
    ascii_text: str,
    understanding: Dict[str, Any],
) -> bool:
    """Verify an assigned sub_category_id actually matches the product and sales channel."""
    if not sub_category_id or sub_category_id == "unknown":
        return False
    sales_ch = (understanding.get("sales_channel") or {}).get("value")
    if sub_category_id == "fashion_tiktok_shopee":
        has_fashion_kw = any(
            _keyword_matches_word_boundary(kw, ascii_text)
            for kw in _SUB_CATEGORY_KEYWORDS["fashion_tiktok_shopee"]
        )
        if not has_fashion_kw:
            return False
        if sales_ch == "offline_direct":
            return False
    return True


def _tracked_entry(
    value: Any,
    status: str,
    *,
    evidence_quote: Optional[str] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return {
            "value": None,
            "status": "unknown",
            "evidence_quote": None,
            "note": note,
        }
    return {
        "value": value,
        "status": status,
        "evidence_quote": evidence_quote,
        "note": note,
    }


def _build_idea_understanding(
    idea_text: str,
    raw_llm_json: Dict[str, Any],
    *,
    archetype: Optional[str],
    capital_vnd: float,
    extracted_slots: Dict[str, Optional[float]],
) -> Dict[str, Any]:
    """Combine clause-aware v2 deterministic extraction with grounded LLM fields.

    Strictly separates sourcing_channel from sales_channel and records provenance per field:
    `user_stated`, `inferred`, or `unknown`.
    """
    from .v2.intake import _extract_deterministic_profile, _quote_in_text

    det = _extract_deterministic_profile(idea_text, capital_vnd=capital_vnd)
    raw_u = raw_llm_json.get("idea_understanding")
    raw_u = raw_u if isinstance(raw_u, dict) else {}
    ascii_text = strip_vn_accents(idea_text)

    def _valid_llm_str(key: str) -> Optional[str]:
        val = _clean_text(raw_u.get(key))
        if not val or strip_vn_accents(val) in {"unknown", "chua ro", "chua biet", "khong ro", "n/a", "null"}:
            return None
        return val

    # 1. Product
    if det.product.category.value:
        product_entry = _tracked_entry(
            det.product.category.value,
            det.product.category.status,
            evidence_quote=det.product.category.evidence_quote,
        )
    else:
        llm_prod = _valid_llm_str("product")
        if llm_prod and _quote_in_text(llm_prod, idea_text):
            product_entry = _tracked_entry(llm_prod, "user_stated", evidence_quote=llm_prod)
        elif llm_prod:
            product_entry = _tracked_entry(llm_prod, "inferred")
        else:
            product_entry = _tracked_entry(None, "unknown")

    # 2. Sourcing channel (strictly separated from sales channel)
    if det.sourcing.source_channel.value:
        sourcing_entry = _tracked_entry(
            det.sourcing.source_channel.value,
            det.sourcing.source_channel.status,
            evidence_quote=det.sourcing.source_channel.evidence_quote,
        )
    else:
        llm_src = _valid_llm_str("sourcing_channel")
        if llm_src and _quote_in_text(llm_src, idea_text):
            sourcing_entry = _tracked_entry(llm_src, "user_stated", evidence_quote=llm_src)
        else:
            sourcing_entry = _tracked_entry(None, "unknown")

    # 3. Sales channel & platform (NEVER polluted by sourcing channel!)
    valid_sales_channels = {"offline_direct", "online_marketplace", "social_online", "hybrid"}
    if det.sales_channel.primary_channel.value in valid_sales_channels:
        sales_val = det.sales_channel.primary_channel.value
        sales_entry = _tracked_entry(
            sales_val,
            det.sales_channel.primary_channel.status,
            evidence_quote=det.sales_channel.primary_channel.evidence_quote,
        )
    else:
        llm_sc = str(raw_u.get("sales_channel") or "").strip().lower()
        if llm_sc in valid_sales_channels:
            # Guard: do not classify as online_marketplace just because TikTok/Shopee was mentioned as sourcing
            if llm_sc == "online_marketplace" and sourcing_entry["value"] is not None and not re.search(
                r"\bban\b[^.,;\n]{0,25}\b(?:tiktok|shopee|lazada|san)\b", ascii_text
            ):
                sales_entry = _tracked_entry(None, "unknown")
            else:
                sales_entry = _tracked_entry(llm_sc, "inferred")
        else:
            sales_entry = _tracked_entry(None, "unknown")

    if sales_entry["value"] == "offline_direct":
        platform_entry = _tracked_entry(
            None,
            "unknown",
            note="Bán trực tiếp ngoài đời — không áp phí bán trên sàn TMĐT.",
        )
    elif det.sales_channel.marketplace_platform.value:
        platform_entry = _tracked_entry(
            det.sales_channel.marketplace_platform.value,
            det.sales_channel.marketplace_platform.status,
            evidence_quote=det.sales_channel.marketplace_platform.evidence_quote,
        )
    else:
        llm_plat = _valid_llm_str("sales_platform")
        if llm_plat and sales_entry["value"] in {"online_marketplace", "hybrid"}:
            platform_entry = _tracked_entry(llm_plat.lower().replace(" ", "_"), "inferred")
        else:
            platform_entry = _tracked_entry(None, "unknown")

    # 4. Target customer (only when explicitly supported by text)
    llm_cust = _valid_llm_str("target_customer")
    if llm_cust and _quote_in_text(llm_cust, idea_text):
        customer_entry = _tracked_entry(llm_cust, "user_stated", evidence_quote=llm_cust)
    else:
        customer_entry = _tracked_entry(None, "unknown")

    # 5. Geography (only when explicitly supported by text)
    llm_geo = _valid_llm_str("geography")
    if llm_geo and _quote_in_text(llm_geo, idea_text):
        geo_entry = _tracked_entry(llm_geo, "user_stated", evidence_quote=llm_geo)
    else:
        geo_entry = _tracked_entry(None, "unknown")

    # Production and order fulfillment are separate: pre-orders can be handmade or resold.
    handmade = bool(re.search(r"\b(?:handmade|dan len|moc len|thu cong|lap rap)\b", ascii_text))
    makes = re.search(r"\b(?:tu (?:lam|dan|moc|san xuat|lap rap)|(?:toi|minh|em) (?:se |dinh )?(?:dan|moc|san xuat)|nguyen lieu|tu tay)\b", ascii_text)
    resells = re.search(r"\b(?:nhap (?:hang|si|lai|thanh pham|do choi|ao thun|my pham)|mua (?:si|di ban lai))\b", ascii_text)
    service = archetype == "TOOL_SKILL_INVEST"
    mode = "self_produced" if makes and not resells else "resale" if resells and not makes else "service" if service else "affiliate" if archetype == "CREATOR_AFFILIATE" else "financial_investment" if archetype == "PASSIVE_POOL_CRYPTO" else "unknown"
    mode_quote = (makes or resells).group(0) if (makes or resells) and mode != "unknown" else None
    if handmade and product_entry["value"] is None:
        product_entry = _tracked_entry("đồ handmade / đan len / lắp ráp", "inferred")
    production_entry = _tracked_entry(mode if mode != "unknown" else None, "user_stated", evidence_quote=mode_quote)
    if mode == "self_produced":
        mon_entry = _tracked_entry("Tự sản xuất / handmade", "user_stated", evidence_quote=mode_quote)
    elif mode == "unknown" and archetype == "INVENTORY_RESALE" and det.business_model_scope != "retail_preorder":
        mon_entry = _tracked_entry(None, "unknown", note="Chưa rõ tự làm hay nhập thành phẩm; phân tích hai hướng có điều kiện.")
    elif det.business_model_scope in {"retail_inventory", "retail_preorder", "retail_hybrid"}:
        mon_code = det.business_model_scope
        mon_label = _MONETIZATION_LABELS_VI[mon_code]
        mon_status = "user_stated" if det.operations.fulfillment_mode.status == "user_stated" else "inferred"
        mon_entry = _tracked_entry(
            mon_label,
            mon_status,
            evidence_quote=det.operations.fulfillment_mode.evidence_quote,
        )
    elif archetype and archetype in _MONETIZATION_LABELS_VI:
        mon_entry = _tracked_entry(_MONETIZATION_LABELS_VI[archetype], "inferred")
    else:
        llm_mon = _valid_llm_str("monetization_model")
        mon_entry = _tracked_entry(llm_mon, "inferred") if llm_mon else _tracked_entry(None, "unknown")

    # 7. Numbers extracted from text (merge deterministic v2 numbers if LLM missed any)
    numbers_in_text: Dict[str, Dict[str, Any]] = {}
    det_slot_map = {
        "unit_cost_vnd": det.unit_economics.purchase_cost_per_unit_vnd,
        "expected_price_vnd": det.unit_economics.selling_price_vnd,
        "expected_monthly_units": det.demand_evidence.expected_monthly_units,
        "monthly_fixed_rent_vnd": det.resources.monthly_fixed_cost_vnd,
    }
    for key, val in extracted_slots.items():
        if val is not None:
            det_f = det_slot_map.get(key)
            numbers_in_text[key] = _tracked_entry(
                val,
                "user_stated",
                evidence_quote=det_f.evidence_quote if det_f is not None else None,
            )
    for key, det_f in det_slot_map.items():
        if key not in numbers_in_text and det_f.value is not None:
            extracted_slots[key] = det_f.value
            numbers_in_text[key] = _tracked_entry(
                det_f.value,
                "user_stated",
                evidence_quote=det_f.evidence_quote,
            )

    return {
        "product": product_entry,
        "product_specific": _tracked_entry(_valid_llm_str("product_specific"), "inferred"),
        "pricing_unit": _tracked_entry(_valid_llm_str("pricing_unit"), "inferred"),
        "monetization_model": mon_entry,
        "production_mode": production_entry,
        "is_handmade": handmade,
        "target_customer": customer_entry,
        "sourcing_channel": sourcing_entry,
        "sales_channel": sales_entry,
        "sales_channel_label": _SALES_CHANNEL_LABELS_VI.get(
            str(sales_entry["value"] or "unknown"),
            "Chưa xác định",
        ),
        "sales_platform": platform_entry,
        "geography": geo_entry,
        "fulfillment_mode": _tracked_entry(
            det.operations.fulfillment_mode.value,
            det.operations.fulfillment_mode.status,
            evidence_quote=det.operations.fulfillment_mode.evidence_quote,
        ),
        "numbers_in_text": numbers_in_text,
    }


def _filter_mismatched_industry_text(
    items: List[str],
    *,
    ascii_text: str,
    sub_category_id: Optional[str],
    sales_channel: Optional[str],
) -> List[str]:
    """Remove wrong-industry fashion/marketplace warnings when product or sales channel does not match."""
    is_fashion = sub_category_id == "fashion_tiktok_shopee" or any(
        _keyword_matches_word_boundary(kw, ascii_text)
        for kw in _SUB_CATEGORY_KEYWORDS["fashion_tiktok_shopee"]
    )
    is_offline_only = sales_channel == "offline_direct"
    cleaned: List[str] = []
    for item in items:
        item_ascii = strip_vn_accents(item)
        if not is_fashion and any(term in item_ascii for term in _FASHION_LEAK_TERMS):
            continue
        if is_offline_only and any(
            term in item_ascii for term in ("phi san", "tiktok shop", "shopee", "affiliate", "freeship xtra")
        ):
            continue
        cleaned.append(item)
    return cleaned


def validate_and_enforce_intake_guardrails(
    raw_llm_json: Dict[str, Any],
    idea_text: str,
    capital_vnd: float,
    *,
    intake_source: str = "llm_primary_gpt",
) -> VentureIntakeResult:
    """Validate LLM JSON schema and enforce deterministic Python anti-scam invariants."""
    ascii_text = strip_vn_accents(idea_text)

    raw_label = str(raw_llm_json.get("predicted_label") or "").strip().upper()
    if raw_label not in VALID_LABELS:
        raw_label = "INVENTORY_RESALE"

    confidence = _clamp_prob(raw_llm_json.get("confidence"), default=0.80)
    default_scam_prob = 0.92 if raw_label in SCAM_LABELS else 0.05
    scam_probability = _clamp_prob(raw_llm_json.get("scam_probability"), default=default_scam_prob)

    raw_scheme = str(raw_llm_json.get("scam_scheme_type") or "").strip().upper()
    if raw_label in SCAM_LABELS:
        scam_scheme_type = raw_label
        scam_probability = max(scam_probability, 0.85)
    elif raw_scheme in SCAM_LABELS:
        scam_scheme_type = raw_scheme
    else:
        scam_scheme_type = "NONE"

    # Parse extracted financial slots safely
    raw_slots = raw_llm_json.get("extracted_financial_slots")
    raw_slots = raw_slots if isinstance(raw_slots, dict) else {}
    slots: Dict[str, Optional[float]] = {
        key: _coerce_non_negative_float(raw_slots.get(key)) for key in FINANCIAL_SLOT_KEYS
    }
    for key, value in _extract_slots_via_regex(ascii_text).items():
        if slots.get(key) is None:
            slots[key] = value
    for key, limit in (("waste_rate_pct", 100), ("selling_fee_pct", 95), ("return_rate_pct", 95)):
        value = slots.get(key)
        if value is not None and (value >= 100 or value > limit):
            slots[key] = None

    # Supplement yield detection from text if LLM missed it
    regex_yield_pct, regex_yield_quote = _detect_promised_monthly_yield_pct(ascii_text)
    if slots["promised_return_pct_per_month"] is None and regex_yield_pct is not None:
        slots["promised_return_pct_per_month"] = regex_yield_pct

    raw_forensic = raw_llm_json.get("forensic_analysis")
    raw_forensic = raw_forensic if isinstance(raw_forensic, dict) else {}
    evidence_quotes = _clean_str_list(raw_forensic.get("evidence_quotes"), max_items=5)
    trap_explanation = _clean_text(raw_forensic.get("trap_mechanism_explanation")) or None
    hidden_cost_warnings = _clean_str_list(raw_forensic.get("hidden_cost_warnings"), max_items=4)
    custom_field_checks = _clean_str_list(raw_forensic.get("custom_field_checks"), max_items=4)

    is_partnership_or_rental = bool(raw_llm_json.get("is_partnership_or_rental")) or bool(
        _PARTNERSHIP_RENTAL_RE.search(ascii_text)
    )
    counterparty_name = _clean_counterparty_name(raw_llm_json.get("counterparty_name"))

    # --- HARD PYTHON GUARDRAILS ---
    guardrail_overrides: List[str] = []
    predicted_label = raw_label

    # 1. Task Top-up Invariant (most specific)
    task_match = _match_first_pattern(_TASK_SCAM_PATTERNS, ascii_text)
    if task_match:
        quote, reason = task_match
        predicted_label = "SCAM_TASK_CTV"
        scam_scheme_type = "SCAM_TASK_CTV"
        scam_probability = max(scam_probability, 0.97)
        confidence = max(confidence, 0.95)
        guardrail_overrides.append("HARD_RULE_TASK_TOPUP_INVARIANT")
        if quote and quote not in evidence_quotes:
            evidence_quotes.append(quote)
        if not trap_explanation:
            trap_explanation = (
                f"{reason}. Kẻ gian cho hoàn tiền nhỏ 1–2 đơn đầu để tạo lòng tin, sau đó ép nạp số tiền lớn dần và khóa rút vốn."
            )

    # 2. Fake Franchise / Guaranteed Income Course Invariant (before generic 'hoan von 100%' Ponzi rule)
    fake_fc_match = _match_first_pattern(_FAKE_FRANCHISE_COURSE_PATTERNS, ascii_text)
    if fake_fc_match and not task_match:
        quote, reason = fake_fc_match
        if predicted_label not in SCAM_LABELS:
            predicted_label = "SCAM_FAKE_FRANCHISE_COURSE"
            scam_scheme_type = "SCAM_FAKE_FRANCHISE_COURSE"
        scam_probability = max(scam_probability, 0.95)
        confidence = max(confidence, 0.94)
        guardrail_overrides.append("HARD_RULE_FAKE_FRANCHISE_COURSE_INVARIANT")
        if quote and quote not in evidence_quotes:
            evidence_quotes.append(quote)
        if not trap_explanation:
            trap_explanation = (
                f"{reason}. Không có mô hình nhượng quyền hay khóa học hợp pháp nào cam kết hoàn vốn/thu nhập chắc chắn."
            )

    # 3. MLM / Recruitment Pyramid Invariant
    mlm_match = _match_first_pattern(_MLM_SCAM_PATTERNS, ascii_text)
    if mlm_match and not task_match:
        quote, reason = mlm_match
        if predicted_label not in SCAM_LABELS:
            predicted_label = "SCAM_MLM_PYRAMID"
            scam_scheme_type = "SCAM_MLM_PYRAMID"
        scam_probability = max(scam_probability, 0.95)
        confidence = max(confidence, 0.94)
        guardrail_overrides.append("HARD_RULE_MLM_PYRAMID_INVARIANT")
        if quote and quote not in evidence_quotes:
            evidence_quotes.append(quote)
        if not trap_explanation:
            trap_explanation = (
                f"{reason}. Dòng tiền phụ thuộc vào việc lôi kéo tuyến dưới đóng gói đại lý thay vì nhu cầu tiêu dùng thật."
            )

    # 4. Hard Yield / Ponzi Invariant
    promised_monthly = slots.get("promised_return_pct_per_month")
    ponzi_guarantee_match = _match_first_pattern(_PONZI_GUARANTEE_PATTERNS, ascii_text)
    if (promised_monthly is not None and promised_monthly >= 15.0) or (
        ponzi_guarantee_match is not None and not task_match and not fake_fc_match
    ):
        if predicted_label not in SCAM_LABELS:
            predicted_label = "SCAM_PONZI_HIGH_YIELD"
            scam_scheme_type = "SCAM_PONZI_HIGH_YIELD"
        scam_probability = max(scam_probability, 0.96)
        confidence = max(confidence, 0.95)
        guardrail_overrides.append("HARD_RULE_HIGH_YIELD_PONZI_INVARIANT")
        if regex_yield_quote and regex_yield_quote not in evidence_quotes:
            evidence_quotes.append(regex_yield_quote)
        if ponzi_guarantee_match and ponzi_guarantee_match[0] not in evidence_quotes:
            evidence_quotes.append(ponzi_guarantee_match[0])
        if not trap_explanation:
            rate_note = f" ({promised_monthly:.1f}%/tháng)" if promised_monthly is not None else ""
            trap_explanation = (
                f"Cam kết lợi nhuận cố định bất thường{rate_note} hoặc 'bao lỗ / hoàn vốn 100%' là đặc trưng điển hình của mô hình Ponzi lấy tiền người sau trả người trước."
            )

    # 5. Legit Passive ETF / Regulated Savings Anti-False-Positive Safeguard
    if (
        not guardrail_overrides
        and _LEGIT_ETF_SAVINGS_RE.search(ascii_text)
        and (promised_monthly is None or promised_monthly < 15.0)
        and "uy thac" not in ascii_text
    ):
        predicted_label = "PASSIVE_POOL_CRYPTO"
        scam_scheme_type = "NONE"
        scam_probability = min(scam_probability, 0.08)
        raw_sub_override = "etf_fund_p2p_passive"
    else:
        raw_sub_override = None

    # --- BALANCED SCAM GATE (User Confirmed: Block >= 0.70, Gray Warn 0.40 - 0.69) ---
    is_scam_blocked = (
        predicted_label in SCAM_LABELS
        or scam_probability >= SCAM_BLOCK_THRESHOLD
        or bool(guardrail_overrides)
    )
    is_scam_warning = (not is_scam_blocked) and (scam_probability >= SCAM_WARN_THRESHOLD)

    if is_scam_blocked:
        if predicted_label not in SCAM_LABELS:
            # High scam_probability (>= 0.70) returned by LLM even if label was legit
            if scam_scheme_type in SCAM_LABELS:
                predicted_label = scam_scheme_type
            elif slots.get("mandatory_deposit_or_topup_vnd"):
                predicted_label = "SCAM_TASK_CTV"
                scam_scheme_type = "SCAM_TASK_CTV"
            else:
                predicted_label = "SCAM_PONZI_HIGH_YIELD"
                scam_scheme_type = "SCAM_PONZI_HIGH_YIELD"
        else:
            scam_scheme_type = predicted_label

        archetype: Optional[str] = None
        archetype_label: Optional[str] = None
        sub_category_id = None
        idea_understanding = _build_idea_understanding(
            idea_text,
            raw_llm_json,
            archetype=None,
            capital_vnd=capital_vnd,
            extracted_slots=slots,
        )
        if not trap_explanation:
            trap_explanation = SCAM_SCHEME_LABELS_VI.get(scam_scheme_type)
    else:
        scam_scheme_type = "NONE"
        archetype = predicted_label
        archetype_label = ARCHETYPE_LABELS_VI[archetype]
        idea_understanding = _build_idea_understanding(
            idea_text,
            raw_llm_json,
            archetype=archetype,
            capital_vnd=capital_vnd,
            extracted_slots=slots,
        )
        raw_sub = raw_sub_override or raw_llm_json.get("sub_category_id")
        if isinstance(raw_sub, str) and raw_sub.strip().lower() == "unknown":
            sub_category_id = "unknown"
        elif (
            isinstance(raw_sub, str)
            and raw_sub in VALID_SUB_CATEGORIES_BY_ARCHETYPE.get(archetype, ())
            and _is_sub_category_compatible_with_understanding(raw_sub, ascii_text, idea_understanding)
        ):
            sub_category_id = raw_sub
        else:
            inferred_sub = _infer_sub_category_from_text(ascii_text, archetype)
            if _is_sub_category_compatible_with_understanding(inferred_sub, ascii_text, idea_understanding):
                sub_category_id = inferred_sub
            else:
                sub_category_id = "unknown"

        sales_ch = (idea_understanding.get("sales_channel") or {}).get("value")
        hidden_cost_warnings = _filter_mismatched_industry_text(
            hidden_cost_warnings,
            ascii_text=ascii_text,
            sub_category_id=sub_category_id,
            sales_channel=sales_ch,
        )
        custom_field_checks = _filter_mismatched_industry_text(
            custom_field_checks,
            ascii_text=ascii_text,
            sub_category_id=sub_category_id,
            sales_channel=sales_ch,
        )

    return VentureIntakeResult(
        predicted_label=predicted_label,
        archetype=archetype,
        archetype_label=archetype_label,
        confidence=confidence,
        scam_probability=scam_probability,
        scam_scheme_type=scam_scheme_type,
        is_scam_blocked=is_scam_blocked,
        is_scam_warning=is_scam_warning,
        sub_category_id=sub_category_id,
        is_partnership_or_rental=is_partnership_or_rental,
        counterparty_name=counterparty_name,
        extracted_financial_slots=slots,
        evidence_quotes=evidence_quotes,
        trap_mechanism_explanation=trap_explanation,
        hidden_cost_warnings=hidden_cost_warnings,
        custom_field_checks=custom_field_checks,
        guardrail_overrides=guardrail_overrides,
        intake_source=intake_source,
        idea_understanding=idea_understanding,
    )


def rescreen_intake_with_updates(
    intake: VentureIntakeResult,
    *,
    clarification_answers: Optional[List[Dict[str, Any]]] = None,
    user_overrides: Optional[Dict[str, Any]] = None,
) -> VentureIntakeResult:
    """Re-run deterministic Python scam guardrails when follow-up answers or overrides arrive.

    Ensures reusing a cached intake result can NEVER bypass anti-scam rules if the user
    supplies risky new text (e.g. MLM recruitment, task top-up, guaranteed high yield).
    """
    extra_fragments: List[str] = []
    for ans in clarification_answers or []:
        if not isinstance(ans, dict) or ans.get("is_unknown"):
            continue
        val = ans.get("value")
        if isinstance(val, str) and val.strip():
            extra_fragments.append(val.strip())

    promised_override = None
    if isinstance(user_overrides, dict):
        promised_override = _coerce_non_negative_float(
            user_overrides.get("promised_return_pct_per_month")
        )

    if not extra_fragments and promised_override is None:
        return intake

    combined_ascii = strip_vn_accents(" ".join(extra_fragments))
    new_overrides = list(intake.guardrail_overrides)
    new_quotes = list(intake.evidence_quotes)
    predicted_label = intake.predicted_label
    scam_scheme_type = intake.scam_scheme_type
    scam_probability = intake.scam_probability
    trap_explanation = intake.trap_mechanism_explanation
    is_scam_blocked = intake.is_scam_blocked
    is_partnership = intake.is_partnership_or_rental

    if combined_ascii and _PARTNERSHIP_RENTAL_RE.search(combined_ascii):
        is_partnership = True

    task_match = _match_first_pattern(_TASK_SCAM_PATTERNS, combined_ascii) if combined_ascii else None
    fake_fc_match = _match_first_pattern(_FAKE_FRANCHISE_COURSE_PATTERNS, combined_ascii) if combined_ascii else None
    mlm_match = _match_first_pattern(_MLM_SCAM_PATTERNS, combined_ascii) if combined_ascii else None
    ponzi_match = _match_first_pattern(_PONZI_GUARANTEE_PATTERNS, combined_ascii) if combined_ascii else None
    regex_yield_pct, regex_yield_quote = (
        _detect_promised_monthly_yield_pct(combined_ascii) if combined_ascii else (None, None)
    )
    eff_yield = promised_override if promised_override is not None else regex_yield_pct

    if task_match:
        q, reason = task_match
        predicted_label = "SCAM_TASK_CTV"
        scam_scheme_type = "SCAM_TASK_CTV"
        scam_probability = max(scam_probability, 0.97)
        is_scam_blocked = True
        if "HARD_RULE_TASK_TOPUP_INVARIANT" not in new_overrides:
            new_overrides.append("HARD_RULE_TASK_TOPUP_INVARIANT")
        if q and q not in new_quotes:
            new_quotes.append(q)
        trap_explanation = trap_explanation or f"{reason}."
    elif fake_fc_match:
        q, reason = fake_fc_match
        predicted_label = "SCAM_FAKE_FRANCHISE_COURSE"
        scam_scheme_type = "SCAM_FAKE_FRANCHISE_COURSE"
        scam_probability = max(scam_probability, 0.95)
        is_scam_blocked = True
        if "HARD_RULE_FAKE_FRANCHISE_COURSE_INVARIANT" not in new_overrides:
            new_overrides.append("HARD_RULE_FAKE_FRANCHISE_COURSE_INVARIANT")
        if q and q not in new_quotes:
            new_quotes.append(q)
        trap_explanation = trap_explanation or f"{reason}."
    elif mlm_match:
        q, reason = mlm_match
        predicted_label = "SCAM_MLM_PYRAMID"
        scam_scheme_type = "SCAM_MLM_PYRAMID"
        scam_probability = max(scam_probability, 0.95)
        is_scam_blocked = True
        if "HARD_RULE_MLM_PYRAMID_INVARIANT" not in new_overrides:
            new_overrides.append("HARD_RULE_MLM_PYRAMID_INVARIANT")
        if q and q not in new_quotes:
            new_quotes.append(q)
        trap_explanation = trap_explanation or f"{reason}."
    elif (eff_yield is not None and eff_yield >= 15.0) or ponzi_match is not None:
        predicted_label = "SCAM_PONZI_HIGH_YIELD"
        scam_scheme_type = "SCAM_PONZI_HIGH_YIELD"
        scam_probability = max(scam_probability, 0.96)
        is_scam_blocked = True
        if "HARD_RULE_HIGH_YIELD_PONZI_INVARIANT" not in new_overrides:
            new_overrides.append("HARD_RULE_HIGH_YIELD_PONZI_INVARIANT")
        if regex_yield_quote and regex_yield_quote not in new_quotes:
            new_quotes.append(regex_yield_quote)
        if ponzi_match and ponzi_match[0] not in new_quotes:
            new_quotes.append(ponzi_match[0])
        trap_explanation = trap_explanation or (
            "Cam kết lợi nhuận cố định bất thường hoặc bảo toàn vốn là dấu hiệu điển hình của bẫy tài chính Ponzi."
        )

    if not is_scam_blocked and is_partnership == intake.is_partnership_or_rental:
        return intake

    return VentureIntakeResult(
        predicted_label=predicted_label,
        archetype=None if is_scam_blocked else intake.archetype,
        archetype_label=None if is_scam_blocked else intake.archetype_label,
        confidence=max(intake.confidence, 0.94) if is_scam_blocked else intake.confidence,
        scam_probability=scam_probability,
        scam_scheme_type=scam_scheme_type,
        is_scam_blocked=is_scam_blocked,
        is_scam_warning=False if is_scam_blocked else intake.is_scam_warning,
        sub_category_id=None if is_scam_blocked else intake.sub_category_id,
        is_partnership_or_rental=is_partnership,
        counterparty_name=intake.counterparty_name,
        extracted_financial_slots=dict(intake.extracted_financial_slots),
        evidence_quotes=new_quotes,
        trap_mechanism_explanation=trap_explanation,
        hidden_cost_warnings=list(intake.hidden_cost_warnings),
        custom_field_checks=list(intake.custom_field_checks),
        guardrail_overrides=new_overrides,
        intake_source=intake.intake_source,
        idea_understanding=dict(intake.idea_understanding),
        intake_timings_ms=dict(intake.intake_timings_ms),
        intake_provider_calls=intake.intake_provider_calls,
    )


def needs_semantic_reintake(
    clarification_answers: Optional[List[Dict[str, Any]]],
) -> bool:
    """Return True ONLY when a clarification answer adds long free-form model semantics
    that cannot be safely applied deterministically to structured fields.
    """
    structured_paths = {
        "sales_channel",
        "sales_platform",
        "pricing_unit",
        "unit_cost_vnd",
        "expected_price_vnd",
        "monthly_fixed_rent_vnd",
        "expected_monthly_units",
        "expected_daily_customers",
        "sunk_equipment_capex_vnd",
        "deposit_vnd",
        "inbound_shipping_per_unit_vnd",
        "packaging_cost_per_unit_vnd",
        "selling_fee_pct",
        "marketing_cost_per_unit_vnd",
        "return_rate_pct",
        "return_handling_cost_vnd",
        "minutes_per_order",
        "material_cost_per_unit_vnd",
        "waste_rate_pct",
        "production_minutes_per_unit",
        "owner_hourly_rate_vnd",
        "outbound_shipping_per_unit_vnd",
        "production_mode",
        "fulfillment_mode",
        "payout_delay_days",
        "initial_batch_units",
        "max_acceptable_test_loss_vnd",
    }
    for ans in clarification_answers or []:
        if not isinstance(ans, dict) or ans.get("is_unknown"):
            continue
        fp = str(ans.get("field_path") or "").strip()
        val = ans.get("value")
        if fp in structured_paths or not isinstance(val, str):
            continue
        cleaned = val.strip()
        if not cleaned:
            continue
        # Short product/spec/geography labels (e.g. "Durex Kingtex hộp 12 chiếc") update directly
        # without re-running intake LLM. Only long multi-clause semantic narratives re-invoke LLM.
        if fp in {"product_specific", "geography", "target_customer", "sourcing_channel"}:
            if len(cleaned.split()) > 18 or any(ch in cleaned for ch in (";", "\n")):
                return True
        else:
            return True
    return False


# ---------------------------------------------------------------------------
# Pure Python Offline Fallback (<1ms, 0 external ML dependencies)
# ---------------------------------------------------------------------------


def _extract_slots_via_regex(ascii_text: str) -> Dict[str, Optional[float]]:
    slots: Dict[str, Optional[float]] = {key: None for key in FINANCIAL_SLOT_KEYS}

    cost_m = re.search(
        r"(?:gia si|gia nhap|nhap|cot|gia von|von moi)\s*(?:tam|khoang|la)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)",
        ascii_text,
    )
    if cost_m:
        slots["unit_cost_vnd"] = parse_vn_amount_to_vnd(cost_m.group(1))

    price_m = re.search(
        r"(?:gia ban|ban|ra gia|ban gia)\s*(?:tam|khoang|la)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)",
        ascii_text,
    )
    if price_m:
        slots["expected_price_vnd"] = parse_vn_amount_to_vnd(price_m.group(1))

    rent_m = re.search(
        r"(?:thue|mat bang|cho ngoi|cho dung|tien nha)\s*(?:tam|khoang|gia|la|cho|phong)?[^.,;\n]{0,25}?(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)\s*(?:/\s*thang|moi thang|thang)?",
        ascii_text,
    )
    if rent_m:
        slots["monthly_fixed_rent_vnd"] = parse_vn_amount_to_vnd(rent_m.group(1))

    capex_m = re.search(
        r"(?:sam|mua may|may ep|xe day|ban ghe|thiet bi|setup|decor)\s*[^.,;\n]{0,30}?(?:het|tam|khoang|gia)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)",
        ascii_text,
    )
    if capex_m:
        slots["sunk_equipment_capex_vnd"] = parse_vn_amount_to_vnd(capex_m.group(1))

    deposit_m = re.search(
        r"(?:nap|ky quy|dat coc|dong coc)\s*(?:truoc|them|vao)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)",
        ascii_text,
    )
    if deposit_m:
        slots["mandatory_deposit_or_topup_vnd"] = parse_vn_amount_to_vnd(deposit_m.group(1))

    yield_pct, _ = _detect_promised_monthly_yield_pct(ascii_text)
    if yield_pct is not None:
        slots["promised_return_pct_per_month"] = yield_pct

    money = r"(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k|vnd|dong)\d*)"
    money_patterns = {
        "material_cost_per_unit_vnd": r"(?:nguyen lieu|vat lieu)\s*(?:het|gia|moi (?:sp|san pham)|la|tam|khoang)?\s*",
        "owner_hourly_rate_vnd": r"(?:tien cong|cong|luong)\s*(?:la|tam|khoang)?\s*",
        "packaging_cost_per_unit_vnd": r"(?:bao bi|dong goi)\s*(?:het|gia|la|tam)?\s*",
        "outbound_shipping_per_unit_vnd": r"(?:ship cho khach|giao hang|phi ship ban)\s*(?:la|tam)?\s*",
        "marketing_cost_per_unit_vnd": r"(?:cac|quang cao moi don)\s*(?:la|tam)?\s*",
    }
    for key, pattern in money_patterns.items():
        match = re.search(pattern + money, ascii_text)
        if match and (key != "owner_hourly_rate_vnd" or re.search(r"(?:/\s*(?:gio|h)|moi gio)", ascii_text[match.end():match.end() + 15])):
            slots[key] = parse_vn_amount_to_vnd(match.group(1))
    for key, pattern in {
        "production_minutes_per_unit": r"(?:lam|dan|moc|san xuat|lap rap)\s*(?:moi (?:sp|san pham)\s*)?(?:mat|het|tam)?\s*(\d+(?:[.,]\d+)?)\s*phut",
        "minutes_per_order": r"(?:dong goi|xu ly don)\s*(?:mat|het|tam)?\s*(\d+(?:[.,]\d+)?)\s*phut",
        "waste_rate_pct": r"hao hut\s*(\d+(?:[.,]\d+)?)\s*%",
        "selling_fee_pct": r"phi (?:san|ban hang)\s*(\d+(?:[.,]\d+)?)\s*%",
        "return_rate_pct": r"(?:doi tra|hoan hang)\s*(\d+(?:[.,]\d+)?)\s*%",
        "initial_batch_units": r"lo (?:dau|thu)\s*(\d+)\s*(?:sp|san pham|cai)",
    }.items():
        match = re.search(pattern, ascii_text)
        if match:
            slots[key] = float(match.group(1).replace(",", "."))
    return slots


def fallback_local_intake(
    idea_text: str,
    capital_vnd: float,
    weekly_hours: float,
) -> VentureIntakeResult:
    """Offline pure-Python fallback when all LLM providers are unavailable (<1ms)."""
    ascii_text = strip_vn_accents(idea_text)
    slots = _extract_slots_via_regex(ascii_text)

    archetype_keywords: Dict[str, Tuple[str, ...]] = {
        "INVENTORY_RESALE": (
            "nhap si", "nhap hang", "quan ao", "ao thun", "my pham", "2hand", "secondhand",
            "shopee", "tiktok shop", "ban le", "an vat", "hoa le", "hoa hong", "do lot", "phu kien",
        ),
        "MICRO_OFFLINE_FNB": (
            "ca phe", "cafe", "tra sua", "nuoc mia", "via he", "cong truong", "quan an",
            "an sang", "xe day", "mat bang", "thue cho", "photobooth", "thue phong", "cho thue lai",
        ),
        "CREATOR_AFFILIATE": (
            "affiliate", "gan gio hang", "quay clip", "quay video", "review", "dropship",
            "pod", "xay kenh", "youtube", "fanpage", "koc", "content",
        ),
        "PASSIVE_POOL_CRYPTO": (
            "gop von", "gop vao", "chia lai", "crypto", "coin", "bitcoin", "futures", "forex",
            "etf", "vn30", "chung chi quy", "quy mo", "tich san", "tiet kiem",
        ),
        "TOOL_SKILL_INVEST": (
            "may anh", "ky yeu", "laptop", "thiet bi", "freelance", "khoa hoc", "hoc nghe",
            "ielts", "ngoai ngu", "chung chi", "ban phim", "den ban",
        ),
    }

    best_label = "INVENTORY_RESALE"
    best_score = 0
    for arch, kws in archetype_keywords.items():
        score = sum(1 for kw in kws if kw in ascii_text)
        if score > best_score:
            best_score = score
            best_label = arch

    sub_cat = _infer_sub_category_from_text(ascii_text, best_label)
    raw_fallback = {
        "predicted_label": best_label,
        "confidence": 0.72 if best_score > 0 else 0.55,
        "scam_probability": 0.06,
        "scam_scheme_type": "NONE",
        "sub_category_id": sub_cat,
        "is_partnership_or_rental": bool(_PARTNERSHIP_RENTAL_RE.search(ascii_text)),
        "counterparty_name": None,
        "extracted_financial_slots": slots,
        "forensic_analysis": {
            "evidence_quotes": [],
            "trap_mechanism_explanation": None,
            "hidden_cost_warnings": [],
            "custom_field_checks": [],
        },
    }
    return validate_and_enforce_intake_guardrails(
        raw_fallback,
        idea_text=idea_text,
        capital_vnd=capital_vnd,
        intake_source="offline_rule_fallback",
    )


# ---------------------------------------------------------------------------
# Async LLM Client (Primary: gpt-6-luna -> Fallback: deepseek-flash -> Offline)
# ---------------------------------------------------------------------------


class VentureIntakeLLMClient:
    """Async Layer 1 client: gpt-6-luna (primary) -> deepseek-flash (fallback) -> offline rules."""

    def __init__(
        self,
        *,
        openai_api_key: Optional[str] = None,
        primary_model: str = OCR_DEFAULT_MODEL,
        primary_base_url: str = OCR_API_BASE_URL,
        primary_timeout: float = DEFAULT_PRIMARY_TIMEOUT_S,
        primary_reasoning_effort: Optional[str] = DEFAULT_INTAKE_REASONING_EFFORT,
        deepseek_api_key: Optional[str] = None,
        fallback_model: str = DEEPSEEK_MODEL,
        fallback_url: str = DEEPSEEK_API_URL,
        fallback_timeout: float = DEFAULT_FALLBACK_TIMEOUT_S,
        temperature: float = DEFAULT_INTAKE_TEMPERATURE,
    ) -> None:
        self.openai_api_key = openai_api_key if openai_api_key is not None else os.getenv("OPENAI_API_KEY")
        self.primary_model = primary_model
        self.primary_api_url = f"{primary_base_url.rstrip('/')}/chat/completions"
        self.primary_timeout = primary_timeout
        self.primary_reasoning_effort = primary_reasoning_effort

        self.deepseek_api_key = deepseek_api_key if deepseek_api_key is not None else os.getenv("LLM_API_KEY")
        self.fallback_model = fallback_model
        self.fallback_api_url = fallback_url
        self.fallback_timeout = fallback_timeout
        self.temperature = temperature
        self.last_timings_ms: Dict[str, float] = {}
        self.last_provider_calls: int = 0

    async def _post_chat_json(
        self,
        *,
        url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_content: str,
        timeout: float,
        reasoning_effort: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
        }
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort

        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        if "error" in data:
            err = data["error"]
            msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise RuntimeError(f"LLM API error ({model}): {msg}")

        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise RuntimeError(f"LLM output truncated ({model})")

        content = choice["message"]["content"]
        raw_text = content if isinstance(content, str) else str(content)
        parsed = _extract_json_object(raw_text)
        if parsed is None:
            raise ValueError(f"LLM ({model}) did not return a valid JSON object")
        return parsed

    async def call_llm_structured_intake(
        self,
        idea_text: str,
        capital_vnd: float,
        weekly_hours: float,
    ) -> Tuple[Dict[str, Any], str]:
        """Try primary gpt-6-luna, then fallback deepseek-flash. Returns `(raw_json, intake_source)`."""
        system_prompt = load_intake_system_prompt()
        user_payload = {
            "idea_text": idea_text.strip(),
            "capital_vnd": round(float(capital_vnd)),
            "weekly_hours": round(float(weekly_hours), 1),
        }
        user_content = (
            "Phân tích và bóc tách dữ liệu từ đầu vào sau theo đúng JSON Schema yêu cầu:\n"
            + json.dumps(user_payload, ensure_ascii=False)
        )

        errors: List[str] = []
        timings: Dict[str, float] = {}
        calls = 0
        self.last_attempted_providers = []
        self.last_provider_calls = 0

        # 1. Primary: gpt-6-luna (OPENAI_API_KEY @ OCR_API_BASE_URL)
        if self.openai_api_key:
            t_p = time.perf_counter()
            calls += 1
            self.last_provider_calls = calls
            self.last_attempted_providers.append("primary" if calls == 1 and self.openai_api_key else "fallback")
            try:
                parsed = await self._post_chat_json(
                    url=self.primary_api_url,
                    api_key=self.openai_api_key,
                    model=self.primary_model,
                    system_prompt=system_prompt,
                    user_content=user_content,
                    timeout=self.primary_timeout,
                    reasoning_effort=self.primary_reasoning_effort,
                )
                timings["intake_primary_ms"] = round((time.perf_counter() - t_p) * 1000.0, 2)
                self.last_timings_ms = timings
                self.last_provider_calls = calls
                return parsed, "llm_primary_gpt"
            except Exception as exc:
                timings["intake_primary_ms"] = round((time.perf_counter() - t_p) * 1000.0, 2)
                errors.append(f"primary({self.primary_model}): {exc!r}")
                logger.warning("Venture intake primary LLM failed (%r); falling back to DeepSeek.", exc)

        # 2. Fallback #1: deepseek-flash (LLM_API_KEY @ DEEPSEEK_API_URL)
        if self.deepseek_api_key:
            t_f = time.perf_counter()
            calls += 1
            self.last_provider_calls = calls
            self.last_attempted_providers.append("primary" if calls == 1 and self.openai_api_key else "fallback")
            try:
                parsed = await self._post_chat_json(
                    url=self.fallback_api_url,
                    api_key=self.deepseek_api_key,
                    model=self.fallback_model,
                    system_prompt=system_prompt,
                    user_content=user_content,
                    timeout=self.fallback_timeout,
                    reasoning_effort=None,
                )
                timings["intake_fallback_ms"] = round((time.perf_counter() - t_f) * 1000.0, 2)
                self.last_timings_ms = timings
                self.last_provider_calls = calls
                return parsed, "llm_fallback_deepseek"
            except Exception as exc:
                timings["intake_fallback_ms"] = round((time.perf_counter() - t_f) * 1000.0, 2)
                errors.append(f"fallback({self.fallback_model}): {exc!r}")
                logger.warning("Venture intake fallback DeepSeek failed (%r); falling back to offline rules.", exc)

        self.last_timings_ms = timings
        self.last_provider_calls = calls
        raise RuntimeError(
            "All LLM intake providers unavailable: " + ("; ".join(errors) if errors else "no API keys configured")
        )


async def run_venture_intake(
    idea_text: str,
    capital_vnd: float,
    weekly_hours: float,
    *,
    llm_client: Optional[VentureIntakeLLMClient] = None,
) -> VentureIntakeResult:
    """Execute Layer 1 intake with full failover chain (gpt-6-luna -> deepseek-flash -> offline rules)."""
    client = llm_client if llm_client is not None else VentureIntakeLLMClient()
    t0 = time.perf_counter()
    try:
        raw_json, source = await client.call_llm_structured_intake(
            idea_text=idea_text,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
        )
        res = validate_and_enforce_intake_guardrails(
            raw_json,
            idea_text=idea_text,
            capital_vnd=capital_vnd,
            intake_source=source,
        )
        timings = dict(getattr(client, "last_timings_ms", {}) or {})
        timings["intake_total_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        res.intake_timings_ms = timings
        res.intake_provider_calls = int(getattr(client, "last_provider_calls", 1) or 1)
        return res
    except Exception as exc:
        logger.warning("Layer 1 falling back to deterministic local rules: %s", exc)
        res = fallback_local_intake(
            idea_text=idea_text,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
        )
        timings = dict(getattr(client, "last_timings_ms", {}) or {})
        timings["intake_total_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
        res.intake_timings_ms = timings
        res.intake_provider_calls = int(getattr(client, "last_provider_calls", 0) or 0)
        return res

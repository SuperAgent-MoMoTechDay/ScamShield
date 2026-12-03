"""Venture Advisor V2 — Structured Intake, Guardrails, Profile Editing & Clarification Generator.

Key guarantees:
- Strictly separates sourcing channel (`sourcing`) from sales channel (`sales_channel`).
- Never fabricates product sub-types, target customers, locations, marketplace platforms, or financial numbers.
- Never falls back to fashion benchmarks when LLM fails or product is out-of-catalog.
- Preserves provenance (`user_stated`, `system_inferred`, `user_confirmed`, `unknown`) and evidence quotes.
- Keeps scam screening independent of request status and data readiness.
"""

from __future__ import annotations

import copy
import json
import logging
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from ..llm_intake import (
    SCAM_LABELS,
    SCAM_SCHEME_LABELS_VI,
    VentureIntakeLLMClient,
    _FAKE_FRANCHISE_COURSE_PATTERNS,
    _LEGIT_ETF_SAVINGS_RE,
    _MLM_SCAM_PATTERNS,
    _PARTNERSHIP_RENTAL_RE,
    _PONZI_GUARANTEE_PATTERNS,
    _TASK_SCAM_PATTERNS,
    _clean_counterparty_name,
    _clean_text,
    _detect_promised_monthly_yield_pct,
    _match_first_pattern,
    parse_vn_amount_to_vnd,
    strip_vn_accents,
)
from .schemas import (
    BusinessModelScope,
    ChannelMixItem,
    ClarificationAnswerInput,
    ClarificationOption,
    ClarificationQuestion,
    ClarificationTurn,
    FieldStatus,
    ProfileContradiction,
    RequestStatus,
    ScamAlertStatus,
    ScamScreeningV2,
    TrackedBool,
    TrackedFloat,
    TrackedStr,
    VentureProfileV2,
    build_empty_profile,
    utc_now_iso,
)

logger = logging.getLogger("backend.VentureAdvisor.v2.intake")

_V2_PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "venture_intake_v2_prompt.md"

_UNKNOWN_TEXT_MARKERS = {
    "chua biet",
    "khong biet",
    "chua ro",
    "khong ro",
    "chua xac dinh",
    "chua tinh",
    "chua co",
    "chua chac",
    "unknown",
    "n/a",
    "?",
    "-",
}

_VALID_SALES_CHANNELS = {"offline_direct", "online_marketplace", "social_online", "hybrid"}
_VALID_FULFILLMENT_MODES = {"inventory_stock", "preorder", "hybrid_stock_preorder"}
_VALID_DEMAND_EVIDENCE = {
    "preorders_paid",
    "pilot_sales",
    "customer_interviews",
    "foot_traffic_count",
    "estimate_only",
    "none",
}
_VALID_PAYMENT_TERMS = {
    "instant_cash_transfer",
    "cash_on_delivery",
    "marketplace_payout_delay",
    "supplier_prepaid",
}

# Field path -> (section_attr, field_attr, value_kind)
EDITABLE_FIELD_SPECS: Dict[str, Tuple[Optional[str], str, str]] = {
    "product.category": ("product", "category", "str"),
    "product.specific_item": ("product", "specific_item", "str"),
    "product.sku_complexity": ("product", "sku_complexity", "str"),
    "product.is_perishable_or_seasonal": ("product", "is_perishable_or_seasonal", "bool"),
    "target_customer.segment": ("target_customer", "segment", "str"),
    "market_geography.location": ("market_geography", "location", "str"),
    "market_geography.market_scope": ("market_geography", "market_scope", "str"),
    "sourcing.source_channel": ("sourcing", "source_channel", "str"),
    "sourcing.source_type": ("sourcing", "source_type", "str"),
    "sourcing.supplier_name": ("sourcing", "supplier_name", "str"),
    "sourcing.lead_time_days": ("sourcing", "lead_time_days", "float"),
    "sourcing.min_order_quantity": ("sourcing", "min_order_quantity", "float"),
    "sales_channel.primary_channel": ("sales_channel", "primary_channel", "str"),
    "sales_channel.channel_details": ("sales_channel", "channel_details", "str"),
    "sales_channel.marketplace_platform": ("sales_channel", "marketplace_platform", "str"),
    "operations.fulfillment_mode": ("operations", "fulfillment_mode", "str"),
    "operations.payment_terms": ("operations", "payment_terms", "str"),
    "operations.payout_delay_days": ("operations", "payout_delay_days", "float"),
    "operations.restock_cycle_days": ("operations", "restock_cycle_days", "float"),
    "operations.initial_batch_units": ("operations", "initial_batch_units", "float"),
    "resources.capital_vnd": ("resources", "capital_vnd", "float"),
    "resources.weekly_hours": ("resources", "weekly_hours", "float"),
    "resources.monthly_fixed_cost_vnd": ("resources", "monthly_fixed_cost_vnd", "float"),
    "resources.upfront_setup_capex_vnd": ("resources", "upfront_setup_capex_vnd", "float"),
    "resources.max_acceptable_test_loss_vnd": ("resources", "max_acceptable_test_loss_vnd", "float"),
    "resources.trial_batch_units": ("resources", "trial_batch_units", "float"),
    "unit_economics.purchase_cost_per_unit_vnd": ("unit_economics", "purchase_cost_per_unit_vnd", "float"),
    "unit_economics.inbound_shipping_per_unit_vnd": ("unit_economics", "inbound_shipping_per_unit_vnd", "float"),
    "unit_economics.packaging_and_prep_per_unit_vnd": ("unit_economics", "packaging_and_prep_per_unit_vnd", "float"),
    "unit_economics.selling_price_vnd": ("unit_economics", "selling_price_vnd", "float"),
    "unit_economics.selling_fee_pct": ("unit_economics", "selling_fee_pct", "float"),
    "unit_economics.selling_fee_fixed_per_unit_vnd": ("unit_economics", "selling_fee_fixed_per_unit_vnd", "float"),
    "unit_economics.marketing_cost_per_unit_vnd": ("unit_economics", "marketing_cost_per_unit_vnd", "float"),
    "unit_economics.return_or_defect_rate_pct": ("unit_economics", "return_or_defect_rate_pct", "float"),
    "unit_economics.return_handling_cost_per_unit_vnd": ("unit_economics", "return_handling_cost_per_unit_vnd", "float"),
    "unit_economics.unsold_liquidation_recovery_pct": ("unit_economics", "unsold_liquidation_recovery_pct", "float"),
    "demand_evidence.expected_monthly_units": ("demand_evidence", "expected_monthly_units", "float"),
    "demand_evidence.slow_monthly_units": ("demand_evidence", "slow_monthly_units", "float"),
    "demand_evidence.good_monthly_units": ("demand_evidence", "good_monthly_units", "float"),
    "demand_evidence.evidence_type": ("demand_evidence", "evidence_type", "str"),
    "demand_evidence.evidence_summary": ("demand_evidence", "evidence_summary", "str"),
    "is_partnership_or_rental": (None, "is_partnership_or_rental", "bool"),
    "counterparty_name": (None, "counterparty_name", "str"),
}


@lru_cache(maxsize=1)
def load_v2_intake_prompt() -> str:
    return _V2_PROMPT_PATH.read_text(encoding="utf-8")


def get_tracked_field(profile: VentureProfileV2, field_path: str) -> TrackedStr | TrackedFloat | TrackedBool:
    spec = EDITABLE_FIELD_SPECS.get(field_path)
    if spec is None:
        raise ValueError(f"Unknown profile field path: {field_path}")
    section_attr, field_attr, _ = spec
    container = getattr(profile, section_attr) if section_attr else profile
    return getattr(container, field_attr)


def set_tracked_field(
    profile: VentureProfileV2,
    field_path: str,
    *,
    value: Any,
    status: FieldStatus,
    evidence_quote: Optional[str] = None,
    turn_id: Optional[str] = None,
    user_marked_unknown: bool = False,
    note: Optional[str] = None,
) -> None:
    spec = EDITABLE_FIELD_SPECS.get(field_path)
    if spec is None:
        raise ValueError(f"Unknown profile field path: {field_path}")
    section_attr, field_attr, kind = spec
    container = getattr(profile, section_attr) if section_attr else profile
    now_iso = utc_now_iso()

    if value is None or status == "unknown":
        if kind == "str":
            obj: Any = TrackedStr(
                value=None,
                status="unknown",
                evidence_quote=None,
                turn_id=turn_id,
                updated_at=now_iso,
                user_marked_unknown=user_marked_unknown,
                note=note,
            )
        elif kind == "float":
            obj = TrackedFloat(
                value=None,
                status="unknown",
                evidence_quote=None,
                turn_id=turn_id,
                updated_at=now_iso,
                user_marked_unknown=user_marked_unknown,
                note=note,
            )
        else:
            obj = TrackedBool(
                value=None,
                status="unknown",
                evidence_quote=None,
                turn_id=turn_id,
                updated_at=now_iso,
                user_marked_unknown=user_marked_unknown,
                note=note,
            )
        setattr(container, field_attr, obj)
        return

    if kind == "str":
        val_str = _clean_text(str(value))
        if not val_str:
            set_tracked_field(
                profile,
                field_path,
                value=None,
                status="unknown",
                turn_id=turn_id,
                user_marked_unknown=user_marked_unknown,
                note=note,
            )
            return
        setattr(
            container,
            field_attr,
            TrackedStr(
                value=val_str,
                status=status,
                evidence_quote=evidence_quote,
                turn_id=turn_id,
                updated_at=now_iso,
                user_marked_unknown=False,
                note=note,
            ),
        )
    elif kind == "float":
        num = _parse_numeric_input(value, is_currency=field_path.endswith("_vnd"))
        if num is None or num < 0:
            raise ValueError(f"Giá trị số không hợp lệ cho trường '{field_path}'")
        setattr(
            container,
            field_attr,
            TrackedFloat(
                value=num,
                status=status,
                evidence_quote=evidence_quote,
                turn_id=turn_id,
                updated_at=now_iso,
                user_marked_unknown=False,
                note=note,
            ),
        )
    else:
        val_bool = _parse_bool_input(value)
        if val_bool is None:
            raise ValueError(f"Giá trị đúng/sai không hợp lệ cho trường '{field_path}'")
        setattr(
            container,
            field_attr,
            TrackedBool(
                value=val_bool,
                status=status,
                evidence_quote=evidence_quote,
                turn_id=turn_id,
                updated_at=now_iso,
                user_marked_unknown=False,
                note=note,
            ),
        )


def _is_unknown_marker(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        norm = strip_vn_accents(value).strip()
        return not norm or norm in _UNKNOWN_TEXT_MARKERS
    return False


def _parse_numeric_input(value: Any, *, is_currency: bool = False) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        return fval if math.isfinite(fval) and fval >= 0 else None
    if isinstance(value, str):
        if _is_unknown_marker(value):
            return None
        if is_currency:
            parsed_vn = parse_vn_amount_to_vnd(value)
            if parsed_vn is not None:
                return parsed_vn
        cleaned = value.strip().replace("%", "").replace("₫", "").replace("vnd", "").replace("VND", "").strip()
        # Handle Vietnamese thousands separator e.g. "10.000.000" or "75.000"
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", cleaned):
            cleaned = cleaned.replace(".", "")
        else:
            cleaned = cleaned.replace(",", ".")
        try:
            fval = float(cleaned)
            return fval if math.isfinite(fval) and fval >= 0 else None
        except ValueError:
            return None
    return None


def _parse_bool_input(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        norm = strip_vn_accents(value)
        if norm in {"true", "co", "yes", "1", "dung"}:
            return True
        if norm in {"false", "khong", "no", "0", "sai"}:
            return False
    return None


def _quote_in_text(quote: Optional[str], raw_text: str) -> bool:
    if not quote or not raw_text:
        return False
    q_norm = strip_vn_accents(quote)
    t_norm = strip_vn_accents(raw_text)
    if len(q_norm) < 2:
        return False
    if q_norm in t_norm:
        return True
    # Allow minor punctuation/word spacing differences when >= 80% of quote tokens appear in order
    q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", q_norm) if tok]
    if not q_tokens:
        return False
    pos = 0
    matched = 0
    for tok in q_tokens:
        idx = t_norm.find(tok, pos)
        if idx != -1:
            matched += 1
            pos = idx + len(tok)
    return matched == len(q_tokens)


# ---------------------------------------------------------------------------
# Deterministic Scam Screening (Independent of readiness & LLM status)
# ---------------------------------------------------------------------------


def screen_scam_signals_v2(
    idea_text: str,
    *,
    llm_scam_status: Optional[str] = None,
    llm_scheme_type: Optional[str] = None,
    llm_quotes: Optional[List[str]] = None,
    llm_trap_explanation: Optional[str] = None,
    promised_return_pct: Optional[float] = None,
) -> ScamScreeningV2:
    """Deterministic Python anti-scam guardrail separated from business readiness."""
    ascii_text = strip_vn_accents(idea_text)
    quotes: List[str] = []
    for q in llm_quotes or []:
        cleaned = _clean_text(q)
        if cleaned and _quote_in_text(cleaned, idea_text) and cleaned not in quotes:
            quotes.append(cleaned)

    regex_yield_pct, regex_yield_quote = _detect_promised_monthly_yield_pct(ascii_text)
    effective_yield = promised_return_pct if promised_return_pct is not None else regex_yield_pct

    guardrail_overrides: List[str] = []
    status: ScamAlertStatus = "none"
    scheme_type = "NONE"
    trap_explanation = _clean_text(llm_trap_explanation) or None

    # 1. Task / Order Top-Up Scam
    task_match = _match_first_pattern(_TASK_SCAM_PATTERNS, ascii_text)
    if task_match:
        q, reason = task_match
        status = "blocked"
        scheme_type = "SCAM_TASK_CTV"
        guardrail_overrides.append("HARD_RULE_TASK_TOPUP_INVARIANT")
        if q not in quotes:
            quotes.append(q)
        if not trap_explanation:
            trap_explanation = (
                f"{reason}. Mô hình thường hoàn tiền nhỏ 1–2 đơn đầu rồi ép nạp số tiền lớn hơn và khóa rút vốn."
            )

    # 2. Fake Franchise / Guaranteed Income Course
    fake_fc_match = _match_first_pattern(_FAKE_FRANCHISE_COURSE_PATTERNS, ascii_text)
    if fake_fc_match and not task_match:
        q, reason = fake_fc_match
        status = "blocked"
        scheme_type = "SCAM_FAKE_FRANCHISE_COURSE"
        guardrail_overrides.append("HARD_RULE_FAKE_FRANCHISE_COURSE_INVARIANT")
        if q not in quotes:
            quotes.append(q)
        if not trap_explanation:
            trap_explanation = (
                f"{reason}. Không có nhượng quyền hay khóa học hợp pháp nào cam kết hoàn vốn hoặc thu nhập chắc chắn."
            )

    # 3. MLM Pyramid
    mlm_match = _match_first_pattern(_MLM_SCAM_PATTERNS, ascii_text)
    if mlm_match and not task_match:
        q, reason = mlm_match
        status = "blocked"
        scheme_type = "SCAM_MLM_PYRAMID"
        guardrail_overrides.append("HARD_RULE_MLM_PYRAMID_INVARIANT")
        if q not in quotes:
            quotes.append(q)
        if not trap_explanation:
            trap_explanation = (
                f"{reason}. Dòng tiền dựa vào tuyển tuyến dưới đóng gói đại lý thay vì bán cho người tiêu dùng thật."
            )

    # 4. Ponzi / High Guaranteed Yield
    ponzi_match = _match_first_pattern(_PONZI_GUARANTEE_PATTERNS, ascii_text)
    if (effective_yield is not None and effective_yield >= 15.0) or (
        ponzi_match is not None and not task_match and not fake_fc_match
    ):
        status = "blocked"
        scheme_type = "SCAM_PONZI_HIGH_YIELD"
        guardrail_overrides.append("HARD_RULE_HIGH_YIELD_PONZI_INVARIANT")
        if regex_yield_quote and regex_yield_quote not in quotes:
            quotes.append(regex_yield_quote)
        if ponzi_match and ponzi_match[0] not in quotes:
            quotes.append(ponzi_match[0])
        if not trap_explanation:
            rate_note = f" ({effective_yield:.1f}%/tháng)" if effective_yield is not None else ""
            trap_explanation = (
                f"Cam kết lãi cố định bất thường{rate_note} hoặc hứa 'bao lỗ / hoàn vốn 100%' là dấu hiệu điển hình của mô hình Ponzi."
            )

    # 5. Anti-False-Positive for regulated ETF / bank savings
    is_regulated_etf = (
        not guardrail_overrides
        and bool(_LEGIT_ETF_SAVINGS_RE.search(ascii_text))
        and (effective_yield is None or effective_yield < 15.0)
        and "uy thac" not in ascii_text
    )

    # 6. Respect LLM scam signal ONLY when backed by real evidence quotes & not regulated ETF
    if not guardrail_overrides and not is_regulated_etf:
        raw_status = (llm_scam_status or "none").strip().lower()
        raw_scheme = (llm_scheme_type or "NONE").strip().upper()
        if raw_status == "blocked" and raw_scheme in SCAM_LABELS and quotes:
            status = "blocked"
            scheme_type = raw_scheme
        elif raw_status in {"warning", "blocked"} and quotes:
            status = "warning"
            scheme_type = raw_scheme if raw_scheme in SCAM_LABELS else "NONE"
            if not trap_explanation:
                trap_explanation = (
                    "Phát hiện yếu tố cần xác minh kỹ trước khi chuyển tiền hoặc đặt cọc."
                )

    protection_steps: List[str] = []
    if status == "blocked":
        protection_steps = [
            "Không chuyển khoản đặt cọc, phí kích hoạt, tiền nạp đơn hộ hoặc vay app dưới bất kỳ hình thức nào.",
            "Lưu lại toàn bộ tin nhắn, số tài khoản, đường dẫn app/web và rời khỏi các nhóm mời chào.",
            "Nếu đã lỡ chuyển tiền, trình báo cơ quan công an gần nhất và liên hệ ngân hàng để khóa giao dịch nếu còn kịp.",
        ]
    elif status == "warning":
        protection_steps = [
            "Chưa chuyển tiền cọc trước khi xác minh danh tính pháp nhân, hợp đồng và điều kiện hoàn tiền bằng văn bản.",
            "Kiểm tra phản hồi độc lập ngoài nhóm giới thiệu trước khi cam kết vốn.",
        ]

    return ScamScreeningV2(
        status=status,
        scheme_type=scheme_type,
        scheme_label=SCAM_SCHEME_LABELS_VI.get(scheme_type, SCAM_SCHEME_LABELS_VI["NONE"]),
        evidence_quotes=quotes[:5],
        guardrail_overrides=guardrail_overrides,
        trap_mechanism_explanation=trap_explanation,
        protection_steps=protection_steps,
        promised_return_pct_per_month=effective_yield,
    )


# ---------------------------------------------------------------------------
# Deterministic Clause-Aware Vietnamese Extraction (Sourcing vs Sales Channel)
# ---------------------------------------------------------------------------

_SOURCING_CHANNEL_PATTERNS: Tuple[Tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"(?:nhap|mua|lay|order|dat)(?:\s+hang|\s+si|\s+le|\s+[\w\s]{1,28})?\s+(?:tren|tu|o|qua)\s+(tiktok(?:\s*shop)?)", re.IGNORECASE), "TikTok", "online_marketplace"),
    (re.compile(r"(?:nhap|mua|lay|order|dat)(?:\s+hang|\s+si|\s+le|\s+[\w\s]{1,28})?\s+(?:tren|tu|o|qua)\s+(shopee)", re.IGNORECASE), "Shopee", "online_marketplace"),
    (re.compile(r"(?:nhap|mua|lay|order|dat)(?:\s+hang|\s+si|\s+le|\s+[\w\s]{1,28})?\s+(?:tren|tu|o|qua)\s+(lazada)", re.IGNORECASE), "Lazada", "online_marketplace"),
    (re.compile(r"(?:nhap|mua|lay|order|dat)(?:\s+hang|\s+si|\s+le|\s+[\w\s]{1,28})?\s+(?:tren|tu|o|qua)\s+(taobao|1688|tmall|pinduoduo|quang chau)", re.IGNORECASE), "", "wholesale_online"),
    (re.compile(r"(?:nhap|mua|lay)(?:\s+hang|\s+si|\s+le|\s+[\w\s]{1,28})?\s+(?:tu|o|tai)\s+(cho dau moi|cho si|cho lon|ngoai doi|truc tiep|kho si|dai ly|cua hang|xuong(?:\s+\w+)?)", re.IGNORECASE), "", "wholesale_market"),
    (re.compile(r"(?:nguon\s+(?:nhap|hang)|lay\s+si)\s*(?:la|tu|o|tren)?\s*(tiktok|shopee|taobao|1688|cho dau moi|xuong|kho si)", re.IGNORECASE), "", "wholesale_market"),
)

_SALES_OFFLINE_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"ban(?:\s+lai|\s+hang|\s+le)?\s+(?:o\s+|tai\s+)?(?:ngoai doi|truc tiep|offline|tan tay|via he|cho phien|hoi cho|cua hang|tiem|kiot|quay|ktx|ky tuc xa|trong truong|lop hoc|cong truong|gan nha)", re.IGNORECASE),
    re.compile(r"(?:mo\s+quay|mo\s+tiem|ban\s+truc\s+tiep|ban\s+ngoai\s+doi|ban\s+offline)", re.IGNORECASE),
)

_SALES_MARKETPLACE_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"ban(?:\s+lai|\s+hang|\s+le)?(?:\s+[\w\s]{0,20})?\s+(?:tren|qua|o|tai)\s+(tiktok\s*shop|top\s*top|tiktok)\b", re.IGNORECASE), "tiktok_shop"),
    (re.compile(r"ban(?:\s+lai|\s+hang|\s+le)?(?:\s+[\w\s]{0,20})?\s+(?:tren|qua|o|tai)\s+(shopee)\b", re.IGNORECASE), "shopee"),
    (re.compile(r"ban(?:\s+lai|\s+hang|\s+le)?(?:\s+[\w\s]{0,20})?\s+(?:tren|qua|o|tai)\s+(lazada)\b", re.IGNORECASE), "lazada"),
    (re.compile(r"ban(?:\s+lai|\s+hang|\s+le)?\s+(?:tren\s+san|san\s+tmdt)", re.IGNORECASE), ""),
)

_SALES_SOCIAL_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"ban(?:\s+lai|\s+hang|\s+le)?(?:\s+[\w\s]{0,20})?\s+(?:tren|qua|o)\s+(facebook|fb|zalo|instagram|ig|group|nhom|online)\b", re.IGNORECASE),
)

_PREORDER_RE = re.compile(r"\b(?:dat truoc|pre-?order|gom order|gom don|nhan order|lam theo don|khach dat moi lam|khach dat moi nhap)\b", re.IGNORECASE)
_INVENTORY_RE = re.compile(r"\b(?:nhap hang|nhap si|om hang|nhap lo|ton kho|nhap truoc|nhap\s+[a-z0-9])", re.IGNORECASE)

_LEGACY_FNB_RE = re.compile(
    r"\b(?:xe ca phe|xe cafe|ca phe mang di|tra sua|nuoc mia|banh mi|quan an|an sang|pho|bun|xoi|xien ban|photobooth|thue phong cho thue lai|sublease|homestay)\b",
    re.IGNORECASE,
)
_LEGACY_AFFILIATE_RE = re.compile(
    r"\b(?:affiliate|gan gio hang|quay review|xay kenh|booking nhan hang|adsense|lam koc|lam kol)\b",
    re.IGNORECASE,
)
_LEGACY_PASSIVE_RE = re.compile(
    r"\b(?:gop von|chia lai|crypto|coin|bitcoin|btc|eth|futures|forex|trade|trading|binance|etf|vn30|chung chi quy|quy mo|tich san|tiet kiem ngan hang|trai phieu)\b",
    re.IGNORECASE,
)
_LEGACY_TOOL_SKILL_RE = re.compile(
    r"\b(?:may anh|chup ky yeu|mua laptop lam freelance|khoa hoc|hoc nghe|ielts|toeic|chung chi|lam freelance)\b",
    re.IGNORECASE,
)
_OUT_OF_SCOPE_RE = re.compile(
    r"\b(?:mua dat|bat dong san|chung cu|nha pho|co phieu|chung khoan|vn-index|mo cong ty phan mem|saas b2b)\b",
    re.IGNORECASE,
)

_PRODUCT_PHRASE_RE = re.compile(
    r"(?:nhap|ban|kinh doanh|gom|order|buon)\s+(?:dat\s+truoc\s+|pre-?order\s+|si\s+|le\s+|cac\s+loai\s+|mat\s+hang\s+)?([a-z0-9][a-z0-9\s/-]{1,36}?)(?=\s+(?:tren|tu|o|tai|qua|roi|de|ve|gia|von|ban|cho|voi|khoang|tam|nhung|ma|va\s+ban|va\s+nhap)\b|[.,;!?]|$)",
    re.IGNORECASE,
)

_STOP_PRODUCT_PHRASES = {
    "hang",
    "hang hoa",
    "san pham",
    "do",
    "si",
    "le",
    "online",
    "offline",
    "ngoai doi",
    "truc tiep",
    "lai",
    "thu",
    "them",
}


def _find_original_span(raw_text: str, ascii_start: int, ascii_end: int) -> str:
    """Recover approximate original Vietnamese substring for an accent-stripped regex span."""
    # Map each character index in strip_vn_accents(raw_text) back to raw_text tokens safely.
    raw_words = raw_text.strip().split()
    ascii_words = [strip_vn_accents(w) for w in raw_words]
    rebuilt = ""
    word_ranges: List[Tuple[int, int, str]] = []
    for rw, aw in zip(raw_words, ascii_words):
        if not aw:
            continue
        start = len(rebuilt)
        rebuilt += (" " if rebuilt else "") + aw
        if start > 0:
            start += 1
        end = len(rebuilt)
        word_ranges.append((start, end, rw))

    picked = [rw for s, e, rw in word_ranges if e > ascii_start and s < ascii_end]
    return " ".join(picked).strip(" ,.;:!?\"'")


def _detect_business_model_scope(
    ascii_text: str,
    *,
    has_sourcing_or_sales: bool,
    has_product: bool,
) -> Tuple[BusinessModelScope, Optional[str]]:
    # Check physical retail signals first so "nhập đồ chơi ... bán trực tiếp" is retail, not legacy
    has_preorder = bool(_PREORDER_RE.search(ascii_text))
    has_inventory = bool(_INVENTORY_RE.search(ascii_text)) or (has_sourcing_or_sales and has_product)

    # Pure non-retail legacy models (only if NOT clearly describing retail goods resale)
    if _LEGACY_FNB_RE.search(ascii_text):
        return "unsupported_legacy_model", "MICRO_OFFLINE_FNB"
    if _LEGACY_PASSIVE_RE.search(ascii_text) and not (has_sourcing_or_sales and has_product):
        return "unsupported_legacy_model", "PASSIVE_POOL_CRYPTO"
    if _LEGACY_AFFILIATE_RE.search(ascii_text) and not (has_inventory and "nhap" in ascii_text):
        return "unsupported_legacy_model", "CREATOR_AFFILIATE"
    if _LEGACY_TOOL_SKILL_RE.search(ascii_text) and not ("ban" in ascii_text and "nhap" in ascii_text):
        return "unsupported_legacy_model", "TOOL_SKILL_INVEST"
    if _OUT_OF_SCOPE_RE.search(ascii_text):
        return "out_of_scope", None

    if has_preorder and has_inventory and ("ton kho" in ascii_text or "nhap truoc" in ascii_text):
        return "retail_hybrid", None
    if has_preorder:
        return "retail_preorder", None
    if has_inventory or has_sourcing_or_sales or ("ban" in ascii_text and has_product):
        return "retail_inventory", None
    return "unknown", None


def _extract_deterministic_profile(
    idea_text: str,
    *,
    capital_vnd: Optional[float] = None,
    weekly_hours: Optional[float] = None,
    turn_id: str = "turn-1",
) -> VentureProfileV2:
    """Pure-Python deterministic V2 extraction. Never invents unstated fields or fashion fallbacks."""
    profile = build_empty_profile(idea_text)
    ascii_text = strip_vn_accents(idea_text)

    # 1. Sourcing channel (strictly separated from sales channel)
    for pattern, fixed_label, source_type in _SOURCING_CHANNEL_PATTERNS:
        m = pattern.search(ascii_text)
        if m:
            quote = _find_original_span(idea_text, m.start(), m.end()) or m.group(0)
            captured = m.group(1).strip() if m.lastindex else ""
            label = fixed_label or _find_original_span(idea_text, m.start(1), m.end(1)) or captured
            set_tracked_field(
                profile,
                "sourcing.source_channel",
                value=label,
                status="user_stated",
                evidence_quote=quote,
                turn_id=turn_id,
            )
            set_tracked_field(
                profile,
                "sourcing.source_type",
                value=source_type,
                status="system_inferred",
                evidence_quote=quote,
                turn_id=turn_id,
            )
            break

    # 2. Sales channel (strictly separated from sourcing channel)
    offline_match = next((p.search(ascii_text) for p in _SALES_OFFLINE_PATTERNS if p.search(ascii_text)), None)
    marketplace_match: Optional[Tuple[re.Match[str], str]] = None
    for pat, plat in _SALES_MARKETPLACE_PATTERNS:
        m = pat.search(ascii_text)
        if m:
            marketplace_match = (m, plat)
            break
    social_match = next((p.search(ascii_text) for p in _SALES_SOCIAL_PATTERNS if p.search(ascii_text)), None)

    has_offline = offline_match is not None
    has_online = marketplace_match is not None or social_match is not None

    if has_offline and has_online:
        q_off = _find_original_span(idea_text, offline_match.start(), offline_match.end())
        online_m = marketplace_match[0] if marketplace_match else social_match
        assert online_m is not None
        q_on = _find_original_span(idea_text, online_m.start(), online_m.end())
        combined_quote = f"{q_off}; {q_on}"
        set_tracked_field(
            profile,
            "sales_channel.primary_channel",
            value="hybrid",
            status="user_stated",
            evidence_quote=combined_quote,
            turn_id=turn_id,
        )
        set_tracked_field(
            profile,
            "sales_channel.channel_details",
            value=combined_quote,
            status="user_stated",
            evidence_quote=combined_quote,
            turn_id=turn_id,
        )
        if marketplace_match and marketplace_match[1]:
            set_tracked_field(
                profile,
                "sales_channel.marketplace_platform",
                value=marketplace_match[1],
                status="user_stated",
                evidence_quote=q_on,
                turn_id=turn_id,
            )
    elif has_offline:
        assert offline_match is not None
        q_off = _find_original_span(idea_text, offline_match.start(), offline_match.end()) or offline_match.group(0)
        set_tracked_field(
            profile,
            "sales_channel.primary_channel",
            value="offline_direct",
            status="user_stated",
            evidence_quote=q_off,
            turn_id=turn_id,
        )
        set_tracked_field(
            profile,
            "sales_channel.channel_details",
            value=q_off,
            status="user_stated",
            evidence_quote=q_off,
            turn_id=turn_id,
        )
    elif marketplace_match is not None:
        m, plat = marketplace_match
        q_mkt = _find_original_span(idea_text, m.start(), m.end()) or m.group(0)
        set_tracked_field(
            profile,
            "sales_channel.primary_channel",
            value="online_marketplace",
            status="user_stated",
            evidence_quote=q_mkt,
            turn_id=turn_id,
        )
        set_tracked_field(
            profile,
            "sales_channel.channel_details",
            value=q_mkt,
            status="user_stated",
            evidence_quote=q_mkt,
            turn_id=turn_id,
        )
        if plat:
            set_tracked_field(
                profile,
                "sales_channel.marketplace_platform",
                value=plat,
                status="user_stated",
                evidence_quote=q_mkt,
                turn_id=turn_id,
            )
    elif social_match is not None:
        q_soc = _find_original_span(idea_text, social_match.start(), social_match.end()) or social_match.group(0)
        set_tracked_field(
            profile,
            "sales_channel.primary_channel",
            value="social_online",
            status="user_stated",
            evidence_quote=q_soc,
            turn_id=turn_id,
        )
        set_tracked_field(
            profile,
            "sales_channel.channel_details",
            value=q_soc,
            status="user_stated",
            evidence_quote=q_soc,
            turn_id=turn_id,
        )

    # 3. Product phrase (preserve exact user product, even out-of-catalog; never force fashion)
    prod_m = _PRODUCT_PHRASE_RE.search(ascii_text)
    if prod_m:
        cand_ascii = prod_m.group(1).strip()
        if cand_ascii and cand_ascii not in _STOP_PRODUCT_PHRASES and not re.fullmatch(r"\d+(?:[.,]\d+)?\s*(?:k|tr|trieu|cu|dong|vnd)?", cand_ascii):
            orig_prod = _find_original_span(idea_text, prod_m.start(1), prod_m.end(1))
            orig_quote = _find_original_span(idea_text, prod_m.start(), prod_m.end())
            if orig_prod:
                set_tracked_field(
                    profile,
                    "product.category",
                    value=orig_prod,
                    status="user_stated",
                    evidence_quote=orig_quote or orig_prod,
                    turn_id=turn_id,
                )

    # 4. Fulfillment mode
    preorder_m = _PREORDER_RE.search(ascii_text)
    inv_m = _INVENTORY_RE.search(ascii_text)
    if preorder_m and inv_m and ("ton kho" in ascii_text or "nhap truoc" in ascii_text):
        set_tracked_field(
            profile,
            "operations.fulfillment_mode",
            value="hybrid_stock_preorder",
            status="user_stated",
            evidence_quote=_find_original_span(idea_text, preorder_m.start(), preorder_m.end()),
            turn_id=turn_id,
        )
    elif preorder_m:
        set_tracked_field(
            profile,
            "operations.fulfillment_mode",
            value="preorder",
            status="user_stated",
            evidence_quote=_find_original_span(idea_text, preorder_m.start(), preorder_m.end()),
            turn_id=turn_id,
        )
    elif inv_m:
        # "nhập đồ chơi ... rồi bán" implies stocking inventory unless user clarifies preorder
        set_tracked_field(
            profile,
            "operations.fulfillment_mode",
            value="inventory_stock",
            status="system_inferred",
            evidence_quote=_find_original_span(idea_text, inv_m.start(), inv_m.end()),
            turn_id=turn_id,
            note="Suy luận sơ bộ từ việc nhập hàng trước khi bán; bạn có thể đổi sang đặt trước (pre-order) nếu gom đơn.",
        )

    # 5. Explicit numbers stated in text (strictly only when explicitly present!)
    cost_m = re.search(
        r"(?:gia\s+si|gia\s+nhap|gia\s+von|nhap\s+gia|nhap\s+vao)\s*(?:tam|khoang|la)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k|nghin|ngan|dong|vnd)\d*)",
        ascii_text,
    ) or re.search(
        r"(?:nhap|mua\s+si|lay\s+si)\b(?:(?!\bban\b)[^.,;\n]){0,45}?\bgia\s*(?:si\s*|nhap\s*|tam\s*|khoang\s*|la\s*)?(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k|nghin|ngan|dong|vnd)\d*)",
        ascii_text,
    )
    if cost_m:
        val = parse_vn_amount_to_vnd(cost_m.group(1))
        if val is not None:
            set_tracked_field(
                profile,
                "unit_economics.purchase_cost_per_unit_vnd",
                value=val,
                status="user_stated",
                evidence_quote=_find_original_span(idea_text, cost_m.start(), cost_m.end()),
                turn_id=turn_id,
            )

    price_m = re.search(
        r"(?:gia\s+ban|ban\s+ra|ban\s+gia|ra\s+gia|ban\s+lai\s+gia)\s*(?:tam|khoang|la)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k|nghin|ngan|dong|vnd)\d*)",
        ascii_text,
    ) or re.search(
        r"\bban\b(?:(?!\bnhap\b|\bvon\b|\bthue\b|\bcoc\b)[^.,;\n]){0,45}?(?:\bgia\s*(?:tam\s*|khoang\s*|la\s*)?|\s)(\d+(?:[.,]\d+)?\s*(?:k|nghin|ngan|dong|vnd)\d*)(?!\s*/?\s*thang)",
        ascii_text,
    )
    if price_m:
        val = parse_vn_amount_to_vnd(price_m.group(1))
        if val is not None:
            set_tracked_field(
                profile,
                "unit_economics.selling_price_vnd",
                value=val,
                status="user_stated",
                evidence_quote=_find_original_span(idea_text, price_m.start(), price_m.end()),
                turn_id=turn_id,
            )

    cap_m = re.search(
        r"(?:von|co\s+san|bo\s+ra|dau\s+tu)\s*(?:ban\s+dau\s*)?(?:tam|khoang|la)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)",
        ascii_text,
    )
    if cap_m:
        val = parse_vn_amount_to_vnd(cap_m.group(1))
        if val is not None:
            set_tracked_field(
                profile,
                "resources.capital_vnd",
                value=val,
                status="user_stated",
                evidence_quote=_find_original_span(idea_text, cap_m.start(), cap_m.end()),
                turn_id=turn_id,
            )

    units_m = re.search(
        r"(?:du\s+kien\s+ban|ban\s+duoc|ban\s+khoang|ban\s+tam|ban)\s+(\d+)\s*(?:don|sp|san pham|mon|cai|bo|hop|chiec)\s*(?:/|moi\s+)?thang",
        ascii_text,
    )
    if units_m:
        set_tracked_field(
            profile,
            "demand_evidence.expected_monthly_units",
            value=float(units_m.group(1)),
            status="user_stated",
            evidence_quote=_find_original_span(idea_text, units_m.start(), units_m.end()),
            turn_id=turn_id,
        )

    rent_m = re.search(
        r"(?:thue\s+mat\s+bang|thue\s+cho|chi\s+phi\s+co\s+dinh|tien\s+mat\s+bang)\s*(?:tam|khoang|la)?\s*(\d+(?:[.,]\d+)?\s*(?:tr(?:ieu)?|cu|k)\d*)\s*(?:/\s*thang|moi\s+thang|thang)?",
        ascii_text,
    )
    if rent_m:
        val = parse_vn_amount_to_vnd(rent_m.group(1))
        if val is not None:
            set_tracked_field(
                profile,
                "resources.monthly_fixed_cost_vnd",
                value=val,
                status="user_stated",
                evidence_quote=_find_original_span(idea_text, rent_m.start(), rent_m.end()),
                turn_id=turn_id,
            )

    # 6. Structured capital/hours explicitly submitted in form (never guess if omitted!)
    if capital_vnd is not None and math.isfinite(capital_vnd) and capital_vnd >= 0:
        set_tracked_field(
            profile,
            "resources.capital_vnd",
            value=float(capital_vnd),
            status="user_stated",
            evidence_quote=f"Người dùng nhập vốn dự kiến: {int(round(capital_vnd)):,} ₫".replace(",", "."),
            turn_id=turn_id,
        )
    if weekly_hours is not None and math.isfinite(weekly_hours) and weekly_hours >= 0:
        set_tracked_field(
            profile,
            "resources.weekly_hours",
            value=float(weekly_hours),
            status="user_stated",
            evidence_quote=f"Người dùng nhập quỹ thời gian: {weekly_hours:g} giờ/tuần",
            turn_id=turn_id,
        )

    # 7. Partnership/rental flag
    part_m = _PARTNERSHIP_RENTAL_RE.search(ascii_text)
    if part_m:
        set_tracked_field(
            profile,
            "is_partnership_or_rental",
            value=True,
            status="user_stated",
            evidence_quote=_find_original_span(idea_text, part_m.start(), part_m.end()),
            turn_id=turn_id,
        )

    # 8. Business model scope
    has_sourcing_or_sales = (
        profile.sourcing.source_channel.value is not None
        or profile.sales_channel.primary_channel.value is not None
    )
    has_product = profile.product.category.value is not None
    scope, legacy_hint = _detect_business_model_scope(
        ascii_text,
        has_sourcing_or_sales=has_sourcing_or_sales,
        has_product=has_product,
    )
    profile.business_model_scope = scope
    profile.legacy_archetype_hint = legacy_hint
    profile.clarification_history.append(
        ClarificationTurn(
            turn_id=turn_id,
            timestamp=utc_now_iso(),
            source="initial_intake",
            changed_fields=_list_known_field_paths(profile),
            summary="Trích xuất hồ sơ ban đầu từ mô tả người dùng.",
        )
    )
    profile.contradictions = detect_profile_contradictions(profile)
    return profile


def _list_known_field_paths(profile: VentureProfileV2) -> List[str]:
    known: List[str] = []
    for path in EDITABLE_FIELD_SPECS:
        field_obj = get_tracked_field(profile, path)
        if field_obj.value is not None and field_obj.status != "unknown":
            known.append(path)
    return known


# ---------------------------------------------------------------------------
# LLM V2 Output Validation & Anti-Hallucination Grounding
# ---------------------------------------------------------------------------

_FORBIDDEN_UNSTATED_INFERENCES: Dict[str, Tuple[str, ...]] = {
    "target_customer.segment": ("tre em", "hoc sinh", "phu huynh", "sinh vien", "gioi tre"),
    "market_geography.location": ("cong truong", "truong hoc", "ktx", "ky tuc xa", "cho dem", "ha noi", "tp hcm", "sai gon"),
}


def merge_and_verify_llm_v2_output(
    raw_llm_json: Dict[str, Any],
    idea_text: str,
    *,
    capital_vnd: Optional[float] = None,
    weekly_hours: Optional[float] = None,
    turn_id: str = "turn-1",
) -> Tuple[VentureProfileV2, ScamScreeningV2]:
    """Verify every LLM-extracted field against evidence quotes in `idea_text` and merge with deterministic rules."""
    det_profile = _extract_deterministic_profile(
        idea_text,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        turn_id=turn_id,
    )
    ascii_text = strip_vn_accents(idea_text)

    raw_fields = raw_llm_json.get("fields")
    if not isinstance(raw_fields, dict):
        raw_fields = {}

    for field_path, (_, _, kind) in EDITABLE_FIELD_SPECS.items():
        # Never overwrite form-submitted capital/hours with LLM guesswork
        if field_path == "resources.capital_vnd" and capital_vnd is not None:
            continue
        if field_path == "resources.weekly_hours" and weekly_hours is not None:
            continue

        entry = raw_fields.get(field_path)
        if not isinstance(entry, dict):
            continue
        val = entry.get("value")
        quote = _clean_text(entry.get("evidence_quote"))
        if val is None or _is_unknown_marker(val):
            continue

        # CRITICAL: Verify evidence_quote actually exists in the user's original text!
        if not _quote_in_text(quote, idea_text):
            continue

        # Anti-hallucination guard for target_customer & location
        if field_path in _FORBIDDEN_UNSTATED_INFERENCES and isinstance(val, str):
            val_ascii = strip_vn_accents(val)
            # Every meaningful token of target/location or the quote itself must appear in text
            if val_ascii and val_ascii not in ascii_text and not any(
                tok in ascii_text for tok in val_ascii.split() if len(tok) >= 3
            ):
                continue

        # CRITICAL: Prevent sourcing-channel bleed into sales_channel.marketplace_platform!
        if field_path == "sales_channel.marketplace_platform":
            if det_profile.sales_channel.primary_channel.value == "offline_direct":
                # Deterministic clause parser confirmed offline direct selling -> NEVER attach marketplace platform!
                continue
            quote_ascii = strip_vn_accents(quote)
            if any(w in quote_ascii for w in ("nhap", "mua si", "lay si", "lay hang")) and "ban" not in quote_ascii:
                continue

        if field_path == "sales_channel.primary_channel":
            norm_val = str(val).strip().lower()
            if norm_val not in _VALID_SALES_CHANNELS:
                continue
            # Do not let LLM override clear deterministic offline_direct with online_marketplace just because TikTok is mentioned as sourcing
            if (
                det_profile.sales_channel.primary_channel.value == "offline_direct"
                and norm_val == "online_marketplace"
                and det_profile.sourcing.source_channel.value is not None
            ):
                continue
            val = norm_val

        if field_path == "operations.fulfillment_mode":
            norm_val = str(val).strip().lower()
            if norm_val not in _VALID_FULFILLMENT_MODES:
                continue
            val = norm_val

        if field_path == "counterparty_name":
            cleaned_cp = _clean_counterparty_name(val)
            if not cleaned_cp:
                continue
            val = cleaned_cp

        # For numeric fields, verify at least one digit appears in the evidence quote
        if kind == "float":
            if not re.search(r"\d", quote):
                continue

        existing = get_tracked_field(det_profile, field_path)
        # Keep deterministic user_stated fields for sourcing/sales if already grounded cleanly; fill unknowns or enrich
        if existing.status == "unknown" or existing.status == "system_inferred":
            try:
                set_tracked_field(
                    det_profile,
                    field_path,
                    value=val,
                    status="user_stated",
                    evidence_quote=quote,
                    turn_id=turn_id,
                )
            except ValueError:
                continue

    # Scope resolution: only accept LLM scope if deterministic didn't already identify a clear scope
    raw_scope = str(raw_llm_json.get("business_model_scope") or "").strip().lower()
    valid_scopes = {
        "retail_inventory",
        "retail_preorder",
        "retail_hybrid",
        "unsupported_legacy_model",
        "out_of_scope",
        "unknown",
    }
    if det_profile.business_model_scope == "unknown" and raw_scope in valid_scopes:
        det_profile.business_model_scope = raw_scope  # type: ignore[assignment]
        raw_hint = raw_llm_json.get("legacy_archetype_hint")
        if isinstance(raw_hint, str) and raw_hint in {
            "MICRO_OFFLINE_FNB",
            "CREATOR_AFFILIATE",
            "PASSIVE_POOL_CRYPTO",
            "TOOL_SKILL_INVEST",
        }:
            det_profile.legacy_archetype_hint = raw_hint

    det_profile.contradictions = detect_profile_contradictions(det_profile)
    if det_profile.clarification_history:
        det_profile.clarification_history[-1].changed_fields = _list_known_field_paths(det_profile)

    scam = screen_scam_signals_v2(
        idea_text,
        llm_scam_status=str(raw_llm_json.get("scam_alert_status") or "none"),
        llm_scheme_type=str(raw_llm_json.get("scam_scheme_type") or "NONE"),
        llm_quotes=raw_llm_json.get("scam_evidence_quotes")
        if isinstance(raw_llm_json.get("scam_evidence_quotes"), list)
        else [],
        llm_trap_explanation=raw_llm_json.get("trap_mechanism_explanation")
        if isinstance(raw_llm_json.get("trap_mechanism_explanation"), str)
        else None,
    )
    return det_profile, scam


async def run_v2_structured_intake(
    idea_text: str,
    *,
    capital_vnd: Optional[float] = None,
    weekly_hours: Optional[float] = None,
    llm_client: Optional[VentureIntakeLLMClient] = None,
    turn_id: str = "turn-1",
) -> Tuple[VentureProfileV2, ScamScreeningV2, RequestStatus, Optional[str], str, Optional[str]]:
    """Run V2 initial intake via existing LLM client (no new providers), degrading honestly on error."""
    client = llm_client if llm_client is not None else VentureIntakeLLMClient()
    system_prompt = load_v2_intake_prompt()
    user_payload = {
        "idea_text": idea_text.strip(),
        "capital_vnd": round(float(capital_vnd)) if capital_vnd is not None else None,
        "weekly_hours": round(float(weekly_hours), 1) if weekly_hours is not None else None,
    }
    user_content = (
        "Bóc tách hồ sơ phương án V2 từ đầu vào sau (KHÔNG suy diễn thông tin không có trong câu gốc):\n"
        + json.dumps(user_payload, ensure_ascii=False)
    )

    parsed: Optional[Dict[str, Any]] = None
    intake_source = "deterministic_v2_fallback"
    intake_model: Optional[str] = None
    had_invalid_json = False
    errors: List[str] = []

    if client.openai_api_key:
        try:
            parsed = await client._post_chat_json(
                url=client.primary_api_url,
                api_key=client.openai_api_key,
                model=client.primary_model,
                system_prompt=system_prompt,
                user_content=user_content,
                timeout=client.primary_timeout,
                reasoning_effort=client.primary_reasoning_effort,
            )
            intake_source = "llm_primary_gpt"
            intake_model = client.primary_model
        except ValueError as exc:
            had_invalid_json = True
            errors.append(f"primary_invalid_json: {exc}")
            logger.warning("V2 intake primary LLM returned invalid JSON: %s", exc)
        except Exception as exc:
            errors.append(f"primary_error: {exc!r}")
            logger.warning("V2 intake primary LLM failed: %r", exc)

    if parsed is None and client.deepseek_api_key:
        try:
            parsed = await client._post_chat_json(
                url=client.fallback_api_url,
                api_key=client.deepseek_api_key,
                model=client.fallback_model,
                system_prompt=system_prompt,
                user_content=user_content,
                timeout=client.fallback_timeout,
                reasoning_effort=None,
            )
            intake_source = "llm_fallback_deepseek"
            intake_model = client.fallback_model
        except ValueError as exc:
            had_invalid_json = True
            errors.append(f"fallback_invalid_json: {exc}")
            logger.warning("V2 intake fallback LLM returned invalid JSON: %s", exc)
        except Exception as exc:
            errors.append(f"fallback_error: {exc!r}")
            logger.warning("V2 intake fallback LLM failed: %r", exc)

    if isinstance(parsed, dict) and (
        "fields" in parsed or "business_model_scope" in parsed
    ):
        profile, scam = merge_and_verify_llm_v2_output(
            parsed,
            idea_text=idea_text,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
            turn_id=turn_id,
        )
        return profile, scam, "ok", None, intake_source, intake_model

    if parsed is not None:
        had_invalid_json = True

    # Honest degraded mode — NEVER fall back to fashion benchmark!
    profile = _extract_deterministic_profile(
        idea_text=idea_text,
        capital_vnd=capital_vnd,
        weekly_hours=weekly_hours,
        turn_id=turn_id,
    )
    scam = screen_scam_signals_v2(idea_text)
    if had_invalid_json:
        req_status: RequestStatus = "degraded_invalid_llm_output"
        req_msg = (
            "Phản hồi từ mô hình ngôn ngữ không đúng định dạng chuẩn. "
            "Hệ thống đã tách các thông tin rõ ràng bằng quy tắc xác định; bạn có thể kiểm tra và điền bổ sung trực tiếp bên dưới."
        )
    else:
        req_status = "degraded_llm_unavailable"
        req_msg = (
            "Dịch vụ ngôn ngữ tạm thời gián đoạn hoặc quá thời gian chờ. "
            "Hệ thống đang chạy ở chế độ trích xuất cấu trúc hạn chế (không tự điền số liệu ngành khác); bạn có thể sửa hoặc điền tiếp các trường bên dưới."
        )
    return profile, scam, req_status, req_msg, "deterministic_v2_fallback", None


# ---------------------------------------------------------------------------
# Contradiction Detection & Profile Updates
# ---------------------------------------------------------------------------


def detect_profile_contradictions(profile: VentureProfileV2) -> List[ProfileContradiction]:
    """Detect logical/financial contradictions whenever profile is built or edited."""
    issues: List[ProfileContradiction] = []

    purchase = profile.unit_economics.purchase_cost_per_unit_vnd.value
    inbound = profile.unit_economics.inbound_shipping_per_unit_vnd.value or 0.0
    packaging = profile.unit_economics.packaging_and_prep_per_unit_vnd.value or 0.0
    price = profile.unit_economics.selling_price_vnd.value

    if purchase is not None and price is not None and price <= purchase + inbound + packaging:
        issues.append(
            ProfileContradiction(
                code="PRICE_NOT_ABOVE_LANDED_COST",
                severity="warning",
                fields=["unit_economics.selling_price_vnd", "unit_economics.purchase_cost_per_unit_vnd"],
                message=(
                    f"Giá bán dự kiến ({int(round(price)):,} ₫) không cao hơn giá vốn đưa hàng về "
                    f"({int(round(purchase + inbound + packaging)):,} ₫/đơn)."
                ).replace(",", "."),
                resolution_hint="Kiểm tra lại đơn vị tính (1 cái vs 1 bộ/lô) hoặc điều chỉnh giá bán / giá nhập.",
            )
        )

    channel = profile.sales_channel.primary_channel.value
    fee_pct = profile.unit_economics.selling_fee_pct.value
    platform = profile.sales_channel.marketplace_platform.value
    if channel == "offline_direct" and platform:
        issues.append(
            ProfileContradiction(
                code="OFFLINE_CHANNEL_WITH_MARKETPLACE_PLATFORM",
                severity="warning",
                fields=["sales_channel.primary_channel", "sales_channel.marketplace_platform"],
                message=f"Bạn đang chọn kênh bán trực tiếp (offline) nhưng vẫn điền sàn '{platform}'.",
                resolution_hint="Nếu bạn chỉ nhập hàng trên sàn rồi bán ngoài đời, hãy xóa tên sàn bán; nếu bán cả 2 kênh, hãy chọn 'Kết hợp (Hybrid)'.",
            )
        )
    if channel == "offline_direct" and fee_pct is not None and fee_pct > 0:
        issues.append(
            ProfileContradiction(
                code="OFFLINE_CHANNEL_WITH_PERCENT_FEE",
                severity="warning",
                fields=["sales_channel.primary_channel", "unit_economics.selling_fee_pct"],
                message=f"Bạn đang chọn bán trực tiếp ngoài đời nhưng có phí bán hàng {fee_pct:g}% doanh thu.",
                resolution_hint="Xác nhận đây là chiết khấu/hoa hồng thực tế khi bán trực tiếp, hay chỉnh về 0% nếu không mất phí sàn.",
            )
        )

    if channel == "hybrid":
        if profile.sales_channel.channel_mix:
            total_share = sum(item.revenue_share_pct for item in profile.sales_channel.channel_mix)
            if abs(total_share - 100.0) > 0.5:
                issues.append(
                    ProfileContradiction(
                        code="HYBRID_CHANNEL_MIX_SUM_INVALID",
                        severity="blocking",
                        fields=["sales_channel.channel_mix"],
                        message=f"Tổng tỷ trọng các kênh bán kết hợp hiện là {total_share:.1f}%, chưa bằng 100%.",
                        resolution_hint="Điều chỉnh tỷ trọng từng kênh sao cho tổng đúng 100%.",
                    )
                )

    capital = profile.resources.capital_vnd.value
    capex = profile.resources.upfront_setup_capex_vnd.value
    init_batch = profile.operations.initial_batch_units.value
    landed = (purchase + inbound + packaging) if purchase is not None else None
    if capital is not None and capex is not None and capex > capital:
        issues.append(
            ProfileContradiction(
                code="CAPEX_EXCEEDS_CAPITAL",
                severity="warning",
                fields=["resources.capital_vnd", "resources.upfront_setup_capex_vnd"],
                message=(
                    f"Chi phí đầu tư ban đầu ({int(round(capex)):,} ₫) lớn hơn tổng vốn hiện có ({int(round(capital)):,} ₫)."
                ).replace(",", "."),
                resolution_hint="Giảm chi phí đầu tư ban đầu hoặc kiểm tra lại tổng vốn bạn dự kiến bỏ ra.",
            )
        )
    if capital is not None and landed is not None and init_batch is not None:
        needed = init_batch * landed + (capex or 0.0)
        if needed > capital:
            issues.append(
                ProfileContradiction(
                    code="INITIAL_BATCH_EXCEEDS_CAPITAL",
                    severity="warning",
                    fields=["operations.initial_batch_units", "resources.capital_vnd"],
                    message=(
                        f"Lô nhập đầu ({int(round(init_batch))} đơn × {int(round(landed)):,} ₫ + đầu tư ban đầu) cần "
                        f"{int(round(needed)):,} ₫, vượt quá vốn {int(round(capital)):,} ₫."
                    ).replace(",", "."),
                    resolution_hint="Giảm số lượng lô nhập đầu tiên để còn đệm tiền mặt xoay vòng.",
                )
            )

    if profile.operations.fulfillment_mode.value == "preorder" and init_batch is not None and init_batch > 0:
        issues.append(
            ProfileContradiction(
                code="PREORDER_WITH_INITIAL_STOCK",
                severity="warning",
                fields=["operations.fulfillment_mode", "operations.initial_batch_units"],
                message="Bạn chọn mô hình đặt trước (pre-order) nhưng vẫn nhập số lượng tồn kho lô đầu > 0.",
                resolution_hint="Nếu có ôm sẵn một phần hàng và nhận đặt trước phần còn lại, hãy chọn 'Kết hợp tồn kho & đặt trước'.",
            )
        )

    slow_u = profile.demand_evidence.slow_monthly_units.value
    base_u = profile.demand_evidence.expected_monthly_units.value
    good_u = profile.demand_evidence.good_monthly_units.value
    if slow_u is not None and base_u is not None and slow_u > base_u:
        issues.append(
            ProfileContradiction(
                code="SLOW_EXCEEDS_BASE_DEMAND",
                severity="blocking",
                fields=["demand_evidence.slow_monthly_units", "demand_evidence.expected_monthly_units"],
                message=f"Sản lượng kịch bản bán chậm ({slow_u:g}) đang lớn hơn mức cơ sở ({base_u:g}).",
                resolution_hint="Đảm bảo: Bán chậm <= Cơ sở <= Bán tốt.",
            )
        )
    if base_u is not None and good_u is not None and base_u > good_u:
        issues.append(
            ProfileContradiction(
                code="BASE_EXCEEDS_GOOD_DEMAND",
                severity="blocking",
                fields=["demand_evidence.expected_monthly_units", "demand_evidence.good_monthly_units"],
                message=f"Sản lượng kịch bản cơ sở ({base_u:g}) đang lớn hơn mức bán tốt ({good_u:g}).",
                resolution_hint="Đảm bảo: Bán chậm <= Cơ sở <= Bán tốt.",
            )
        )

    return issues


def apply_profile_updates(
    profile: VentureProfileV2,
    *,
    answers: Optional[List[ClarificationAnswerInput]] = None,
    channel_mix: Optional[List[ChannelMixItem]] = None,
    business_model_scope: Optional[BusinessModelScope] = None,
    source: str = "clarification_answer",
) -> Tuple[VentureProfileV2, List[str]]:
    """Apply structured answers/edits cleanly while preserving unrelated fields and incrementing revision."""
    updated = copy.deepcopy(profile)
    turn_id = f"turn-{updated.revision + 1}-{uuid4().hex[:6]}"
    changed: List[str] = []

    for ans in answers or []:
        path = ans.field_path.strip()
        if path not in EDITABLE_FIELD_SPECS:
            raise ValueError(f"Trường không hợp lệ: '{path}'")

        if ans.is_unknown or _is_unknown_marker(ans.value):
            set_tracked_field(
                updated,
                path,
                value=None,
                status="unknown",
                turn_id=turn_id,
                user_marked_unknown=True,
                note=ans.note or "Người dùng chọn 'Chưa biết' — không tự quy đổi về 0 hay số mặc định.",
            )
            changed.append(path)
            continue

        # Domain value validation for enum-like string fields
        val = ans.value
        if path == "sales_channel.primary_channel":
            norm_v = str(val).strip().lower()
            if norm_v not in _VALID_SALES_CHANNELS:
                raise ValueError("Kênh bán phải thuộc: offline_direct, online_marketplace, social_online, hybrid")
            val = norm_v
            # Clear stale marketplace platform if user explicitly switched to offline_direct
            if norm_v == "offline_direct" and updated.sales_channel.marketplace_platform.status == "system_inferred":
                set_tracked_field(updated, "sales_channel.marketplace_platform", value=None, status="unknown", turn_id=turn_id)
        elif path == "operations.fulfillment_mode":
            norm_v = str(val).strip().lower()
            if norm_v not in _VALID_FULFILLMENT_MODES:
                raise ValueError("Cách vận hành phải thuộc: inventory_stock, preorder, hybrid_stock_preorder")
            val = norm_v
            if updated.business_model_scope in {"retail_inventory", "retail_preorder", "retail_hybrid", "unknown"}:
                updated.business_model_scope = (
                    "retail_preorder"
                    if norm_v == "preorder"
                    else ("retail_hybrid" if norm_v == "hybrid_stock_preorder" else "retail_inventory")
                )
        elif path == "demand_evidence.evidence_type":
            norm_v = str(val).strip().lower()
            if norm_v not in _VALID_DEMAND_EVIDENCE:
                raise ValueError("Loại bằng chứng nhu cầu không hợp lệ")
            val = norm_v
        elif path == "operations.payment_terms":
            norm_v = str(val).strip().lower()
            if norm_v not in _VALID_PAYMENT_TERMS:
                raise ValueError("Điều khoản thanh toán không hợp lệ")
            val = norm_v

        set_tracked_field(
            updated,
            path,
            value=val,
            status="user_confirmed",
            evidence_quote=f"Người dùng xác nhận ({turn_id}): {val}",
            turn_id=turn_id,
            note=ans.note,
        )
        changed.append(path)

    if channel_mix is not None:
        updated.sales_channel.channel_mix = copy.deepcopy(channel_mix)
        changed.append("sales_channel.channel_mix")
        if len(channel_mix) >= 2 and updated.sales_channel.primary_channel.value != "hybrid":
            set_tracked_field(
                updated,
                "sales_channel.primary_channel",
                value="hybrid",
                status="user_confirmed",
                evidence_quote="Người dùng khai báo phân bổ nhiều kênh bán",
                turn_id=turn_id,
            )
            changed.append("sales_channel.primary_channel")

    if business_model_scope is not None and business_model_scope != updated.business_model_scope:
        updated.business_model_scope = business_model_scope
        if business_model_scope in {"retail_inventory", "retail_preorder", "retail_hybrid"}:
            updated.legacy_archetype_hint = None
        changed.append("business_model_scope")

    # Auto-promote scope from unknown to retail if user supplied retail unit/channel info
    if updated.business_model_scope == "unknown":
        if (
            updated.sales_channel.primary_channel.value is not None
            or updated.unit_economics.purchase_cost_per_unit_vnd.value is not None
            or updated.unit_economics.selling_price_vnd.value is not None
        ):
            fm = updated.operations.fulfillment_mode.value
            updated.business_model_scope = (
                "retail_preorder"
                if fm == "preorder"
                else ("retail_hybrid" if fm == "hybrid_stock_preorder" else "retail_inventory")
            )

    if changed:
        updated.revision += 1
        updated.clarification_history.append(
            ClarificationTurn(
                turn_id=turn_id,
                timestamp=utc_now_iso(),
                source="profile_edit" if source == "profile_edit" else "clarification_answer",
                changed_fields=list(dict.fromkeys(changed)),
                summary=f"Cập nhật {len(set(changed))} trường thông tin (phiên bản hồ sơ #{updated.revision}).",
            )
        )

    updated.contradictions = detect_profile_contradictions(updated)
    return updated, list(dict.fromkeys(changed))


# ---------------------------------------------------------------------------
# Priority Clarification Question Generator (2-3 questions/turn)
# ---------------------------------------------------------------------------


def generate_clarification_questions(
    profile: VentureProfileV2,
    *,
    scam_status: ScamAlertStatus = "none",
    max_questions: int = 3,
    conflict_parameters: Optional[List[str]] = None,
) -> List[ClarificationQuestion]:
    """Generate 2-3 highest-impact clarification questions without nagging user-marked-unknown fields."""
    if scam_status == "blocked":
        return []
    if profile.business_model_scope in {"unsupported_legacy_model", "out_of_scope"}:
        return []

    candidates: List[ClarificationQuestion] = []

    def is_missing(path: str, *, respect_marked_unknown: bool = True) -> bool:
        f = get_tracked_field(profile, path)
        if f.value is not None and f.status != "unknown":
            return False
        if respect_marked_unknown and f.user_marked_unknown:
            return False
        return True

    # Priority 1: Sales channel (crucial so fees are never misapplied)
    if is_missing("sales_channel.primary_channel", respect_marked_unknown=False):
        candidates.append(
            ClarificationQuestion(
                question_id="q_sales_channel",
                field_path="sales_channel.primary_channel",
                label="Kênh bán hàng chính",
                prompt="Bạn dự định bán hàng trực tiếp ngoài đời, qua sàn TMĐT hay kết hợp cả hai?",
                input_type="select",
                options=[
                    ClarificationOption(value="offline_direct", label="Bán trực tiếp ngoài đời (không qua sàn)"),
                    ClarificationOption(value="online_marketplace", label="Bán trên sàn TMĐT (Shopee / TikTok Shop / Lazada)"),
                    ClarificationOption(value="social_online", label="Bán qua mạng xã hội / nhóm chat (Facebook / Zalo)"),
                    ClarificationOption(value="hybrid", label="Kết hợp cả trực tiếp và online/sàn"),
                ],
                allow_unknown=True,
                priority=1,
                impact_reason="Quyết định việc có phát sinh phí sàn, phí ship và tỷ lệ hoàn đơn hay không.",
            )
        )

    # Priority 1: Marketplace platform if selling on marketplace
    if (
        profile.sales_channel.primary_channel.value in {"online_marketplace", "hybrid"}
        and is_missing("sales_channel.marketplace_platform")
    ):
        candidates.append(
            ClarificationQuestion(
                question_id="q_marketplace_platform",
                field_path="sales_channel.marketplace_platform",
                label="Sàn TMĐT dự kiến bán",
                prompt="Nếu có bán trên sàn, bạn định bán trên sàn nào?",
                input_type="select",
                options=[
                    ClarificationOption(value="shopee", label="Shopee"),
                    ClarificationOption(value="tiktok_shop", label="TikTok Shop"),
                    ClarificationOption(value="lazada", label="Lazada"),
                    ClarificationOption(value="other", label="Sàn khác"),
                ],
                allow_unknown=True,
                priority=1,
                impact_reason="Mỗi sàn có biểu phí và thời gian giữ tiền (payout) khác nhau.",
            )
        )

    # Priority 1: Unit purchase cost & selling price (minimum needed for unit economics!)
    if is_missing("unit_economics.purchase_cost_per_unit_vnd"):
        prod_name = profile.product.category.value or "sản phẩm"
        candidates.append(
            ClarificationQuestion(
                question_id="q_purchase_cost",
                field_path="unit_economics.purchase_cost_per_unit_vnd",
                label="Giá nhập dự kiến mỗi sản phẩm",
                prompt=f"Giá nhập dự kiến cho 1 đơn vị {prod_name} là bao nhiêu (chưa cần chính xác tuyệt đối)?",
                input_type="currency_vnd",
                unit="₫/sản phẩm",
                allow_unknown=True,
                priority=1,
                impact_reason="Cần có giá nhập để tính lãi đóng góp trên từng đơn và vốn nhập lô hàng.",
                placeholder="VD: 45.000",
            )
        )

    if is_missing("unit_economics.selling_price_vnd"):
        prod_name = profile.product.category.value or "sản phẩm"
        candidates.append(
            ClarificationQuestion(
                question_id="q_selling_price",
                field_path="unit_economics.selling_price_vnd",
                label="Giá bán dự kiến mỗi sản phẩm",
                prompt=f"Bạn dự kiến bán 1 đơn vị {prod_name} với giá bao nhiêu?",
                input_type="currency_vnd",
                unit="₫/sản phẩm",
                allow_unknown=True,
                priority=1,
                impact_reason="Cần giá bán để tính lãi đóng góp mỗi đơn và ngưỡng hòa vốn.",
                placeholder="VD: 85.000",
            )
        )

    # Priority 2: Scenario-unlocking financial inputs once unit economics prices are provided,
    # or product specifics on Turn 1 alongside price/cost.
    has_unit_prices = (
        profile.unit_economics.purchase_cost_per_unit_vnd.value is not None
        and profile.unit_economics.selling_price_vnd.value is not None
    )
    scenario_prio = 2 if has_unit_prices else 3
    context_prio = 3 if has_unit_prices else 2

    if is_missing("product.specific_item") and profile.product.category.value:
        candidates.append(
            ClarificationQuestion(
                question_id="q_specific_item",
                field_path="product.specific_item",
                label="Loại sản phẩm cụ thể",
                prompt=f"Cụ thể bạn định bán loại '{profile.product.category.value}' nào (VD: đồ chơi lắp ráp, gấu bông, blindbox...)?",
                input_type="text",
                allow_unknown=True,
                priority=context_prio,
                impact_reason="Ảnh hưởng trực tiếp đến mức giá chấp nhận được, tỷ lệ hàng lỗi và tính theo trào lưu.",
                placeholder="VD: Đồ chơi lắp ráp mini / blindbox",
            )
        )

    if is_missing("target_customer.segment") or is_missing("market_geography.location"):
        if is_missing("target_customer.segment"):
            candidates.append(
                ClarificationQuestion(
                    question_id="q_target_customer",
                    field_path="target_customer.segment",
                    label="Người mua mục tiêu",
                    prompt="Ai là người trực tiếp trả tiền mua hàng của bạn?",
                    input_type="text",
                    allow_unknown=True,
                    priority=context_prio,
                    impact_reason="Người mua khác nhau sẽ quyết định mức giá bán và cách tiếp cận khách.",
                    placeholder="VD: Sinh viên cùng trường, phụ huynh có con nhỏ, người sưu tầm...",
                )
            )
        if is_missing("market_geography.location"):
            candidates.append(
                ClarificationQuestion(
                    question_id="q_location",
                    field_path="market_geography.location",
                    label="Địa điểm hoặc khu vực bán",
                    prompt="Bạn dự định bán ở khu vực / địa điểm cụ thể nào?",
                    input_type="text",
                    allow_unknown=True,
                    priority=context_prio,
                    impact_reason="Địa điểm quyết định chi phí chỗ bán, lưu lượng khách và khả năng bán trực tiếp.",
                    placeholder="VD: Chợ phiên cuối tuần quận 1, trong KTX, hội chợ trường...",
                )
            )

    # Variable fees (if conflicting reference or online without fee), fixed costs, capital & volume
    if (
        conflict_parameters
        and "selling_fee_pct" in conflict_parameters
        and is_missing("unit_economics.selling_fee_pct")
    ):
        candidates.append(
            ClarificationQuestion(
                question_id="q_selling_fee_pct",
                field_path="unit_economics.selling_fee_pct",
                label="Tỷ lệ phí bán hàng biến đổi (%)",
                prompt="Các nguồn tham chiếu phí sàn đang chênh nhau; bạn dự kiến mức phí bán hàng bao nhiêu % doanh thu?",
                input_type="percentage",
                unit="%",
                allow_unknown=True,
                priority=1,
                impact_reason="Phí bán hàng theo % trừ thẳng vào lãi đóng góp mỗi đơn.",
                placeholder="VD: 10",
            )
        )

    if is_missing("demand_evidence.expected_monthly_units"):
        candidates.append(
            ClarificationQuestion(
                question_id="q_expected_monthly_units",
                field_path="demand_evidence.expected_monthly_units",
                label="Sản lượng bán dự kiến mỗi tháng",
                prompt="Theo quan sát hoặc thử nghiệm của bạn, mỗi tháng ước tính bán được khoảng bao nhiêu sản phẩm?",
                input_type="number",
                unit="sản phẩm/tháng",
                allow_unknown=True,
                priority=scenario_prio,
                impact_reason="Không có ước lượng lượng bán thì chỉ tính được lãi từng đơn, chưa đủ căn cứ dựng kịch bản tháng.",
                placeholder="VD: 40",
            )
        )

    if is_missing("resources.monthly_fixed_cost_vnd"):
        candidates.append(
            ClarificationQuestion(
                question_id="q_monthly_fixed_cost",
                field_path="resources.monthly_fixed_cost_vnd",
                label="Chi phí cố định hàng tháng",
                prompt="Mỗi tháng bạn có tốn chi phí cố định nào không (thuê chỗ, gửi đồ, đi lại, công cụ)? Nhập 0 nếu chắc chắn bằng 0.",
                input_type="currency_vnd",
                unit="₫/tháng",
                allow_unknown=True,
                priority=scenario_prio,
                impact_reason="Cần chi phí cố định để tính số đơn hòa vốn hàng tháng và dòng tiền theo kỳ.",
                placeholder="VD: 500.000 hoặc 0",
            )
        )

    if is_missing("resources.capital_vnd"):
        candidates.append(
            ClarificationQuestion(
                question_id="q_capital",
                field_path="resources.capital_vnd",
                label="Tổng vốn dự kiến bỏ ra",
                prompt="Tổng số tiền bạn định dành cho phương án này (nhập hàng + chi phí chuẩn bị ban đầu) là bao nhiêu?",
                input_type="currency_vnd",
                unit="₫",
                allow_unknown=True,
                priority=scenario_prio,
                impact_reason="Quyết định số lượng hàng nhập được, đệm dòng tiền và mức thử nghiệm an toàn.",
                placeholder="VD: 5.000.000",
            )
        )

    if is_missing("unit_economics.inbound_shipping_per_unit_vnd"):
        candidates.append(
            ClarificationQuestion(
                question_id="q_inbound_shipping",
                field_path="unit_economics.inbound_shipping_per_unit_vnd",
                label="Phí vận chuyển đưa hàng về (trên mỗi sản phẩm)",
                prompt="Phí ship/vận chuyển để đưa 1 sản phẩm từ nguồn nhập về tay bạn khoảng bao nhiêu?",
                input_type="currency_vnd",
                unit="₫/sản phẩm",
                allow_unknown=True,
                priority=4,
                impact_reason="Cộng vào giá vốn thực tế đưa hàng về (landed cost).",
                placeholder="VD: 5.000",
            )
        )

    if is_missing("unit_economics.return_or_defect_rate_pct"):
        candidates.append(
            ClarificationQuestion(
                question_id="q_return_rate",
                field_path="unit_economics.return_or_defect_rate_pct",
                label="Tỷ lệ hàng lỗi hoặc khách hoàn trả (%)",
                prompt="Bạn ước tính tỷ lệ hàng bị lỗi/hỏng/hoàn trả là khoảng bao nhiêu %?",
                input_type="percentage",
                unit="%",
                allow_unknown=True,
                priority=5,
                impact_reason="Hàng lỗi và hoàn đơn làm giảm trực tiếp lãi thực tế.",
                placeholder="VD: 5",
            )
        )

    if is_missing("demand_evidence.evidence_type") and profile.demand_evidence.expected_monthly_units.value is not None:
        candidates.append(
            ClarificationQuestion(
                question_id="q_demand_evidence_type",
                field_path="demand_evidence.evidence_type",
                label="Căn cứ ước lượng lượng bán",
                prompt="Con số sản lượng dự kiến trên dựa trên bằng chứng nào?",
                input_type="select",
                options=[
                    ClarificationOption(value="preorders_paid", label="Đã có khách đặt cọc / đặt trước"),
                    ClarificationOption(value="pilot_sales", label="Đã bán thử một lô nhỏ"),
                    ClarificationOption(value="foot_traffic_count", label="Đã đếm lưu lượng khách / hỏi thăm thực tế"),
                    ClarificationOption(value="customer_interviews", label="Đã hỏi trực tiếp người mua tiềm năng"),
                    ClarificationOption(value="estimate_only", label="Mới tự ước lượng, chưa kiểm chứng"),
                ],
                allow_unknown=True,
                priority=5,
                impact_reason="Giúp phân biệt nhu cầu đã kiểm chứng với giả định cần thử nghiệm thêm.",
            )
        )

    candidates.sort(key=lambda q: q.priority)
    return candidates[:max_questions]

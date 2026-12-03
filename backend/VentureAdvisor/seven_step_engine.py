"""7-Step Grounded VentureAdvisor Engine (Steps 3–7).

Implements:
- Step 3: Priority clarification questions (1–2 per turn, skip known/unknown, no infinite loops).
- Step 4: Input resolution prioritizing user numbers > valid internal data > ONE batched DeepSeek JSON search,
          with strict validation, separate retrieval vs source dates, and scope-fingerprinted snapshot reuse.
- Step 5: Traceable unit economics, feasibility thresholds (contribution margin, breakeven, max unit cost,
          max CAC), separation of profit / cashflow / inventory capital (reusing v2 accounting engine),
          and one-at-a-time sensitivity.
- Step 6: Personal cashflow & time fit (strictly flagging missing minutes/order or data limits).
- Step 7: Viability conditions, highest-impact assumption, and concrete validation experiment
          (no hardcoded capital percentage as "safe budget").
"""

from __future__ import annotations

import copy
import asyncio
import hashlib
import math
import re
import time
from collections import OrderedDict
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from backend.web_search import WebSearch, _extract_json_object, _normalize_company_verification

from .llm_intake import (
    VentureIntakeResult,
    _clean_text,
    parse_vn_amount_to_vnd,
    strip_vn_accents,
)
from .v2.engine import _run_cashflow_horizon
from .v2.schemas import ScenarioAssumption

SNAPSHOT_TTL_DAYS = 7
SOURCE_MAX_AGE_DAYS = 540  # legacy upper fallback; per-parameter policy below governs freshness
SOURCE_MAX_AGE_DAYS_BY_PARAMETER: Dict[str, int] = {
    "market_price_vnd": 90,
    "wholesale_unit_cost_vnd": 90,
    "channel_fee_pct": 180,
    "selling_fee_pct": 180,
    "payout_delay_days": 180,
    "local_stall_rent_vnd": 365,
    "inbound_shipping_per_unit_vnd": 365,
}
DEFAULT_OFFER_MAX_AGE_DAYS = 90
MAX_CLARIFICATION_QUESTIONS_PER_TURN = 2
MAX_CLARIFICATION_ROUNDS = 4

# Server-authoritative market search cache (never trusts client-forged verified flags)
_MARKET_CACHE_TTL_S = float(SNAPSHOT_TTL_DAYS * 86400)
_MARKET_CACHE_MAX_SIZE = 256
_VENTURE_MARKET_CACHE: "OrderedDict[str, Tuple[float, Dict[str, Any]]]" = OrderedDict()


def clear_venture_market_cache() -> None:
    _VENTURE_MARKET_CACHE.clear()


def _get_server_cached_market_snapshot(cache_key: str) -> Optional[Dict[str, Any]]:
    entry = _VENTURE_MARKET_CACHE.get(cache_key)
    if entry is None:
        return None
    expires_at, snapshot = entry
    if time.monotonic() > expires_at:
        _VENTURE_MARKET_CACHE.pop(cache_key, None)
        return None
    _VENTURE_MARKET_CACHE.move_to_end(cache_key)
    return copy.deepcopy(snapshot)


def _set_server_cached_market_snapshot(cache_key: str, snapshot: Dict[str, Any]) -> None:
    _VENTURE_MARKET_CACHE[cache_key] = (
        time.monotonic() + (60.0 if snapshot.get("status") == "unavailable" else _MARKET_CACHE_TTL_S),
        copy.deepcopy(snapshot),
    )
    _VENTURE_MARKET_CACHE.move_to_end(cache_key)
    while len(_VENTURE_MARKET_CACHE) > _MARKET_CACHE_MAX_SIZE:
        _VENTURE_MARKET_CACHE.popitem(last=False)

_UNKNOWN_MARKERS = {
    "chua biet",
    "khong biet",
    "chua ro",
    "khong ro",
    "chua xac dinh",
    "chua co",
    "unknown",
    "n/a",
    "?",
    "-",
}

_PLACEHOLDER_HOSTS = {
    "example.com",
    "www.example.com",
    "localhost",
    "127.0.0.1",
    "test.com",
    "placeholder.com",
    "domain.com",
}

# Curated official VN marketplace fee references (ONLY applied when sales_channel is online_marketplace/hybrid)
_FASHION_LEAK_KEYWORDS = (
    "thoi trang",
    "quan ao",
    "ao thun",
    "xuong may",
    "lech size",
    "fashion",
)

_SALES_CHANNEL_LABELS = {
    "offline_direct": "Bán trực tiếp ngoài đời",
    "online_marketplace": "Bán trên sàn TMĐT",
    "social_online": "Bán qua mạng xã hội / nhóm chat",
    "hybrid": "Bán kết hợp (trực tiếp + online)",
    "unknown": "Chưa xác định",
}

_PARAMETER_SPECS: Dict[str, Dict[str, Any]] = {
    "market_price_vnd": {
        "label": "Giá bán lẻ tham khảo trên thị trường",
        "canonical_unit": "VND/item",
        "accepted_units": {"vnd/item", "vnd/sp", "vnd/unit", "vnd", "đ/sp", "đồng/sp", "vnd/cái", "vnd/sản phẩm"},
    },
    "wholesale_unit_cost_vnd": {
        "label": "Giá nhập sỉ tham khảo",
        "canonical_unit": "VND/item",
        "accepted_units": {"vnd/item", "vnd/sp", "vnd/unit", "vnd", "đ/sp", "đồng/sp", "vnd/cái", "vnd/sản phẩm"},
    },
    "channel_fee_pct": {
        "label": "Phí bán hàng theo kênh (%)",
        "canonical_unit": "%",
        "accepted_units": {"%", "pct", "percent", "%/order", "% doanh thu"},
    },
    "local_stall_rent_vnd": {
        "label": "Chi phí thuê chỗ bán tham khảo (/tháng)",
        "canonical_unit": "VND/month",
        "accepted_units": {"vnd/month", "vnd/tháng", "vnd/thang", "đ/tháng"},
    },
    "inbound_shipping_per_unit_vnd": {
        "label": "Phí vận chuyển nhập hàng tham khảo (/sp)",
        "canonical_unit": "VND/item",
        "accepted_units": {"vnd/item", "vnd/sp", "vnd/order", "vnd/đơn", "vnd"},
    },
}


def _fmt_vnd(amount: Optional[float]) -> str:
    if amount is None or not isinstance(amount, (int, float)) or not math.isfinite(float(amount)):
        return "Chưa đủ dữ liệu"
    return f"{int(round(float(amount))):,}".replace(",", ".") + " ₫"


def _is_unknown_value(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str):
        norm = strip_vn_accents(val).strip()
        return not norm or norm in _UNKNOWN_MARKERS
    return False


def _parse_numeric(value: Any, *, is_currency: bool = False) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        fval = float(value)
        return fval if math.isfinite(fval) and fval >= 0 else None
    if isinstance(value, str):
        if _is_unknown_value(value):
            return None
        if is_currency:
            parsed_vn = parse_vn_amount_to_vnd(value)
            if parsed_vn is not None:
                return parsed_vn
        cleaned = (
            value.strip()
            .replace("%", "")
            .replace("₫", "")
            .replace("vnd", "")
            .replace("VND", "")
            .strip()
        )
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


def _today_vn() -> date:
    return datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()


def _parse_source_date(raw: Any) -> Optional[date]:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    # Accept YYYY-MM-DD, YYYY-MM, or YYYY
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", text):
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None
    if re.fullmatch(r"\d{4}-\d{2}", text):
        try:
            return date.fromisoformat(f"{text}-01")
        except ValueError:
            return None
    if re.fullmatch(r"\d{4}", text):
        try:
            return date(int(text), 1, 1)
        except ValueError:
            return None
    return None


def _is_valid_http_url(raw: Any) -> bool:
    if not isinstance(raw, str):
        return False
    text = raw.strip()
    if not text or len(text) > 1000:
        return False
    try:
        parsed = urlparse(text)
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    if not host or "." not in host or host in _PLACEHOLDER_HOSTS:
        return False
    return True


_PRICING_UNIT_PATTERN = re.compile(
    r"\b(hộp\s+\d+\s*(?:chiếc|cái|gói|viên|miếng)|combo\s+\d+\s*(?:hộp|cái|chiếc|bộ|sản phẩm)|lốc\s+\d+\s*(?:hộp|lon|chai)|thùng\s+\d+\s*(?:hộp|cái|chiếc)|set\s+\d+\s*(?:món|chiếc|cái)|bộ\s+\d+\s*(?:chi tiết|món)|hộp|chiếc|cái|bộ|combo|đơn hàng|gói|chai|lọ|tuýp|túi)\b",
    re.IGNORECASE,
)


def _infer_pricing_unit_from_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    m = _PRICING_UNIT_PATTERN.search(text.strip())
    if m:
        return " ".join(m.group(1).strip().split()).lower()
    return None


def _normalize_url_for_match(url: str) -> Tuple[str, str]:
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return "", ""
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parsed.path or "").rstrip("/")
    if parsed.query:
        path += "?" + parsed.query
    return host, path


def _is_url_corroborated(source_url: Optional[str], citation_urls: List[str]) -> bool:
    if not source_url or not citation_urls:
        return False
    src_host, src_path = _normalize_url_for_match(source_url)
    if not src_host:
        return False
    for cite in citation_urls:
        c_host, c_path = _normalize_url_for_match(cite)
        if not c_host or c_host != src_host:
            continue
        if src_path == c_path:
            return True
    return False


def _parameter_max_age_days(parameter: str) -> int:
    return SOURCE_MAX_AGE_DAYS_BY_PARAMETER.get(parameter, SOURCE_MAX_AGE_DAYS)


def _classify_freshness(
    parsed_date: Optional[date],
    *,
    today: date,
    max_age_days: int,
) -> Tuple[str, Optional[int]]:
    if parsed_date is None:
        return "missing_date", None
    age_days = (today - parsed_date).days
    if age_days < -7:
        return "future_invalid", age_days
    if age_days > max_age_days:
        return "stale_for_pricing", age_days
    return "fresh", age_days


# ---------------------------------------------------------------------------
# Step 3: Apply Clarification Answers & Generate 1–2 Priority Questions
# ---------------------------------------------------------------------------


def apply_inputs_and_clarifications(
    *,
    intake: VentureIntakeResult,
    capital_vnd: float,
    weekly_hours: float,
    user_overrides: Optional[Dict[str, Any]],
    clarification_answers: Optional[List[Dict[str, Any]]],
) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]], set[str], List[Dict[str, Any]]]:
    """Merge idea_understanding, text-extracted numbers, form overrides, and clarification answers.

    Returns:
      - updated `idea_understanding` (with provenance per field)
      - `user_params`: field_key -> {value, status, source_label, evidence_quote}
      - `marked_unknown`: set of field_paths explicitly marked "chưa biết"
      - `normalized_answers`: list of preserved answers for UI & history persistence
    """
    understanding: Dict[str, Any] = {
        k: (dict(v) if isinstance(v, dict) else v)
        for k, v in (intake.idea_understanding or {}).items()
    }
    user_params: Dict[str, Dict[str, Any]] = {}
    marked_unknown: set[str] = set()
    normalized_answers: List[Dict[str, Any]] = []

    # 1. Start with numbers extracted from idea_text
    numbers_in_text = understanding.get("numbers_in_text") or {}
    for key, val in (intake.extracted_financial_slots or {}).items():
        if val is not None:
            entry = numbers_in_text.get(key) if isinstance(numbers_in_text, dict) else None
            user_params[key] = {
                "value": float(val),
                "status": "user_stated",
                "source_label": "Trích từ mô tả ý tưởng",
                "evidence_quote": entry.get("evidence_quote") if isinstance(entry, dict) else None,
            }

    # 2. Apply explicit form user_overrides (higher precedence than text extraction)
    for key, raw_val in (user_overrides or {}).items():
        if raw_val is None or isinstance(raw_val, bool):
            continue
        num = _parse_numeric(raw_val, is_currency=key.endswith("_vnd"))
        if num is not None and key in {"waste_rate_pct", "selling_fee_pct", "return_rate_pct"} and (num >= 100 or (key != "waste_rate_pct" and num > 95)):
            num = None
        if num is not None:
            user_params[key] = {
                "value": num,
                "status": "user_confirmed",
                "source_label": "Người dùng nhập trực tiếp",
                "evidence_quote": None,
            }

    # 3. Apply clarification answers (highest precedence; also records "chưa biết")
    numeric_answer_keys = {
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
        "payout_delay_days",
        "initial_batch_units",
        "max_acceptable_test_loss_vnd",
    }
    text_understanding_keys = {
        "sales_channel",
        "sales_platform",
        "product_specific",
        "pricing_unit",
        "geography",
        "target_customer",
        "sourcing_channel",
        "production_mode",
        "fulfillment_mode",
    }

    for ans in clarification_answers or []:
        if not isinstance(ans, dict):
            continue
        field_path = str(ans.get("field_path") or "").strip()
        if not field_path:
            continue
        q_id = str(ans.get("question_id") or f"q_{field_path}")
        label = _clean_text(ans.get("label")) or field_path
        is_unk = bool(ans.get("is_unknown")) or _is_unknown_value(ans.get("value"))

        if is_unk:
            marked_unknown.add(field_path)
            if field_path in numeric_answer_keys:
                user_params.pop(field_path, None)
            elif field_path in text_understanding_keys:
                understanding[field_path] = {"value": None, "status": "unknown", "evidence_quote": None}
            normalized_answers.append(
                {
                    "question_id": q_id,
                    "field_path": field_path,
                    "label": label,
                    "value": None,
                    "is_unknown": True,
                }
            )
            continue

        raw_val = ans.get("value")
        if field_path in numeric_answer_keys:
            num = _parse_numeric(raw_val, is_currency=field_path.endswith("_vnd"))
            if num is not None and field_path in {"waste_rate_pct", "selling_fee_pct", "return_rate_pct"} and (num >= 100 or (field_path != "waste_rate_pct" and num > 95)):
                num = None
            if num is None:
                marked_unknown.add(field_path)
                normalized_answers.append(
                    {
                        "question_id": q_id,
                        "field_path": field_path,
                        "label": label,
                        "value": None,
                        "is_unknown": True,
                    }
                )
                continue
            user_params[field_path] = {
                "value": num,
                "status": "user_confirmed",
                "source_label": "Người dùng trả lời bổ sung",
                "evidence_quote": None,
            }
            normalized_answers.append(
                {
                    "question_id": q_id,
                    "field_path": field_path,
                    "label": label,
                    "value": num,
                    "is_unknown": False,
                }
            )
        elif field_path in text_understanding_keys:
            val_str = _clean_text(str(raw_val))
            if not val_str:
                marked_unknown.add(field_path)
                continue
            if field_path == "sales_channel":
                val_norm = val_str.lower()
                if val_norm in _SALES_CHANNEL_LABELS:
                    understanding["sales_channel"] = {
                        "value": val_norm,
                        "status": "user_confirmed",
                        "evidence_quote": None,
                        "note": None,
                    }
                    understanding["sales_channel_label"] = _SALES_CHANNEL_LABELS[val_norm]
                    if val_norm == "offline_direct":
                        understanding["sales_platform"] = {
                            "value": None,
                            "status": "unknown",
                            "evidence_quote": None,
                            "note": "Bán trực tiếp ngoài đời — không áp phí bán trên sàn TMĐT.",
                        }
            elif field_path == "sales_platform":
                understanding["sales_platform"] = {
                    "value": val_str.lower().replace(" ", "_"),
                    "status": "user_confirmed",
                    "evidence_quote": None,
                    "note": None,
                }
            elif field_path == "pricing_unit":
                understanding["pricing_unit"] = {
                    "value": val_str,
                    "status": "user_confirmed",
                    "evidence_quote": None,
                    "note": None,
                }
            else:
                understanding[field_path] = {
                    "value": val_str,
                    "status": "user_confirmed",
                    "evidence_quote": None,
                    "note": None,
                }
                if field_path == "product_specific" and not (understanding.get("pricing_unit") or {}).get("value"):
                    inferred_unit = _infer_pricing_unit_from_text(val_str)
                    if inferred_unit:
                        understanding["pricing_unit"] = {
                            "value": inferred_unit,
                            "status": "user_stated",
                            "evidence_quote": val_str,
                            "note": None,
                        }
            normalized_answers.append(
                {
                    "question_id": q_id,
                    "field_path": field_path,
                    "label": label,
                    "value": val_str,
                    "is_unknown": False,
                }
            )

    if any(a["field_path"] in {"production_mode", "fulfillment_mode"} and not a["is_unknown"] for a in normalized_answers):
        selected_mode = (understanding.get("production_mode") or {}).get("value")
        selected_fulfillment = (understanding.get("fulfillment_mode") or {}).get("value")
        model_label = {"self_produced": "Tự sản xuất / handmade", "resale": "Nhập thành phẩm bán lại", "service": "Dịch vụ"}.get(selected_mode)
        if model_label:
            if selected_fulfillment == "preorder":
                model_label += " · làm/bán theo đơn đặt trước"
            understanding["monetization_model"] = {"value": model_label, "status": "inferred", "evidence_quote": None, "note": "Từ hướng bạn chọn để tinh chỉnh."}

    # Record capital & weekly_hours explicitly in user_params
    user_params["capital_vnd"] = {
        "value": float(capital_vnd),
        "status": "user_confirmed",
        "source_label": "Người dùng nhập vốn dự định",
        "evidence_quote": None,
    }
    user_params["weekly_hours"] = {
        "value": float(weekly_hours),
        "status": "user_confirmed",
        "source_label": "Người dùng nhập quỹ giờ/tuần",
        "evidence_quote": None,
    }

    # Auto-infer pricing unit from product text if not yet set
    if not (understanding.get("pricing_unit") or {}).get("value"):
        prod_text = (
            (understanding.get("product_specific") or {}).get("value")
            or (understanding.get("product") or {}).get("value")
        )
        inferred_unit = _infer_pricing_unit_from_text(prod_text)
        if inferred_unit:
            understanding["pricing_unit"] = {
                "value": inferred_unit,
                "status": "inferred",
                "evidence_quote": prod_text,
                "note": None,
            }

    return understanding, user_params, marked_unknown, normalized_answers


def should_defer_search_for_clarification(
    *,
    intake: VentureIntakeResult,
    understanding: Dict[str, Any],
    user_params: Dict[str, Dict[str, Any]],
    marked_unknown: set[str],
    benchmark: Optional[Dict[str, Any]],
) -> Tuple[bool, Optional[str]]:
    """Only evidence-based scam blocking can defer research; broad ideas use exploration."""
    if intake.is_scam_blocked:
        return True, "Đã dừng tại bước kiểm tra rủi ro lừa đảo."
    return False, None


def build_clarification_questions(
    *,
    intake: VentureIntakeResult,
    understanding: Dict[str, Any],
    user_params: Dict[str, Dict[str, Any]],
    marked_unknown: set[str],
    answered_history: List[Dict[str, Any]],
    max_questions: int = MAX_CLARIFICATION_QUESTIONS_PER_TURN,
) -> Dict[str, Any]:
    """Select 1–2 highest-impact clarification questions that change formulas, references, or cash constraints."""
    if intake.is_scam_blocked:
        return {
            "needs_clarification": False,
            "round_number": 0,
            "max_questions_per_turn": max_questions,
            "questions": [],
            "answered": answered_history,
            "completed": True,
        }

    # Stop asking after enough rounds to prevent infinite loops
    answered_paths = {item["field_path"] for item in answered_history}
    round_number = min(MAX_CLARIFICATION_ROUNDS, (len(answered_paths) // max(1, max_questions)) + 1)
    if len(answered_paths) >= MAX_CLARIFICATION_ROUNDS * max_questions:
        return {
            "needs_clarification": False,
            "round_number": round_number,
            "max_questions_per_turn": max_questions,
            "questions": [],
            "answered": answered_history,
            "completed": True,
        }

    # Only skip for passive investment models where unit_cost/price don't apply
    if intake.archetype == "PASSIVE_POOL_CRYPTO":
        return {
            "needs_clarification": False,
            "round_number": round_number,
            "max_questions_per_turn": max_questions,
            "questions": [],
            "answered": answered_history,
            "completed": True,
        }

    def is_missing(field_path: str) -> bool:
        if field_path in marked_unknown or field_path in answered_paths:
            return False
        if field_path in user_params and user_params[field_path].get("value") is not None:
            return False
        u_entry = understanding.get(field_path)
        if isinstance(u_entry, dict) and u_entry.get("value") not in (None, "", "unknown"):
            return False
        return True

    product_name = (
        (understanding.get("product_specific") or {}).get("value")
        or (understanding.get("product") or {}).get("value")
        or "sản phẩm"
    )
    pricing_unit = (understanding.get("pricing_unit") or {}).get("value") or "sản phẩm"
    sales_channel = (understanding.get("sales_channel") or {}).get("value")
    candidates: List[Tuple[int, Dict[str, Any]]] = []

    has_both_core_prices = (
        user_params.get("unit_cost_vnd", {}).get("value") is not None
        and user_params.get("expected_price_vnd", {}).get("value") is not None
    )

    # Priority 1: Product specificity / brand / pack spec FIRST for broad/unknown categories
    # (Without SKU & pack unit, asking/searching a generic price range is meaningless.)
    if (
        intake.archetype in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB"}
        and intake.sub_category_id == "unknown"
        and not has_both_core_prices
        and is_missing("product_specific")
    ):
        candidates.append(
            (
                1,
                {
                    "question_id": "q_product_specific",
                    "field_path": "product_specific",
                    "label": "Dòng sản phẩm / nhãn hàng / quy cách dự định",
                    "prompt": f"Bạn dự định bán cụ thể dòng {product_name} nào (nhãn hàng, phân khúc, quy cách đóng gói như hộp/chiếc/combo)?",
                    "input_type": "text",
                    "unit": None,
                    "options": [],
                    "allow_unknown": True,
                    "impact_reason": "Giúp chốt đúng đơn vị tính và đối chiếu giá theo cùng quy cách. Chọn “Chưa biết” để xem vài phương án tham khảo.",
                    "placeholder": "VD: Nhãn hàng + quy cách hộp/bộ cụ thể (hoặc chọn Chưa biết)",
                },
            )
        )

    # Priority 1: Sales channel (changes whether marketplace fees/shipping/returns apply)
    if intake.archetype in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB"} and is_missing("sales_channel"):
        candidates.append(
            (
                1,
                {
                    "question_id": "q_sales_channel",
                    "field_path": "sales_channel",
                    "label": "Kênh bán hàng chính",
                    "prompt": f"Bạn dự định bán {product_name} qua kênh nào hoặc tiếp cận nhóm khách nào?",
                    "input_type": "select",
                    "unit": None,
                    "options": [
                        {"value": "offline_direct", "label": "Bán trực tiếp ngoài đời (không mất phí sàn)"},
                        {"value": "online_marketplace", "label": "Bán trên sàn TMĐT (Shopee / TikTok Shop / Lazada)"},
                        {"value": "social_online", "label": "Bán qua Facebook / Zalo / nhóm chat"},
                        {"value": "hybrid", "label": "Kết hợp bán trực tiếp và online"},
                    ],
                    "allow_unknown": True,
                    "impact_reason": "Quyết định trực tiếp công thức có tính phí sàn TMĐT, độ trễ thu tiền và hoàn đơn hay không.",
                    "placeholder": None,
                },
            )
        )

    # Priority 1: Marketplace platform if selling on online marketplace/hybrid
    if sales_channel in {"online_marketplace", "hybrid"} and is_missing("sales_platform"):
        candidates.append(
            (
                1,
                {
                    "question_id": "q_sales_platform",
                    "field_path": "sales_platform",
                    "label": "Sàn TMĐT dự kiến bán",
                    "prompt": "Bạn dự định mở gian hàng bán trên sàn nào?",
                    "input_type": "select",
                    "unit": None,
                    "options": [
                        {"value": "shopee", "label": "Shopee"},
                        {"value": "tiktok_shop", "label": "TikTok Shop"},
                        {"value": "lazada", "label": "Lazada"},
                        {"value": "other", "label": "Sàn khác"},
                    ],
                    "allow_unknown": True,
                    "impact_reason": "Mỗi sàn có biểu phí bán hàng và thời gian giữ tiền đối soát khác nhau.",
                    "placeholder": None,
                },
            )
        )

    # Priority 2: Unit cost & selling price (core unit economics formula, aligned to pricing_unit)
    if intake.archetype in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB"}:
        if is_missing("unit_cost_vnd"):
            src = (understanding.get("sourcing_channel") or {}).get("value")
            src_hint = f" từ {src}" if src else ""
            candidates.append(
                (
                    2,
                    {
                        "question_id": "q_unit_cost",
                        "field_path": "unit_cost_vnd",
                        "label": f"Giá nhập dự kiến mỗi {pricing_unit}",
                        "prompt": f"Giá nhập dự kiến cho 1 {pricing_unit} {product_name}{src_hint} (gồm ship về tay nếu có) khoảng bao nhiêu?",
                        "input_type": "currency_vnd",
                        "unit": f"₫/{pricing_unit}",
                        "options": [],
                        "allow_unknown": True,
                        "impact_reason": "Quyết định biên lợi nhuận trên từng đơn vị và số lượng tối đa nhập được theo vốn.",
                        "placeholder": "VD: 45.000",
                    },
                )
            )
        if is_missing("expected_price_vnd"):
            ch_hint = " ngoài đời" if sales_channel == "offline_direct" else ""
            candidates.append(
                (
                    2,
                    {
                        "question_id": "q_expected_price",
                        "field_path": "expected_price_vnd",
                        "label": f"Giá bán dự kiến mỗi {pricing_unit}",
                        "prompt": f"Bạn dự định bán 1 {pricing_unit} {product_name}{ch_hint} với giá khoảng bao nhiêu?",
                        "input_type": "currency_vnd",
                        "unit": f"₫/{pricing_unit}",
                        "options": [],
                        "allow_unknown": True,
                        "impact_reason": "Quyết định biên lợi nhuận mỗi đơn vị, trần giá nhập chịu được và số đơn hòa vốn.",
                        "placeholder": "VD: 85.000",
                    },
                )
            )

    # Priority 3: Fixed monthly cost (unlocks breakeven formula!)
    if intake.archetype in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB"} and is_missing("monthly_fixed_rent_vnd"):
        candidates.append(
            (
                3,
                {
                    "question_id": "q_monthly_fixed_cost",
                    "field_path": "monthly_fixed_rent_vnd",
                    "label": "Chi phí cố định hàng tháng",
                    "prompt": "Mỗi tháng bạn có tốn tiền thuê chỗ bán, gửi đồ hay chi phí cố định nào không? (Nhập 0 nếu không tốn)",
                    "input_type": "currency_vnd",
                    "unit": "₫/tháng",
                    "options": [],
                    "allow_unknown": True,
                    "impact_reason": "Quyết định số đơn tối thiểu phải bán mỗi tháng để hòa vốn và áp lực tiền mặt.",
                    "placeholder": "VD: 0 hoặc 1.500.000",
                },
            )
        )

    # Priority 3: Initial trial batch size (only once unit_cost is known, so trial outlay is grounded!)
    if (
        intake.archetype == "INVENTORY_RESALE"
        and user_params.get("unit_cost_vnd", {}).get("value") is not None
        and is_missing("initial_batch_units")
    ):
        candidates.append(
            (
                3,
                {
                    "question_id": "q_initial_batch_units",
                    "field_path": "initial_batch_units",
                    "label": f"Số lượng lô nhập thử tối thiểu ({pricing_unit})",
                    "prompt": f"Nhà cung cấp yêu cầu lấy tối thiểu hoặc bạn dự định nhập thử bao nhiêu {pricing_unit} cho đợt đầu?",
                    "input_type": "number",
                    "unit": pricing_unit,
                    "options": [],
                    "allow_unknown": True,
                    "impact_reason": "Giúp tính chính xác số tiền thực sự cần ứng trước cho đợt thử nhỏ thay vì ước lượng theo toàn bộ vốn.",
                    "placeholder": "VD: 10 hoặc 20",
                },
            )
        )

    # Priority 4: Minutes per order (unlocks Step 6 time feasibility check!)
    if intake.archetype in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB", "TOOL_SKILL_INVEST"} and is_missing("minutes_per_order"):
        candidates.append(
            (
                4,
                {
                    "question_id": "q_minutes_per_order",
                    "field_path": "minutes_per_order",
                    "label": "Thời gian xử lý mỗi đơn",
                    "prompt": "Ước tính bạn tốn khoảng bao nhiêu phút để chuẩn bị, tư vấn và giao xong 1 đơn hàng?",
                    "input_type": "number",
                    "unit": "phút/đơn",
                    "options": [],
                    "allow_unknown": True,
                    "impact_reason": "Cần có để đối chiếu số đơn hòa vốn với quỹ giờ mỗi tuần của bạn.",
                    "placeholder": "VD: 15",
                },
            )
        )

    candidates.sort(key=lambda pair: pair[0])
    selected = [q for _, q in candidates[:max_questions]]

    return {
        "needs_clarification": len(selected) > 0,
        "round_number": round_number,
        "max_questions_per_turn": max_questions,
        "questions": selected,
        "answered": answered_history,
        "completed": len(selected) == 0,
    }


# ---------------------------------------------------------------------------
# Step 4: Market Reference Resolution + Single DeepSeek JSON Search + Snapshot
# ---------------------------------------------------------------------------


def compute_market_scope_fingerprint(understanding: Dict[str, Any]) -> str:
    """Compute stable hash over product, sourcing, sales channel, platform, geography & model."""
    fields = {
        "product": strip_vn_accents(str((understanding.get("product") or {}).get("value") or "")),
        "product_specific": strip_vn_accents(str((understanding.get("product_specific") or {}).get("value") or "")),
        "sourcing_channel": strip_vn_accents(str((understanding.get("sourcing_channel") or {}).get("value") or "")),
        "sales_channel": strip_vn_accents(str((understanding.get("sales_channel") or {}).get("value") or "")),
        "sales_platform": strip_vn_accents(str((understanding.get("sales_platform") or {}).get("value") or "")),
        "geography": strip_vn_accents(str((understanding.get("geography") or {}).get("value") or "")),
        "production_mode": str((understanding.get("production_mode") or {}).get("value") or "unknown"),
        "fulfillment_mode": str((understanding.get("fulfillment_mode") or {}).get("value") or "unknown"),
        "target_customer": str((understanding.get("target_customer") or {}).get("value") or ""),
        "research_schema": "3",
        "monetization_model": strip_vn_accents(str((understanding.get("monetization_model") or {}).get("value") or "")),
    }
    raw = "|".join(f"{k}={fields[k]}" for k in sorted(fields))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _validate_external_search_item(
    raw_item: Any,
    *,
    requested_param_names: set[str],
    understanding: Dict[str, Any],
    today: date,
    provider_search_evidenced: bool = False,
    provider_citation_urls: Optional[List[str]] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Validate one item from DeepSeek JSON search output with data-type freshness & 4-level verification.

    Returns `(accepted_item, rejected_item)` — exactly one is non-None.
    Note: accepted items carry explicit `verification_level` and `calculation_eligible` flags;
    valid JSON + valid URL NEVER automatically means verified or calculation-eligible.
    """
    if not isinstance(raw_item, dict):
        return None, {"parameter": "unknown", "reason": "Phần tử không phải JSON object hợp lệ."}

    param = str(raw_item.get("parameter") or "").strip()
    if not param or param not in requested_param_names or param not in _PARAMETER_SPECS:
        return None, {
            "parameter": param or "unknown",
            "reason": "Tham số không nằm trong danh sách cần tra cứu (không chấp nhận dữ liệu tự suy diễn như nhu cầu thị trường).",
        }

    spec = _PARAMETER_SPECS[param]

    # 1. Numeric validation (value or range)
    val = _parse_numeric(raw_item.get("value"), is_currency=param.endswith("_vnd"))
    raw_range = raw_item.get("range")
    parsed_range: Optional[List[float]] = None
    if isinstance(raw_range, list) and len(raw_range) == 2:
        r_min = _parse_numeric(raw_range[0], is_currency=param.endswith("_vnd"))
        r_max = _parse_numeric(raw_range[1], is_currency=param.endswith("_vnd"))
        if r_min is not None and r_max is not None and r_min <= r_max:
            parsed_range = [r_min, r_max]

    if val is None and parsed_range is None:
        return None, {
            "parameter": param,
            "reason": "Không có giá trị số hoặc khoảng giá trị hợp lệ.",
        }

    # Sanity bounds for percentages
    if param.endswith("_pct"):
        check_vals = ([val] if val is not None else []) + (parsed_range or [])
        if any(v > 80.0 for v in check_vals):
            return None, {
                "parameter": param,
                "reason": "Tỷ lệ phần trăm vượt ngoài biên hợp lý (>80%).",
            }

    # 2. Unit validation (accept concrete Vietnamese pack units like VND/hộp, VND/hộp 12 chiếc, VND/bộ, VND/combo)
    raw_unit = str(raw_item.get("unit") or "").strip()
    unit_ascii = strip_vn_accents(raw_unit).lower()
    is_valid_unit = False
    if raw_unit:
        if raw_unit.lower() in spec["accepted_units"] or unit_ascii in spec["accepted_units"]:
            is_valid_unit = True
        elif param in {"market_price_vnd", "wholesale_unit_cost_vnd", "inbound_shipping_per_unit_vnd"}:
            if any(tok in unit_ascii for tok in ("vnd", "dong", "d/", "₫")):
                is_valid_unit = True
        elif param == "local_stall_rent_vnd":
            if any(tok in unit_ascii for tok in ("vnd", "dong", "d/", "₫")) and any(
                tok in unit_ascii for tok in ("thang", "month")
            ):
                is_valid_unit = True
    if not is_valid_unit:
        return None, {
            "parameter": param,
            "reason": f"Đơn vị '{raw_unit or 'trống'}' không khớp đơn vị yêu cầu ({spec['canonical_unit']}).",
        }

    # Preserve concrete unit after slash (e.g., "VND/hộp 10 chiếc" -> pricing_unit="hộp 10 chiếc")
    extracted_unit_suffix: Optional[str] = None
    if "/" in raw_unit:
        suffix = raw_unit.split("/", 1)[1].strip()
        if suffix and suffix.lower() not in {"item", "sp", "unit", "san pham", "sản phẩm"}:
            extracted_unit_suffix = suffix

    # 3. Source URL validation (must be real http/https URL, never fabricated/empty)
    source_url = raw_item.get("source_url")
    if not _is_valid_http_url(source_url):
        return None, {
            "parameter": param,
            "reason": "Thiếu URL nguồn hợp lệ (http/https) nên không sử dụng số liệu này.",
        }
    clean_url = str(source_url).strip()

    # 4. Data-type-specific freshness validation (NEVER substitute retrieved_date for source_date!)
    source_date_raw = raw_item.get("source_date")
    parsed_date = _parse_source_date(source_date_raw)
    max_age_days = _parameter_max_age_days(param)
    freshness_status, age_days = _classify_freshness(
        parsed_date, today=today, max_age_days=max_age_days
    )

    limitations = [
        str(x).strip()
        for x in (raw_item.get("limitations") if isinstance(raw_item.get("limitations"), list) else [])
        if str(x).strip()
    ]
    conditions = [
        str(x).strip()
        for x in (raw_item.get("conditions") if isinstance(raw_item.get("conditions"), list) else [])
        if str(x).strip()
    ]

    if freshness_status == "future_invalid":
        return None, {
            "parameter": param,
            "source_url": clean_url,
            "reason": f"Ngày nguồn ({source_date_raw}) nằm trong tương lai nên không hợp lệ.",
        }
    if freshness_status == "missing_date":
        limitations.append(
            "Thiếu ngày nguồn dữ liệu — chỉ dùng để khám phá tham khảo, không coi là báo giá hiện hành và không dùng ngày truy xuất thay thế."
        )
    elif freshness_status == "stale_for_pricing":
        limitations.append(
            f"Nguồn dữ liệu ({source_date_raw}, cách đây {age_days} ngày) đã vượt hạn {max_age_days} ngày cho nhóm tham số này — chỉ tham khảo, không tự đưa vào phép tính."
        )

    # 5. Scope validation (reject fashion leaks & wrong sales channel!)
    scope = raw_item.get("scope") if isinstance(raw_item.get("scope"), dict) else {}
    user_product = strip_vn_accents(str((understanding.get("product") or {}).get("value") or ""))
    user_sales_ch = str((understanding.get("sales_channel") or {}).get("value") or "unknown")
    scope_text = strip_vn_accents(" ".join(str(v) for v in scope.values() if v is not None))

    user_is_fashion = any(kw in user_product for kw in _FASHION_LEAK_KEYWORDS)
    if not user_is_fashion and any(kw in scope_text for kw in _FASHION_LEAK_KEYWORDS):
        return None, {
            "parameter": param,
            "source_url": clean_url,
            "reason": "Phạm vi nguồn thuộc ngành thời trang, không khớp sản phẩm của người dùng.",
        }

    scope_ch = strip_vn_accents(str(scope.get("sales_channel") or ""))
    if user_sales_ch == "offline_direct" and (
        param == "channel_fee_pct"
        or any(tok in scope_ch for tok in ("online_marketplace", "tiktok shop", "shopee", "lazada", "san tmdt"))
    ):
        return None, {
            "parameter": param,
            "source_url": clean_url,
            "reason": "Nguồn thuộc kênh bán sàn TMĐT, không áp dụng cho bán trực tiếp ngoài đời.",
        }

    scope_prod = strip_vn_accents(str(scope.get("product") or ""))
    if user_product and scope_prod and scope_prod not in {"*", "all", "chung", "tong quat"}:
        u_tokens = {t for t in user_product.split() if len(t) >= 2}
        s_tokens = {t for t in scope_prod.split() if len(t) >= 2}
        if u_tokens and s_tokens and not (u_tokens & s_tokens) and user_product not in scope_prod and scope_prod not in user_product:
            return None, {
                "parameter": param,
                "source_url": clean_url,
                "reason": f"Phạm vi sản phẩm nguồn ('{scope.get('product')}') không khớp '{(understanding.get('product') or {}).get('value')}'.",
            }

    # 6. 4-level source verification (separate JSON valid, search executed, citation matched, calc eligible)
    citations = list(provider_citation_urls or [])
    url_corroborated = _is_url_corroborated(clean_url, citations)
    if provider_search_evidenced and url_corroborated:
        verification_level = "corroborated"
    elif provider_search_evidenced:
        verification_level = "provider_evidenced_unmatched_url"
    else:
        verification_level = "unverified_json_only"

    pricing_unit = (
        _clean_text(raw_item.get("pricing_unit"))
        or _clean_text(raw_item.get("unit_detail"))
        or extracted_unit_suffix
        or None
    )
    brand = _clean_text(raw_item.get("brand")) or None
    pack_spec = _clean_text(raw_item.get("pack_spec")) or None
    price_type = _clean_text(raw_item.get("price_type")) or None

    # Price items with multi-SKU ranges are NEVER automatically calculation-eligible as expected_price/unit_cost
    is_price_param = param in {"market_price_vnd", "wholesale_unit_cost_vnd"}
    fee_scope_valid = param != "channel_fee_pct" or (
        user_sales_ch == "online_marketplace"
        and scope.get("platform") == (understanding.get("sales_platform") or {}).get("value")
        and bool(scope.get("category")) and bool(scope.get("program"))
        and scope.get("fee_basis") == "mandatory_total"
    )
    calculation_eligible = bool(
        fee_scope_valid
        and verification_level == "corroborated"
        and freshness_status == "fresh"
        and not is_price_param
        and val is not None
    )

    return (
        {
            "parameter": param,
            "label": spec["label"],
            "value": val,
            "range": parsed_range,
            "unit": raw_unit if extracted_unit_suffix else spec["canonical_unit"],
            "pricing_unit": pricing_unit,
            "unit_detail": _clean_text(raw_item.get("unit_detail")) or pack_spec or extracted_unit_suffix,
            "brand": brand,
            "pack_spec": pack_spec,
            "price_type": price_type,
            "source_url": clean_url,
            "source_date": str(source_date_raw).strip() if parsed_date is not None else None,
            "scope": scope,
            "conditions": conditions,
            "limitations": limitations,
            "freshness_status": freshness_status,
            "max_age_days_policy": max_age_days,
            "verification_level": verification_level,
            "calculation_eligible": calculation_eligible,
        },
        None,
    )


def _validate_exploratory_offer(
    raw_offer: Any,
    *,
    index: int,
    understanding: Dict[str, Any],
    today: date,
    retrieved_date: str,
    provider_search_evidenced: bool,
    provider_citation_urls: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Validate one concrete SKU/pack offer for exploratory comparison.

    Allows missing source_date strictly as discovery (never treated as a current quote or
    auto-plugged into calculations). Rejects fashion leaks and invalid URLs.
    """
    if not isinstance(raw_offer, dict):
        return None
    product_name = _clean_text(raw_offer.get("product_name"))
    if not product_name:
        return None

    user_product = strip_vn_accents(str((understanding.get("product") or {}).get("value") or ""))
    offer_ascii = strip_vn_accents(
        f"{product_name} {raw_offer.get('brand') or ''} {raw_offer.get('pack_spec') or ''}"
    )
    user_is_fashion = any(kw in user_product for kw in _FASHION_LEAK_KEYWORDS)
    if not user_is_fashion and any(kw in offer_ascii for kw in _FASHION_LEAK_KEYWORDS):
        return None

    source_url = raw_offer.get("source_url")
    if not _is_valid_http_url(source_url):
        return None
    clean_url = str(source_url).strip()

    price_vnd = _parse_numeric(raw_offer.get("price_vnd"), is_currency=True)
    raw_rng = raw_offer.get("price_range_vnd")
    price_range: Optional[List[float]] = None
    if isinstance(raw_rng, list) and len(raw_rng) == 2:
        r0 = _parse_numeric(raw_rng[0], is_currency=True)
        r1 = _parse_numeric(raw_rng[1], is_currency=True)
        if r0 is not None and r1 is not None and r0 <= r1:
            price_range = [r0, r1]
    if price_vnd is None and price_range is None:
        return None

    source_date_raw = raw_offer.get("source_date")
    parsed_date = _parse_source_date(source_date_raw)
    freshness_status, _ = _classify_freshness(
        parsed_date, today=today, max_age_days=DEFAULT_OFFER_MAX_AGE_DAYS
    )
    if freshness_status == "future_invalid":
        return None

    citations = list(provider_citation_urls or [])
    url_corroborated = _is_url_corroborated(clean_url, citations)
    if provider_search_evidenced and url_corroborated:
        verification_level = "corroborated"
    elif provider_search_evidenced:
        verification_level = "provider_evidenced_unmatched_url"
    else:
        verification_level = "unverified_json_only"

    pack_spec = _clean_text(raw_offer.get("pack_spec")) or None
    pricing_unit = (
        _clean_text(raw_offer.get("unit"))
        or _clean_text(raw_offer.get("pricing_unit"))
        or pack_spec
        or _infer_pricing_unit_from_text(product_name)
    )
    brand = _clean_text(raw_offer.get("brand")) or None
    raw_pt = str(raw_offer.get("price_type") or "retail").strip().lower()
    price_type = "wholesale" if raw_pt == "wholesale" else "retail"

    conditions = [
        str(x).strip()
        for x in (raw_offer.get("conditions") if isinstance(raw_offer.get("conditions"), list) else [])
        if str(x).strip()
    ]
    limitations = [
        str(x).strip()
        for x in (raw_offer.get("limitations") if isinstance(raw_offer.get("limitations"), list) else [])
        if str(x).strip()
    ]
    if freshness_status == "missing_date":
        limitations.append("Nguồn thiếu ngày đăng/cập nhật — hữu ích để khám phá sản phẩm, chưa coi là báo giá hiện hành.")
    elif freshness_status == "stale_for_pricing":
        limitations.append(f"Báo giá cũ hơn {DEFAULT_OFFER_MAX_AGE_DAYS} ngày — cần kiểm tra lại giá hiện hành trước khi chốt.")

    offer_id = hashlib.sha256(f"{product_name}|{pack_spec or ''}|{clean_url}|{index}".encode("utf-8")).hexdigest()[:12]
    return {
        "offer_id": f"offer_{offer_id}",
        "product_name": product_name,
        "brand": brand,
        "pack_spec": pack_spec,
        "pricing_unit": pricing_unit,
        "price_type": price_type,
        "price_vnd": price_vnd,
        "price_range_vnd": price_range,
        "source_url": clean_url,
        "source_date": str(source_date_raw).strip() if parsed_date is not None else None,
        "retrieved_date": retrieved_date,
        "conditions": conditions,
        "limitations": limitations,
        "freshness_status": freshness_status,
        "verification_level": verification_level,
        # Exploratory offers are NEVER auto-used for calculations until the user explicitly selects/confirms them
        "calculation_eligible": False,
    }


def _is_reusable_snapshot(
    snapshot: Optional[Dict[str, Any]],
    *,
    scope_fingerprint: str,
    today: date,
) -> bool:
    if not isinstance(snapshot, dict):
        return False
    if snapshot.get("scope_fingerprint") != scope_fingerprint:
        return False
    if snapshot.get("status") not in {"ok", "partial", "unavailable"}:
        return False
    for item in snapshot.get("external_items") or []:
        if item.get("calculation_eligible") and _classify_freshness(_parse_source_date(item.get("source_date")), today=today, max_age_days=_parameter_max_age_days(item["parameter"]))[0] != "fresh":
            return False
    ret_date = _parse_source_date(snapshot.get("retrieved_date"))
    if ret_date is None:
        return False
    return 0 <= (today - ret_date).days <= SNAPSHOT_TTL_DAYS


def _summarize_verification(
    *,
    json_valid: bool,
    provider_search_evidenced: bool,
    external_items: List[Dict[str, Any]],
    exploratory_offers: List[Dict[str, Any]],
) -> Dict[str, Any]:
    all_items = list(external_items) + list(exploratory_offers)
    corroborated = sum(1 for x in all_items if x.get("verification_level") == "corroborated")
    unverified = len(all_items) - corroborated
    calc_eligible = sum(1 for x in external_items if x.get("calculation_eligible"))
    return {
        "json_valid": json_valid,
        "provider_search_evidenced": provider_search_evidenced,
        "corroborated_count": corroborated,
        "unverified_count": unverified,
        "calculation_eligible_count": calc_eligible,
    }


def normalize_research_content(parsed, *, provider_evidenced, citations, retrieved_date, today):
    """Keep claims traceable; a model-written URL alone is never retrieval evidence."""
    parsed = {**parsed, **{key: parsed.get(key) if isinstance(parsed.get(key), list) else [] for key in ("sources", "options", "market_overview", "cost_items", "risks", "experiment_suggestions", "limitations")}}
    sources = []
    for raw in (parsed.get("sources") or [])[:30]:
        if not isinstance(raw, dict) or not _is_valid_http_url(raw.get("url")):
            continue
        source_date = _parse_source_date(raw.get("source_date"))
        if source_date and source_date > today:
            continue
        matched = provider_evidenced and _is_url_corroborated(raw["url"], citations)
        sources.append({
            "source_id": str(raw.get("source_id") or f"s{len(sources) + 1}"),
            "title": _clean_text(raw.get("title")) or raw["url"],
            "url": raw["url"], "source_date": str(raw["source_date"]) if source_date else None,
            "retrieved_date": retrieved_date,
            "verification_level": "corroborated" if matched else "unverified_json_only",
        })
    by_id = {s["source_id"]: s for s in sources}

    def claims(key, limit=8):
        raw_list = parsed.get(key)
        if not isinstance(raw_list, list):
            return []
        result = []
        for raw in raw_list[:limit]:
            if not isinstance(raw, dict) or not _clean_text(raw.get("text")):
                continue
            ids = [str(x) for x in (raw.get("source_ids") if isinstance(raw.get("source_ids"), list) else []) if str(x) in by_id]
            inference = bool(raw.get("is_inference")) or not ids or any(by_id[x]["verification_level"] != "corroborated" for x in ids)
            result.append({"topic": _clean_text(raw.get("topic")), "text": _clean_text(raw["text"]), "source_ids": ids, "is_inference": inference})
        return result

    options = []
    for raw in (parsed.get("options") or [])[:3]:
        if not isinstance(raw, dict) or not _clean_text(raw.get("title")):
            continue
        options.append({
            "title": _clean_text(raw["title"]), "description": _clean_text(raw.get("description")),
            "production_mode": raw.get("production_mode") if raw.get("production_mode") in {"self_produced", "resale", "service"} else "unknown",
            "fulfillment_mode": raw.get("fulfillment_mode") if raw.get("fulfillment_mode") in {"preorder", "inventory_stock", "hybrid_stock_preorder"} else None,
            "economics": _clean_text(raw.get("economics")),
            "source_ids": [str(x) for x in (raw.get("source_ids") if isinstance(raw.get("source_ids"), list) else []) if str(x) in by_id],
            "is_inference": True,
        })
    costs = []
    for raw in (parsed.get("cost_items") or [])[:20]:
        if not isinstance(raw, dict) or not raw.get("unit") or not isinstance(raw.get("scope"), dict):
            continue
        source = by_id.get(str(raw.get("source_id")))
        if source is None:
            continue
        value = _parse_numeric(raw.get("value"))
        bounds = raw.get("range")
        low = _parse_numeric(bounds[0]) if isinstance(bounds, list) and len(bounds) == 2 else None
        high = _parse_numeric(bounds[1]) if isinstance(bounds, list) and len(bounds) == 2 else None
        if value is None and (low is None or high is None or low > high):
            continue
        costs.append({
            "label": _clean_text(raw.get("label")), "value": value,
            "range": [low, high] if low is not None and high is not None and low <= high else None,
            "unit": str(raw["unit"]), "scope": raw["scope"], "source_id": source["source_id"],
            "source_date": source["source_date"], "retrieved_date": retrieved_date,
            "verification_level": source["verification_level"],
            "mandatory": raw.get("mandatory") if isinstance(raw.get("mandatory"), bool) else None,
            "conditions": _clean_text(raw.get("conditions")),
            "calculation_eligible": False,
        })
    return {
        "market_overview": claims("market_overview"), "options": options, "cost_items": costs,
        "risks": claims("risks", 5), "experiment_suggestions": claims("experiment_suggestions", 3),
        "sources": sources, "limitations": [str(x) for x in (parsed.get("limitations") or [])[:10]],
    }


def add_market_guidance(understanding, market_reference):
    """Useful conditional advice also survives missing configuration or failed retrieval."""
    mode = (understanding.get("production_mode") or {}).get("value")
    handmade = understanding.get("is_handmade") or mode == "self_produced"
    product = (understanding.get("product") or {}).get("value") or "sản phẩm/dịch vụ dự kiến"
    if not market_reference.get("options"):
        if handmade:
            candidates = [
                ("Mẫu handmade cá nhân hóa, làm theo đơn", "Làm 1 mẫu, giới hạn màu/kích thước; thử với khách mua quà và nhận đặt trước có hẹn giao.", "self_produced", "Giá bán − nguyên liệu/(1 − hao hụt) − bao bì − phí − công làm; số đơn bị giới hạn bởi phút làm."),
                ("Bộ lắp ráp hoặc thành phẩm chọn lọc", "Nếu bạn định nhập lại: thử 1 quy cách, kiểm tra độ an toàn, độ đầy đủ chi tiết và điều kiện đổi lỗi.", "resale", "Giá bán − giá nhập − ship − bao bì − phí kênh − đổi trả; tách tiền lô đầu và tiền thu về."),
            ]
            if mode == "self_produced":
                candidates[1] = ("Mẫu tiêu chuẩn làm lô nhỏ", "Tự làm cùng một mẫu theo lô để đo tiết kiệm thời gian; chỉ tăng lô khi đã có đơn.", "self_produced", "So sánh công mỗi sản phẩm và chi phí nguyên liệu giữa làm theo đơn và làm sẵn.")
            elif mode == "resale":
                candidates = [candidates[1]]
        elif mode == "financial_investment":
            candidates = [("Thẩm định cơ chế thu tiền và quyền rút vốn", "Đối chiếu pháp lý, tài sản cơ sở, phí và điều kiện thoát; chỉ xem xét phần tiền không dùng cho sinh hoạt.", mode, "Lãi/lỗ = tiền thực thu + giá trị thu hồi − vốn bỏ ra − phí; lợi nhuận chưa thực hiện tách khỏi tiền rút được.")]
        elif mode == "affiliate":
            candidates = [("Nội dung cho một nhóm khách cụ thể", "Thử một dòng sản phẩm và định dạng nội dung, theo dõi đơn được đối soát thay vì chỉ lượt xem.", mode, "Hoa hồng thực nhận − mẫu/đạo cụ − quảng cáo − công làm; đơn hoàn/hủy không được coi là doanh thu.")]
        elif mode == "service":
            candidates = [("Gói dịch vụ nhỏ có trả phí", "Đề xuất một đầu ra cụ thể cho một nhóm khách; thử một đơn có phạm vi và thời hạn rõ.", "service", "Phí dịch vụ − chi phí trực tiếp − phí tìm khách − giờ làm × tiền công mục tiêu.")]
        else:
            candidates = [
                (f"{product}: một mẫu, một nhóm khách", "Chọn một quy cách và nhóm khách dễ tiếp cận; so sánh sản phẩm cùng quy cách trước khi thử lô nhỏ.", mode or "unknown", "Giá bán − các biến phí mỗi đơn; sản lượng hòa vốn = chi phí cố định / lãi đóng góp."),
                ("Nhận đơn trước khi giữ hàng", "Thử chào bán có thời hạn giao rõ; chỉ đặt/làm hàng khi đã kiểm chứng sự sẵn lòng trả tiền.", mode or "unknown", "So sánh tiền phải ứng trước, lịch khách trả và lịch trả nhà cung cấp; không coi đặt trước là hết rủi ro."),
            ]
        market_reference["options"] = [{"title": t, "description": d, "production_mode": m, "economics": e, "source_ids": [], "is_inference": True} for t, d, m, e in candidates]
        for option in market_reference["options"]:
            if option["title"] in {"Mẫu handmade cá nhân hóa, làm theo đơn", "Nhận đơn trước khi giữ hàng"}:
                option["fulfillment_mode"] = "preorder"
            elif option["title"] == "Mẫu tiêu chuẩn làm lô nhỏ":
                option["fulfillment_mode"] = "inventory_stock"
    if len(market_reference.get("market_overview") or []) < 3:
        fallback_overview = [
            {"topic": "Khách hàng & nhu cầu cần thử", "text": f"Với {product}, hãy chọn một nhu cầu sử dụng cụ thể và hỏi khách về lần mua gần nhất, mức giá đã trả và thời hạn cần hàng. Đây là giả thuyết khám phá, chưa có bằng chứng về quy mô nhu cầu.", "source_ids": [], "is_inference": True},
            {"topic": "Cạnh tranh & khác biệt", "text": "Đối chiếu 3–5 sản phẩm/dịch vụ cùng quy cách. Thử khác biệt ở thiết kế, tùy chỉnh, chất lượng hoặc thời gian giao; vài listing chỉ cho thấy chào bán, không chứng minh sức mua.", "source_ids": [], "is_inference": True},
            {"topic": "Kênh tiếp cận", "text": "Thử nhóm khách dễ tiếp cận qua kênh đã chọn; nếu chưa chọn, so sánh bán trực tiếp với mạng xã hội theo chi phí tìm khách và giờ xử lý. Mua hàng từ sàn không đồng nghĩa bán trên sàn.", "source_ids": [], "is_inference": True},
        ]
        existing = market_reference.get("market_overview") or []
        market_reference["market_overview"] = existing + fallback_overview[len(existing):]
    market_reference.setdefault("sources", [])
    market_reference.setdefault("limitations", [])
    if market_reference.get("status") in {"unavailable", "skipped"}:
        market_reference["limitations"].append(market_reference.get("note") or "Chưa có nghiên cứu web được xác nhận; các hướng bên trên là suy luận để kiểm chứng.")
    return market_reference


async def resolve_market_references(
    *,
    intake: VentureIntakeResult,
    understanding: Dict[str, Any],
    user_params: Dict[str, Dict[str, Any]],
    benchmark: Optional[Dict[str, Any]],
    previous_snapshot: Optional[Dict[str, Any]],
    web_search: Optional[WebSearch],
    include_web_signals: bool,
    enable_market_web_search: bool,
    marked_unknown: Optional[set[str]] = None,
    counterparty_name: Optional[str] = None,
    defer_search_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Step 4: Prioritize user data > server cache > ONE DeepSeek JSON search.

    - Broad/unknown scope enters exploration immediately without clarification gates.
    - Batches `counterparty_name` verification into the SAME single DeepSeek request when both run.
    - Never trusts client-forged verified/corroborated flags in `previous_snapshot`.
    """
    import inspect

    today = _today_vn()
    today_iso = today.isoformat()
    scope_fingerprint = compute_market_scope_fingerprint(understanding)
    sales_channel = str((understanding.get("sales_channel") or {}).get("value") or "unknown")
    sales_platform = str((understanding.get("sales_platform") or {}).get("value") or "").lower()
    exploratory_mode = (
        intake.sub_category_id == "unknown"
        and not (understanding.get("product_specific") or {}).get("value")
    )

    internal_items: List[Dict[str, Any]] = []
    # Static platform-wide fee estimates lack current category/program scope; never auto-apply.

    # 2. Check SERVER-SIDE authoritative market cache BEFORE calling DeepSeek
    # (Client-submitted `previous_snapshot` is NEVER trusted to assert verified provenance!)
    cp_key = strip_vn_accents(counterparty_name or "")
    mode_key = "exploratory" if exploratory_mode else "targeted"
    server_cache_key = f"{scope_fingerprint}|{mode_key}|{cp_key}"
    cached_server_snap = _get_server_cached_market_snapshot(server_cache_key)
    if _is_reusable_snapshot(cached_server_snap, scope_fingerprint=scope_fingerprint, today=today):
        assert isinstance(cached_server_snap, dict)
        return {
            "scope_fingerprint": scope_fingerprint,
            "status": cached_server_snap.get("status", "partial"),
            "search_mode": "reused_server_cache",
            "reused_from_snapshot": True,
            "request_count": 0,
            "retrieved_at": cached_server_snap.get("retrieved_at"),
            "retrieved_date": cached_server_snap.get("retrieved_date"),
            "internal_items": internal_items,
            "external_items": list(cached_server_snap.get("external_items") or []),
            "exploratory_offers": list(cached_server_snap.get("exploratory_offers") or []),
            "rejected_items": list(cached_server_snap.get("rejected_items") or []),
            "missing": list(cached_server_snap.get("missing") or []),
            "verification_summary": cached_server_snap.get("verification_summary"),
            "search_verification": cached_server_snap.get("search_verification"),
            "batched_counterparty_verification": cached_server_snap.get("batched_counterparty_verification"),
            "market_overview": cached_server_snap.get("market_overview", []),
            "options": cached_server_snap.get("options", []),
            "cost_items": cached_server_snap.get("cost_items", []),
            "risks": cached_server_snap.get("risks", []),
            "experiment_suggestions": cached_server_snap.get("experiment_suggestions", []),
            "sources": cached_server_snap.get("sources", []),
            "limitations": cached_server_snap.get("limitations", []),
            "error": None,
            "note": "Đã dùng lại kết quả tra cứu còn hạn phía máy chủ do sản phẩm, kênh bán và địa bàn không thay đổi.",
        }

    # 3. Determine which external parameters are genuinely needed
    requested_params: List[Dict[str, Any]] = []
    if intake.archetype in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB"}:
        if "expected_price_vnd" not in user_params or exploratory_mode:
            requested_params.append(
                {
                    "parameter": "market_price_vnd",
                    "unit": "VND/item",
                    "description": "Giá bán lẻ tham khảo tại Việt Nam kèm đúng nhãn hàng/quy cách/đơn vị cho sản phẩm và kênh bán này.",
                }
            )
        if ("unit_cost_vnd" not in user_params or exploratory_mode) and (understanding.get("production_mode") or {}).get("value") != "self_produced":
            requested_params.append(
                {
                    "parameter": "wholesale_unit_cost_vnd",
                    "unit": "VND/item",
                    "description": "Giá nhập sỉ tham khảo kèm điều kiện số lượng/quy cách (nếu có nguồn công khai).",
                }
            )
        if (
            sales_channel in {"online_marketplace", "hybrid"}
            and "selling_fee_pct" not in user_params
        ):
            requested_params.append(
                {
                    "parameter": "channel_fee_pct",
                    "unit": "%",
                    "description": "Tỷ lệ phí bán hàng hiện hành trên sàn TMĐT dự kiến bán.",
                }
            )
        if (
            sales_channel == "offline_direct"
            and "monthly_fixed_rent_vnd" not in user_params
            and (understanding.get("geography") or {}).get("value")
        ):
            requested_params.append(
                {
                    "parameter": "local_stall_rent_vnd",
                    "unit": "VND/month",
                    "description": "Chi phí thuê chỗ bán nhỏ/chợ phiên tham khảo tại địa bàn nêu trên.",
                }
            )

    needs_external_call = (
        not intake.is_scam_blocked
        and include_web_signals
        and web_search is not None
        and (enable_market_web_search or benchmark is None or exploratory_mode or bool(counterparty_name))
    )

    if not needs_external_call:
        reason = (
            "Đã dùng số liệu bạn cung cấp và dữ liệu tham khảo phù hợp."
            if (len(requested_params) == 0 or benchmark is not None)
            else "Chưa bật tra cứu trực tuyến hoặc chưa cấu hình dịch vụ tìm kiếm."
        )
        return {
            "scope_fingerprint": scope_fingerprint,
            "status": "skipped",
            "search_mode": "skipped_not_needed",
            "reused_from_snapshot": False,
            "request_count": 0,
            "retrieved_at": None,
            "retrieved_date": None,
            "internal_items": internal_items,
            "external_items": [],
            "exploratory_offers": [],
            "rejected_items": [],
            "missing": [p["parameter"] for p in requested_params],
            "verification_summary": None,
            "search_verification": None,
            "batched_counterparty_verification": None,
            "error": None,
            "note": reason,
        }

    # Market context ONLY — strictly NO personal cashflow or user identifiers!
    market_context = {
        "product": (understanding.get("product") or {}).get("value"),
        "product_specific": (understanding.get("product_specific") or {}).get("value"),
        "pricing_unit": (understanding.get("pricing_unit") or {}).get("value"),
        "monetization_model": (understanding.get("monetization_model") or {}).get("value"),
        "production_mode": (understanding.get("production_mode") or {}).get("value"),
        "fulfillment_mode": (understanding.get("fulfillment_mode") or {}).get("value"),
        "target_customer": (understanding.get("target_customer") or {}).get("value"),
        "sourcing_channel": (understanding.get("sourcing_channel") or {}).get("value"),
        "sales_channel": sales_channel,
        "sales_platform": sales_platform or None,
        "geography": (understanding.get("geography") or {}).get("value") or "Việt Nam",
    }

    assert web_search is not None
    call_kwargs: Dict[str, Any] = {
        "market_context": market_context,
        "requested_parameters": requested_params,
    }
    try:
        sig = inspect.signature(web_search.search_venture_references)
        if "counterparty_name" in sig.parameters:
            call_kwargs["counterparty_name"] = counterparty_name
        if "exploratory_mode" in sig.parameters:
            call_kwargs["exploratory_mode"] = exploratory_mode
    except (TypeError, ValueError):
        pass

    try:
        raw_bundle = await asyncio.wait_for(web_search.search_venture_references(**call_kwargs), timeout=40.0)
    except asyncio.TimeoutError:
        raw_bundle = {"http_ok": False, "error": "Quá thời gian tra cứu thị trường (40s).", "retrieved_date": today_iso}

    retrieved_at = raw_bundle.get("retrieved_at")
    retrieved_date = raw_bundle.get("retrieved_date") or today_iso
    search_verification = raw_bundle.get("search_verification") if isinstance(raw_bundle.get("search_verification"), dict) else {}
    provider_evidenced = bool(search_verification.get("has_provider_search_metadata"))
    provider_citations = list(search_verification.get("provider_citation_urls") or [])
    req_names = {p["parameter"] for p in requested_params}

    if not raw_bundle.get("http_ok"):
        result = {
            "scope_fingerprint": scope_fingerprint,
            "status": "unavailable",
            "search_mode": mode_key,
            "reused_from_snapshot": False,
            "request_count": 1,
            "retrieved_at": retrieved_at,
            "retrieved_date": retrieved_date,
            "internal_items": internal_items,
            "external_items": [],
            "exploratory_offers": [],
            "rejected_items": [],
            "missing": sorted(req_names),
            "verification_summary": _summarize_verification(
                json_valid=False,
                provider_search_evidenced=provider_evidenced,
                external_items=[],
                exploratory_offers=[],
            ),
            "search_verification": search_verification,
            "batched_counterparty_verification": None,
            "error": raw_bundle.get("error") or "Không thể kết nối dịch vụ tìm kiếm.",
            "note": "Tra cứu trực tuyến không thành công; giữ nguyên trạng thái thiếu dữ liệu và tiếp tục phần đã có căn cứ.",
        }

        _set_server_cached_market_snapshot(server_cache_key, result)
        return result

    parsed = _extract_json_object(str(raw_bundle.get("raw_content") or ""))
    if not isinstance(parsed, dict) or not isinstance(parsed.get("items", []), list):
        result = {
            "scope_fingerprint": scope_fingerprint,
            "status": "unavailable",
            "search_mode": mode_key,
            "reused_from_snapshot": False,
            "request_count": 1,
            "retrieved_at": retrieved_at,
            "retrieved_date": retrieved_date,
            "internal_items": internal_items,
            "external_items": [],
            "exploratory_offers": [],
            "rejected_items": [],
            "missing": sorted(req_names),
            "verification_summary": _summarize_verification(
                json_valid=False,
                provider_search_evidenced=provider_evidenced,
                external_items=[],
                exploratory_offers=[],
            ),
            "search_verification": search_verification,
            "batched_counterparty_verification": None,
            "error": "INVALID_SEARCH_JSON",
            "note": "Dữ liệu tra cứu trả về chưa đúng cấu trúc chuẩn nên không đưa vào phép tính.",
        }

        _set_server_cached_market_snapshot(server_cache_key, result)
        return result

    accepted: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    accepted_params: set[str] = set()

    for raw_item in parsed.get("items") or []:
        ok_item, bad_item = _validate_external_search_item(
            raw_item,
            requested_param_names=req_names,
            understanding=understanding,
            today=today,
            provider_search_evidenced=provider_evidenced,
            provider_citation_urls=provider_citations,
        )
        if ok_item is not None:
            if ok_item["parameter"] not in accepted_params:
                ok_item["origin"] = "deepseek_web_search"
                ok_item["retrieved_date"] = retrieved_date
                accepted.append(ok_item)
                accepted_params.add(ok_item["parameter"])
        elif bad_item is not None:
            rejected.append(bad_item)

    exploratory_offers: List[Dict[str, Any]] = []
    raw_offers = parsed.get("offers") if isinstance(parsed.get("offers"), list) else []
    for idx, raw_offer in enumerate(raw_offers):
        valid_offer = _validate_exploratory_offer(
            raw_offer,
            index=idx,
            understanding=understanding,
            today=today,
            retrieved_date=retrieved_date,
            provider_search_evidenced=provider_evidenced,
            provider_citation_urls=provider_citations,
        )
        if valid_offer is not None:
            exploratory_offers.append(valid_offer)
        if len(exploratory_offers) >= 4:
            break

    batched_cp_ver: Optional[Dict[str, Any]] = None
    if counterparty_name and provider_evidenced and isinstance(parsed.get("counterparty_verification"), dict):
        batched_cp_ver = _normalize_company_verification(
            parsed.get("counterparty_verification"),
            company_name=counterparty_name,
            tax_id=None,
        )

    raw_missing = [str(m).strip() for m in (parsed.get("missing") if isinstance(parsed.get("missing"), list) else []) if str(m).strip()]
    missing = sorted((req_names - accepted_params) | (set(raw_missing) & req_names))

    research = normalize_research_content(
        parsed, provider_evidenced=provider_evidenced, citations=provider_citations,
        retrieved_date=retrieved_date, today=today,
    )
    if (accepted or exploratory_offers or research["market_overview"]) and not missing and provider_evidenced:
        status = "ok"
    elif accepted or exploratory_offers or research["market_overview"] or research["options"]:
        status = "partial"
    else:
        status = "unavailable"

    if not provider_evidenced:
        status = "unavailable"
        research["limitations"].append("Provider chưa có bằng chứng đã tìm kiếm; nội dung chỉ là suy luận chưa xác minh.")

    verification_summary = _summarize_verification(
        json_valid=True,
        provider_search_evidenced=provider_evidenced,
        external_items=accepted,
        exploratory_offers=exploratory_offers,
    )
    known_urls = {item.get("source_url") for item in accepted + exploratory_offers}
    extra_sources = [source for source in research["sources"] if source["url"] not in known_urls]
    verification_summary["corroborated_count"] += sum(source["verification_level"] == "corroborated" for source in extra_sources)
    verification_summary["unverified_count"] += sum(source["verification_level"] != "corroborated" for source in extra_sources)

    if exploratory_offers:
        note = (
            f"Đã tổng hợp {len(exploratory_offers)} phương án sản phẩm tham khảo để bạn so sánh theo đúng quy cách từng đơn vị "
            "(chưa tự đưa vào công thức cho tới khi bạn chọn)."
        )
    elif accepted:
        note = (
            f"Đã thu thập {len(accepted)} nguồn tham khảo phù hợp phạm vi"
            + (f" (còn thiếu {len(missing)} mục)." if missing else ".")
        )
    else:
        note = "Chưa tìm thấy nguồn tham khảo đạt chuẩn cho đúng sản phẩm và kênh bán này."

    result = {
        **research,
        "schema_version": 3,
        "scope_fingerprint": scope_fingerprint,
        "status": status,
        "search_mode": mode_key,
        "reused_from_snapshot": False,
        "request_count": 1,
        "retrieved_at": retrieved_at,
        "retrieved_date": retrieved_date,
        "internal_items": internal_items,
        "external_items": accepted,
        "exploratory_offers": exploratory_offers,
        "rejected_items": rejected,
        "missing": missing,
        "verification_summary": verification_summary,
        "search_verification": search_verification,
        "batched_counterparty_verification": batched_cp_ver,
        "error": None,
        "note": note,
    }
    _set_server_cached_market_snapshot(server_cache_key, result)
    return result


# ---------------------------------------------------------------------------
# Step 5: Traceable Economics & Feasibility Engine
# ---------------------------------------------------------------------------


def _classify_cost_status(value: Optional[float]) -> str:
    if value is None:
        return "unknown"
    if float(value) == 0.0:
        return "confirmed_zero"
    return "known_value"


def _extract_reference_range(
    item: Optional[Dict[str, Any]],
) -> Tuple[Optional[List[float]], Optional[str]]:
    if not isinstance(item, dict):
        return None, None
    unit = _clean_text(item.get("unit")) or None
    rng = item.get("range")
    if isinstance(rng, list) and len(rng) == 2:
        return [float(rng[0]), float(rng[1])], unit
    if item.get("value") is not None:
        v = float(item["value"])
        return [v, v], unit
    return None, unit


def compute_traceable_economics(
    *,
    intake: VentureIntakeResult,
    understanding: Dict[str, Any],
    user_params: Dict[str, Dict[str, Any]],
    market_reference: Dict[str, Any],
    benchmark: Optional[Dict[str, Any]],
    capital_vnd: float,
    weekly_hours: float,
) -> Dict[str, Any]:
    """Step 5: Compute traceable unit economics, thresholds, cashflow separation & sensitivity.

    - NEVER averages multi-SKU price ranges into `expected_price_vnd` or `unit_cost_vnd`.
    - Separates `known_value`, `confirmed_zero`, and `unknown` explicitly.
    - Labels partial margins / thresholds as conditional when variable costs are unknown.
    """
    sales_channel = str((understanding.get("sales_channel") or {}).get("value") or "unknown")
    sourcing_channel = (understanding.get("sourcing_channel") or {}).get("value")
    fulfillment = str((understanding.get("fulfillment_mode") or {}).get("value") or "inventory_stock")
    pricing_unit_entry = understanding.get("pricing_unit") or {}
    pricing_unit = str(pricing_unit_entry.get("value") or "sản phẩm")
    pricing_unit_status = str(pricing_unit_entry.get("status") or "generic")

    ext_by_param = {
        item["parameter"]: item for item in (market_reference.get("external_items") or [])
    }
    int_by_param = {
        item["parameter"]: item for item in (market_reference.get("internal_items") or [])
    }

    def resolve_user_only(user_key: str) -> Tuple[Optional[float], str, str]:
        u = user_params.get(user_key)
        if u is not None and u.get("value") is not None:
            return float(u["value"]), str(u["status"]), str(u["source_label"])
        return None, "unknown", "Chưa có dữ liệu"

    def resolve_with_eligible_ref(
        user_key: str,
        *,
        ext_key: Optional[str] = None,
        int_key: Optional[str] = None,
    ) -> Tuple[Optional[float], str, str]:
        """Use user value first; only fall back to a concrete single calculation-eligible reference (never a range midpoint)."""
        val, st, src = resolve_user_only(user_key)
        if val is not None:
            return val, st, src
        if int_key and int_key in int_by_param:
            ref = int_by_param[int_key]
            if ref.get("value") is not None:
                return float(ref["value"]), "reference", f"{ref['label']} (nguồn ngày {ref['source_date']})"
        if ext_key and ext_key in ext_by_param:
            ref = ext_by_param[ext_key]
            if ref.get("calculation_eligible") and ref.get("value") is not None:
                dt = ref.get("source_date") or "không rõ ngày"
                return float(ref["value"]), "reference", f"Tra cứu web ({ref['source_url']}, nguồn ngày {dt})"
        return None, "unknown", "Chưa có dữ liệu"

    production_mode = (understanding.get("production_mode") or {}).get("value") or "unknown"
    self_produced = production_mode == "self_produced"
    material, material_status, material_src = resolve_user_only("material_cost_per_unit_vnd")
    waste, waste_status, waste_src = resolve_user_only("waste_rate_pct")
    production_minutes, prod_status, prod_src = resolve_user_only("production_minutes_per_unit")
    handling_minutes, handling_status, handling_src = resolve_user_only("minutes_per_order")
    hourly_rate, hourly_status, hourly_src = resolve_user_only("owner_hourly_rate_vnd")
    outbound, outbound_status, outbound_src = resolve_user_only("outbound_shipping_per_unit_vnd")
    total_minutes = (production_minutes + handling_minutes if self_produced and production_minutes is not None and handling_minutes is not None
                     else handling_minutes if not self_produced else None)
    capacity = math.floor(weekly_hours * 4.33 * 60 / total_minutes) if total_minutes is not None and total_minutes > 0 else None
    production_capacity_upper = math.floor(weekly_hours * 4.33 * 60 / production_minutes) if self_produced and production_minutes is not None and production_minutes > 0 else None
    labor_per_unit = round(total_minutes / 60 * hourly_rate, 2) if self_produced and total_minutes is not None and hourly_rate is not None else None

    # Prices and purchase costs MUST come from user input / user-selected offer (never auto-midpoint of search ranges!)
    unit_cost, unit_cost_status, unit_cost_src = resolve_user_only("unit_cost_vnd")
    selling_price, price_status, price_src = resolve_user_only("expected_price_vnd")
    if self_produced and material is not None:
        unit_cost = round(material / (1 - waste / 100), 2) if waste is not None and waste < 100 else material
        unit_cost_status, unit_cost_src = "calculated" if waste is not None else material_status, material_src + (f"; nguyên liệu / (1 − {waste:g}% hao hụt)" if waste is not None else "; chưa tính hao hụt")

    market_price_ref_range, market_price_ref_unit = _extract_reference_range(
        ext_by_param.get("market_price_vnd")
    )
    wholesale_cost_ref_range, wholesale_cost_ref_unit = _extract_reference_range(
        ext_by_param.get("wholesale_unit_cost_vnd")
    )

    inbound_ship, inbound_status, inbound_src = resolve_user_only("inbound_shipping_per_unit_vnd")
    packaging, pack_status, pack_src = resolve_user_only("packaging_cost_per_unit_vnd")
    marketing_per_unit, mkt_status, mkt_src = resolve_user_only("marketing_cost_per_unit_vnd")
    fixed_monthly, fixed_status, fixed_src = resolve_with_eligible_ref(
        "monthly_fixed_rent_vnd", ext_key="local_stall_rent_vnd"
    )
    upfront_capex, capex_status, capex_src = resolve_user_only("sunk_equipment_capex_vnd")
    deposit_vnd, dep_status, dep_src = resolve_user_only("deposit_vnd")
    return_rate_pct, ret_status, ret_src = resolve_user_only("return_rate_pct")
    return_handling, ret_cost_status, ret_cost_src = resolve_user_only("return_handling_cost_vnd")
    expected_units, units_status, units_src = resolve_user_only("expected_monthly_units")
    initial_batch_units, batch_status, batch_src = resolve_user_only("initial_batch_units")

    # Selling fee %: NEVER apply marketplace fee when sales_channel == offline_direct!
    if "selling_fee_pct" in user_params and user_params["selling_fee_pct"].get("value") is not None:
        selling_fee_pct: Optional[float] = float(user_params["selling_fee_pct"]["value"])
        fee_status = str(user_params["selling_fee_pct"]["status"])
        fee_src = str(user_params["selling_fee_pct"]["source_label"])
    elif sales_channel == "offline_direct":
        selling_fee_pct = 0.0
        fee_status = "inferred"
        src_note = f" dù nhập hàng từ {sourcing_channel}" if sourcing_channel else ""
        fee_src = f"Bán trực tiếp ngoài đời: phí sàn TMĐT = 0%{src_note}."
    elif "selling_fee_pct" in int_by_param and int_by_param["selling_fee_pct"].get("value") is not None:
        ref = int_by_param["selling_fee_pct"]
        selling_fee_pct = float(ref["value"])
        fee_status = "reference"
        fee_src = f"{ref['label']} (nguồn ngày {ref['source_date']})"
    elif (
        "channel_fee_pct" in ext_by_param
        and ext_by_param["channel_fee_pct"].get("calculation_eligible")
        and ext_by_param["channel_fee_pct"].get("value") is not None
    ):
        ref = ext_by_param["channel_fee_pct"]
        selling_fee_pct = float(ref["value"])
        fee_status = "reference"
        fee_src = f"Tra cứu web ({ref['source_url']}, nguồn ngày {ref.get('source_date') or 'không rõ ngày'})"
    else:
        selling_fee_pct = None
        fee_status = "unknown"
        fee_src = "Chưa xác định phí bán hàng theo kênh"

    # Payout delay days
    if "payout_delay_days" in user_params and user_params["payout_delay_days"].get("value") is not None:
        payout_delay_days = float(user_params["payout_delay_days"]["value"])
        payout_note = f"Người dùng khai báo ({payout_delay_days:g} ngày)"
    elif sales_channel == "offline_direct":
        payout_delay_days = 0.0
        payout_note = "Bán trực tiếp thu tiền ngay (0 ngày)"
    elif "payout_delay_days" in int_by_param:
        ref = int_by_param["payout_delay_days"]
        payout_delay_days = float(ref["value"])
        payout_note = f"{ref['label']} ({payout_delay_days:g} ngày, nguồn ngày {ref['source_date']})"
    else:
        payout_delay_days = None
        payout_note = "Chưa rõ lịch thu/đối soát tiền; chưa tính kịch bản dòng tiền nhiều kỳ."

    # Explicit separation of known_value / confirmed_zero / unknown for every cost line
    cost_statuses: Dict[str, str] = {
        "unit_cost": _classify_cost_status(unit_cost),
        "inbound_shipping": _classify_cost_status(inbound_ship),
        "packaging": _classify_cost_status(packaging),
        "selling_fee_pct": _classify_cost_status(selling_fee_pct),
        "marketing": _classify_cost_status(marketing_per_unit),
        "returns": _classify_cost_status(return_rate_pct),
        "fixed_monthly": _classify_cost_status(fixed_monthly),
    }

    unknown_cost_items: List[str] = []
    if self_produced and waste is None:
        unknown_cost_items.append("Hao hụt nguyên liệu (%)")
    if outbound is None and intake.archetype == "INVENTORY_RESALE":
        unknown_cost_items.append("Phí giao hàng người bán chịu mỗi đơn")
    if return_rate_pct is not None and return_rate_pct > 0 and return_handling is None:
        unknown_cost_items.append("Chi phí xử lý/thiệt hại mỗi lần đổi trả")
    if inbound_ship is None and intake.archetype == "INVENTORY_RESALE":
        unknown_cost_items.append("Phí vận chuyển đưa hàng về tay (chưa tính vào giá vốn)")
    if packaging is None and intake.archetype == "INVENTORY_RESALE":
        unknown_cost_items.append("Chi phí túi/bao bì đóng gói mỗi đơn")
    if selling_fee_pct is None and sales_channel != "offline_direct":
        unknown_cost_items.append("Phí bán hàng theo % doanh thu của kênh bán")
    if marketing_per_unit is None:
        unknown_cost_items.append("Chi phí quảng cáo / khuyến mãi trên mỗi đơn (nếu có)")
    if return_rate_pct is None and intake.archetype == "INVENTORY_RESALE":
        unknown_cost_items.append("Tỷ lệ hàng lỗi / đổi trả thực tế (%)")

    has_unknown_costs = len(unknown_cost_items) > 0
    unknown_short_list = ", ".join(unknown_cost_items[:3])

    landed_cost: Optional[float] = None
    if unit_cost is not None:
        landed_cost = round(unit_cost + float(inbound_ship or 0.0) + float(packaging or 0.0), 2)

    fee_rate = float(selling_fee_pct or 0.0) / 100.0
    return_drag: Optional[float] = None
    if return_rate_pct is not None:
        r = min(0.95, max(0.0, return_rate_pct / 100.0))
        if r == 0.0:
            return_drag = 0.0
        elif return_handling is not None:
            return_drag = round((r / (1.0 - r)) * return_handling, 2)
        elif landed_cost is not None:
            return_drag = round((r / (1.0 - r)) * landed_cost, 2)

    calculations: List[Dict[str, Any]] = []
    contribution_margin: Optional[float] = None
    contribution_margin_pct: Optional[float] = None
    max_viable_unit_cost: Optional[float] = None
    min_viable_selling_price: Optional[float] = None
    max_cac_per_order: Optional[float] = None

    margin_label: Optional[str] = None
    max_viable_unit_cost_label: Optional[str] = None
    min_viable_selling_price_label: Optional[str] = None
    breakeven_label: Optional[str] = None

    # A. Max viable unit cost (conditional upper bound when variable costs are missing!)
    if selling_price is not None:
        non_purchase_var = (
            selling_price * fee_rate
            + float(inbound_ship or 0.0)
            + float(packaging or 0.0)
            + float(marketing_per_unit or 0.0)
            + float(return_drag or 0.0)
            + float(outbound or 0.0)
        )
        max_viable_unit_cost = round(max(0.0, selling_price - non_purchase_var), 2)
        max_viable_unit_cost_label = (
            f"Trần giá nhập tạm tính trước chi phí chưa khai báo (₫/{pricing_unit})"
            if has_unknown_costs
            else f"Giá nhập tối đa để không lỗ mỗi {pricing_unit}"
        )
        if self_produced:
            max_viable_unit_cost_label = "Trần nguyên liệu sau hao hụt, trước công và chi phí cố định" + (" (tạm tính)" if has_unknown_costs else "")
        calculations.append(
            {
                "metric_id": "max_viable_unit_cost_vnd",
                "label": max_viable_unit_cost_label,
                "value": max_viable_unit_cost,
                "formatted_value": f"{_fmt_vnd(max_viable_unit_cost)}/{pricing_unit}",
                "formula": "Giá bán × (1 - % phí bán đã biết) - Các chi phí biến đổi đã khai báo",
                "parameters_used": [
                    {"name": f"Giá bán (1 {pricing_unit})", "value": selling_price, "formatted_value": _fmt_vnd(selling_price), "source": price_src, "status": price_status},
                    {"name": "Phí bán (%)", "value": selling_fee_pct, "formatted_value": f"{selling_fee_pct:g}%" if selling_fee_pct is not None else "Chưa biết (chưa trừ)", "source": fee_src, "status": fee_status},
                ],
                "assumptions": (
                    [
                        f"Đơn vị tính: 1 {pricing_unit}. Đây là mức trần tạm tính trước khi trừ các khoản chưa khai báo ({unknown_short_list}) — chưa phải ngưỡng bảo đảm hòa vốn.",
                    ]
                    if has_unknown_costs
                    else [f"Đơn vị tính: 1 {pricing_unit}. Chưa tính chi phí cố định hàng tháng."]
                ),
                "limitations": list(unknown_cost_items),
            }
        )

    # B. Min viable selling price (conditional lower bound when variable costs are missing!)
    if landed_cost is not None:
        min_viable_selling_price = round(
            (landed_cost + float(marketing_per_unit or 0.0) + float(return_drag or 0.0) + float(outbound or 0.0))
            / (1.0 - fee_rate),
            2,
        )
        min_viable_selling_price_label = (
            f"Giá bán tối thiểu tạm tính trước chi phí chưa khai báo (₫/{pricing_unit})"
            if has_unknown_costs
            else f"Giá bán tối thiểu để hòa vốn mỗi {pricing_unit}"
        )
        if self_produced:
            min_viable_selling_price_label += " (trước công người làm)"
        calculations.append(
            {
                "metric_id": "min_viable_selling_price_vnd",
                "label": min_viable_selling_price_label,
                "value": min_viable_selling_price,
                "formatted_value": f"{_fmt_vnd(min_viable_selling_price)}/{pricing_unit}",
                "formula": "(Giá vốn đưa hàng về + Marketing + Giao hàng người bán chịu + Tổn thất hoàn/lỗi đã biết) / (1 - % phí bán đã biết)",
                "parameters_used": [
                    {"name": f"Giá vốn đã biết (1 {pricing_unit})", "value": landed_cost, "formatted_value": _fmt_vnd(landed_cost), "source": unit_cost_src, "status": unit_cost_status},
                    {"name": "Phí bán (%)", "value": selling_fee_pct, "formatted_value": f"{selling_fee_pct:g}%" if selling_fee_pct is not None else "Chưa biết (chưa trừ)", "source": fee_src, "status": fee_status},
                ],
                "assumptions": (
                    [
                        f"Đơn vị tính: 1 {pricing_unit}. Chưa trừ các chi phí chưa khai báo ({unknown_short_list}) nên giá hòa vốn thực tế có thể cao hơn mức này.",
                    ]
                    if has_unknown_costs
                    else [f"Đơn vị tính: 1 {pricing_unit}. Mức giá tối thiểu để lãi đóng góp bằng 0 trước chi phí cố định."]
                ),
                "limitations": list(unknown_cost_items),
            }
        )

    # C. Contribution margin & Max CAC (when both user landed_cost and selling_price are known!)
    var_selling_cost = (
        round(selling_price * fee_rate + float(marketing_per_unit or 0.0) + float(outbound or 0.0), 2)
        if selling_price is not None
        else None
    )
    if landed_cost is not None and selling_price is not None:
        assert var_selling_cost is not None
        contribution_margin = round(
            selling_price - landed_cost - var_selling_cost - float(return_drag or 0.0), 2
        )
        contribution_margin_pct = round((contribution_margin / selling_price) * 100.0, 1) if selling_price > 0 else 0.0

        margin_before_mkt = selling_price - landed_cost - (selling_price * fee_rate) - float(return_drag or 0.0) - float(outbound or 0.0)
        max_cac_per_order = round(max(0.0, margin_before_mkt), 2)

        margin_label = (
            f"Biên tạm tính trước chi phí chưa khai báo (₫/{pricing_unit})"
            if has_unknown_costs
            else f"Lãi đóng góp mỗi {pricing_unit}"
        )
        if self_produced:
            margin_label = f"Lãi tiền mặt mỗi {pricing_unit}, chưa trừ công" + (" (tạm tính)" if has_unknown_costs else "")

        calculations.append(
            {
                "metric_id": "contribution_margin_per_unit_vnd",
                "label": margin_label,
                "value": contribution_margin,
                "formatted_value": f"{_fmt_vnd(contribution_margin)}/{pricing_unit} ({contribution_margin_pct:.1f}%)",
                "formula": (
                    "Giá bán - Giá nhập đã biết - Chi phí biến đổi đã khai báo (chưa trừ khoản chưa biết)"
                    if has_unknown_costs
                    else "Giá bán - Giá vốn đưa hàng về - Phí bán biến đổi - Chi phí hoàn/lỗi"
                ),
                "parameters_used": [
                    {"name": f"Giá bán (1 {pricing_unit})", "value": selling_price, "formatted_value": _fmt_vnd(selling_price), "source": price_src, "status": price_status},
                    {"name": f"Giá nhập (1 {pricing_unit})", "value": unit_cost, "formatted_value": _fmt_vnd(unit_cost), "source": unit_cost_src, "status": unit_cost_status},
                    {"name": "Phí bán biến đổi đã biết", "value": var_selling_cost, "formatted_value": _fmt_vnd(var_selling_cost), "source": fee_src, "status": fee_status},
                ],
                "assumptions": (
                    [
                        f"Đơn vị tính: 1 {pricing_unit}. Đây là biên tạm tính trước khi trừ {unknown_short_list} — không phải lãi ròng hay mức hòa vốn bảo đảm.",
                    ]
                    if has_unknown_costs
                    else [f"Đơn vị tính: 1 {pricing_unit}. Đã tính đủ các khoản chi phí biến đổi đã khai báo (chưa gồm chi phí cố định hàng tháng)."]
                ),
                "limitations": list(unknown_cost_items),
            }
        )
        calculations.append(
            {
                "metric_id": "max_cac_per_order_vnd",
                "label": (
                    f"Trần chi phí quảng cáo/tìm khách tạm tính mỗi {pricing_unit}"
                    if has_unknown_costs
                    else f"Chi phí tìm khách (CAC) tối đa mỗi {pricing_unit}"
                ),
                "value": max_cac_per_order,
                "formatted_value": f"{_fmt_vnd(max_cac_per_order)}/{pricing_unit}",
                "formula": "Giá bán × (1 - % phí bán đã biết) - Giá vốn đưa hàng về - Giao hàng người bán chịu - Chi phí hoàn/lỗi đã biết",
                "parameters_used": [
                    {"name": f"Giá bán (1 {pricing_unit})", "value": selling_price, "formatted_value": _fmt_vnd(selling_price), "source": price_src, "status": price_status},
                    {"name": f"Giá vốn đã biết (1 {pricing_unit})", "value": landed_cost, "formatted_value": _fmt_vnd(landed_cost), "source": unit_cost_src, "status": unit_cost_status},
                ],
                "assumptions": (
                    [f"Nếu cộng thêm các chi phí chưa khai báo ({unknown_short_list}), trần chi phí tìm khách thực tế sẽ thấp hơn mức này."]
                    if has_unknown_costs
                    else ["Vượt mức này trên mỗi đơn sẽ khiến đơn hàng bị lỗ trực tiếp (chưa tính chi phí cố định)."]
                ),
                "limitations": list(unknown_cost_items[:3]),
            }
        )

    # D. Breakeven units (computable even without expected monthly volume, strictly labeled conditional when unknown costs exist)
    breakeven_units: Optional[int] = None
    breakeven_revenue: Optional[float] = None
    breakeven_status = "missing_unit_economics"
    breakeven_note = "Chưa đủ giá nhập và giá bán có căn cứ để tính ngưỡng hòa vốn."
    capex_payback_units: Optional[int] = None

    if contribution_margin is not None:
        breakeven_label = (
            "Ngưỡng hòa vốn tạm tính (có điều kiện)"
            if has_unknown_costs
            else "Số đơn hòa vốn mỗi tháng"
        )
        if self_produced:
            breakeven_label += " (trước công người làm)"
        if contribution_margin <= 0:
            breakeven_status = "non_positive_margin"
            breakeven_note = (
                f"Không tồn tại điểm hòa vốn vì biên mỗi {pricing_unit} không dương ({_fmt_vnd(contribution_margin)}/{pricing_unit}). "
                "Cần giảm giá nhập/chi phí bán hoặc tăng giá bán."
            )
        else:
            if upfront_capex is not None and upfront_capex > 0:
                capex_payback_units = int(math.ceil(upfront_capex / contribution_margin))
            if fixed_monthly is None:
                breakeven_status = "missing_fixed_cost"
                breakeven_note = (
                    "Đã có biên dương tạm tính nhưng chưa biết chi phí cố định hàng tháng "
                    "(nhập 0 nếu chắc chắn không mất phí thuê chỗ/cố định)."
                )
            elif fixed_monthly == 0.0:
                breakeven_status = "zero_fixed_cost"
                breakeven_units = 0
                breakeven_revenue = 0.0
                if has_unknown_costs:
                    breakeven_note = (
                        f"Chi phí cố định hàng tháng bằng 0 ₫; biên tạm tính trước các chi phí chưa khai báo đang là "
                        f"{_fmt_vnd(contribution_margin)}/{pricing_unit}. Cần trừ đủ các chi phí còn thiếu để xác nhận lãi thực."
                    )
                else:
                    breakeven_note = (
                        f"Chi phí cố định hàng tháng bằng 0 ₫ và lãi đóng góp dương ({_fmt_vnd(contribution_margin)}/{pricing_unit}) — "
                        "có lãi đóng góp ngay từ đơn đầu tiên."
                    )
            else:
                breakeven_status = "computed"
                breakeven_units = int(math.ceil(fixed_monthly / contribution_margin))
                breakeven_revenue = round(breakeven_units * float(selling_price or 0.0), 2)
                cond_tail = (
                    " (ngưỡng tối thiểu tạm tính — số đơn thực tế sẽ cao hơn nếu phát sinh thêm các chi phí chưa khai báo)"
                    if has_unknown_costs
                    else ""
                )
                breakeven_note = (
                    f"Cần bán tối thiểu {breakeven_units} {pricing_unit}/tháng (doanh thu ~{_fmt_vnd(breakeven_revenue)}) "
                    f"để bù chi phí cố định {_fmt_vnd(fixed_monthly)}/tháng{cond_tail}."
                )

        calculations.append(
            {
                "metric_id": "breakeven_units_per_month",
                "label": breakeven_label,
                "value": breakeven_units,
                "formatted_value": (
                    f"{breakeven_units} {pricing_unit}/tháng"
                    if breakeven_units is not None
                    else "Chưa đủ dữ liệu" if breakeven_status == "missing_fixed_cost" else "Không thể hòa vốn"
                ),
                "formula": "ceil(Chi phí cố định hàng tháng / Biên đóng góp đã tính mỗi đơn vị)",
                "parameters_used": [
                    {"name": "Chi phí cố định/tháng", "value": fixed_monthly, "formatted_value": _fmt_vnd(fixed_monthly), "source": fixed_src, "status": fixed_status},
                    {"name": margin_label or "Lãi đóng góp/đơn", "value": contribution_margin, "formatted_value": _fmt_vnd(contribution_margin), "source": "Tính từ bước kinh tế từng đơn", "status": "inferred"},
                ],
                "assumptions": (
                    [f"Có điều kiện: chưa trừ {unknown_short_list}; nếu các chi phí này phát sinh, số đơn hòa vốn thực tế sẽ tăng lên."]
                    if has_unknown_costs
                    else ["Tính theo chi phí cố định và biên đóng góp đã khai báo, không cần ước lượng sẵn lượng bán."]
                ),
                "limitations": [breakeven_note] if breakeven_status != "computed" else list(unknown_cost_items[:3]),
            }
        )

    # E. Upfront cash requirement & inventory capacity
    upfront_non_inventory = float(upfront_capex or 0.0) + float(deposit_vnd or 0.0)
    max_affordable_units: Optional[int] = None
    if landed_cost is not None and landed_cost > 0:
        max_affordable_units = max(0, int(math.floor(max(0.0, capital_vnd - upfront_non_inventory) / landed_cost)))

    if initial_batch_units is not None and landed_cost is not None:
        upfront_cash_required = round(upfront_non_inventory + initial_batch_units * landed_cost, 2)
        upfront_basis = (
            f"Gồm chi phí ban đầu + cọc ({_fmt_vnd(upfront_non_inventory)}) + lô nhập đầu "
            f"({int(round(initial_batch_units))} {pricing_unit} × {_fmt_vnd(landed_cost)})."
        )
    elif upfront_non_inventory > 0:
        upfront_cash_required = round(upfront_non_inventory, 2)
        upfront_basis = f"Chi phí thiết bị/tiền cọc ứng trước đã khai báo ({_fmt_vnd(upfront_non_inventory)}); chưa tính tiền nhập lô hàng."
    else:
        upfront_cash_required = None
        upfront_basis = (
            f"Tạm đối chiếu với trần vốn bạn dự định dành ra ({_fmt_vnd(capital_vnd)}) "
            "vì chưa chốt quy mô lô nhập đầu — đây là trần vốn, chưa phải số tiền cần chi ngay."
        )

    # F. Profit vs Cashflow vs Inventory separation (3 scenarios ONLY when volume IS known!)
    scenarios: List[Dict[str, Any]] = []
    sensitivity: List[Dict[str, Any]] = []
    monthly_profit_status = "unknown_volume"
    monthly_profit_note = (
        "Chưa có ước lượng lượng bán thực tế mỗi tháng nên chưa khẳng định lợi nhuận tháng — "
        "chỉ tính kinh tế từng đơn vị và ngưỡng hòa vốn khi có đủ dữ liệu."
    )
    if expected_units is not None and expected_units > 0:
        missing_scenario_inputs = []
        if contribution_margin is None:
            missing_scenario_inputs.append("giá bán và chi phí từng đơn")
        if fixed_monthly is None:
            missing_scenario_inputs.append("chi phí cố định")
        if payout_delay_days is None:
            missing_scenario_inputs.append("lịch thu/đối soát tiền")
        if self_produced and capacity is None:
            missing_scenario_inputs.append("phút sản xuất và xử lý đơn")
        if missing_scenario_inputs:
            monthly_profit_status = "missing_scenario_inputs"
            monthly_profit_note = "Đã có sản lượng dự kiến; chưa tính kịch bản nhiều kỳ khi chưa rõ " + ", ".join(missing_scenario_inputs) + "."

    if (
        contribution_margin is not None
        and landed_cost is not None
        and selling_price is not None
        and expected_units is not None
        and expected_units > 0
        and fixed_monthly is not None
        and payout_delay_days is not None
        and (not self_produced or capacity is not None)
    ):
        monthly_profit_status = "scenario_computed"
        monthly_profit_note = (
            "Đã tách riêng lợi nhuận hoạt động, dòng tiền thực thu/chi và tiền nằm trong hàng tồn kho."
            + (
                f" Lưu ý: chưa trừ các khoản chưa khai báo ({unknown_short_list})."
                if has_unknown_costs
                else ""
            )
        )
        eff_var_sell = float(var_selling_cost or 0.0)
        eff_ret = float(return_drag or 0.0)
        horizon = 3

        for sc_id, sc_label, mult, price_mult, sc_note in (
            ("slow", "Kịch bản bán chậm", 0.55, 0.95, "Giả định lượng bán 55% mức cơ sở và giảm giá 5%."),
            ("base", "Kịch bản cơ sở", 1.0, 1.0, "Theo lượng bán và giá bán bạn cung cấp."),
            ("good", "Kịch bản bán tốt", 1.35, 1.0, "Giả định lượng bán 135% mức cơ sở (bị chặn bởi tồn kho và tiền nhập lại)."),
        ):
            requested_demand = float(max(0, round(expected_units * mult)))
            sc_demand = min(requested_demand, capacity) if capacity is not None else requested_demand
            sc_price = round(selling_price * price_mult, 2)
            sc_var_sell = max(0.0, eff_var_sell - (selling_price - sc_price) * fee_rate)
            sc_res = _run_cashflow_horizon(
                scenario_id=sc_id,
                label=sc_label,
                horizon_months=horizon,
                capital_vnd=capital_vnd,
                upfront_capex_vnd=upfront_non_inventory,
                monthly_fixed_cost_vnd=fixed_monthly,
                monthly_demand_units=sc_demand,
                selling_price_vnd=sc_price,
                landed_unit_cost_vnd=landed_cost,
                variable_selling_cost_vnd=sc_var_sell,
                return_defect_drag_vnd=eff_ret,
                fulfillment_mode=fulfillment,
                payment_terms="supplier_prepaid",
                payout_delay_days=payout_delay_days,
                explicit_initial_batch_units=initial_batch_units,
                liquidation_recovery_pct=None,
                assumptions=[
                    ScenarioAssumption(
                        parameter="Sản lượng nhu cầu/tháng",
                        value_label=f"{sc_demand:g} {pricing_unit}/tháng",
                        basis="user_confirmed" if sc_id == "base" else "explicit_assumption",
                        note=sc_note,
                    )
                ],
            )
            scenarios.append(
                {
                    "scenario_id": sc_id,
                    "label": sc_label,
                    "horizon_months": horizon,
                    "monthly_demand_units": sc_demand,
                    "requested_monthly_units": requested_demand,
                    "capacity_limited": sc_demand < requested_demand,
                    "owner_labor_cost_vnd": round(sc_res.total_units_sold * labor_per_unit, 2) if labor_per_unit is not None else None,
                    "profit_after_owner_labor_vnd": round(sc_res.total_operating_profit_vnd - sc_res.total_units_sold * labor_per_unit, 2) if labor_per_unit is not None else None,
                    "is_conditional": has_unknown_costs,
                    "probability": None,
                    "total_units_sold": sc_res.total_units_sold,
                    "total_operating_profit_vnd": sc_res.total_operating_profit_vnd,
                    "average_monthly_operating_profit_vnd": sc_res.average_monthly_operating_profit_vnd,
                    "ending_cash_vnd": sc_res.ending_cash_vnd,
                    "min_cash_balance_vnd": sc_res.min_cash_balance_vnd,
                    "ending_inventory_units": sc_res.ending_inventory_units,
                    "ending_inventory_value_vnd": sc_res.ending_inventory_value_vnd,
                    "receivables_ending_vnd": sc_res.receivables_ending_vnd,
                    "profitable_but_cash_constrained": sc_res.profitable_but_cash_constrained,
                    "assumption_note": sc_note + " Giả định thận trọng: ứng tiền mua vật tư/hàng trước khi thu khách; chưa dùng tiền đặt trước của khách để tài trợ vốn.",
                }
            )

        base_sc = next((s for s in scenarios if s["scenario_id"] == "base"), None)
        if base_sc is not None:
            for driver_key, driver_label, shock_label, d_mult, p_mult, c_mult, f_mult in (
                ("expected_price_vnd", f"Giá bán mỗi {pricing_unit}", "Giảm 10%", 1.0, 0.90, 1.0, 1.0),
                ("unit_cost_vnd", f"Giá vốn mỗi {pricing_unit}", "Tăng 10%", 1.0, 1.0, 1.10, 1.0),
                ("expected_monthly_units", "Sản lượng bán/tháng", "Giảm 30%", 0.70, 1.0, 1.0, 1.0),
                ("monthly_fixed_rent_vnd", "Chi phí cố định/tháng", "Tăng 20%", 1.0, 1.0, 1.0, 1.20),
            ):
                if driver_key == "monthly_fixed_rent_vnd" and fixed_monthly == 0:
                    continue
                sh_price = round(selling_price * p_mult, 2)
                sh_landed = round(landed_cost * c_mult, 2)
                sh_demand = float(max(0, round(expected_units * d_mult)))
                if capacity is not None:
                    sh_demand = min(sh_demand, capacity)
                sh_fixed = round(fixed_monthly * f_mult, 2)
                sh_var = max(0.0, eff_var_sell - (selling_price - sh_price) * fee_rate)
                sh_res = _run_cashflow_horizon(
                    scenario_id="base",
                    label="sensitivity",
                    horizon_months=horizon,
                    capital_vnd=capital_vnd,
                    upfront_capex_vnd=upfront_non_inventory,
                    monthly_fixed_cost_vnd=sh_fixed,
                    monthly_demand_units=sh_demand,
                    selling_price_vnd=sh_price,
                    landed_unit_cost_vnd=sh_landed,
                    variable_selling_cost_vnd=sh_var,
                    return_defect_drag_vnd=eff_ret,
                    fulfillment_mode=fulfillment,
                    payment_terms="supplier_prepaid",
                    payout_delay_days=payout_delay_days,
                    explicit_initial_batch_units=initial_batch_units,
                    liquidation_recovery_pct=None,
                    assumptions=[],
                )
                sensitivity.append(
                    {
                        "driver_key": driver_key,
                        "driver_label": driver_label,
                        "shock_label": shock_label,
                        "metric_label": "Lợi nhuận hoạt động 3 tháng",
                        "base_value_vnd": base_sc["total_operating_profit_vnd"],
                        "shocked_value_vnd": sh_res.total_operating_profit_vnd,
                        "delta_vnd": round(sh_res.total_operating_profit_vnd - base_sc["total_operating_profit_vnd"], 2),
                        "shocked_ending_cash_vnd": sh_res.ending_cash_vnd,
                    }
                )
            sensitivity.sort(key=lambda item: abs(item["delta_vnd"]), reverse=True)
    elif contribution_margin is not None and landed_cost is not None and selling_price is not None:
        eff_var_sell = float(var_selling_cost or 0.0)
        eff_ret = float(return_drag or 0.0)
        for driver_key, driver_label, shock_label, new_cm in (
            (
                "expected_price_vnd",
                f"Giá bán mỗi {pricing_unit}",
                "Giảm 10%",
                round(selling_price * 0.90 * (1.0 - fee_rate) - landed_cost - float(marketing_per_unit or 0.0) - float(outbound or 0.0) - eff_ret, 2),
            ),
            (
                "unit_cost_vnd",
                f"Giá vốn mỗi {pricing_unit}",
                "Tăng 10%",
                round(selling_price - landed_cost * 1.10 - eff_var_sell - eff_ret, 2),
            ),
        ):
            sensitivity.append(
                {
                    "driver_key": driver_key,
                    "driver_label": driver_label,
                    "shock_label": shock_label,
                    "metric_label": margin_label or f"Lãi đóng góp mỗi {pricing_unit}",
                    "base_value_vnd": contribution_margin,
                    "shocked_value_vnd": new_cm,
                    "delta_vnd": round(new_cm - contribution_margin, 2),
                    "shocked_ending_cash_vnd": None,
                }
            )
        sensitivity.sort(key=lambda item: abs(item["delta_vnd"]), reverse=True)

    # Determine readiness status honestly
    if contribution_margin is None:
        readiness_status = "exploratory_ready"
        readiness_summary = "Đã có hướng khám phá, công thức và phép thử; chưa khẳng định lợi nhuận khi giá bán/chi phí còn mở."
    elif scenarios:
        readiness_status = "scenario_ready"
        readiness_summary = (
            "Đã tính được kinh tế từng đơn vị, ngưỡng hòa vốn và kịch bản dòng tiền 3 tháng"
            + (" (có điều kiện do còn một số chi phí biến đổi chưa khai báo)." if has_unknown_costs else ".")
        )
    else:
        readiness_status = "unit_economics_only"
        readiness_summary = (
            "Đã tính được biên từng đơn vị và ngưỡng hòa vốn"
            + (" (tạm tính trước các chi phí chưa khai báo)" if has_unknown_costs else "")
            + ". " + monthly_profit_note
        )

    should_run_monte_carlo = bool(
        benchmark is not None
        and intake.sub_category_id not in (None, "unknown")
        and not self_produced
        and (intake.archetype not in {"INVENTORY_RESALE", "MICRO_OFFLINE_FNB"} or (
            not has_unknown_costs and expected_units is not None and fixed_monthly is not None
            and fulfillment != "preorder" and sales_channel == "online_marketplace"
        ))
        and (
            intake.archetype in {"PASSIVE_POOL_CRYPTO", "CREATOR_AFFILIATE", "TOOL_SKILL_INVEST"}
            or (unit_cost is not None or selling_price is not None or fixed_monthly is not None)
        )
    )

    cost_lines = []
    for key, label, value, status, source, unit in (
        ("unit_cost_vnd", "Nguyên liệu sau hao hụt" if self_produced else "Giá vốn/giá nhập", unit_cost, unit_cost_status, unit_cost_src, "VND/sp"),
        ("inbound_shipping_per_unit_vnd", "Vận chuyển đầu vào", inbound_ship, inbound_status, inbound_src, "VND/sp"),
        ("packaging_cost_per_unit_vnd", "Bao bì", packaging, pack_status, pack_src, "VND/sp"),
        ("outbound_shipping_per_unit_vnd", "Giao hàng người bán chịu", outbound, outbound_status, outbound_src, "VND/sp"),
        ("selling_fee_pct", "Phí bán hàng", selling_fee_pct, fee_status, fee_src, "%"),
        ("marketing_cost_per_unit_vnd", "Quảng cáo/tìm khách", marketing_per_unit, mkt_status, mkt_src, "VND/sp"),
        ("return_defect_drag_vnd", "Đổi trả/lỗi", return_drag, ret_status, ret_src, "VND/sp"),
        ("owner_labor_per_unit_vnd", "Công người làm (sản xuất + xử lý đơn)", labor_per_unit, "calculated" if labor_per_unit is not None else "unknown", "Phút × tiền công/giờ / 60", "VND/sp"),
    ):
        cost_lines.append({"key": key, "label": label, "value": value, "status": status, "source": source, "unit": unit})
    return {
        "production_mode": production_mode,
        "cost_lines": cost_lines,
        "production": {
            "material_cost_per_unit_vnd": material, "waste_rate_pct": waste,
            "production_minutes_per_unit": production_minutes, "handling_minutes_per_order": handling_minutes,
            "total_minutes_per_unit": total_minutes, "owner_hourly_rate_vnd": hourly_rate,
            "owner_labor_per_unit_vnd": labor_per_unit, "monthly_capacity_units": capacity,
            "monthly_capacity_upper_bound_units": production_capacity_upper,
            "labor_formula": "(Phút sản xuất + phút xử lý) × tiền công mục tiêu/giờ / 60",
            "cash_contribution_per_unit_vnd": contribution_margin,
            "contribution_after_owner_labor_vnd": round(contribution_margin - labor_per_unit, 2) if contribution_margin is not None and labor_per_unit is not None else None,
            "breakeven_after_owner_labor_units": math.ceil(fixed_monthly / (contribution_margin - labor_per_unit)) if contribution_margin is not None and labor_per_unit is not None and contribution_margin > labor_per_unit and fixed_monthly is not None else None,
            "minimum_price_after_owner_labor_vnd": round((landed_cost + float(marketing_per_unit or 0) + float(return_drag or 0) + float(outbound or 0) + labor_per_unit) / (1 - fee_rate), 2) if landed_cost is not None and labor_per_unit is not None and fee_rate < 1 else None,
            "note": "Công suất là trần theo giờ đã khai báo, chưa phải dự báo lượng bán. Lãi tiền mặt chưa trừ công người làm." if self_produced else "Thời gian xử lý đơn tách khỏi thời gian sản xuất.",
        },
        "readiness_status": readiness_status,
        "readiness_summary": readiness_summary,
        "should_run_monte_carlo": should_run_monte_carlo,
        "sales_channel": sales_channel,
        "selling_fee_pct_applied": selling_fee_pct,
        "selling_fee_note": fee_src,
        "payout_delay_days": payout_delay_days,
        "payout_schedule_note": payout_note,
        "unit_economics": {
            "pricing_unit": pricing_unit,
            "pricing_unit_status": pricing_unit_status,
            "unit_cost_vnd": unit_cost,
            "landed_unit_cost_vnd": landed_cost,
            "selling_price_vnd": selling_price,
            "variable_selling_cost_vnd": var_selling_cost,
            "return_defect_drag_vnd": return_drag,
            "contribution_margin_per_unit_vnd": contribution_margin,
            "contribution_margin_pct": contribution_margin_pct,
            "margin_label": margin_label,
            "is_upper_bound_due_to_unknown_costs": has_unknown_costs,
            "unknown_cost_items": unknown_cost_items,
            "cost_statuses": cost_statuses,
            "market_price_reference_range": market_price_ref_range,
            "market_price_reference_unit": market_price_ref_unit,
            "wholesale_cost_reference_range": wholesale_cost_ref_range,
            "wholesale_cost_reference_unit": wholesale_cost_ref_unit,
        },
        "thresholds": {
            "max_viable_unit_cost_vnd": max_viable_unit_cost,
            "max_viable_unit_cost_label": max_viable_unit_cost_label,
            "min_viable_selling_price_vnd": min_viable_selling_price,
            "min_viable_selling_price_label": min_viable_selling_price_label,
            "max_cac_per_order_vnd": max_cac_per_order,
            "breakeven_status": breakeven_status,
            "breakeven_label": breakeven_label,
            "breakeven_units_per_month": breakeven_units,
            "breakeven_revenue_per_month_vnd": breakeven_revenue,
            "breakeven_note": breakeven_note,
            "is_conditional_due_to_unknown_costs": has_unknown_costs,
            "capex_payback_units": capex_payback_units,
            "max_affordable_initial_units": max_affordable_units,
        },
        "financial_separation": {
            "capital_ceiling_vnd": capital_vnd,
            "upfront_is_lower_bound": upfront_cash_required is not None and (upfront_capex is None or deposit_vnd is None or has_unknown_costs),
            "upfront_cash_required_vnd": upfront_cash_required,
            "upfront_cash_basis": upfront_basis,
            "monthly_fixed_cost_vnd": fixed_monthly,
            "monthly_profit_status": monthly_profit_status,
            "monthly_profit_note": monthly_profit_note,
            "scenarios": scenarios,
        },
        "sensitivity": sensitivity,
        "calculations": calculations,
        "editable_assumptions": {
            "unit_cost_vnd": unit_cost,
            "expected_price_vnd": selling_price,
            "monthly_fixed_rent_vnd": fixed_monthly,
            "selling_fee_pct": selling_fee_pct,
            "expected_monthly_units": expected_units,
            "initial_batch_units": initial_batch_units,
            "inbound_shipping_per_unit_vnd": inbound_ship,
            "packaging_cost_per_unit_vnd": packaging,
            "marketing_cost_per_unit_vnd": marketing_per_unit,
            "minutes_per_order": user_params.get("minutes_per_order", {}).get("value"),
            "deposit_vnd": deposit_vnd,
            "return_rate_pct": return_rate_pct,
            "return_handling_cost_vnd": return_handling,
            "sunk_equipment_capex_vnd": upfront_capex,
            "payout_delay_days": payout_delay_days,
            "material_cost_per_unit_vnd": material,
            "waste_rate_pct": waste,
            "production_minutes_per_unit": production_minutes,
            "owner_hourly_rate_vnd": hourly_rate,
            "outbound_shipping_per_unit_vnd": outbound,
        },
    }


# ---------------------------------------------------------------------------
# Step 6: Personal Cash & Time Fit
# ---------------------------------------------------------------------------


def evaluate_resource_fit(
    *,
    economics: Dict[str, Any],
    cashflow_stress: Dict[str, Any],
    user_params: Dict[str, Dict[str, Any]],
    capital_vnd: float,
    weekly_hours: float,
    minimum_reserve_months: int,
) -> Dict[str, Any]:
    """Step 6: Compare upfront cash, payout schedule, living reserve, and required hours against user resources."""
    fin_sep = economics.get("financial_separation") or {}
    thresholds = economics.get("thresholds") or {}

    # Preserve valid 0.0 (never replace 0.0 with capital_vnd via `or`!)
    raw_upfront = fin_sep.get("upfront_cash_required_vnd")
    upfront_cash = float(raw_upfront) if raw_upfront is not None else None
    upfront_partial = bool(fin_sep.get("upfront_is_lower_bound"))
    payout_note = str(economics.get("payout_schedule_note") or "Chưa rõ lịch thu tiền.")

    cf_provided = bool(cashflow_stress.get("cashflow_provided"))
    if cf_provided:
        liq = float(cashflow_stress.get("liquidity_before_invest_vnd") or 0.0)
        essential = float(cashflow_stress.get("monthly_essential_outflow_vnd") or 0.0)
        required_reserve = round(essential * minimum_reserve_months, 2)
        safe_surplus = round(max(0.0, liq - required_reserve), 2)
        remaining_after_upfront = round(liq - upfront_cash, 2) if upfront_cash is not None else None
        runway = round(max(0.0, remaining_after_upfront) / essential, 2) if essential > 0 and remaining_after_upfront is not None else None

        if upfront_cash is None:
            cash_status = "upfront_unknown"
            cash_note = f"Trần vốn là {_fmt_vnd(capital_vnd)}; phần tiền mặt sau dự phòng là {_fmt_vnd(safe_surplus)}. Chưa chốt lô/dụng cụ nên chưa xác định tiền thực cần ứng trước."
        elif upfront_cash > liq:
            cash_status = "insufficient_liquidity"
            cash_note = (
                f"Tiền cần ứng trước ({_fmt_vnd(upfront_cash)}) vượt quá tiền mặt sẵn có ({_fmt_vnd(liq)})."
            )
        elif remaining_after_upfront < required_reserve:
            cash_status = "below_minimum_reserve"
            cash_note = (
                f"Nếu ứng trước {_fmt_vnd(upfront_cash)}, tiền còn lại ({_fmt_vnd(remaining_after_upfront)}) "
                f"thấp hơn quỹ sinh hoạt cần giữ {minimum_reserve_months} tháng ({_fmt_vnd(required_reserve)})."
            )
        elif upfront_partial:
            cash_status = "upfront_partial"
            cash_note = f"Phần ứng trước đã biết ít nhất {_fmt_vnd(upfront_cash)}; tiền còn lại tối đa {_fmt_vnd(remaining_after_upfront)}. Còn khoản chưa chốt nên chưa xác nhận đủ vốn hoặc quỹ dự phòng sau khi chi."
        else:
            cash_status = "within_reserve_limit"
            cash_note = (
                f"Nếu ứng trước {_fmt_vnd(upfront_cash)}, vẫn giữ được {_fmt_vnd(remaining_after_upfront)} "
                f"(đạt ngưỡng dự phòng {minimum_reserve_months} tháng = {_fmt_vnd(required_reserve)})."
            )
    else:
        required_reserve = None
        safe_surplus = None
        remaining_after_upfront = None
        runway = None
        cash_status = "cashflow_not_provided"
        cash_note = (
            "Chưa gắn hồ sơ dòng tiền cá nhân nên chưa kiểm tra được quỹ sinh hoạt còn lại; "
            "không tự kết luận đủ khả năng chịu rủi ro tiền mặt."
        )

    if upfront_cash is not None and upfront_cash > capital_vnd:
        cash_status = "exceeds_capital_ceiling"
        cash_note = f"Phần tiền ứng trước đã biết ({_fmt_vnd(upfront_cash)}) vượt trần vốn bạn dành ra ({_fmt_vnd(capital_vnd)}). Giảm quy mô trước khi chi tiền. " + cash_note

    cash_fit = {
        "status": cash_status,
        "cashflow_provided": cf_provided,
        "upfront_cash_required_vnd": upfront_cash,
        "upfront_is_lower_bound": upfront_partial,
        "payout_schedule_note": payout_note,
        "minimum_reserve_months": minimum_reserve_months,
        "required_living_reserve_vnd": required_reserve,
        "safe_surplus_after_reserve_vnd": safe_surplus,
        "remaining_liquidity_after_upfront_vnd": remaining_after_upfront,
        "post_upfront_runway_months": runway,
        "note": cash_note,
    }

    # Time fit check (NEVER conclude sufficient time if minutes_per_order or breakeven_units is missing!)
    minutes_per_order = (economics.get("production") or {}).get("total_minutes_per_unit")
    if economics.get("production_mode") != "self_produced":
        minutes_per_order = (user_params.get("minutes_per_order") or {}).get("value")
    be_units = thresholds.get("breakeven_units_per_month")
    be_status = thresholds.get("breakeven_status")
    monthly_hours_available = round(max(0.0, weekly_hours) * 4.33, 1)

    if be_status == "non_positive_margin":
        time_fit = {
            "status": "not_viable_margin",
            "weekly_hours_available": weekly_hours,
            "monthly_hours_available": monthly_hours_available,
            "minutes_per_order": minutes_per_order,
            "breakeven_units_per_month": None,
            "hours_needed_for_breakeven_per_month": None,
            "hours_needed_per_week": None,
            "limitation": "Biên mỗi đơn không dương nên chưa có ngưỡng hòa vốn để quy đổi thời gian.",
            "note": "Cần sửa bài toán giá bán/chi phí trước khi đánh giá quỹ giờ.",
        }
    elif minutes_per_order is None or be_units is None:
        missing_parts: List[str] = []
        if minutes_per_order is None:
            missing_parts.append("thời gian xử lý mỗi đơn (phút/đơn)")
        if be_units is None:
            missing_parts.append("số đơn hòa vốn hàng tháng")
        lim = (
            f"Cần bổ sung {' và '.join(missing_parts)} để quy đổi số giờ cần đạt ngưỡng hòa vốn — "
            "chưa kết luận quỹ thời gian hiện có là đủ."
        )
        time_fit = {
            "status": "insufficient_data",
            "weekly_hours_available": weekly_hours,
            "monthly_hours_available": monthly_hours_available,
            "minutes_per_order": minutes_per_order,
            "breakeven_units_per_month": be_units,
            "hours_needed_for_breakeven_per_month": None,
            "hours_needed_per_week": None,
            "limitation": lim,
            "note": lim,
        }
    else:
        hours_month = round((float(be_units) * float(minutes_per_order)) / 60.0, 1)
        hours_week = round(hours_month / 4.33, 1)
        if hours_month > monthly_hours_available:
            t_status = "exceeds_time_budget"
            t_note = (
                f"Để đạt ngưỡng hòa vốn {be_units} đơn/tháng (với {minutes_per_order:g} phút/đơn) cần khoảng "
                f"{hours_month} giờ/tháng (~{hours_week} giờ/tuần), vượt quá quỹ {weekly_hours:g} giờ/tuần hiện có."
            )
        elif monthly_hours_available > 0 and hours_month >= monthly_hours_available * 0.8:
            t_status = "tight_time_budget"
            t_note = (
                f"Đạt ngưỡng hòa vốn {be_units} đơn/tháng cần ~{hours_month} giờ/tháng (~{hours_week} giờ/tuần), "
                f"chiếm sát quỹ {weekly_hours:g} giờ/tuần của bạn — dễ quá tải nếu có việc đột xuất."
            )
        else:
            t_status = "within_time_budget"
            t_note = (
                f"Đạt ngưỡng hòa vốn {be_units} đơn/tháng (với {minutes_per_order:g} phút/đơn) cần ~{hours_month} giờ/tháng "
                f"(~{hours_week} giờ/tuần), nằm trong quỹ {weekly_hours:g} giờ/tuần đã khai báo."
            )
        time_fit = {
            "status": t_status,
            "weekly_hours_available": weekly_hours,
            "monthly_hours_available": monthly_hours_available,
            "minutes_per_order": float(minutes_per_order),
            "breakeven_units_per_month": int(be_units),
            "hours_needed_for_breakeven_per_month": hours_month,
            "hours_needed_per_week": hours_week,
            "limitation": None if weekly_hours <= 25 else "Quỹ giờ > 25 giờ/tuần có nguy cơ ảnh hưởng lịch học/công việc chính.",
            "note": t_note,
        }

    return {
        "cash_fit": cash_fit,
        "time_fit": time_fit,
    }


# ---------------------------------------------------------------------------
# Step 7: Decision Summary & Concrete Experiment Proposal
# ---------------------------------------------------------------------------


def build_decision_and_experiment(
    *,
    intake: VentureIntakeResult,
    understanding: Dict[str, Any],
    economics: Dict[str, Any],
    resource_fit: Dict[str, Any],
    user_params: Dict[str, Dict[str, Any]],
    verdict: str,
    capital_vnd: float,
    market_reference: Optional[Dict[str, Any]] = None,
    clarification: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Step 7: Answer the core decision questions, summarize concrete progress, and design a grounded experiment.

    - Strictly separates user capital ceiling, actual trial outlay, and acceptable loss limit.
    - NEVER defaults to full capital or a hardcoded 5-unit batch when unit cost or batch size is unknown.
    """
    product = (
        (understanding.get("product_specific") or {}).get("value")
        or (understanding.get("product") or {}).get("value")
        or "sản phẩm dự kiến"
    )
    pricing_unit = str((understanding.get("pricing_unit") or {}).get("value") or "sản phẩm")
    sourcing = (understanding.get("sourcing_channel") or {}).get("value")
    sales_ch = str((understanding.get("sales_channel") or {}).get("value") or "unknown")
    sales_label = _SALES_CHANNEL_LABELS.get(sales_ch, "kênh bán chưa chốt")

    cash_fit = resource_fit.get("cash_fit") or {}
    time_fit = resource_fit.get("time_fit") or {}
    safe_surplus = cash_fit.get("safe_surplus_after_reserve_vnd")
    user_capital_ceiling = int(round(max(float(capital_vnd), 0.0)))
    safe_cashflow_ceiling = (
        int(round(max(float(safe_surplus), 0.0))) if safe_surplus is not None else None
    )
    user_max_loss = (user_params.get("max_acceptable_test_loss_vnd") or {}).get("value")
    acceptable_loss_limit = (
        int(round(max(float(user_max_loss), 0.0))) if user_max_loss is not None else None
    )

    if verdict == "SCAM_BLOCK" or intake.is_scam_blocked:
        decision = {
            "viability_conditions": [
                "Không có điều kiện khả thi — mô hình có dấu hiệu bẫy tài chính/lừa đảo và đã bị ngắt mạch."
            ],
            "highest_impact_assumption": {
                "parameter": "scam_pattern",
                "label": "Tính hợp pháp và cơ chế dòng tiền của đối tác",
                "reason": intake.trap_mechanism_explanation or "Phát hiện cấu trúc lừa đảo từ mô tả gốc.",
            },
            "pre_capital_measurement": "Không chi bất kỳ khoản tiền nào (0 ₫); dừng tương tác và xác minh qua kênh cơ quan chức năng.",
            "known_useful_facts": [
                "Đã phát hiện dấu hiệu lừa đảo từ mô tả và khóa ngân sách thử nghiệm về 0 ₫."
            ],
            "compared_options_summary": None,
            "next_confirmation_needed": "Dừng giao dịch, lưu bằng chứng nếu đã tương tác.",
            "current_actionable_decision": "Không chuyển khoản, không đặt cọc và không tham gia mô hình này.",
        }
        experiment = {
            "is_enabled": False,
            "experiment_name": "Ngắt mạch bảo vệ vốn (0 ₫)",
            "objective": "Bảo toàn 100% số tiền hiện có khỏi dấu hiệu bẫy tài chính.",
            "steps": [
                "Không chuyển khoản đặt cọc, phí kích hoạt, tiền nạp đơn hộ hoặc vay app.",
                "Chụp màn hình đoạn chat, số tài khoản, đường dẫn và rời khỏi nhóm mời chào.",
                "Kiểm tra cảnh báo chính thức trên Cổng thông tin Bộ Công An nếu đã lỡ tương tác.",
            ],
            "metrics_to_record": ["Bằng chứng giao dịch / tài khoản đối tác (nếu đã phát sinh)."],
            "evaluation_criteria": "Dừng hoàn toàn — không thử nghiệm dưới bất kỳ mức vốn nào.",
            "trial_stage": "blocked",
            "trial_budget_vnd": 0,
            "user_capital_ceiling_vnd": user_capital_ceiling,
            "safe_cashflow_ceiling_vnd": safe_cashflow_ceiling,
            "acceptable_loss_limit_vnd": acceptable_loss_limit,
            "pilot_batch_units": None,
            "budget_basis": "Khóa cứng 0 ₫ vì phát hiện dấu hiệu lừa đảo.",
            "methodology_note": "Ngắt mạch ngay ở Bước 2 để bảo toàn toàn bộ vốn.",
        }
        return decision, experiment

    ue = economics.get("unit_economics") or {}
    thresholds = economics.get("thresholds") or {}
    sensitivity = economics.get("sensitivity") or []
    has_unknown_costs = bool(ue.get("is_upper_bound_due_to_unknown_costs"))
    unknown_costs = list(ue.get("unknown_cost_items") or [])
    offers = list((market_reference or {}).get("exploratory_offers") or [])
    clar_questions = list((clarification or {}).get("questions") or [])

    # 1. Viability conditions
    conditions: List[str] = []
    min_price = thresholds.get("min_viable_selling_price_vnd")
    max_cost = thresholds.get("max_viable_unit_cost_vnd")
    be_units = thresholds.get("breakeven_units_per_month")
    be_status = thresholds.get("breakeven_status")
    cm = ue.get("contribution_margin_per_unit_vnd")
    cond_suffix = " (tạm tính trước các chi phí chưa khai báo)" if has_unknown_costs else ""

    if cm is not None and cm <= 0:
        conditions.append(
            f"Phải đưa biên mỗi {pricing_unit} lên dương (bán cao hơn {_fmt_vnd(min_price)}/{pricing_unit} "
            f"hoặc hạ giá nhập xuống dưới {_fmt_vnd(max_cost)}/{pricing_unit}{cond_suffix})."
        )
    else:
        if min_price is not None:
            conditions.append(
                f"Giữ giá bán thực tế cao hơn {_fmt_vnd(min_price)}/{pricing_unit}{cond_suffix}."
            )
        if max_cost is not None and ue.get("unit_cost_vnd") is None:
            conditions.append(
                f"Tìm nguồn nhập có tổng giá về tay dưới {_fmt_vnd(max_cost)}/{pricing_unit}{cond_suffix}."
            )
        if be_status == "computed" and be_units is not None:
            conditions.append(
                f"Đạt tối thiểu {be_units} {pricing_unit}/tháng để bù chi phí cố định hàng tháng{cond_suffix}."
            )
        elif be_status == "missing_fixed_cost":
            conditions.append("Xác nhận rõ chi phí cố định hàng tháng (thuê chỗ, gửi đồ...) để chốt số đơn hòa vốn.")

    if has_unknown_costs and cm is not None:
        conditions.append(
            f"Kiểm tra thêm các khoản biến đổi chưa khai báo ({', '.join(unknown_costs[:2])}) để chắc chắn biên thực vẫn dương."
        )

    if cash_fit.get("status") in {"insufficient_liquidity", "below_minimum_reserve", "exceeds_capital_ceiling"}:
        conditions.append(
            f"Giữ số tiền ứng trước trong trần vốn an toàn ({_fmt_vnd(min(capital_vnd, safe_surplus) if safe_surplus is not None else capital_vnd)})."
        )
    elif cash_fit.get("status") == "cashflow_not_provided":
        conditions.append("Gắn hồ sơ thu nhập & chi tiêu cá nhân để kiểm tra phần tiền ứng trước không chạm quỹ sinh hoạt.")

    if time_fit.get("status") == "exceeds_time_budget":
        conditions.append("Giảm thời gian xử lý mỗi đơn hoặc hạ chi phí cố định để số đơn hòa vốn nằm trong quỹ giờ mỗi tuần.")
    elif time_fit.get("status") == "insufficient_data" and be_units is not None:
        conditions.append("Đo thời gian thực tế cho mỗi đơn hàng để kiểm chứng có phù hợp với quỹ giờ mỗi tuần hay không.")

    if not conditions:
        conditions.append(
            f"Chốt rõ dòng sản phẩm/quy cách, kênh bán, giá nhập thực tế và giá bán cho '{product}' trước khi bỏ tiền nhập hàng."
        )

    # 2. Highest-impact assumption
    if sensitivity:
        top = sensitivity[0]
        highest_impact = {
            "parameter": top["driver_key"],
            "label": top["driver_label"],
            "reason": (
                f"Khi '{top['driver_label']}' biến động ({top['shock_label']}), "
                f"{top['metric_label'].lower()} thay đổi {_fmt_vnd(top['delta_vnd'])}."
            ),
        }
    elif (understanding.get("product_specific") or {}).get("value") is None and sales_ch == "unknown":
        highest_impact = {
            "parameter": "product_specific_and_sales_channel",
            "label": "Dòng sản phẩm/quy cách cụ thể và kênh bán",
            "reason": "Hai yếu tố này quyết định trực tiếp đơn vị tính giá, mức chiết khấu sỉ, phí bán hàng và nhóm khách mục tiêu.",
        }
    elif ue.get("unit_cost_vnd") is None or ue.get("selling_price_vnd") is None:
        highest_impact = {
            "parameter": "unit_cost_vnd_and_selling_price_vnd",
            "label": f"Chênh lệch giữa giá nhập về tay và giá bán thực tế (theo 1 {pricing_unit})",
            "reason": "Chưa có đủ giá nhập và giá bán trên cùng một quy cách nên chưa xác định được mỗi đơn bán ra lãi hay lỗ.",
        }
    else:
        highest_impact = {
            "parameter": "expected_monthly_units",
            "label": "Tốc độ bán thực tế (số đơn chốt được mỗi tháng)",
            "reason": "Lượng bán thực tế quyết định khả năng vượt ngưỡng hòa vốn và tránh kẹt vốn trong hàng tồn kho.",
        }

    # 3. Grounded Trial Budget (strictly separate ceiling vs actual trial spend vs acceptable loss!)
    landed = ue.get("landed_unit_cost_vnd")
    initial_batch = (user_params.get("initial_batch_units") or {}).get("value")
    pilot_units: Optional[int] = None
    trial_budget_vnd: Optional[int] = None
    trial_stage = "discovery_zero_cost"
    methodology_note = (
        "Chi phí phép thử chỉ được chốt khi đã có giá vốn thực tế và số lượng lô tối thiểu, "
        "tách riêng với trần vốn bạn dự định và giới hạn lỗ chấp nhận (không mặc định theo tỷ lệ % vốn cố định)."
    )

    if landed is not None and landed > 0 and initial_batch is not None and initial_batch > 0:
        pilot_units = int(round(float(initial_batch)))
        pilot_cost = round(pilot_units * float(landed), 2)
        constraints: List[Tuple[float, str]] = [
            (pilot_cost, f"chi phí lô thử {pilot_units} {pricing_unit} ({_fmt_vnd(pilot_cost)})")
        ]
        if acceptable_loss_limit is not None:
            constraints.append(
                (float(acceptable_loss_limit), f"mức lỗ tối đa bạn chấp nhận ({_fmt_vnd(acceptable_loss_limit)})")
            )
        if safe_cashflow_ceiling is not None:
            constraints.append(
                (float(safe_cashflow_ceiling), f"phần dư tiền mặt an toàn sau quỹ sinh hoạt ({_fmt_vnd(safe_cashflow_ceiling)})")
            )
        if user_capital_ceiling >= 0:
            constraints.append(
                (float(user_capital_ceiling), f"trần vốn bạn dự định ({_fmt_vnd(user_capital_ceiling)})")
            )

        binding_val, binding_desc = min(constraints, key=lambda pair: pair[0])
        trial_budget_vnd = int(round(max(0.0, binding_val)))
        trial_stage = "pilot_batch"
        if trial_budget_vnd < pilot_cost:
            budget_basis = (
                f"Lô thử {pilot_units} {pricing_unit} cần {_fmt_vnd(pilot_cost)}, nhưng bị giới hạn bởi {binding_desc}. "
                f"Chỉ nên hạ quy mô lô thử xuống tối đa {_fmt_vnd(trial_budget_vnd)}."
            )
            pilot_units = math.floor(trial_budget_vnd / landed)
            trial_budget_vnd = round(pilot_units * landed)
            if pilot_units == 0:
                trial_stage, pilot_units, trial_budget_vnd = "discovery_zero_cost", None, None
        else:
            budget_basis = f"Tính trực tiếp từ lô thử {pilot_units} {pricing_unit} × {_fmt_vnd(landed)}/{pricing_unit} = {_fmt_vnd(trial_budget_vnd)}."
    else:
        trial_stage = "discovery_zero_cost"
        trial_budget_vnd = None
        pilot_units = None
        if landed is None:
            budget_basis = (
                f"Chưa đề xuất chi tiền nhập hàng vì chưa chốt giá nhập về tay và số lượng lô tối thiểu. "
                f"Trần vốn bạn có thể dành ra là {_fmt_vnd(user_capital_ceiling)}, nhưng bước hiện tại nên làm khảo sát & xin báo giá với 0 ₫ trước."
            )
        else:
            budget_basis = (
                f"Đã có giá vốn dự kiến {_fmt_vnd(landed)}/{pricing_unit} nhưng chưa rõ số lượng lấy sỉ tối thiểu (MOQ) từ nhà cung cấp. "
                "Hãy xác nhận MOQ hoặc gom đặt trước 0 ₫ rồi nhập quy mô lô thử để chốt đúng số tiền cần chi."
            )

    # 4. Pre-capital measurement & Concrete Experiment Proposal tailored to stage, product & channel
    src_text = f" trên {sourcing}" if sourcing else ""
    if trial_stage == "discovery_zero_cost":
        if sales_ch == "offline_direct":
            pre_measure = (
                f"Xin báo giá sỉ (kèm số lượng lấy tối thiểu và phí ship về tay) cho '{product}'{src_text}, "
                "đối chiếu giá bán tại đúng điểm bán ngoài đời và hỏi nhu cầu đặt trước với chi phí 0 ₫ trước khi nhập hàng."
            )
            steps = [
                f"Hỏi giá sỉ từ 2–3 nguồn{src_text} cho đúng quy cách (1 {pricing_unit}), ghi rõ phí ship về tay, số lượng tối thiểu (MOQ) và điều kiện đổi hàng lỗi.",
                f"Khảo sát trực tiếp giá bán và sản phẩm bán chạy tại đúng điểm bán ngoài đời cho '{product}', đồng thời kiểm tra phí chỗ đứng (nếu có).",
                f"Chào thử / nhận đặt trước với 15–20 khách mục tiêu (0 ₫ nhập kho) để kiểm chứng mức giá khách sẵn sàng trả trước khi chốt lô thử.",
            ]
        elif sales_ch in {"online_marketplace", "hybrid"}:
            pre_measure = (
                f"Xin báo giá sỉ kèm MOQ cho đúng quy cách '{product}'{src_text}, kiểm tra biểu phí sàn + giá bán sau voucher của shop cạnh tranh, "
                "rồi nhập lại số liệu thực tế trước khi bỏ tiền nhập hàng."
            )
            steps = [
                f"Xin báo giá sỉ từ 2–3 nhà cung cấp{src_text} theo đúng đơn vị ({pricing_unit}), ghi rõ MOQ, hóa đơn/chứng từ nguồn gốc và phí vận chuyển.",
                f"Kiểm tra biểu phí sàn, phí thanh toán và giá bán sau voucher của 5 shop có lượt mua cao cho đúng quy cách '{product}'.",
                "Đăng bán thăm dò hoặc gom đơn đặt trước (0 ₫ tồn kho) để đo tỷ lệ hỏi mua và giá khách chấp nhận trước khi nhập lô đầu.",
            ]
        else:
            pre_measure = (
                f"Chốt 1–2 dòng sản phẩm/quy cách cụ thể và kênh bán cho '{product}', xin báo giá sỉ thực tế (gồm ship + MOQ) "
                "và kiểm tra mức giá khách chấp nhận bằng khảo sát 0 ₫ trước khi chi tiền."
            )
            steps = [
                f"Chọn 1–2 dòng sản phẩm/quy cách cụ thể của '{product}' và xác định kênh bán ưu tiên (ngoài đời, mạng xã hội hay sàn TMĐT).",
                f"Liên hệ 2–3 nguồn sỉ{src_text} để lấy báo giá theo đúng đơn vị ({pricing_unit}), gồm ship về tay, MOQ và chính sách đổi trả.",
                f"Khảo sát giá bán thị trường và hỏi thử nhu cầu với 15–20 khách mục tiêu (chi phí 0 ₫) rồi nhập lại số thực tế để tính lãi đóng góp.",
            ]
    else:
        batch_label = f"{pilot_units} {pricing_unit}" if pilot_units is not None else f"lô thử tối thiểu ({pricing_unit})"
        if sales_ch == "offline_direct":
            pre_measure = (
                f"Chốt lại báo giá sỉ trọn gói{src_text} cho lô thử {batch_label} và chạy thử 7 ngày tại đúng điểm bán ngoài đời "
                "để đo tốc độ bán, giá khách trả và số giờ đứng bán thực tế."
            )
            steps = [
                f"Xác nhận lại giá nhập trọn gói (gồm ship + bao bì) và chính sách đổi lỗi cho lô thử {batch_label} '{product}'{src_text}.",
                f"Chạy thử bán {batch_label} trong 7 ngày tại điểm bán ngoài đời, ghi chép từng đơn và mọi chi phí phát sinh.",
                "Đo tổng giờ bán hàng, số đơn chốt và giá bán thực tế; nhập lại số liệu sau 7 ngày để quyết định có nhập tiếp hay không.",
            ]
        elif sales_ch in {"online_marketplace", "hybrid"}:
            pre_measure = (
                f"Chạy thử lô {batch_label} trên {sales_label} trong 7–14 ngày để đo phí sàn thực khấu trừ, chi phí quảng cáo và tỷ lệ hoàn đơn."
            )
            steps = [
                f"Nhập đúng lô thử {batch_label} '{product}' (trong ngân sách {_fmt_vnd(trial_budget_vnd)}) sau khi kiểm tra hạn dùng/chứng từ nguồn hàng.",
                f"Mở bán trên {sales_label} trong 7–14 ngày, theo dõi sát phí sàn thực tế, voucher, chi phí quảng cáo và số đơn hoàn.",
                "Đối chiếu tiền thực nhận sau khi sàn quyết toán với biên tạm tính trước khi quyết định nhập lô kế tiếp.",
            ]
        else:
            pre_measure = (
                f"Chạy thử lô {batch_label} '{product}' trên kênh dự kiến ({sales_label}) trong 7–14 ngày để đo sức mua và chi phí phát sinh."
            )
            steps = [
                f"Nhập đúng lô thử {batch_label} '{product}' (tối đa {_fmt_vnd(trial_budget_vnd)}) theo báo giá đã kiểm chứng.",
                f"Bán thử trên {sales_label} trong 7–14 ngày, ghi nhận giá bán chốt được, phí ship/bao bì và phản hồi khách hàng.",
                "Nhập lại số liệu thực tế sau đợt thử để cập nhật ngưỡng hòa vốn và quyết định bước tiếp theo.",
            ]

    metrics_to_record = [
        f"Giá nhập thực tế đã cộng phí ship về tay và bao bì (₫/{pricing_unit})",
        f"Số lượng lấy tối thiểu (MOQ) từ nhà cung cấp ({pricing_unit})",
        "Số người hỏi mua và số đơn chốt thành công (đơn)",
        f"Giá bán thực tế khách chấp nhận trả (₫/{pricing_unit})",
        "Số sản phẩm bị lỗi/hỏng hoặc khách hoàn trả",
        "Tổng số giờ bỏ ra trong đợt thử (để tính phút/đơn)",
    ]

    eval_parts: List[str] = []
    if min_price is not None:
        eval_parts.append(f"giá bán thực tế giữ được cao hơn {_fmt_vnd(min_price)}/{pricing_unit}")
    if be_status == "computed" and be_units is not None:
        eval_parts.append(f"tốc độ bán quy đổi đạt ít nhất ~{be_units} {pricing_unit}/tháng")
    if eval_parts:
        eval_criteria = (
            "Chỉ cân nhắc nhập thêm hàng khi kết quả đợt thử đạt: "
            + " và ".join(eval_parts)
            + "; nếu biên thực tế sau khi trừ đủ chi phí <= 0 hoặc hàng bán chậm kéo dài, dừng mở rộng."
        )
    else:
        eval_criteria = (
            "Nhập lại giá nhập thực tế, giá bán chốt được, chi phí cố định và quy mô lô tối thiểu sau khảo sát; "
            "chỉ bỏ tiền nhập hàng khi biên mỗi đơn vị dương và nằm trong trần tiền mặt + quỹ giờ của bạn."
        )

    # 5. Actionable Progression Summary (always moves the user one step forward!)
    known_useful_facts: List[str] = [
        f"Trần vốn dự định: {_fmt_vnd(user_capital_ceiling)} · Quỹ thời gian: {float((user_params.get('weekly_hours') or {}).get('value') or 0):g} giờ/tuần."
    ]
    if sales_ch == "offline_direct":
        known_useful_facts.append("Kênh bán ngoài đời: không mất phí sàn TMĐT (0%) và thu tiền ngay.")
    elif sales_ch != "unknown":
        fee_applied = economics.get("selling_fee_pct_applied")
        fee_txt = f" (phí kênh tham khảo ~{fee_applied:g}%)" if fee_applied is not None else ""
        known_useful_facts.append(f"Kênh bán: {sales_label}{fee_txt}.")
    if cm is not None:
        known_useful_facts.append(
            f"{ue.get('margin_label') or 'Biên mỗi đơn'}: {_fmt_vnd(cm)}/{pricing_unit} ({ue.get('contribution_margin_pct')}%)."
        )
    elif ue.get("selling_price_vnd") is not None:
        known_useful_facts.append(
            f"Giá bán dự kiến: {_fmt_vnd(ue['selling_price_vnd'])}/{pricing_unit} (cần thêm giá nhập để tính biên)."
        )
    elif ue.get("unit_cost_vnd") is not None:
        known_useful_facts.append(
            f"Giá nhập dự kiến: {_fmt_vnd(ue['unit_cost_vnd'])}/{pricing_unit} (cần thêm giá bán để tính biên)."
        )
    if offers:
        known_useful_facts.append(
            f"Đã tổng hợp {len(offers)} phương án sản phẩm tham khảo cụ thể theo từng quy cách để bạn chọn."
        )
    elif ue.get("market_price_reference_range"):
        lo, hi = ue["market_price_reference_range"]
        u_ref = ue.get("market_price_reference_unit") or pricing_unit
        known_useful_facts.append(
            f"Khoảng giá thị trường tham khảo (để đối chiếu, chưa đưa vào công thức): {_fmt_vnd(lo)} – {_fmt_vnd(hi)}/{u_ref}."
        )
    if cash_fit.get("cashflow_provided"):
        known_useful_facts.append(str(cash_fit.get("note") or ""))

    compared_options_summary: Optional[str] = None
    if offers:
        preview_names: List[str] = []
        for off in offers[:3]:
            p_str = (
                _fmt_vnd(off["price_vnd"])
                if off.get("price_vnd") is not None
                else (
                    f"{_fmt_vnd(off['price_range_vnd'][0])}–{_fmt_vnd(off['price_range_vnd'][1])}"
                    if off.get("price_range_vnd")
                    else "chưa rõ giá"
                )
            )
            u_str = off.get("pricing_unit") or off.get("pack_spec") or "đơn vị"
            preview_names.append(f"{off['product_name']} ({p_str}/{u_str})")
        compared_options_summary = (
            f"Đang đối chiếu {len(offers)} lựa chọn cụ thể: "
            + "; ".join(preview_names)
            + ". Chọn 1 phương án để tính chi tiết theo đúng quy cách."
        )
    elif ue.get("market_price_reference_range") or ue.get("wholesale_cost_reference_range"):
        parts: List[str] = []
        if ue.get("wholesale_cost_reference_range"):
            lo, hi = ue["wholesale_cost_reference_range"]
            parts.append(f"giá sỉ tham khảo {_fmt_vnd(lo)}–{_fmt_vnd(hi)}/{ue.get('wholesale_cost_reference_unit') or pricing_unit}")
        if ue.get("market_price_reference_range"):
            lo, hi = ue["market_price_reference_range"]
            parts.append(f"giá bán lẻ tham khảo {_fmt_vnd(lo)}–{_fmt_vnd(hi)}/{ue.get('market_price_reference_unit') or pricing_unit}")
        compared_options_summary = "Đối chiếu khoảng tham khảo thị trường: " + " · ".join(parts) + "."

    if clar_questions:
        q_labels = [str(q.get("label") or "").strip() for q in clar_questions[:2] if q.get("label")]
        next_confirmation_needed = (
            "Cần bạn xác nhận tiếp: " + " và ".join(q_labels) + "."
            if q_labels
            else "Bổ sung thông tin còn thiếu để hoàn tất phép tính."
        )
    elif has_unknown_costs:
        next_confirmation_needed = (
            f"Cập nhật các khoản chi phí còn thiếu ({', '.join(unknown_costs[:2])}) để khóa biên lợi nhuận thực."
        )
    elif trial_stage == "discovery_zero_cost":
        next_confirmation_needed = "Xác nhận số lượng nhập tối thiểu (MOQ) từ nhà cung cấp để tính chi phí lô thử thực tế."
    else:
        next_confirmation_needed = "Thực hiện phép thử và cập nhật lại số liệu thực tế sau đợt thử."

    if cm is not None and cm <= 0:
        current_actionable_decision = (
            f"Không nên nhập hàng ở mức giá hiện tại vì mỗi {pricing_unit} đang không có biên dương ({_fmt_vnd(cm)})."
        )
    elif cm is not None and has_unknown_costs:
        current_actionable_decision = (
            f"Có biên tạm tính dương ({_fmt_vnd(cm)}/{pricing_unit}) trước các chi phí chưa khai báo — "
            "cần bổ sung các chi phí còn thiếu và chốt MOQ trước khi nhập lô."
        )
    elif cm is not None and trial_budget_vnd is not None:
        current_actionable_decision = (
            f"Có thể cân nhắc chạy lô thử {pilot_units} {pricing_unit} trong mức {_fmt_vnd(trial_budget_vnd)} "
            "nếu tuân thủ tiêu chí dừng đã nêu."
        )
    elif offers:
        current_actionable_decision = (
            "Chưa chi tiền nhập hàng — chọn 1 phương án bên dưới hoặc nhập báo giá sỉ thực tế để tính lãi đóng góp theo đúng quy cách."
        )
    else:
        current_actionable_decision = (
            "Chưa nên nhập hàng ngay (chi 0 ₫ ở bước này) — hãy thu hẹp đúng dòng sản phẩm, kênh bán và xin báo giá sỉ trước."
        )

    decision = {
        "viability_conditions": conditions[:4],
        "highest_impact_assumption": highest_impact,
        "pre_capital_measurement": pre_measure,
        "known_useful_facts": [f for f in known_useful_facts if f][:4],
        "compared_options_summary": compared_options_summary,
        "next_confirmation_needed": next_confirmation_needed,
        "current_actionable_decision": current_actionable_decision,
    }
    experiment = {
        "is_enabled": True,
        "experiment_name": (
            f"Phép thử 0 ₫ khảo sát & xin báo giá cho '{product}'"
            if trial_stage == "discovery_zero_cost"
            else f"Phép thử nhỏ kiểm chứng '{product}' ({sales_label})"
        ),
        "objective": (
            f"Xác nhận báo giá sỉ thực tế, quy mô tối thiểu (MOQ) và mức giá khách chấp nhận cho '{product}' trước khi bỏ tiền."
            if trial_stage == "discovery_zero_cost"
            else f"Kiểm chứng giá vốn về tay, sức mua thực tế và biên lợi nhuận của '{product}' trên lô thử {pilot_units} {pricing_unit}."
        ),
        "steps": steps,
        "metrics_to_record": metrics_to_record,
        "evaluation_criteria": eval_criteria,
        "trial_stage": trial_stage,
        "trial_budget_vnd": trial_budget_vnd,
        "user_capital_ceiling_vnd": user_capital_ceiling,
        "safe_cashflow_ceiling_vnd": safe_cashflow_ceiling,
        "acceptable_loss_limit_vnd": acceptable_loss_limit,
        "pilot_batch_units": pilot_units,
        "budget_basis": budget_basis,
        "methodology_note": methodology_note,
    }
    experiment["duration_days"] = 7 if trial_stage == "discovery_zero_cost" else 14
    experiment["trial_budget_is_lower_bound"] = bool(unknown_costs) or (economics.get("financial_separation") or {}).get("upfront_is_lower_bound", False)
    experiment["hypothesis"] = f"Khách mục tiêu chấp nhận giá của '{product}' và mỗi đơn còn đóng góp dương sau đủ chi phí."
    mode = (understanding.get("production_mode") or {}).get("value")
    handmade = understanding.get("is_handmade") or mode == "self_produced"
    if handmade and mode != "resale":
        experiment.update({
            "experiment_name": f"Làm mẫu / chào đặt trước cho '{product}' trong 7 ngày",
            "objective": "Kiểm chứng mẫu khách muốn mua, giá chấp nhận và công thực tế trước khi làm lô.",
            "hypothesis": "Có khách sẵn lòng đặt ở mức giá bù nguyên liệu, hao hụt, phí và công làm; giao kịp trong quỹ giờ.",
            "duration_days": 7,
            "steps": [
                "Nếu tự làm: chọn 1 mẫu đan/móc hoặc lắp ráp, bấm giờ làm mẫu và đóng gói riêng; ghi lượng nguyên liệu và phần hao hụt.",
                "Chào mẫu/ảnh thật cho 15–20 khách phù hợp, nêu giá và ngày giao; ghi số người hỏi, đặt và từ chối. Nếu chưa có mẫu, khảo sát ý tưởng trước với 0 ₫.",
                "Chỉ nhận số đơn nằm trong công suất; thông báo rõ điều kiện đặt trước/hoàn tiền. Sau 7 ngày đối chiếu lãi tiền mặt và lãi sau công.",
            ],
            "metrics_to_record": ["Nguyên liệu + hao hụt + bao bì + ship + phí mỗi sản phẩm", "Phút sản xuất và phút xử lý đơn riêng", "Số khách tiếp cận / hỏi / đặt có trả tiền", "Giá chốt, thời hạn giao và tỷ lệ lỗi", "Tiền còn lại trước và sau tính công người làm"],
            "evaluation_criteria": "Tiếp tục khi có đơn thật, lãi sau đủ chi phí và công dương, giao kịp quỹ giờ và không dùng quỹ sinh hoạt. Dừng tăng lô nếu không có đặt hàng sau đợt chào 15–20 khách, biên không dương hoặc trễ hẹn.",
            "trial_budget_vnd": trial_budget_vnd if mode == "self_produced" else None,
            "budget_basis": "Ngân sách mẫu = số mẫu × nguyên liệu sau hao hụt + bao bì + dụng cụ phải mua thêm + phí chào bán. Chỉ chi sau khi có báo giá; giới hạn bởi trần vốn, mức lỗ chấp nhận và tiền sau dự phòng. Khảo sát chưa làm mẫu: 0 ₫.",
        })
        decision.update({
            "current_actionable_decision": "Ưu tiên thử một mẫu handmade có thể tùy chỉnh và nhận đặt trước; giới hạn đơn theo thời gian làm." if mode == "self_produced" else "Có thể khám phá handmade làm theo đơn hoặc thành phẩm chọn lọc. Chưa rõ bạn tự làm hay nhập lại; hai hướng có kinh tế và phép thử riêng.",
            "pre_capital_measurement": experiment["steps"][0],
            "next_confirmation_needed": "Tùy chọn: chọn hướng, bổ sung nguyên liệu/giá nhập, giá bán và thời gian để tính sát hơn.",
        })
        after_labor = (economics.get("production") or {}).get("contribution_after_owner_labor_vnd")
        if verdict == "HIGH_RISK_AVOID" or (after_labor is not None and after_labor <= 0):
            decision["current_actionable_decision"] = "Chưa chi thêm để làm lô. Điều chỉnh giá/chi phí/công làm và xử lý cảnh báo nguồn lực trước khi thử có trả tiền."
        production = economics.get("production") or {}
        labor_price = production.get("minimum_price_after_owner_labor_vnd")
        labor_breakeven = production.get("breakeven_after_owner_labor_units")
        handmade_conditions = [
            f"Giá bán cần cao hơn {_fmt_vnd(labor_price)}/{pricing_unit} để bù biến phí và công, trước chi phí cố định{cond_suffix}."
            if labor_price is not None else "Giá bán phải bù nguyên liệu sau hao hụt, bao bì, ship, phí và công làm.",
        ]
        if labor_breakeven is not None:
            handmade_conditions.append(f"Đạt ít nhất {labor_breakeven} {pricing_unit}/tháng để bù chi phí cố định sau tính công{cond_suffix}.")
        handmade_conditions.append("Số đơn × (phút sản xuất + xử lý) không vượt quỹ giờ; tiền ứng trước nằm trong phần vốn an toàn.")
        if cash_fit.get("status") in {"insufficient_liquidity", "below_minimum_reserve", "exceeds_capital_ceiling"}:
            handmade_conditions.append(str(cash_fit.get("note") or "Giảm tiền ứng trước để giữ quỹ sinh hoạt."))
        decision["viability_conditions"] = handmade_conditions
        if mode is None:
            decision["highest_impact_assumption"] = {
                "parameter": "production_mode", "label": "Tự làm hay nhập thành phẩm",
                "reason": "Tự làm cần đo nguyên liệu, hao hụt và phút làm; nhập lại cần giá về tay và điều kiện lô. Hai hướng có giới hạn vốn và thời gian khác nhau.",
            }
    elif mode in {"financial_investment", "affiliate"}:
        experiment.update({
            "experiment_name": "Kiểm chứng cơ chế thu tiền trong 7 ngày",
            "hypothesis": "Có thể kiểm chứng độc lập nguồn thu, chi phí và điều kiện nhận tiền của mô hình.",
            "duration_days": 7, "trial_budget_vnd": 0,
            "budget_basis": "Chỉ thẩm định/đo thử bằng tài liệu và công cụ có sẵn; chưa chuyển vốn hoặc mua thêm thiết bị/mẫu.",
            "steps": ["Đối chiếu điều khoản, nguồn thu và các khoản phí trên tài liệu gốc.", "Tìm một trường hợp đối soát/thu hồi tiền có thể xác minh độc lập; ghi rủi ro mất vốn hoặc đơn bị hủy.", "Sau 7 ngày, chỉ cân nhắc bước tiếp khi cơ chế thu tiền rõ, chi phí có căn cứ và không chạm quỹ sinh hoạt."],
            "metrics_to_record": ["Phí và lịch nhận/rút tiền", "Nguồn thu đã xác minh / chưa xác minh", "Giới hạn mất vốn và số giờ cần bỏ ra"],
            "evaluation_criteria": "Dừng nếu có yêu cầu nạp thêm để rút tiền, không xác minh được bên trả tiền hoặc không hiểu cơ chế thua lỗ. Chỉ tiếp tục khi kiểm chứng độc lập được điều khoản và nguồn thu.",
        })
        decision["current_actionable_decision"] = "Ưu tiên kiểm chứng cơ chế thu tiền, phí và điều kiện thoát trước khi cam kết thêm vốn."
        decision["pre_capital_measurement"] = experiment["steps"][0]
    elif mode == "service":
        experiment.update({
            "experiment_name": "Thử một đầu ra có trả phí trong 7 ngày",
            "hypothesis": "Khách trả đủ phí để bù chi phí trực tiếp, tìm khách và thời gian thực hiện.",
            "duration_days": 7, "trial_budget_vnd": None,
            "budget_basis": "Chi phí thử = vật tư/thuê công cụ thực dùng + chi phí tiếp cận khách; xác nhận báo giá trước, giới hạn bằng vốn và tiền sau dự phòng.",
            "steps": ["Chọn một đầu ra/gói việc cụ thể và thời hạn giao.", "Chào thử 5–10 khách đúng nhóm; ghi yêu cầu và mức phí chấp nhận.", "Thực hiện một đơn nhỏ, ghi chi phí và giờ thực làm; chỉ mở rộng khi thu nhập sau chi phí/giờ đạt mục tiêu."],
            "metrics_to_record": ["Số khách tiếp cận và nhận đơn", "Phí thực thu và chi phí trực tiếp", "Giờ thực hiện và thu nhập sau chi phí/giờ"],
            "evaluation_criteria": "Tiếp tục khi có khách trả tiền, đầu ra đạt yêu cầu và thu nhập theo giờ đạt mục tiêu; dừng tăng chi nếu không có đơn hoặc chi phí vượt phí dịch vụ.",
        })
        decision["current_actionable_decision"] = "Thử một gói việc nhỏ có đầu ra và mức phí rõ, đo thu nhập thực theo giờ trước khi mua thêm công cụ."
        decision["pre_capital_measurement"] = experiment["steps"][0]
    elif cm is None:
        decision["current_actionable_decision"] = "Ưu tiên một quy cách cho một nhóm khách; so sánh chào bán và thử sự sẵn lòng trả tiền trước khi giữ hàng."
        decision["next_confirmation_needed"] = "Tùy chọn: chọn hướng hoặc bổ sung giá bán/chi phí để cập nhật phép tính."
    decision["headline"] = (
        "Điều chỉnh giá, chi phí và quy mô trước khi chi thêm" if verdict == "HIGH_RISK_AVOID"
        else "Khám phá hai hướng handmade trước khi chốt mẫu và cách bán" if handmade and mode in {None, "unknown"}
        else "Thử một mẫu nhỏ để đo giá bán, công làm và nhu cầu" if mode == "self_produced"
        else "Kiểm chứng cơ chế thu tiền trước khi cam kết vốn" if mode in {"financial_investment", "affiliate"}
        else "Thử một gói việc có đầu ra và mức phí rõ" if mode == "service"
        else "Ưu tiên một quy cách, một nhóm khách và phép thử nhỏ"
    )
    return decision, experiment

"""Versioned parameter-level reference data selection, freshness, scope-fit, and conflict checks.

Guarantees (Section 6):
- Selects data per parameter & scope (never an industry pack applied blindly).
- Separates freshness, scope fit, and source quality.
- Never substitutes fetch/check date for `observed_at`.
- Rejects expired, out-of-scope, or unsourced records.
- Never averages conflicting sources; surfaces conflict and requires user confirmation.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from ..llm_intake import strip_vn_accents
from .schemas import (
    EvaluatedReferenceItem,
    FreshnessStatus,
    ReferenceCatalogV2,
    ReferenceConflict,
    ReferenceDatumV2,
    ReferenceSelectionResult,
    ScopeFitStatus,
    VentureProfileV2,
)

V2_REFERENCES_PATH = Path(__file__).resolve().parents[1] / "data" / "vn_venture_v2_references.json"


def _parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


@lru_cache(maxsize=1)
def load_v2_reference_catalog() -> ReferenceCatalogV2:
    raw = json.loads(V2_REFERENCES_PATH.read_text(encoding="utf-8"))
    return ReferenceCatalogV2.model_validate(raw)


def evaluate_freshness(datum: ReferenceDatumV2, as_of: date) -> Tuple[FreshnessStatus, str]:
    """Evaluate freshness strictly from `observed_at` and `valid_until` (never fetch/check time)."""
    observed = _parse_iso_date(datum.observed_at)
    valid_from = _parse_iso_date(datum.valid_from)
    valid_until = _parse_iso_date(datum.valid_until)

    if observed is None:
        return "unknown", "Thiếu ngày quan sát thực tế (observed_at)."
    if valid_from is not None and as_of < valid_from:
        return "expired", f"Dữ liệu chưa tới thời điểm hiệu lực ({datum.valid_from})."
    if valid_until is not None and as_of > valid_until:
        return "expired", f"Dữ liệu đã hết hạn hiệu lực từ ngày {datum.valid_until}."

    age_days = (as_of - observed).days
    if age_days < 0:
        return "unknown", "Ngày quan sát lớn hơn ngày đánh giá."
    if age_days > 365:
        return "aging", f"Dữ liệu đã quan sát cách đây {age_days} ngày (từ {datum.observed_at}), cần kiểm tra lại."
    return "fresh", f"Quan sát ngày {datum.observed_at}, còn trong khoảng hiệu lực."


def evaluate_scope_fit(
    datum: ReferenceDatumV2,
    profile: VentureProfileV2,
    *,
    channel_override: Optional[str] = None,
    platform_override: Optional[str] = None,
) -> Tuple[ScopeFitStatus, str]:
    """Evaluate whether a reference datum's product/channel/platform/geography scope matches the profile."""
    channel = channel_override or profile.sales_channel.primary_channel.value or "unknown"
    platform = platform_override or profile.sales_channel.marketplace_platform.value or ""
    product_cat = strip_vn_accents(profile.product.category.value or "")
    geo = strip_vn_accents(profile.market_geography.location.value or "vn")

    scope = datum.scope
    # 1. Sales channel check (strict! Never apply marketplace fee to offline_direct!)
    if "*" not in scope.sales_channels:
        if channel == "unknown" or channel not in scope.sales_channels:
            return (
                "out_of_scope",
                f"Phạm vi kênh bán của dữ liệu là {scope.sales_channels}, không khớp kênh '{channel}'.",
            )

    # 2. Platform check
    if "*" not in scope.platforms:
        norm_platform = strip_vn_accents(platform).replace(" ", "_")
        if not norm_platform or norm_platform not in [strip_vn_accents(p).replace(" ", "_") for p in scope.platforms]:
            return (
                "out_of_scope",
                f"Dữ liệu chỉ áp dụng cho sàn {scope.platforms}, không khớp sàn '{platform or 'chưa rõ'}'.",
            )

    # 3. Product category check
    prod_exact = False
    if "*" not in scope.product_categories:
        norm_cats = [strip_vn_accents(c) for c in scope.product_categories]
        if not product_cat or not any(c in product_cat or product_cat in c for c in norm_cats):
            return (
                "out_of_scope",
                f"Dữ liệu chỉ áp dụng cho nhóm sản phẩm {scope.product_categories}, không khớp '{profile.product.category.value or 'chưa rõ'}'.",
            )
        prod_exact = True

    # 4. Geography check (VN-wide matches Vietnam cities/locations, specific city requires match)
    geo_exact = False
    if "*" not in scope.geographies and "VN" not in scope.geographies:
        norm_geos = [strip_vn_accents(g) for g in scope.geographies]
        if not geo or not any(g in geo for g in norm_geos):
            return (
                "out_of_scope",
                f"Dữ liệu chỉ áp dụng cho địa bàn {scope.geographies}, không khớp '{profile.market_geography.location.value or 'chưa rõ'}'.",
            )
        geo_exact = True

    is_exact = (
        ("*" not in scope.sales_channels and channel in scope.sales_channels)
        and ("*" not in scope.platforms or channel == "offline_direct")
        and (prod_exact or "*" in scope.product_categories)
        and (geo_exact or "VN" in scope.geographies)
    )
    if is_exact:
        return "exact", "Khớp trực tiếp kênh bán và phạm vi áp dụng."
    return "broad_compatible", "Khớp phạm vi tổng quát (toàn quốc / đa ngành hàng)."


def _sources_materially_conflict(items: Sequence[ReferenceDatumV2]) -> bool:
    """Detect material conflict between two or more matched references for the same parameter."""
    if len(items) < 2:
        return False
    mids = [item.value_mid for item in items if item.value_mid is not None]
    if len(mids) >= 2:
        lo = min(mids)
        hi = max(mids)
        if lo == 0.0 and hi > 0.0:
            return True
        if lo > 0.0 and (hi - lo) / lo > 0.25:
            return True

    # Also check disjoint [min, max] intervals
    intervals = [
        (
            item.value_min if item.value_min is not None else item.value_mid,
            item.value_max if item.value_max is not None else item.value_mid,
        )
        for item in items
        if (item.value_min is not None or item.value_mid is not None)
    ]
    for i in range(len(intervals)):
        for j in range(i + 1, len(intervals)):
            a_lo, a_hi = intervals[i]
            b_lo, b_hi = intervals[j]
            if a_lo is None or a_hi is None or b_lo is None or b_hi is None:
                continue
            if a_hi < b_lo or b_hi < a_lo:
                return True
    return False


def select_references_for_profile(
    profile: VentureProfileV2,
    *,
    catalog: Optional[ReferenceCatalogV2] = None,
    as_of_date: Optional[date] = None,
    channel_override: Optional[str] = None,
    platform_override: Optional[str] = None,
) -> ReferenceSelectionResult:
    """Select parameter-scoped references with strict freshness, scope, source quality, and conflict checks."""
    cat = catalog if catalog is not None else load_v2_reference_catalog()
    effective_date = as_of_date if as_of_date is not None else datetime.now(timezone.utc).date()

    valid_by_param: Dict[str, List[Tuple[ReferenceDatumV2, FreshnessStatus, ScopeFitStatus, str]]] = {}
    rejected: List[EvaluatedReferenceItem] = []

    for datum in cat.items:
        freshness, fresh_reason = evaluate_freshness(datum, effective_date)
        scope_fit, scope_reason = evaluate_scope_fit(
            datum,
            profile,
            channel_override=channel_override,
            platform_override=platform_override,
        )

        # Reject unsourced, synthetic fixtures, expired, or out-of-scope records
        if not datum.source.name.strip() or not datum.source.url_or_ref.strip():
            rejected.append(
                _to_evaluated(
                    datum,
                    freshness=freshness,
                    scope_fit=scope_fit,
                    decision="rejected",
                    reason="Từ chối vì thiếu thông tin nguồn gốc rõ ràng.",
                )
            )
            continue

        if datum.source.publisher_type == "synthetic_fixture":
            rejected.append(
                _to_evaluated(
                    datum,
                    freshness=freshness,
                    scope_fit=scope_fit,
                    decision="rejected",
                    reason="Fixture tổng hợp chỉ dùng cho kiểm thử, không được trình bày như dữ liệu thị trường thật.",
                )
            )
            continue

        if scope_fit == "out_of_scope":
            rejected.append(
                _to_evaluated(
                    datum,
                    freshness=freshness,
                    scope_fit=scope_fit,
                    decision="rejected",
                    reason=scope_reason,
                )
            )
            continue

        if freshness in {"expired", "unknown"}:
            rejected.append(
                _to_evaluated(
                    datum,
                    freshness=freshness,
                    scope_fit=scope_fit,
                    decision="rejected",
                    reason=fresh_reason,
                )
            )
            continue

        if datum.source_quality == "unverified_assumption":
            rejected.append(
                _to_evaluated(
                    datum,
                    freshness=freshness,
                    scope_fit=scope_fit,
                    decision="downgraded_assumption",
                    reason="Nguồn chưa kiểm chứng chính thức — hạ xuống giả định có nhãn, không tự động áp vào mô hình.",
                )
            )
            continue

        valid_by_param.setdefault(datum.parameter_key, []).append(
            (datum, freshness, scope_fit, f"{scope_reason} {fresh_reason}".strip())
        )

    applied: List[EvaluatedReferenceItem] = []
    advisory: List[EvaluatedReferenceItem] = []
    conflicts: List[ReferenceConflict] = []

    for param_key, matches in valid_by_param.items():
        data_only = [m[0] for m in matches]
        if _sources_materially_conflict(data_only):
            # NEVER average conflicting sources!
            conflicts.append(
                ReferenceConflict(
                    parameter_key=param_key,
                    datum_ids=[d.datum_id for d in data_only],
                    message=(
                        f"Phát hiện {len(data_only)} nguồn tham chiếu mâu thuẫn cho tham số '{param_key}'. "
                        "Hệ thống KHÔNG tự lấy trung bình; cần người dùng xác nhận mức áp dụng thực tế."
                    ),
                )
            )
            for datum, freshness, scope_fit, _ in matches:
                rejected.append(
                    _to_evaluated(
                        datum,
                        freshness=freshness,
                        scope_fit=scope_fit,
                        decision="rejected_conflict",
                        reason=f"Bị giữ lại do mâu thuẫn giữa nhiều nguồn cho '{param_key}'; không tự lấy trung bình.",
                    )
                )
            continue

        # Sort by exact scope fit > fresh > newest observed_at
        matches.sort(
            key=lambda item: (
                0 if item[2] == "exact" else 1,
                0 if item[1] == "fresh" else 1,
                item[0].observed_at,
            )
        )
        chosen_datum, chosen_fresh, chosen_scope, chosen_reason = matches[0]
        if param_key == "reference_hourly_wage_vnd":
            advisory.append(
                _to_evaluated(
                    chosen_datum,
                    freshness=chosen_fresh,
                    scope_fit=chosen_scope,
                    decision="reference_only",
                    reason=chosen_reason,
                )
            )
        else:
            applied.append(
                _to_evaluated(
                    chosen_datum,
                    freshness=chosen_fresh,
                    scope_fit=chosen_scope,
                    decision="applied",
                    reason=chosen_reason,
                )
            )

    return ReferenceSelectionResult(
        catalog_version=cat.catalog_version,
        as_of_date=effective_date.isoformat(),
        applied_references=applied,
        advisory_references=advisory,
        rejected_references=rejected,
        conflicts=conflicts,
    )


def _to_evaluated(
    datum: ReferenceDatumV2,
    *,
    freshness: FreshnessStatus,
    scope_fit: ScopeFitStatus,
    decision: str,
    reason: str,
) -> EvaluatedReferenceItem:
    return EvaluatedReferenceItem(
        datum_id=datum.datum_id,
        parameter_key=datum.parameter_key,
        label=datum.label,
        value_min=datum.value_min,
        value_mid=datum.value_mid,
        value_max=datum.value_max,
        unit=datum.unit,
        period=datum.period,
        source=datum.source,
        observed_at=datum.observed_at,
        checked_at=datum.checked_at,
        valid_from=datum.valid_from,
        valid_until=datum.valid_until,
        scope=datum.scope,
        collection_method=datum.collection_method,
        version=datum.version,
        usage_limits=datum.usage_limits,
        freshness_status=freshness,
        scope_fit_status=scope_fit,
        source_quality=datum.source_quality,
        decision=decision,  # type: ignore[arg-type]
        decision_reason=reason,
    )


def find_applied_reference(
    selection: ReferenceSelectionResult,
    parameter_key: str,
) -> Optional[EvaluatedReferenceItem]:
    for item in selection.applied_references:
        if item.parameter_key == parameter_key:
            return item
    return None

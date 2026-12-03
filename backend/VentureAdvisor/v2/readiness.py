"""Data sufficiency & scope readiness evaluator for Venture Advisor V2.

Explicitly classifies every profile into one of four mutually exclusive readiness states:
- `out_of_scope`: Business model is outside V2 retail scope (legacy V1 models are explicitly marked, never silently substituted).
- `needs_clarification`: Not enough data even for reliable unit economics (or has blocking contradiction).
- `unit_economics_only`: Enough data to compute per-unit contribution margin (and break-even if fixed cost known),
  but missing demand volume / capital / fixed costs needed for multi-period scenarios.
- `scenario_ready`: Enough data to compute unit economics, break-even, multi-period cashflow, and Slow/Base/Good scenarios.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from ..llm_intake import ARCHETYPE_LABELS_VI
from .schemas import (
    OutOfScopeInfoV2,
    ReadinessStatus,
    ReferenceSelectionResult,
    VentureProfileV2,
)

SUPPORTED_V2_SCOPE_DESC = (
    "Venture Advisor V2 hiện hỗ trợ mô hình bán lẻ hàng hóa vật lý (nhập tồn kho, nhận đặt trước pre-order, "
    "hoặc kết hợp) bán trực tiếp ngoài đời, qua sàn TMĐT, mạng xã hội hoặc bán kết hợp đa kênh — "
    "áp dụng cho mọi sản phẩm hợp pháp kể cả sản phẩm ngoài danh mục cũ."
)


@dataclass
class ReadinessAssessment:
    status: ReadinessStatus
    summary: str
    missing_for_unit_economics: List[str] = field(default_factory=list)
    missing_for_scenarios: List[str] = field(default_factory=list)
    out_of_scope_info: Optional[OutOfScopeInfoV2] = None


def evaluate_readiness(
    profile: VentureProfileV2,
    reference_selection: Optional[ReferenceSelectionResult] = None,
) -> ReadinessAssessment:
    """Evaluate what the V2 financial engine can honestly calculate right now."""
    if profile.business_model_scope == "unsupported_legacy_model":
        legacy_hint = profile.legacy_archetype_hint
        legacy_label = ARCHETYPE_LABELS_VI.get(legacy_hint or "", "mô hình ngoài bán lẻ")
        return ReadinessAssessment(
            status="out_of_scope",
            summary=(
                f"Phương án này thuộc nhóm '{legacy_label}' — chưa được chuyển sang engine V2. "
                "Hệ thống không âm thầm gán sang mô hình bán lẻ hay thời trang."
            ),
            out_of_scope_info=OutOfScopeInfoV2(
                reason=f"Mô hình '{legacy_label}' chưa có trong phạm vi triển khai V2 đầu tiên.",
                supported_v2_scope=SUPPORTED_V2_SCOPE_DESC,
                legacy_archetype_hint=legacy_hint,
                legacy_v1_available=legacy_hint is not None,
                guidance=(
                    "Nếu bạn muốn tham khảo bộ tính toán cũ (V1) cho mô hình này, hãy chủ động chuyển sang luồng cũ V1. "
                    "Hoặc nếu thực tế bạn đang bán lẻ hàng hóa vật lý, hãy sửa mục 'Phạm vi mô hình' trong hồ sơ."
                ),
            ),
        )

    if profile.business_model_scope == "out_of_scope":
        return ReadinessAssessment(
            status="out_of_scope",
            summary="Phương án nằm ngoài phạm vi bán lẻ quy mô nhỏ của Venture Advisor V2.",
            out_of_scope_info=OutOfScopeInfoV2(
                reason="Ý tưởng này không thuộc nhóm bán lẻ hàng hóa vật lý quy mô nhỏ.",
                supported_v2_scope=SUPPORTED_V2_SCOPE_DESC,
                legacy_archetype_hint=None,
                legacy_v1_available=False,
                guidance="Vui lòng dùng phân hệ phù hợp khác (VD: Cổ phiếu VN50, Bất động sản, Kiểm tra hợp đồng) hoặc mô tả rõ hơn nếu đây là mô hình bán lẻ.",
            ),
        )

    blocking_contradictions = [c for c in profile.contradictions if c.severity == "blocking"]

    missing_unit: List[str] = []
    channel = profile.sales_channel.primary_channel.value
    if not channel:
        missing_unit.append("Kênh bán hàng (trực tiếp, qua sàn hay kết hợp)")
    if channel == "hybrid" and not profile.sales_channel.channel_mix:
        missing_unit.append("Tỷ trọng doanh thu từng kênh trong mô hình bán kết hợp")
    if profile.unit_economics.purchase_cost_per_unit_vnd.value is None:
        missing_unit.append("Giá nhập mỗi sản phẩm")
    if profile.unit_economics.selling_price_vnd.value is None:
        missing_unit.append("Giá bán dự kiến mỗi sản phẩm")

    # If there is a conflict on selling_fee_pct and user hasn't confirmed a fee, note it
    if reference_selection and reference_selection.conflicts:
        for conflict in reference_selection.conflicts:
            if (
                conflict.parameter_key == "selling_fee_pct"
                and profile.unit_economics.selling_fee_pct.value is None
            ):
                missing_unit.append("Xác nhận tỷ lệ phí bán hàng (%) do các nguồn tham chiếu đang mâu thuẫn")

    if blocking_contradictions or missing_unit:
        reasons = list(missing_unit)
        for bc in blocking_contradictions:
            reasons.append(f"Mâu thuẫn cần xử lý: {bc.message}")
        return ReadinessAssessment(
            status="needs_clarification",
            summary=(
                "Chưa đủ dữ liệu nền để tính kinh tế từng đơn hàng. "
                "Hệ thống không tự điền giá vốn, giá bán hay số liệu ngành khác."
            ),
            missing_for_unit_economics=reasons,
            missing_for_scenarios=_compute_missing_for_scenarios(profile),
        )

    missing_scen = _compute_missing_for_scenarios(profile)
    if missing_scen:
        return ReadinessAssessment(
            status="unit_economics_only",
            summary=(
                "Đã đủ căn cứ tính lãi đóng góp trên từng đơn hàng, nhưng chưa đủ dữ liệu để khẳng định "
                "lợi nhuận tháng hay dòng tiền kịch bản."
            ),
            missing_for_unit_economics=[],
            missing_for_scenarios=missing_scen,
        )

    return ReadinessAssessment(
        status="scenario_ready",
        summary="Đã đủ dữ liệu tính kinh tế từng đơn, điểm hòa vốn, dòng tiền theo kỳ và 3 kịch bản (bán chậm / cơ sở / bán tốt).",
        missing_for_unit_economics=[],
        missing_for_scenarios=[],
    )


def _compute_missing_for_scenarios(profile: VentureProfileV2) -> List[str]:
    missing: List[str] = []
    if profile.demand_evidence.expected_monthly_units.value is None:
        missing.append("Sản lượng bán dự kiến mỗi tháng (hoặc kịch bản lượng bán)")
    if profile.resources.capital_vnd.value is None:
        missing.append("Tổng vốn dự kiến bỏ ra")
    if profile.resources.monthly_fixed_cost_vnd.value is None:
        missing.append("Chi phí cố định hàng tháng (nhập 0 nếu chắc chắn không có)")
    return missing

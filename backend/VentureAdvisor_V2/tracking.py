from collections import defaultdict
from .schemas import BLOCKERS
from .errors import V2Error

BLOCKER_ACTIONS = {
    "cannot_reach_customers": "Chọn nhóm dễ tiếp cận hoặc đổi kênh; ghi giới hạn đại diện của mẫu mới.",
    "cannot_start_conversation": "Soạn 2–3 lời mở đầu và câu hỏi ngắn; lời lịch sự chưa phải ý định mua.",
    "not_enough_time": "Giảm số việc và quy mô, dời hạn trong quỹ giờ thực tế; kết luận sẽ yếu hơn.",
    "cost_increase": "Giảm mẫu, cập nhật chi phí và tìm nguồn; không vượt trần ngân sách.",
    "changed_idea": "Tạo dự án mới liên kết dự án hiện tại; giữ nguyên lịch sử giả thuyết cũ.",
}


def effective_observations(observations, orders):
    superseded = {o.get("supersedes_id") for o in observations if o.get("supersedes_id")}
    order_refs = {o.get("source_ref") for o in orders if o.get("source_ref")}
    order_kinds = {"order", "payment", "refund", "cancellation", "fulfillment"}
    return [o for o in observations if o["id"] not in superseded and not o.get("superseded_by")
            and not (o["kind"] in order_kinds and o.get("source_ref") in order_refs)]


def metrics(observations, orders):
    totals = defaultdict(float)
    evidence_ids = []
    for obs in effective_observations(observations, orders):
        key = f'{obs["kind"]}|{obs["unit"]}|{obs["period"]}|{obs.get("cohort") or "unknown"}'
        totals[key] += obs["value"]
        evidence_ids.append(obs["id"])
    conversions = []
    # Aggregate people counts do not establish unique-customer denominators.
    # Suppress conversion rates until explicit deduplicated cohort semantics exist.
    return {"observation_totals": dict(totals), "order_count": len(orders),
            "confirmed_orders": sum(o["status"] in ("confirmed", "fulfilled") for o in orders),
            "amount_received_vnd": sum(o.get("amount_received_vnd", 0) for o in orders),
            "refund_vnd": sum(o.get("refund_vnd", 0) for o in orders), "conversions": conversions,
            "evidence_ids": evidence_ids, "limitations": ["Chỉ số cùng loại/đơn vị/kỳ/nhóm mới được cộng. Chưa xác minh người độc nhất giữa các dòng.", "Đơn hàng và số liệu tự nhập được trình bày riêng; lượt thích không được xem là thanh toán.", "Tỷ lệ mô tả mẫu hiện tại, không chứng minh mức nhu cầu toàn thị trường."]}


def validate_review(review, evidence_ids, checkin):
    allowed = set(evidence_ids)
    for claim in review["observations"]:
        if not claim["evidence_refs"] or not set(claim["evidence_refs"]) <= allowed:
            raise V2Error("ungrounded_review", "Quan sát của review thiếu tham chiếu bằng chứng hợp lệ.", 503)
    for claim in review["interpretations"] + review["proposed_changes"]:
        if not set(claim["evidence_refs"]) <= allowed:
            raise V2Error("ungrounded_review", "Review dẫn bằng chứng không tồn tại.", 503)
    if checkin["execution_status"] == "not_started":
        review["hypothesis_assessment"] = "not_tested"
    return review

"""Build a planning search query from the real estate OCR summary."""

from collections.abc import Mapping


def build_real_estate_query(summary: Mapping[str, object]) -> str | None:
    """Read property_info from the OCR summary. Return None without an address."""
    property_info = summary.get("property_info")
    if not isinstance(property_info, Mapping):
        return None

    address = property_info.get("address")
    if not isinstance(address, str) or not address.strip():
        return None

    location = [f"địa chỉ: {' '.join(address.split())}"]
    for field, label in (("parcel_number", "số thửa"), ("map_sheet_number", "số tờ bản đồ")):
        value = property_info.get(field)
        if isinstance(value, str) and value.strip():
            location.append(f"{label}: {' '.join(value.split())}")

    return (
        f"Tìm nguồn chính thức về quy hoạch cho {'; '.join(location)}. "
        "Ưu tiên đúng địa chỉ và mã thửa nếu nguồn có nêu. "
        "Nếu không có tài liệu quy hoạch phù hợp với khu vực, trả danh sách rỗng."
    )

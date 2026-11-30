from datetime import datetime
import json
import os
from pathlib import Path
import re
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"

_VALID_EXISTS_STATUSES = {"verified", "not_found", "inactive", "mismatch", "unknown"}
_VALID_SCAM_ALERT_LEVELS = {"none", "warning", "high"}
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    fence_match = _JSON_FENCE_RE.search(text)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return None


def _normalize_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if text and text not in out:
            out.append(text)
    return out


def _normalize_company_verification(
    raw: dict[str, Any] | None,
    *,
    company_name: str | None,
    tax_id: str | None,
    fallback_summary: str = "",
) -> dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    exists_status = str(data.get("exists_status") or "unknown").strip().lower()
    if exists_status not in _VALID_EXISTS_STATUSES:
        exists_status = "unknown"

    tax_id_matches = data.get("tax_id_matches_name")
    if not isinstance(tax_id_matches, bool):
        tax_id_matches = None

    company_status = data.get("company_status")
    company_status_str = (
        str(company_status).strip() if company_status is not None and str(company_status).strip() else None
    )

    scam_alert_level = str(data.get("scam_alert_level") or "none").strip().lower()
    if scam_alert_level not in _VALID_SCAM_ALERT_LEVELS:
        scam_alert_level = "none"

    scam_alerts = _normalize_str_list(data.get("scam_alerts"))
    sources = _normalize_str_list(data.get("sources"))
    summary = str(data.get("summary") or fallback_summary or "").strip()

    return {
        "company_name": company_name.strip() if isinstance(company_name, str) and company_name.strip() else None,
        "tax_id": tax_id.strip() if isinstance(tax_id, str) and tax_id.strip() else None,
        "exists_status": exists_status,
        "tax_id_matches_name": tax_id_matches,
        "company_status": company_status_str,
        "scam_alert_level": scam_alert_level,
        "scam_alerts": scam_alerts,
        "summary": summary,
        "sources": sources,
    }


class WebSearch:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEEPSEEK_MODEL,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        if not self.api_key:
            raise ValueError("Missing LLM_API_KEY in .env")
        self.model = model
        self.timeout = timeout

    async def _request(self, content: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "tools": [
                {
                    "type": "deepseek_web_search",
                }
            ],
            "messages": [
                {"role": "user", "content": content},
            ],
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                DEEPSEEK_API_URL, headers=headers, json=payload
            )
            response.raise_for_status()
            data = response.json()

        print("[WebSearch] usage:", data.get("usage"))
        return data["choices"][0]["message"]["content"]

    async def search_query(self, prompt: str) -> str:
        """Send a custom search prompt through the configured provider."""
        return await self._request(prompt)

    async def search(self) -> str:
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
        prompt = (
            f"Hôm nay là {today} theo giờ Việt Nam. Tra cứu giá vàng trong nước. "
            "Viết toàn bộ bản tin và tiêu đề bằng tiếng Việt. Nêu ngày báo giá và đơn vị. "
            "Dùng bảng Markdown gồm Loại vàng, Mua vào, Bán ra, Nguồn và thời điểm. "
            "Giữ đúng đơn vị, trích nguồn, ghi rõ khi chỉ có giá phiên trước hoặc thiếu giá. "
            "Sau bảng ghi giá vàng thế giới kèm nguồn nếu có. Dưới tiêu đề Markdown "
            "'### Diễn biến thị trường', tóm tắt các tin quan trọng trong 14 ngày qua "
            "bằng gạch đầu dòng, mỗi tin có ngày và nguồn."
        )
        return await self._request(prompt)

    async def search_with_input(self, stock: str) -> str:
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
        prompt = (
            f"Hôm nay là {today}. Tra cứu tin trong 14 ngày qua có thể ảnh hưởng đến "
            f"giá cổ phiếu {stock}. Viết toàn bộ bản tin và tiêu đề bằng tiếng Việt. "
            "Ưu tiên tin mới, mỗi gạch đầu dòng nêu một diễn biến, ngày và nguồn. "
            "Giải thích thuật ngữ tài chính bằng từ ngữ dễ hiểu."
        )
        return await self._request(prompt)

    async def verify_company(
        self,
        company_name: str | None = None,
        tax_id: str | None = None,
    ) -> dict[str, Any]:
        """Use web search to verify whether a Vietnamese company/tax ID exists and check for scam alerts."""
        clean_name = company_name.strip() if isinstance(company_name, str) and company_name.strip() else None
        clean_tax_id = tax_id.strip() if isinstance(tax_id, str) and tax_id.strip() else None

        if not clean_name and not clean_tax_id:
            return _normalize_company_verification(
                None,
                company_name=None,
                tax_id=None,
                fallback_summary="Không có tên doanh nghiệp hoặc mã số thuế để tra cứu.",
            )

        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
        target_parts: list[str] = []
        if clean_name:
            target_parts.append(f"Tên doanh nghiệp: {clean_name}")
        if clean_tax_id:
            target_parts.append(f"Mã số thuế (MST): {clean_tax_id}")
        target_desc = "\n".join(target_parts)

        prompt = (
            f"Hôm nay là {today} tại Việt Nam. Hãy sử dụng web search để xác minh doanh nghiệp sau "
            "trên Cổng thông tin doanh nghiệp / trang tra cứu mã số thuế uy tín (masothue, hosocongty, dangkykinhdoanh...) "
            "và đồng thời kiểm tra xem có tin tức báo chí, cảnh báo từ cơ quan chức năng hoặc phốt lừa đảo/huy động vốn trái phép/tuyển dụng lừa đảo nào liên quan không.\n\n"
            f"{target_desc}\n\n"
            "Chỉ trả về DUY NHẤT một JSON object đúng cấu trúc sau (không thêm giải thích ngoài JSON):\n"
            "{\n"
            '  "exists_status": "verified" | "not_found" | "inactive" | "mismatch" | "unknown",\n'
            '  "tax_id_matches_name": true | false | null,\n'
            '  "company_status": string | null,\n'
            '  "scam_alert_level": "none" | "warning" | "high",\n'
            '  "scam_alerts": [string],\n'
            '  "summary": string,\n'
            '  "sources": [string]\n'
            "}\n\n"
            "Quy tắc gán giá trị:\n"
            '- exists_status: "verified" nếu doanh nghiệp tồn tại, đang hoạt động và khớp MST (nếu có MST); '
            '"inactive" nếu đã giải thể/tạm ngừng/đóng MST/ngừng hoạt động; '
            '"mismatch" nếu MST tìm thấy thuộc về doanh nghiệp khác hẳn tên cung cấp; '
            '"not_found" nếu tìm kiếm kỹ nhưng không thấy doanh nghiệp/MST này; '
            '"unknown" nếu không đủ dữ liệu kết luận.\n'
            '- scam_alert_level: "high" nếu có cảnh báo chính thức từ Công an/UBCKNN/báo chí chính thống về lừa đảo, giả mạo, đa cấp bất chính, chiếm đoạt tài sản; '
            '"warning" nếu có phản ánh/tranh chấp đáng chú ý từ người dùng/cộng đồng; '
            '"none" nếu không thấy phốt hoặc cảnh báo.\n'
            "- Không bịa đặt thông tin hoặc nguồn không có trong kết quả tìm kiếm. Nội dung tóm tắt bằng tiếng Việt."
        )

        raw_content = await self._request(prompt)
        parsed = _extract_json_object(raw_content)
        return _normalize_company_verification(
            parsed,
            company_name=clean_name,
            tax_id=clean_tax_id,
            fallback_summary=raw_content,
        )

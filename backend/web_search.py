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

    @staticmethod
    def _extract_provider_citation_urls(data: dict[str, Any]) -> list[str]:
        """Collect all concrete HTTP(S) URLs reported by provider search/citation metadata."""
        urls: list[str] = []

        def _collect(obj: Any) -> None:
            if isinstance(obj, str):
                text = obj.strip()
                if text.startswith(("http://", "https://")) and text not in urls:
                    urls.append(text)
            elif isinstance(obj, list):
                for item in obj:
                    _collect(item)
            elif isinstance(obj, dict):
                for key in ("url", "uri", "link", "href", "source_url"):
                    val = obj.get(key)
                    if isinstance(val, str):
                        _collect(val)
                for nested_key in ("url_citation", "citation", "source", "results", "items"):
                    if nested_key in obj:
                        _collect(obj[nested_key])

        choices = data.get("choices") if isinstance(data.get("choices"), list) else []
        first_choice = choices[0] if choices and isinstance(choices[0], dict) else {}
        message = first_choice.get("message") if isinstance(first_choice.get("message"), dict) else {}

        for container in (message, first_choice, data):
            for key in ("annotations", "citations", "search_results"):
                if container.get(key):
                    _collect(container.get(key))
        return urls

    @staticmethod
    def _inspect_search_metadata(data: dict[str, Any]) -> dict[str, Any]:
        """Inspect DeepSeek response payload for actual search execution evidence.

        Never treats the outgoing `tools` payload as proof that web search executed.
        """
        evidence: list[str] = []
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        for key in ("server_tool_use", "web_search_requests", "search_count", "tool_calls"):
            val = usage.get(key)
            if val:
                evidence.append(f"usage.{key}")

        choices = data.get("choices") if isinstance(data.get("choices"), list) else []
        first_choice = choices[0] if choices and isinstance(choices[0], dict) else {}
        message = first_choice.get("message") if isinstance(first_choice.get("message"), dict) else {}

        for key in ("annotations", "citations", "search_results", "tool_calls"):
            if message.get(key):
                evidence.append(f"message.{key}")
            if first_choice.get(key):
                evidence.append(f"choice.{key}")
            if data.get(key):
                evidence.append(f"response.{key}")

        citation_urls = WebSearch._extract_provider_citation_urls(data)

        return {
            "endpoint": DEEPSEEK_API_URL,
            "model": data.get("model"),
            "tool_requested": "deepseek_web_search",
            "has_provider_search_metadata": len(evidence) > 0,
            "provider_search_evidence": evidence,
            "provider_citation_urls": citation_urls,
            "usage": usage,
        }

    async def search_venture_references(
        self,
        *,
        market_context: dict[str, Any],
        requested_parameters: list[dict[str, Any]],
        counterparty_name: str | None = None,
        exploratory_mode: bool = False,
    ) -> dict[str, Any]:
        """Execute ONE DeepSeek web-search request returning raw JSON + retrieval metadata.

        Optionally batches counterparty verification and concrete exploratory SKU offers
        into the SAME single request. Only sends market context (never Personal Cashflow
        or user identifiers). Never issues a second LLM call to repair malformed JSON.
        """
        now_vn = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))
        retrieved_date = now_vn.date().isoformat()
        retrieved_at = now_vn.isoformat()

        context_json = json.dumps(market_context, ensure_ascii=False)
        params_json = json.dumps(requested_parameters, ensure_ascii=False)

        clean_cp = counterparty_name.strip() if isinstance(counterparty_name, str) and counterparty_name.strip() else None
        cp_block = ""
        cp_schema_line = ""
        if clean_cp:
            cp_block = (
                f"\nĐỐI TÁC CẦN XÁC MINH TRONG CÙNG LƯỢT TRA CỨU NÀY: {clean_cp}\n"
                "Hãy đồng thời kiểm tra tình trạng hoạt động và cảnh báo lừa đảo/tranh chấp của đối tác này, "
                "trả kết quả vào trường `counterparty_verification`.\n"
            )
            cp_schema_line = (
                ',\n  "counterparty_verification": {\n'
                '    "exists_status": "verified" | "not_found" | "inactive" | "mismatch" | "unknown",\n'
                '    "tax_id_matches_name": true | false | null,\n'
                '    "company_status": string | null,\n'
                '    "scam_alert_level": "none" | "warning" | "high",\n'
                '    "scam_alerts": [string],\n'
                '    "summary": string,\n'
                '    "sources": [string]\n'
                "  }"
            )

        exploratory_instruction = (
            "CHẾ ĐỘ KHÁM PHÁ LỰA CHỌN: Người dùng chưa chốt nhãn hàng/quy cách cụ thể. "
            "Hãy ưu tiên trả về 3–4 quan sát sản phẩm/mẫu cụ thể (`offers`) kèm rõ nhãn hàng, dòng sản phẩm, "
            "quy cách đóng gói (VD: hộp 3 chiếc, hộp 12 chiếc, bộ, combo), loại giá (retail/wholesale), "
            "giá thực tế, URL nguồn và ngày nguồn để người dùng so sánh chọn 1 phương án tính tiếp. "
            "TUYỆT ĐỐI không gộp giá nhiều SKU/quy cách khác nhau để tính một mức giá trung bình.\n"
            if exploratory_mode
            else "Hãy trả về cả `offers` (2–4 quan sát cụ thể có quy cách, đơn vị, giá sỉ/lẻ, nguồn, ngày) nếu tìm thấy, "
            "đồng thời ghi rõ đơn vị (`pricing_unit`, VD: hộp 12 chiếc, chiếc, combo) cho từng mục trong `items`.\n"
        )

        prompt = (
            f"Hôm nay là {retrieved_date} tại Việt Nam. Hãy dùng công cụ tìm kiếm web để tra cứu thông tin tham khảo "
            "thị trường thực tế cho bối cảnh kinh doanh sau (CHỈ dùng nguồn có thật từ kết quả tìm kiếm):\n\n"
            f"BỐI CẢNH THỊ TRƯỜNG:\n{context_json}\n\n"
            f"CÁC THAM SỐ CẦN TRA CỨU:\n{params_json}\n"
            f"{cp_block}\n"
            f"{exploratory_instruction}\n"
            "QUY TẮC BẮT BUỘC:\n"
            "1. Trả về DUY NHẤT một chuỗi JSON hợp lệ (không markdown, không văn bản ngoài JSON) theo cấu trúc:\n"
            "{\n"
            '  "status": "ok" | "partial" | "unavailable",\n'
            '  "items": [\n'
            "    {\n"
            '      "parameter": "tên_tham_số",\n'
            '      "value": number | null,\n'
            '      "range": [min_number, max_number] | null,\n'
            '      "unit": "VND/item | VND/month | % | days | VND/order",\n'
            '      "pricing_unit": "hộp 12 chiếc | chiếc | bộ | combo | đơn hàng | tháng",\n'
            '      "brand": "nhãn hàng hoặc null",\n'
            '      "pack_spec": "quy cách đóng gói cụ thể hoặc null",\n'
            '      "price_type": "retail" | "wholesale" | "fee" | "rent",\n'
            '      "source_url": "https://..." | null,\n'
            '      "source_date": "YYYY-MM-DD hoặc YYYY-MM hoặc null",\n'
            '      "scope": {"product": "...", "sales_channel": "...", "platform": "...", "geography": "..."},\n'
            '      "conditions": ["điều kiện số lượng/voucher/áp dụng nếu có"],\n'
            '      "limitations": ["giới hạn của dữ liệu nếu có"]\n'
            "    }\n"
            "  ],\n"
            '  "offers": [\n'
            "    {\n"
            '      "product_name": "Tên sản phẩm / dòng cụ thể",\n'
            '      "brand": "Nhãn hàng hoặc null",\n'
            '      "pack_spec": "Quy cách đóng gói (VD: Hộp 12 chiếc, Bộ 100 chi tiết)",\n'
            '      "unit": "Đơn vị tính giá (VD: hộp 12 chiếc, chiếc, bộ)",\n'
            '      "price_type": "retail" | "wholesale",\n'
            '      "price_vnd": number | null,\n'
            '      "price_range_vnd": [min, max] | null,\n'
            '      "source_url": "https://..." | null,\n'
            '      "source_date": "YYYY-MM-DD hoặc YYYY-MM hoặc null",\n'
            '      "conditions": ["điều kiện số lượng / voucher / kênh bán"],\n'
            '      "limitations": ["giới hạn nếu có"]\n'
            "    }\n"
            "  ],\n"
            '  "missing": ["tên_tham_số_không_tìm_thấy_nguồn_phù_hợp"]'
            f"{cp_schema_line}\n"
            "}\n"
            "2. KHÔNG bịa số liệu, KHÔNG bịa URL, KHÔNG bịa sản lượng bán/nhu cầu thị trường.\n"
            "3. KHÔNG gộp giá của các nhãn hàng/quy cách đóng gói khác nhau thành một giá bán trung bình.\n"
            "4. Nếu không tìm thấy nguồn phù hợp đúng sản phẩm/kênh bán/địa bàn thì đưa tham số vào `missing`, "
            "tuyệt đối không lấy số của ngành khác (như thời trang) để thay thế.\n"
            "5. `source_date` là ngày đăng/cập nhật của nguồn dữ liệu, KHÔNG dùng ngày hôm nay nếu nguồn không ghi ngày.\n"
            "6. Nếu kênh bán là bán trực tiếp ngoài đời (offline_direct), KHÔNG áp phí bán hàng trên sàn TMĐT."
        )

        prompt += (
            "\nMỞ RỘNG JSON CÙNG REQUEST (schema_version=3): ngoài items/offers/missing, trả thêm các trường sau. "
            "Không gọi riêng từng tham số. Chỉ 2–3 hướng trong options khi ý tưởng rộng; khi rõ thì tập trung đúng hướng.\n"
            '"market_overview": [{"topic":"phân khúc | khách hàng | nhu cầu sử dụng | cạnh tranh | kênh bán | khác biệt", '
            '"text":"nhận định", "source_ids":["s1"], "is_inference":false}],\n'
            '"options": [{"title":"hướng kinh doanh", "description":"cho ai, sản phẩm và kênh", '
            '"production_mode":"self_produced | resale | service | unknown", "fulfillment_mode":"preorder | inventory_stock | hybrid_stock_preorder | null", "economics":"các chi phí và điều kiện cần xét, không tự tính", "source_ids":["s1"]}],\n'
            '"sources": [{"source_id":"s1", "title":"tên nguồn", "url":"URL từ kết quả tìm kiếm", "source_date":null}],\n'
            '"cost_items": [{"label":"nguyên liệu/giá nhập/bao bì/ship/phí bắt buộc hoặc tùy chọn/CAC/đổi trả", '
            '"value":null, "range":null, "unit":"VND/sp hoặc %", "scope":{"product":"quy cách", "platform":"sàn", "category":"nhóm hàng", "program":"chương trình"}, '
            '"source_id":"s1", "mandatory":true, "conditions":"điều kiện áp dụng"}],\n'
            '"risks": [{"topic":"rủi ro cụ thể", "text":"tác động và cách kiểm chứng", "source_ids":[], "is_inference":true}],\n'
            '"experiment_suggestions": [{"topic":"giả thuyết", "text":"cách thử, thời hạn, cách tính ngân sách, chỉ số và điều kiện dừng", "source_ids":[], "is_inference":true}],\n'
            '"limitations": ["giới hạn dữ liệu và phạm vi"].\n'
            "Mỗi nhận định phải có source_ids hoặc is_inference=true. Không suy ra nhu cầu/doanh số từ listing. "
            "Mỗi số tham khảo phải có đơn vị, nguồn, phạm vi, ngày nguồn nếu có; ngày truy xuất riêng. "
            "Nếu tính phí sàn tổng trong items/channel_fee_pct: scope bắt buộc có platform, category, program, "
            "fee_basis='mandatory_total', tách rõ khoản tùy chọn trong cost_items, không cộng trùng thanh toán/affiliate. "
            "Handmade tự làm: xét nguyên liệu, hao hụt, công, dụng cụ, công suất; không mặc định nhập sỉ. "
            "Nếu chưa rõ tự làm hay nhập thành phẩm, phân tích hai hướng có điều kiện; không giả thành lựa chọn người dùng. "
            "Dịch vụ/affiliate/đầu tư: dùng hướng và chi phí đúng mô hình; không ép về tồn kho hàng hóa."
        )

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "tools": [
                {
                    "type": "deepseek_web_search",
                    "name": "deepseek_web_search",
                }
            ],
            "messages": [
                {"role": "user", "content": prompt},
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    DEEPSEEK_API_URL, headers=headers, json=payload
                )
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            return {
                "http_ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "raw_content": "",
                "retrieved_at": retrieved_at,
                "retrieved_date": retrieved_date,
                "search_verification": {
                    "endpoint": DEEPSEEK_API_URL,
                    "model": self.model,
                    "tool_requested": "deepseek_web_search",
                    "has_provider_search_metadata": False,
                    "provider_search_evidence": [],
                    "provider_citation_urls": [],
                    "usage": {},
                },
            }

        search_verification = self._inspect_search_metadata(data if isinstance(data, dict) else {})
        if not search_verification.get("model"):
            search_verification["model"] = self.model

        raw_content = ""
        try:
            content = data["choices"][0]["message"]["content"]
            raw_content = content if isinstance(content, str) else str(content)
        except Exception as exc:
            return {
                "http_ok": False,
                "error": f"Malformed provider response: {exc}",
                "raw_content": "",
                "retrieved_at": retrieved_at,
                "retrieved_date": retrieved_date,
                "search_verification": search_verification,
            }

        return {
            "http_ok": True,
            "error": None,
            "raw_content": raw_content,
            "retrieved_at": retrieved_at,
            "retrieved_date": retrieved_date,
            "search_verification": search_verification,
        }

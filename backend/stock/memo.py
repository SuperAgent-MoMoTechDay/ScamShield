"""Tính năng 4 — AI Investment Memo đối xứng (Bull vs. Bear) theo nguyên tắc 'Compute First, Narrate Second'.

Nguyên tắc cốt lõi:
    1. Python tính 100% chỉ số Quant, Fundamental Scorecard, Quy đổi lô chẵn 100 cp và Luật cứng
       (`STK-RF01..06`, `CF-01..06`) trước khi gọi LLM.
    2. LLM (dùng `OPENAI_API_KEY` tại `OCR_API_BASE_URL`) CHỈ đóng vai trò diễn giải cô đọng từ JSON
       số liệu thật -> không tự tính toán, không bịa số, không phím giá mục tiêu.
    3. Đầu ra được ép JSON chuẩn và chuẩn hóa hậu kiểm (schema + enum + guardrail) để Frontend
       render trực tiếp các thẻ Badge, 3 Bull / 3 Bear, Dòng tiền & Watchlist mà không cần parse chữ.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import httpx
from dotenv import load_dotenv

from backend.DataContract.data_contracts import PersonalCashflow
from backend.document_extractor.ocr_llm import OCR_API_BASE_URL, OCR_DEFAULT_MODEL
from backend.stock.loader import (
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_QUANT_PATH,
    DEFAULT_SCORECARDS_PATH,
    get_symbol_fundamentals,
    get_symbol_quant,
    get_symbol_scorecard,
)
from backend.stock.suitability import (
    DEFAULT_EXPENSE_INCREASE_PCT,
    DEFAULT_INCOME_DROP_PCT,
    DEFAULT_MINIMUM_RESERVE_MONTHS,
    assess_stock_suitability_from_records,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DEFAULT_MEMO_TIMEOUT = 120.0
DEFAULT_MEMO_TEMPERATURE = 0.2
DEFAULT_MEMO_REASONING_EFFORT: Optional[str] = "low"
MAX_NEWS_CONTEXT_CHARS = 2000

VALID_ARCHETYPE_CODES = {
    "GROWTH_BLUECHIP": "Bluechip Tăng trưởng",
    "DEFENSIVE_DIVIDEND": "Phòng thủ & Ổn định",
    "CYCLICAL": "Chu kỳ / Nhạy sóng",
    "TURNAROUND_CAUTION": "Tái cơ cấu / Thận trọng",
    "SPECULATIVE_HIGH_RISK": "Đầu cơ / Rủi ro cao",
}
VALID_STANCE_BADGES = ("POSITIVE", "NEUTRAL", "CAUTIOUS", "AVOID")

STANDARD_DISCLAIMER_VI = (
    "Nội dung tổng hợp từ số liệu định lượng và BCTC lịch sử phục vụ tham khảo quản trị rủi ro, "
    "không phải khuyến nghị mua/bán hay cam kết lợi nhuận."
)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)

STOCK_MEMO_SYSTEM_PROMPT = """Bạn là chuyên gia phân tích rủi ro cổ phiếu Việt Nam của ScamSheild.
Nhiệm vụ: Đọc JSON số liệu đã tính sẵn và viết bản AI Investment Memo ngắn gọn, khách quan, đối xứng 2 chiều (Bull vs. Bear) bằng tiếng Việt.

QUY TẮC BẮT BUỘC:
1. Chỉ dùng số liệu, cảnh báo và tin tức có trong JSON đầu vào. TUYỆT ĐỐI KHÔNG tự tính lại, KHÔNG bịa số liệu, KHÔNG bịa tin tức khi `recent_news_14d` là null.
2. KHÔNG đưa ra giá mục tiêu (target price) và KHÔNG dùng lời kêu gọi "mua ngay/bán ngay/tất tay".
3. Viết cực kỳ súc tích, trực diện, không mở bài/kết bài thừa:
   - `summary`: đúng 1-2 câu (tối đa 45 từ).
   - Mỗi ý trong `bull_case`, `bear_case`, `next_quarter_watchlist`: đúng 1 câu ngắn (tối đa 28 từ), ưu tiên gắn kèm con số thật từ JSON.
4. Nhất quán với bộ luật cảnh báo:
   - Nếu `stock_risk_flags` hoặc `cashflow_risk_flags` có cảnh báo, `bear_case` và `cashflow_fit_note` phải nêu rõ cảnh báo đó.
   - Nếu `suitability_status` là `BLOCKED` hoặc `NOT_SUITABLE`, hoặc có cờ `high`/`critical`, KHÔNG được đặt `stance_badge` là `POSITIVE`.
5. Phản ánh đúng đặc thù kế toán (`BANK` chú ý NIM/NPL/LLR; `SECURITIES` chú ý D/E margin/ROE; `CORPORATE` chú ý CFO/D/E/biên lợi nhuận).

CHỈ TRẢ VỀ DUY NHẤT 1 JSON OBJECT (không markdown, không văn bản ngoài JSON) theo đúng cấu trúc:
{
  "archetype_code": "GROWTH_BLUECHIP" | "DEFENSIVE_DIVIDEND" | "CYCLICAL" | "TURNAROUND_CAUTION" | "SPECULATIVE_HIGH_RISK",
  "stock_archetype": "Nhãn tiếng Việt ngắn gọn (2-5 từ)",
  "stance_badge": "POSITIVE" | "NEUTRAL" | "CAUTIOUS" | "AVOID",
  "summary": "1-2 câu nhận định tổng quan súc tích.",
  "bull_case": ["Ý tích cực 1", "Ý tích cực 2", "Ý tích cực 3"],
  "bear_case": ["Rủi ro 1", "Rủi ro 2", "Rủi ro 3"],
  "cashflow_fit_note": "1-2 câu gắn với số tiền dự định mua, lô chẵn 100 cp, mức lỗ CVaR VNĐ và quỹ dự phòng.",
  "suitable_investor_profile": "1 câu ngắn mô tả hồ sơ nhà đầu tư phù hợp.",
  "next_quarter_watchlist": ["Chỉ tiêu/sự kiện cần theo dõi 1", "Chỉ tiêu 2", "Chỉ tiêu 3"]
}"""


_KNOWN_TOP_KEYS = (
    "archetype_code",
    "stock_archetype",
    "stance_badge",
    "summary",
    "bull_case",
    "bear_case",
    "cashflow_fit_note",
    "suitable_investor_profile",
    "next_quarter_watchlist",
)
_MISSING_LIST_CLOSE_RE = re.compile(
    r'("\s*),\s*"(' + "|".join(_KNOWN_TOP_KEYS) + r')"\s*:'
)


def _repair_missing_array_brackets(text: str) -> str:
    """Sửa lỗi thiếu dấu `]` đóng mảng trước key cấp 1 hoặc trước dấu `}` cuối cùng."""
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
        for attempt_text in (cand, _repair_missing_array_brackets(cand)):
            try:
                parsed = json.loads(attempt_text)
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


def _clean_str_list(value: Any, *, max_items: int = 3) -> List[str]:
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


def format_official_filings(fundamentals: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Chuẩn hóa danh sách link BCTC gốc từ `BCTC/sources.csv` (100% Python, không qua LLM)."""
    raw_filings = fundamentals.get("official_filings") or []
    formatted: List[Dict[str, Any]] = []
    for f in raw_filings:
        formatted.append(
            {
                "period": f.get("period"),
                "title": f.get("source_title") or f.get("report_type") or "Báo cáo tài chính",
                "report_type": f.get("report_type"),
                "source_url": f.get("source_url"),
                "is_audited": bool(f.get("is_audited")),
                "is_reviewed": bool(f.get("is_reviewed")),
                "is_standalone_only": bool(f.get("is_standalone_only")),
                "has_restatement_or_adjustment": bool(f.get("has_restatement_or_adjustment")),
                "note": f.get("note"),
            }
        )
    return formatted


def build_memo_input_payload(
    *,
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    suitability: Dict[str, Any],
    news_context: Optional[str] = None,
) -> Dict[str, Any]:
    """Tạo gói dữ liệu sự thật gọn nhẹ (~1.5-2 KB) làm đầu vào duy nhất cho LLM."""
    val_details = (scorecard.get("pillar_details") or {}).get("valuation") or {}
    garch = quant.get("garch") or {}
    mc = quant.get("monte_carlo_1m") or {}
    order = suitability.get("order_reality") or {}
    stress = suitability.get("stress_test_vnd") or {}
    sizing = suitability.get("sizing_recommendation") or {}
    cf_fit = suitability.get("cashflow_fit") or {}

    mcap_raw = fundamentals.get("market_cap_vnd")
    mcap_bn = round(float(mcap_raw) / 1e9, 1) if isinstance(mcap_raw, (int, float)) else None

    trimmed_news: Optional[str] = None
    if isinstance(news_context, str) and news_context.strip():
        trimmed_news = news_context.strip()[:MAX_NEWS_CONTEXT_CHARS]

    def _compact_flags(flags: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return [
            {
                "rule_id": r.get("rule_id"),
                "severity": r.get("severity"),
                "title": r.get("title"),
                "detail": r.get("detail"),
            }
            for r in flags
        ]

    return {
        "company": {
            "symbol": fundamentals.get("symbol"),
            "company_name_vi": fundamentals.get("company_name_vi"),
            "exchange": fundamentals.get("exchange"),
            "sector_vi": fundamentals.get("sector_vi"),
            "accounting_regime": fundamentals.get("accounting_regime"),
            "as_of_date": quant.get("as_of_date"),
            "latest_period": fundamentals.get("latest_period"),
            "current_price_vnd": fundamentals.get("current_price_vnd"),
            "market_cap_bn_vnd": mcap_bn,
        },
        "fundamental_scorecard": {
            "overall_score": scorecard.get("overall_score"),
            "grade": scorecard.get("grade"),
            "rating_vi": scorecard.get("rating_vi"),
            "rank_vn50": scorecard.get("rank_vn50"),
            "rank_in_sector": scorecard.get("rank_in_sector"),
            "sector_size": scorecard.get("sector_size"),
            "valuation_score": scorecard.get("valuation_score"),
            "profitability_score": scorecard.get("profitability_score"),
            "growth_score": scorecard.get("growth_score"),
            "safety_score": scorecard.get("safety_score"),
            "valuation_label": val_details.get("valuation_label"),
            "sector_median_pe": val_details.get("sector_median_pe"),
            "sector_median_pb": val_details.get("sector_median_pb"),
            "hist_3y_median_pe": val_details.get("hist_3y_median_pe"),
            "hist_3y_median_pb": val_details.get("hist_3y_median_pb"),
            "key_ratios": scorecard.get("key_ratios"),
            "guards_triggered": scorecard.get("guards_triggered") or [],
        },
        "quant_summary": {
            **(quant.get("summary") or {}),
            "garch_vol_regime": garch.get("vol_regime"),
            "garch_vol_regime_ratio": garch.get("vol_regime_ratio"),
            "prob_loss_gt_10pct_1m": mc.get("prob_loss_gt_10pct"),
            "p05_return_1m_pct": mc.get("p05_return_pct"),
            "p50_return_1m_pct": mc.get("p50_return_pct"),
            "p90_return_1m_pct": mc.get("p90_return_pct"),
        },
        "suitability_and_flags": {
            "suitability_status": suitability.get("suitability_status"),
            "intended_investment_vnd": suitability.get("intended_investment_vnd"),
            "cashflow_checked": suitability.get("cashflow_checked"),
            "post_investment_runway_months": cf_fit.get("post_investment_runway_months"),
            "cvar_loss_in_surplus_months": cf_fit.get("cvar_loss_in_surplus_months"),
            "order_reality": {
                "min_lot_cost_vnd": order.get("min_lot_cost_vnd"),
                "can_buy_board_lot": order.get("can_buy_board_lot"),
                "affordable_shares": order.get("affordable_shares"),
                "estimated_total_cost_vnd": order.get("estimated_total_cost_vnd"),
            },
            "stress_test_vnd": {
                "conservative_monthly_var_loss_vnd": stress.get("conservative_monthly_var_loss_vnd"),
                "conservative_monthly_cvar_loss_vnd": stress.get("conservative_monthly_cvar_loss_vnd"),
                "historical_worst_1y_drawdown_loss_vnd": stress.get("historical_worst_1y_drawdown_loss_vnd"),
            },
            "recommended_max_for_stock_vnd": sizing.get("recommended_max_for_stock_vnd"),
            "recommended_shares": sizing.get("recommended_shares"),
            "stock_risk_flags": _compact_flags(suitability.get("stock_risk_flags") or []),
            "cashflow_risk_flags": _compact_flags(suitability.get("cashflow_risk_flags") or []),
            "guidance_hint": cf_fit.get("guidance"),
        },
        "filing_flags": [
            {
                "period": f.get("period"),
                "is_audited": bool(f.get("is_audited")),
                "is_standalone_only": bool(f.get("is_standalone_only")),
                "has_restatement_or_adjustment": bool(f.get("has_restatement_or_adjustment")),
                "note": f.get("note"),
            }
            for f in (fundamentals.get("official_filings") or [])
        ],
        "recent_news_14d": trimmed_news,
    }


def _infer_fallback_archetype(scorecard: Dict[str, Any], quant: Dict[str, Any]) -> str:
    overall = float(scorecard.get("overall_score") or 0.0)
    growth = float(scorecard.get("growth_score") or 0.0)
    stab = float((quant.get("summary") or {}).get("quant_stability_score") or 0.0)
    beta = (quant.get("summary") or {}).get("beta_vnindex")

    if overall < 45.0:
        return "SPECULATIVE_HIGH_RISK"
    if overall < 58.0:
        return "TURNAROUND_CAUTION"
    if overall >= 72.0 and growth >= 15.0:
        return "GROWTH_BLUECHIP"
    if stab >= 65.0 and (beta is None or float(beta) <= 0.85):
        return "DEFENSIVE_DIVIDEND"
    return "CYCLICAL"


def _normalize_memo_output(
    raw: Dict[str, Any],
    *,
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
    suitability: Dict[str, Any],
) -> Dict[str, Any]:
    """Chuẩn hóa đầu ra LLM và ép guardrail an toàn để Frontend luôn nhận schema nhất quán."""
    archetype_code = str(raw.get("archetype_code") or "").strip().upper()
    if archetype_code not in VALID_ARCHETYPE_CODES:
        archetype_code = _infer_fallback_archetype(scorecard, quant)

    stock_archetype = _clean_text(
        raw.get("stock_archetype"),
        fallback=VALID_ARCHETYPE_CODES[archetype_code],
    )

    stance_badge = str(raw.get("stance_badge") or "").strip().upper()
    if stance_badge not in VALID_STANCE_BADGES:
        stance_badge = "NEUTRAL"

    # Guardrail hậu kiểm: ngăn LLM trả nhãn POSITIVE khi hệ thống luật cứng đã cảnh báo nặng
    verdict = str(suitability.get("suitability_status") or "SUITABLE").upper()
    all_flags = suitability.get("all_risk_flags") or []
    stock_flags = suitability.get("stock_risk_flags") or []
    has_critical = any(r.get("severity") == "critical" for r in all_flags)
    high_stock_count = sum(1 for r in stock_flags if r.get("severity") == "high")
    overall_score = float(scorecard.get("overall_score") or 0.0)

    if verdict == "BLOCKED" or has_critical or high_stock_count >= 2 or overall_score < 40.0:
        stance_badge = "AVOID"
    elif verdict == "NOT_SUITABLE" or high_stock_count >= 1:
        if stance_badge in {"POSITIVE", "NEUTRAL"}:
            stance_badge = "CAUTIOUS"
    elif verdict == "CAUTION" and stance_badge == "POSITIVE":
        stance_badge = "NEUTRAL"

    cf_guidance = str((suitability.get("cashflow_fit") or {}).get("guidance") or "")
    summary = _clean_text(raw.get("summary"), fallback=cf_guidance)
    bull_case = _clean_str_list(raw.get("bull_case"), max_items=3)
    bear_case = _clean_str_list(raw.get("bear_case"), max_items=3)
    cashflow_fit_note = _clean_text(raw.get("cashflow_fit_note"), fallback=cf_guidance)
    suitable_investor_profile = _clean_text(
        raw.get("suitable_investor_profile"),
        fallback="Phù hợp nhà đầu tư ưu tiên quản trị rủi ro và kỷ luật phân bổ vốn.",
    )
    watchlist = _clean_str_list(raw.get("next_quarter_watchlist"), max_items=3)

    if not bull_case:
        bull_case = ["Cần theo dõi thêm động lực tăng trưởng lợi nhuận cốt lõi trong các kỳ công bố tới."]
    if not bear_case:
        if all_flags:
            bear_case = [str(f.get("title") or f.get("detail") or "") for f in all_flags[:3] if f.get("title") or f.get("detail")]
        if not bear_case:
            bear_case = ["Rủi ro biến động chung của VN-Index có thể gây áp lực giảm giá ngắn hạn."]
    if not watchlist:
        watchlist = ["Tiến độ doanh thu, biên lợi nhuận và chất lượng dòng tiền ở kỳ BCTC tiếp theo."]

    return {
        "archetype_code": archetype_code,
        "stock_archetype": stock_archetype,
        "stance_badge": stance_badge,
        "summary": summary,
        "bull_case": bull_case,
        "bear_case": bear_case,
        "cashflow_fit_note": cashflow_fit_note,
        "suitable_investor_profile": suitable_investor_profile,
        "next_quarter_watchlist": watchlist,
        "disclaimer": STANDARD_DISCLAIMER_VI,
    }


class StockMemoGenerator:
    """Async LLM client sinh AI Investment Memo đối xứng bằng `OPENAI_API_KEY`."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = OCR_DEFAULT_MODEL,
        base_url: str = OCR_API_BASE_URL,
        timeout: float = DEFAULT_MEMO_TIMEOUT,
        temperature: float = DEFAULT_MEMO_TEMPERATURE,
        reasoning_effort: Optional[str] = DEFAULT_MEMO_REASONING_EFFORT,
        max_retries: int = 2,
    ) -> None:
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("Missing OPENAI_API_KEY in .env")
        self.model = model
        self.api_url = f"{base_url.rstrip('/')}/chat/completions"
        self.timeout = timeout
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self.max_retries = max(1, int(max_retries))

    async def generate_memo_from_records(
        self,
        *,
        fundamentals: Dict[str, Any],
        scorecard: Dict[str, Any],
        quant: Dict[str, Any],
        suitability: Dict[str, Any],
        news_context: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Gọi LLM để diễn giải JSON sự thật thành AI Investment Memo chuẩn hóa cho Frontend."""
        fact_sheet = build_memo_input_payload(
            fundamentals=fundamentals,
            scorecard=scorecard,
            quant=quant,
            suitability=suitability,
            news_context=news_context,
        )
        user_message = (
            "Dưới đây là JSON dữ liệu đã tính toán sẵn. Hãy tổng hợp AI Investment Memo đúng định dạng JSON yêu cầu:\n"
            + json.dumps(fact_sheet, ensure_ascii=False, separators=(",", ":"))
        )

        payload: Dict[str, Any] = {
            "model": self.model,
            "temperature": self.temperature,
            "messages": [
                {"role": "system", "content": STOCK_MEMO_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            "response_format": {"type": "json_object"},
        }
        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort

        parsed: Optional[Dict[str, Any]] = None
        last_timeout: Optional[Exception] = None
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    response = await client.post(
                        self.api_url,
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json=payload,
                    )
                except httpx.TimeoutException as exc:
                    last_timeout = exc
                    if attempt + 1 < self.max_retries:
                        continue
                    raise
                response.raise_for_status()
                data = response.json()

                if "error" in data:
                    err = data["error"]
                    message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                    raise RuntimeError(f"Stock Memo LLM failed: {message}")

                choice = data["choices"][0]
                if choice.get("finish_reason") == "length":
                    raise RuntimeError("Stock Memo LLM returned incomplete JSON (output limit reached)")

                content = choice["message"]["content"]
                raw_text = content if isinstance(content, str) else str(content)
                parsed = _extract_json_object(raw_text)
                if parsed is not None:
                    break

        if parsed is None:
            if last_timeout is not None:
                raise last_timeout
            raise ValueError("Stock Memo LLM did not return a valid JSON object")

        return _normalize_memo_output(
            parsed,
            scorecard=scorecard,
            quant=quant,
            suitability=suitability,
        )

    async def generate_symbol_memo(
        self,
        symbol: str,
        intended_investment_vnd: float = 0.0,
        *,
        personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
        news_context: Optional[str] = None,
        income_drop_pct: float = DEFAULT_INCOME_DROP_PCT,
        expense_increase_pct: float = DEFAULT_EXPENSE_INCREASE_PCT,
        minimum_reserve_months: int = DEFAULT_MINIMUM_RESERVE_MONTHS,
        fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH,
        scorecards_path: Path = DEFAULT_SCORECARDS_PATH,
        quant_path: Path = DEFAULT_QUANT_PATH,
    ) -> Dict[str, Any]:
        """Tiện ích tải dữ liệu offline của 1 mã VN50, chạy Tính năng 3 rồi sinh `ai_memo`."""
        sym = symbol.strip().upper()
        fundamentals = get_symbol_fundamentals(sym, path=fundamentals_path)
        scorecard = get_symbol_scorecard(sym, path=scorecards_path)
        quant = get_symbol_quant(sym, path=quant_path)
        suitability = assess_stock_suitability_from_records(
            fundamentals=fundamentals,
            scorecard=scorecard,
            quant=quant,
            intended_investment_vnd=intended_investment_vnd,
            personal_cashflow=personal_cashflow,
            income_drop_pct=income_drop_pct,
            expense_increase_pct=expense_increase_pct,
            minimum_reserve_months=minimum_reserve_months,
        )
        return await self.generate_memo_from_records(
            fundamentals=fundamentals,
            scorecard=scorecard,
            quant=quant,
            suitability=suitability,
            news_context=news_context,
        )


async def analyze_stock_full(
    symbol: str,
    intended_investment_vnd: float = 0.0,
    *,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    news_context: Optional[str] = None,
    include_ai_memo: bool = True,
    memo_generator: Optional[StockMemoGenerator] = None,
    income_drop_pct: float = DEFAULT_INCOME_DROP_PCT,
    expense_increase_pct: float = DEFAULT_EXPENSE_INCREASE_PCT,
    minimum_reserve_months: int = DEFAULT_MINIMUM_RESERVE_MONTHS,
    fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH,
    scorecards_path: Path = DEFAULT_SCORECARDS_PATH,
    quant_path: Path = DEFAULT_QUANT_PATH,
) -> Dict[str, Any]:
    """Bộ điều phối tổng hợp Tính năng 1 + 2 + 3 + 4 thành 1 JSON chuẩn sẵn sàng cho Frontend."""
    sym = symbol.strip().upper()
    fundamentals = get_symbol_fundamentals(sym, path=fundamentals_path)
    scorecard = get_symbol_scorecard(sym, path=scorecards_path)
    quant = get_symbol_quant(sym, path=quant_path)

    suitability = assess_stock_suitability_from_records(
        fundamentals=fundamentals,
        scorecard=scorecard,
        quant=quant,
        intended_investment_vnd=intended_investment_vnd,
        personal_cashflow=personal_cashflow,
        income_drop_pct=income_drop_pct,
        expense_increase_pct=expense_increase_pct,
        minimum_reserve_months=minimum_reserve_months,
    )

    ai_memo: Optional[Dict[str, Any]] = None
    if include_ai_memo:
        generator = memo_generator or StockMemoGenerator()
        ai_memo = await generator.generate_memo_from_records(
            fundamentals=fundamentals,
            scorecard=scorecard,
            quant=quant,
            suitability=suitability,
            news_context=news_context,
        )

    return {
        "symbol": sym,
        "company_name": fundamentals.get("company_name_vi"),
        "exchange": fundamentals.get("exchange"),
        "sector": fundamentals.get("sector_vi"),
        "accounting_regime": fundamentals.get("accounting_regime"),
        "as_of_date": quant.get("as_of_date"),
        "latest_period": fundamentals.get("latest_period"),
        "quant_metrics": quant.get("summary"),
        "quant_details": {
            "trend": quant.get("trend"),
            "risk": quant.get("risk"),
            "spread_zscore": quant.get("spread_zscore"),
            "garch": quant.get("garch"),
            "monte_carlo_1m": quant.get("monte_carlo_1m"),
        },
        "fundamental_scorecard": {
            "overall_score": scorecard.get("overall_score"),
            "grade": scorecard.get("grade"),
            "rating_vi": scorecard.get("rating_vi"),
            "rank_vn50": scorecard.get("rank_vn50"),
            "rank_in_sector": scorecard.get("rank_in_sector"),
            "sector_size": scorecard.get("sector_size"),
            "valuation_score": scorecard.get("valuation_score"),
            "profitability_score": scorecard.get("profitability_score"),
            "growth_score": scorecard.get("growth_score"),
            "safety_score": scorecard.get("safety_score"),
            "key_ratios": scorecard.get("key_ratios"),
            "guards_triggered": scorecard.get("guards_triggered") or [],
        },
        "order_reality": suitability["order_reality"],
        "stress_test_vnd": suitability["stress_test_vnd"],
        "sizing_recommendation": suitability["sizing_recommendation"],
        "cashflow_fit": suitability["cashflow_fit"],
        "risk_flags": suitability["all_risk_flags"],
        "stock_risk_flags": suitability["stock_risk_flags"],
        "cashflow_risk_flags": suitability["cashflow_risk_flags"],
        "actionable_steps": suitability["actionable_steps"],
        "ai_memo": ai_memo,
        "official_filings": format_official_filings(fundamentals),
    }

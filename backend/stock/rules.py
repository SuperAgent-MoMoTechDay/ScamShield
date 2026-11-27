"""Deterministic Stock Red-Flag & Anti-Hype Rule Engine (`STK-RF01` .. `STK-RF06`).

Bộ luật cứng thuần Python (tất định 100%, không dùng LLM/ML hộp đen) kế thừa cấu trúc
`TriggeredRule` từ `backend/FraudDetection/`, phân nhánh theo 3 chế độ kế toán thực tế
trên TTCK Việt Nam (`CORPORATE`, `BANK`, `SECURITIES`):
    - STK-RF01: Tăng nóng lệch pha / Bẫy FOMO ngắn hạn
    - STK-RF02: Rủi ro Đòn bẩy & Đứt gãy Dòng tiền (Corporate-only)
    - STK-RF03: Suy giảm Chất lượng Tài sản Ngân hàng (Bank-only: NPL & LLR)
    - STK-RF04: Đòn bẩy Margin/Tự doanh cao (Securities-only)
    - STK-RF05: Định giá ảo / Bẫy P/E trên nền lợi nhuận suy yếu
    - STK-RF06: Cụm biến động cực đoan & Rủi ro đuôi sâu
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.FraudDetection.rules.common import TriggeredRule
from backend.stock.loader import (
    DEFAULT_FUNDAMENTALS_PATH,
    DEFAULT_QUANT_PATH,
    DEFAULT_SCORECARDS_PATH,
    get_symbol_fundamentals,
    get_symbol_quant,
    get_symbol_scorecard,
)


def _as_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if f != f:  # NaN
        return None
    return f


def _fmt_num(val: Optional[float], decimals: int = 2, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    return f"{val:.{decimals}f}{suffix}"


def evaluate_stock_red_flags(
    fundamentals: Dict[str, Any],
    scorecard: Dict[str, Any],
    quant: Dict[str, Any],
) -> List[TriggeredRule]:
    """Đánh giá 6 luật cứng cảnh báo rủi ro cổ phiếu (`STK-RF01`..`STK-RF06`) từ dữ liệu thật."""
    symbol = str(fundamentals.get("symbol") or scorecard.get("symbol") or quant.get("symbol") or "").upper()
    regime = str(fundamentals.get("accounting_regime") or scorecard.get("accounting_regime") or "CORPORATE").upper()

    latest = fundamentals.get("latest") or {}
    trend = quant.get("trend") or {}
    risk = quant.get("risk") or {}
    spread = quant.get("spread_zscore") or {}
    garch = quant.get("garch") or {}
    pillar_val = ((scorecard.get("pillar_details") or {}).get("valuation")) or {}
    pillar_growth = ((scorecard.get("pillar_details") or {}).get("growth")) or {}

    overall_score = _as_float(scorecard.get("overall_score"))
    pe = _as_float(latest.get("pe"))
    roe = _as_float(latest.get("roe_pct"))
    debt_to_equity = _as_float(latest.get("debt_to_equity"))
    cfo_ttm = _as_float(latest.get("cfo_ttm_vnd"))
    neg_cfo_quarters = int(fundamentals.get("consecutive_negative_cfo_quarters") or 0)
    np_yoy = _as_float(latest.get("net_profit_yoy_pct"))
    np_ttm_yoy = _as_float(pillar_growth.get("net_profit_ttm_yoy_pct"))
    pe_to_bench = _as_float(pillar_val.get("pe_to_benchmark"))

    npl = _as_float(latest.get("npl_pct"))
    llr = _as_float(latest.get("llr_pct"))

    rsi_14 = _as_float(trend.get("rsi_14"))
    ma20_gap = _as_float(trend.get("ma20_gap_pct"))
    vol_ratio = _as_float(trend.get("volume_vs_ma20"))
    trend_regime = str(trend.get("trend_regime") or "")
    zscore_20d = _as_float(spread.get("zscore_20d"))
    beta = _as_float(risk.get("beta_vnindex"))
    cvar_1m = _as_float(risk.get("cvar_95_monthly_pct"))
    garch_regime = str(garch.get("vol_regime") or "")
    garch_ratio = _as_float(garch.get("vol_regime_ratio"))

    triggered: List[TriggeredRule] = []

    # --- STK-RF01: Tăng nóng lệch pha / Bẫy FOMO ngắn hạn ---
    overbought_stretched = (
        rsi_14 is not None
        and rsi_14 >= 72.0
        and ma20_gap is not None
        and ma20_gap >= 10.0
    )
    spread_volume_spike = (
        zscore_20d is not None
        and zscore_20d >= 2.0
        and vol_ratio is not None
        and vol_ratio >= 2.0
    )
    if overbought_stretched or spread_volume_spike:
        weak_fundamental = (overall_score is not None and overall_score < 55.0) or (
            np_yoy is not None and np_yoy < 0.0
        )
        severity = "high" if weak_fundamental else "medium"
        reasons: List[str] = []
        evidence: List[str] = []
        if overbought_stretched:
            reasons.append(f"RSI(14)={_fmt_num(rsi_14)} (>=72) và giá cách xa MA20 {_fmt_num(ma20_gap, suffix='%')}")
            evidence.extend(["quant.trend.rsi_14", "quant.trend.ma20_gap_pct"])
        if spread_volume_spike:
            reasons.append(
                f"Spread Z-Score 20 phiên={_fmt_num(zscore_20d)} (>=2.0) kèm khối lượng nổ {_fmt_num(vol_ratio, suffix='x')} MA20"
            )
            evidence.extend(["quant.spread_zscore.zscore_20d", "quant.trend.volume_vs_ma20"])
        if weak_fundamental:
            reasons.append(
                f"nền tảng cơ bản yếu (điểm cơ bản={_fmt_num(overall_score, 1)}/100, tăng trưởng LNST={_fmt_num(np_yoy, suffix='%')})"
            )
            evidence.extend(["scorecard.overall_score", "fundamentals.latest.net_profit_yoy_pct"])
        triggered.append(
            TriggeredRule(
                rule_id="STK-RF01",
                severity=severity,
                title="Cảnh báo tăng nóng lệch pha / nguy cơ bẫy FOMO ngắn hạn",
                detail=f"{symbol} có dấu hiệu kéo giá nóng: {'; '.join(reasons)}.",
                evidence_fields=evidence,
                verification_item="Tránh mua đuổi giá trần/xanh mạnh; chờ nhịp tích lũy kiểm định lại hỗ trợ và kiểm tra nguyên nhân tăng giá.",
            )
        )

    # --- STK-RF02: Rủi ro Đòn bẩy & Đứt gãy Dòng tiền (Corporate-only) ---
    if regime == "CORPORATE":
        cfo_neg_leveraged = (
            cfo_ttm is not None
            and cfo_ttm < 0.0
            and neg_cfo_quarters >= 2
            and debt_to_equity is not None
            and debt_to_equity >= 1.0
        )
        chronic_neg_cfo = neg_cfo_quarters >= 4
        heavy_debt_neg_cfo = (
            debt_to_equity is not None
            and debt_to_equity >= 2.0
            and cfo_ttm is not None
            and cfo_ttm < 0.0
        )
        heavy_debt_consec_neg_cfo = (
            debt_to_equity is not None
            and debt_to_equity >= 2.0
            and neg_cfo_quarters >= 2
        )
        if cfo_neg_leveraged or chronic_neg_cfo or heavy_debt_neg_cfo or heavy_debt_consec_neg_cfo:
            is_high = cfo_neg_leveraged or heavy_debt_neg_cfo or (
                chronic_neg_cfo and cfo_ttm is not None and cfo_ttm < 0.0
            )
            severity = "high" if is_high else "medium"
            cfo_bn = (cfo_ttm / 1e9) if cfo_ttm is not None else None
            parts: List[str] = []
            if debt_to_equity is not None:
                parts.append(f"Nợ vay/VCSH={_fmt_num(debt_to_equity)}")
            if cfo_bn is not None:
                parts.append(f"CFO 4 quý trượt={cfo_bn:,.1f} tỷ ₫")
            if neg_cfo_quarters > 0:
                parts.append(f"{neg_cfo_quarters} quý liên tiếp CFO âm")
            triggered.append(
                TriggeredRule(
                    rule_id="STK-RF02",
                    severity=severity,
                    title="Rủi ro đòn bẩy nợ vay và suy yếu dòng tiền kinh doanh",
                    detail=f"{symbol} (doanh nghiệp phi tài chính) ghi nhận áp lực dòng tiền/đòn bẩy: {', '.join(parts)}.",
                    evidence_fields=[
                        "fundamentals.latest.debt_to_equity",
                        "fundamentals.latest.cfo_ttm_vnd",
                        "fundamentals.consecutive_negative_cfo_quarters",
                    ],
                    verification_item="Kiểm tra lịch đáo hạn nợ vay, trái phiếu và khả năng thu hồi công nợ/hàng tồn kho trên BCTC gần nhất.",
                )
            )

    # --- STK-RF03: Suy giảm Chất lượng Tài sản Ngân hàng (Bank-only) ---
    if regime == "BANK":
        high_npl = npl is not None and npl >= 3.0
        thin_llr = llr is not None and llr < 50.0
        elevated_npl_thin_buffer = (
            npl is not None and npl >= 2.5 and llr is not None and llr < 80.0
        )
        if high_npl or thin_llr or elevated_npl_thin_buffer:
            severity = "high" if (high_npl or thin_llr) else "medium"
            triggered.append(
                TriggeredRule(
                    rule_id="STK-RF03",
                    severity=severity,
                    title="Chất lượng tài sản ngân hàng suy giảm (nợ xấu cao / bộ đệm dự phòng mỏng)",
                    detail=(
                        f"{symbol} có tỷ lệ nợ xấu NPL={_fmt_num(npl, suffix='%')} "
                        f"(ngưỡng cảnh báo NHNN: 3,0%) và tỷ lệ bao phủ nợ xấu LLR={_fmt_num(llr, suffix='%')}."
                    ),
                    evidence_fields=[
                        "fundamentals.latest.npl_pct",
                        "fundamentals.latest.llr_pct",
                    ],
                    verification_item="Theo dõi diễn biến nợ nhóm 2–5, áp lực trích lập dự phòng rủi ro tín dụng và tỷ lệ an toàn vốn CAR.",
                )
            )

    # --- STK-RF04: Đòn bẩy Margin/Tự doanh cao (Securities-only) ---
    if regime == "SECURITIES":
        very_high_leverage = debt_to_equity is not None and debt_to_equity >= 2.0
        elevated_lev_weak_roe = (
            debt_to_equity is not None
            and debt_to_equity >= 1.5
            and roe is not None
            and roe < 8.0
        )
        if very_high_leverage or elevated_lev_weak_roe:
            severity = "high" if very_high_leverage else "medium"
            triggered.append(
                TriggeredRule(
                    rule_id="STK-RF04",
                    severity=severity,
                    title="Đòn bẩy nợ vay công ty chứng khoán ở mức cao",
                    detail=(
                        f"{symbol} (nhóm Chứng khoán) có Nợ vay/VCSH={_fmt_num(debt_to_equity)} "
                        f"với ROE={_fmt_num(roe, suffix='%')}, làm tăng độ nhạy khi thị trường điều chỉnh."
                    ),
                    evidence_fields=[
                        "fundamentals.latest.debt_to_equity",
                        "fundamentals.latest.roe_pct",
                    ],
                    verification_item="Kiểm tra dư nợ cho vay margin so với vốn chủ sở hữu và danh mục tự doanh (FVTPL) trên thuyết minh BCTC.",
                )
            )

    # --- STK-RF05: Định giá ảo / Bẫy P/E trên nền lợi nhuận suy yếu ---
    negative_pe = pe is not None and pe < 0.0
    high_pe_low_roe = pe is not None and pe > 35.0 and roe is not None and roe < 8.0
    very_high_pe_moderate_roe = pe is not None and pe > 40.0 and (roe is None or roe < 15.0)
    rich_pe_declining_profit = (
        pe_to_bench is not None
        and pe_to_bench > 1.6
        and np_ttm_yoy is not None
        and np_ttm_yoy < 0.0
    )
    if negative_pe or high_pe_low_roe or very_high_pe_moderate_roe or rich_pe_declining_profit:
        severity = "high" if (negative_pe or high_pe_low_roe) else "medium"
        if negative_pe:
            detail = f"{symbol} có P/E âm ({_fmt_num(pe)}), phản ánh doanh nghiệp đang ghi nhận lỗ lũy kế 4 quý gần nhất."
        elif high_pe_low_roe:
            detail = (
                f"{symbol} giao dịch ở mức P/E rất cao ({_fmt_num(pe)}x) trong khi hiệu quả sinh lời ROE thấp ({_fmt_num(roe, suffix='%')})."
            )
        elif very_high_pe_moderate_roe:
            detail = (
                f"{symbol} có định giá P/E cao ({_fmt_num(pe)}x) so với mức ROE hiện tại ({_fmt_num(roe, suffix='%')}), biên an toàn định giá mỏng."
            )
        else:
            detail = (
                f"{symbol} có P/E cao gấp {_fmt_num(pe_to_bench)}x mặt bằng tham chiếu trong khi LNST 4 quý trượt đang suy giảm ({_fmt_num(np_ttm_yoy, suffix='%')})."
            )
        triggered.append(
            TriggeredRule(
                rule_id="STK-RF05",
                severity=severity,
                title="Cảnh báo định giá cao / bẫy P/E trên nền lợi nhuận yếu",
                detail=detail,
                evidence_fields=[
                    "fundamentals.latest.pe",
                    "fundamentals.latest.roe_pct",
                    "scorecard.pillar_details.valuation.pe_to_benchmark",
                    "scorecard.pillar_details.growth.net_profit_ttm_yoy_pct",
                ],
                verification_item="Kiểm tra xem lợi nhuận có bị méo bởi khoản thu nhập/lỗ bất thường một lần không trước khi chấp nhận P/E cao.",
            )
        )

    # --- STK-RF06: Cụm biến động cực đoan & Rủi ro đuôi sâu ---
    garch_elevated = garch_regime == "ELEVATED" or (garch_ratio is not None and garch_ratio >= 1.25)
    deep_monthly_cvar = cvar_1m is not None and cvar_1m <= -22.0
    falling_knife = (
        beta is not None
        and beta >= 1.4
        and trend_regime in {"DOWNTREND", "STRONG_DOWNTREND"}
    )
    hit_count = sum(1 for cond in (garch_elevated, deep_monthly_cvar, falling_knife) if cond)
    if hit_count > 0:
        is_high = (
            hit_count >= 2
            or (cvar_1m is not None and cvar_1m <= -25.0)
            or (garch_ratio is not None and garch_ratio >= 1.35)
        )
        severity = "high" if is_high else "medium"
        reasons = []
        evidence = []
        if garch_elevated:
            reasons.append(f"GARCH(1,1) vào pha rung lắc cao ({_fmt_num(garch_ratio, suffix='x')} mức dài hạn)")
            evidence.extend(["quant.garch.vol_regime", "quant.garch.vol_regime_ratio"])
        if deep_monthly_cvar:
            reasons.append(f"Historical CVaR 95% 1 tháng ở mức sâu ({_fmt_num(cvar_1m, suffix='%')})")
            evidence.append("quant.risk.cvar_95_monthly_pct")
        if falling_knife:
            reasons.append(f"Beta cao ({_fmt_num(beta)}) trong pha xu hướng giảm ({trend_regime})")
            evidence.extend(["quant.risk.beta_vnindex", "quant.trend.trend_regime"])
        triggered.append(
            TriggeredRule(
                rule_id="STK-RF06",
                severity=severity,
                title="Biến động cực đoan và rủi ro đuôi giảm giá sâu",
                detail=f"{symbol} đang có rủi ro biến động giá cao: {'; '.join(reasons)}.",
                evidence_fields=evidence,
                verification_item="Tuyệt đối không dùng margin hay giải ngân toàn bộ một lần; chỉ cân nhắc tỷ trọng nhỏ nếu đã kiểm soát tốt quỹ dự phòng.",
            )
        )

    return triggered


def evaluate_symbol_red_flags(
    symbol: str,
    *,
    fundamentals_path: Path = DEFAULT_FUNDAMENTALS_PATH,
    scorecards_path: Path = DEFAULT_SCORECARDS_PATH,
    quant_path: Path = DEFAULT_QUANT_PATH,
) -> List[TriggeredRule]:
    """Tiện ích tải dữ liệu offline của 1 mã VN50 và chạy bộ luật `STK-RF01`..`STK-RF06`."""
    sym = symbol.strip().upper()
    fundamentals = get_symbol_fundamentals(sym, path=fundamentals_path)
    scorecard = get_symbol_scorecard(sym, path=scorecards_path)
    quant = get_symbol_quant(sym, path=quant_path)
    return evaluate_stock_red_flags(fundamentals, scorecard, quant)

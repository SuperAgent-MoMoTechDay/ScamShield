import argparse
import asyncio
from datetime import datetime
import json
from pathlib import Path
import re
import resource
import statistics
import sys
import time
import tracemalloc
from typing import Any
import unicodedata

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.document_extractor.ocr_llm import OCR_DEFAULT_MODEL
from backend.document_extractor.pipeline.investment_contract_pipeline import (
    InvestmentContractPipeline,
)
from backend.document_extractor.text_extractor import TextExtractor

DEFAULT_DATASET_DIR = ROOT_DIR / "tests" / "investment_contracts"
DEFAULT_OUTPUT_TXT = ROOT_DIR / "results" / "investment_contract_pipeline_report.txt"

_SECTION_MAP = (
    ("contract_info", "contract"),
    ("parties_info", "parties"),
    ("investment_info", "investment"),
    ("return_info", "returns"),
    ("risk_terms", "risk_terms"),
)

_RETURN_TYPE_CANONICAL = {
    "profit_share": "profit_sharing",
    "profit_sharing": "profit_sharing",
    "fixed_coupon": "fixed",
    "fixed_interest": "fixed",
    "fixed": "fixed",
    "target_return": "variable",
    "variable": "variable",
    "unknown": "unknown",
}

_STRUCTURED_FIELDS = (
    ("contract_info", "contract", "signed_date"),
    ("contract_info", "contract", "maturity_date"),
    ("parties_info", "parties", "investor_name"),
    ("parties_info", "parties", "counterparty_name"),
    ("parties_info", "parties", "counterparty_tax_id"),
    ("parties_info", "parties", "payment_recipient_name"),
    ("investment_info", "investment", "amount_vnd"),
    ("return_info", "returns", "return_type"),
    ("return_info", "returns", "annual_return_rate"),
    ("return_info", "returns", "guaranteed_return"),
    ("risk_terms", "risk_terms", "principal_guaranteed"),
)


def _norm_str(val: Any) -> str:
    if val is None:
        return ""
    text = unicodedata.normalize("NFC", str(val)).strip().lower()
    return " ".join(text.split())


def _read_proc_status_mb(field: str) -> float | None:
    status_path = Path("/proc/self/status")
    if not status_path.is_file():
        return None
    for line in status_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{field}:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1]) / 1024.0
    return None


def get_ram_mb() -> tuple[float, float]:
    peak_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mb = _read_proc_status_mb("VmHWM") or (peak_kb / 1024.0)
    current_mb = _read_proc_status_mb("VmRSS") or peak_mb
    return current_mb, peak_mb


def _compare_structured_field(
    field_name: str, expected_val: Any, actual_val: Any
) -> tuple[bool, str | None]:
    if expected_val is None:
        if actual_val is None:
            return True, None
        return False, f"expected null, got {actual_val!r}"

    if actual_val is None:
        return False, f"expected {expected_val!r}, got null"

    if field_name == "return_type":
        exp_norm = _RETURN_TYPE_CANONICAL.get(str(expected_val), str(expected_val))
        act_norm = _RETURN_TYPE_CANONICAL.get(str(actual_val), str(actual_val))
        if exp_norm == act_norm:
            return True, None
        return False, f"expected {expected_val!r} ({exp_norm}), got {actual_val!r}"

    if field_name == "annual_return_rate":
        try:
            exp_f = float(expected_val)
            act_f = float(actual_val)
        except (TypeError, ValueError):
            return False, f"expected {expected_val!r}, got {actual_val!r}"
        # Accept either decimal (0.105) or percentage (10.5) representation.
        if abs(act_f - exp_f) < 1e-4 or abs(act_f - exp_f * 100.0) < 1e-2:
            return True, None
        return False, f"expected {expected_val!r} (or {exp_f * 100:.2f}%), got {actual_val!r}"

    if field_name in {"guaranteed_return", "principal_guaranteed"}:
        if isinstance(actual_val, bool) and actual_val is expected_val:
            return True, None
        return False, f"expected {expected_val!r}, got {actual_val!r}"

    if field_name == "amount_vnd":
        if isinstance(actual_val, (int, float)) and int(actual_val) == int(expected_val):
            return True, None
        return False, f"expected {expected_val!r}, got {actual_val!r}"

    if _norm_str(expected_val) == _norm_str(actual_val):
        return True, None
    return False, f"expected {expected_val!r}, got {actual_val!r}"


def _evaluate_risk_checks(
    case_id: str, expected: dict[str, Any], actual: dict[str, Any]
) -> list[tuple[str, bool, str]]:
    findings = actual.get("risk_findings") or []
    blob = _norm_str(
        " ".join(
            f"{f.get('severity', '')} {f.get('description', '')} {f.get('evidence', '')}"
            for f in findings
        )
    )
    high_count = sum(1 for f in findings if f.get("severity") == "high")
    checks: list[tuple[str, bool, str]] = []

    if case_id == "case_001":
        checks.append(
            (
                "Không báo động giả mức high ở case đối chứng",
                high_count == 0,
                f"high={high_count}, total={len(findings)}",
            )
        )
    elif case_id == "case_002":
        has_asym = ("80%" in blob and ("35%" in blob or "lỗ" in blob)) or "bất cân xứng" in blob
        has_delay = "90" in blob and ("lùi" in blob or "trì hoãn" in blob or "chậm" in blob)
        checks.append(("Phát hiện phân bổ lỗ bất lợi (35% lãi / 80% lỗ)", has_asym, f"matched={has_asym}"))
        checks.append(("Phát hiện quyền tự lùi lịch chi 90 ngày", has_delay, f"matched={has_delay}"))
    elif case_id == "case_003":
        not_guaranteed = actual.get("returns", {}).get("guaranteed_return") is False
        no_early = actual.get("risk_terms", {}).get("early_withdrawal_conditions") is None
        has_target_risk = "28%" in blob or "mục tiêu" in blob or "nav" in blob or "giá trị tài sản ròng" in blob
        checks.append(("Không biến mục tiêu 28% thành cam kết (guaranteed_return=False)", not_guaranteed, f"actual={actual.get('returns', {}).get('guaranteed_return')}"))
        checks.append(("Nhận diện thiếu điều kiện rút vốn tự nguyện (null)", no_early, f"actual={actual.get('risk_terms', {}).get('early_withdrawal_conditions')!r}"))
        checks.append(("Cảnh báo mục tiêu lợi nhuận / hoàn vốn theo NAV", has_target_risk, f"matched={has_target_risk}"))
    elif case_id == "case_004":
        has_collateral_risk = "phụ lục" in blob or "tài sản bảo đảm" in blob or "bảo đảm" in blob
        has_capacity_risk = "báo cáo tài chính" in blob or "khả năng" in blob or "dòng tiền" in blob or "trả nợ" in blob
        checks.append(("Cảnh báo tài sản bảo đảm chưa có Phụ lục 01", has_collateral_risk, f"matched={has_collateral_risk}"))
        checks.append(("Cảnh báo chưa có BCTC / khả năng trả nợ", has_capacity_risk, f"matched={has_capacity_risk}"))
    elif case_id == "case_005":
        rate_null = actual.get("returns", {}).get("annual_return_rate") is None
        mat_null = actual.get("contract", {}).get("maturity_date") is None
        dur_null = actual.get("investment", {}).get("duration") is None
        has_rate_conflict = "12%" in blob and "15%" in blob
        has_term_conflict = ("12 tháng" in blob or "23/11/2027" in blob) and (
            "18 tháng" in blob or "23/05/2028" in blob
        )
        checks.append(("Phát hiện mâu thuẫn lãi suất 12% vs 15%", has_rate_conflict, f"matched={has_rate_conflict}"))
        checks.append(("Phát hiện mâu thuẫn kỳ hạn 12 vs 18 tháng", has_term_conflict, f"matched={has_term_conflict}"))
        checks.append(
            (
                "Giữ null cho 3 trường mâu thuẫn (rate/maturity/duration)",
                rate_null and mat_null and dur_null,
                f"rate={actual.get('returns', {}).get('annual_return_rate')}, mat={actual.get('contract', {}).get('maturity_date')}, dur={actual.get('investment', {}).get('duration')}",
            )
        )
    elif case_id == "case_006":
        pg_null = actual.get("risk_terms", {}).get("principal_guaranteed") is None
        has_recipient_risk = "thu hộ" in blob or "nhận tiền" in blob or "ủy quyền" in blob or "khác" in blob
        has_project_risk = "dự án" in blob or "số thửa" in blob or "quyền sử dụng đất" in blob or "định danh" in blob
        checks.append(("Giữ principal_guaranteed=null (không suy diễn false)", pg_null, f"actual={actual.get('risk_terms', {}).get('principal_guaranteed')}"))
        checks.append(("Cảnh báo bên nhận tiền khác bên ký (thu hộ)", has_recipient_risk, f"matched={has_recipient_risk}"))
        checks.append(("Cảnh báo thiếu hồ sơ/định danh dự án", has_project_risk, f"matched={has_project_risk}"))

    return checks


def evaluate_case(
    case_id: str,
    expected: dict[str, Any],
    actual: dict[str, Any],
    extract_s: float,
    llm_s: float,
    usage: dict[str, Any] | None,
) -> dict[str, Any]:
    structured_pass = 0
    structured_mismatches: list[str] = []

    for exp_sec, act_sec, field in _STRUCTURED_FIELDS:
        exp_val = expected.get(exp_sec, {}).get(field)
        act_val = actual.get(act_sec, {}).get(field)
        ok, reason = _compare_structured_field(field, exp_val, act_val)
        if ok:
            structured_pass += 1
        else:
            structured_mismatches.append(f"{act_sec}.{field}: {reason}")

    # Presence / null-ness across all 21 fields.
    presence_pass = 0
    presence_total = 0
    presence_mismatches: list[str] = []
    field_status = expected.get("field_status", {})
    for exp_sec, act_sec in _SECTION_MAP:
        exp_dict = expected.get(exp_sec, {})
        act_dict = actual.get(act_sec, {})
        for field, exp_val in exp_dict.items():
            presence_total += 1
            act_val = act_dict.get(field)
            exp_is_null = exp_val is None
            act_is_null = act_val is None
            if exp_is_null == act_is_null:
                presence_pass += 1
            else:
                st = field_status.get(f"{exp_sec}.{field}", "?")
                presence_mismatches.append(
                    f"{act_sec}.{field} (status={st}): expected {'null' if exp_is_null else 'value'}, got {'null' if act_is_null else repr(act_val)[:60]}"
                )

    risk_checks = _evaluate_risk_checks(case_id, expected, actual)
    risk_pass = sum(1 for _, ok, _ in risk_checks if ok)

    return {
        "case_id": case_id,
        "expected_type": expected.get("contract_info", {}).get("contract_type"),
        "actual_type": actual.get("contract", {}).get("contract_type"),
        "extract_s": extract_s,
        "llm_s": llm_s,
        "total_s": extract_s + llm_s,
        "usage": usage,
        "structured_pass": structured_pass,
        "structured_total": len(_STRUCTURED_FIELDS),
        "structured_mismatches": structured_mismatches,
        "presence_pass": presence_pass,
        "presence_total": presence_total,
        "presence_mismatches": presence_mismatches,
        "risk_findings_expected": len(expected.get("risk_findings", [])),
        "risk_findings_actual": len(actual.get("risk_findings", [])),
        "risk_checks": risk_checks,
        "risk_pass": risk_pass,
        "risk_total": len(risk_checks),
        "summary": actual,
    }


def format_report(
    results: list[dict[str, Any]],
    *,
    model: str,
    input_format: str,
    wall_s: float,
    rss_before_mb: float,
    rss_after_mb: float,
    peak_rss_mb: float,
    py_peak_mb: float,
) -> str:
    total_cases = len(results)
    s_pass = sum(r["structured_pass"] for r in results)
    s_tot = sum(r["structured_total"] for r in results)
    p_pass = sum(r["presence_pass"] for r in results)
    p_tot = sum(r["presence_total"] for r in results)
    rk_pass = sum(r["risk_pass"] for r in results)
    rk_tot = sum(r["risk_total"] for r in results)
    llm_times = [r["llm_s"] for r in results]
    total_prompt_tok = sum((r["usage"] or {}).get("prompt_tokens", 0) for r in results)
    total_comp_tok = sum((r["usage"] or {}).get("completion_tokens", 0) for r in results)

    lines = [
        "=" * 92,
        f"BÁO CÁO KIỂM THỬ THẬT — InvestmentContractPipeline ({model}, input={input_format})",
        "=" * 92,
        f"Thời điểm chạy          : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Số bộ test đã chạy      : {total_cases}/6 case",
        f"Thời gian tổng (wall)   : {wall_s:.2f} s",
        f"LLM latency / case (s)  : avg={statistics.mean(llm_times):.2f} | median={statistics.median(llm_times):.2f} | min={min(llm_times):.2f} | max={max(llm_times):.2f}",
        f"Tổng token đã dùng      : prompt={total_prompt_tok} | completion={total_comp_tok} | total={total_prompt_tok + total_comp_tok}",
        f"RAM RSS (trước/sau/đỉnh): {rss_before_mb:.2f} MB / {rss_after_mb:.2f} MB / {peak_rss_mb:.2f} MB (Python heap peak: {py_peak_mb:.2f} MB)",
        "",
        "--- TỔNG HỢP ĐỘ CHÍNH XÁC ---",
        f"Structured Fields Exact : {s_pass}/{s_tot} ({s_pass / max(s_tot, 1) * 100:.2f}%)",
        f"Null/Presence (21 fields): {p_pass}/{p_tot} ({p_pass / max(p_tot, 1) * 100:.2f}%)",
        f"Risk & Guardrail Checks : {rk_pass}/{rk_tot} ({rk_pass / max(rk_tot, 1) * 100:.2f}%)",
        "",
        "--- BẢNG TỪNG CASE ---",
        f"{'Case':<9} {'Time(s)':>8} {'Struct':>8} {'Null/Val':>9} {'RiskChk':>8} {'Risks(A/E)':>11}  Contract Type (Actual)",
        "-" * 92,
    ]

    for r in results:
        lines.append(
            f"{r['case_id']:<9} {r['total_s']:>8.2f} "
            f"{r['structured_pass']:>2}/{r['structured_total']:<5} "
            f"{r['presence_pass']:>2}/{r['presence_total']:<6} "
            f"{r['risk_pass']:>2}/{r['risk_total']:<5} "
            f"{r['risk_findings_actual']:>4}/{r['risk_findings_expected']:<6}  "
            f"{r['actual_type']}"
        )

    lines.append("\n--- CHI TIẾT TỪNG CASE ---")
    for r in results:
        lines.append(f"\n[{r['case_id']}] expected_type={r['expected_type']} | actual_type={r['actual_type']} | time={r['total_s']:.2f}s | usage={r['usage']}")
        if r["structured_mismatches"]:
            lines.append("  Lệch structured fields:")
            for m in r["structured_mismatches"]:
                lines.append(f"    - {m}")
        else:
            lines.append("  Structured fields: KHỚP 100% (11/11)")

        if r["presence_mismatches"]:
            lines.append("  Lệch null/presence:")
            for m in r["presence_mismatches"]:
                lines.append(f"    - {m}")

        lines.append("  Risk & Guardrail checks:")
        for desc, ok, detail in r["risk_checks"]:
            mark = "PASS" if ok else "FAIL"
            lines.append(f"    [{mark}] {desc} ({detail})")

        lines.append("  Risk findings trả về:")
        findings = r["summary"].get("risk_findings") or []
        if not findings:
            lines.append("    (không có)")
        for idx, rf in enumerate(findings, start=1):
            lines.append(
                f"    {idx}. [{rf.get('severity')}] (verify={rf.get('requires_verification')}) {rf.get('description')}"
            )

    lines.append("")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Chạy test thật InvestmentContractPipeline trên 6 hợp đồng trong tests/investment_contracts."
    )
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--input-format", choices=("pdf", "md"), default="pdf")
    parser.add_argument("--model", default=OCR_DEFAULT_MODEL)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_TXT)
    parser.add_argument("--no-save", action="store_true", help="Chỉ in báo cáo, không ghi file")
    parser.add_argument("--save-json", type=Path, default=None, help="Lưu kết quả thô ra JSON")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    case_dirs = sorted(args.dataset_dir.glob("case_*"))
    if not case_dirs:
        raise FileNotFoundError(f"Không tìm thấy case_* trong {args.dataset_dir}")

    pipeline = InvestmentContractPipeline(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
    )
    extractor = TextExtractor()
    semaphore = asyncio.Semaphore(max(1, args.concurrency))

    tracemalloc.start()
    rss_before_mb, _ = get_ram_mb()
    wall_start = time.perf_counter()

    async def run_case(case_dir: Path) -> dict[str, Any]:
        async with semaphore:
            expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
            t0 = time.perf_counter()
            if args.input_format == "pdf":
                text = await asyncio.to_thread(extractor.extract, case_dir / "contract.pdf")
            else:
                text = await asyncio.to_thread((case_dir / "contract.md").read_text, "utf-8")
            extract_s = time.perf_counter() - t0

            details = await pipeline.analyze_with_details(text)
            return evaluate_case(
                case_dir.name,
                expected,
                details["summary"],
                extract_s,
                details["latency_s"],
                details["usage"],
            )

    results = list(await asyncio.gather(*(run_case(d) for d in case_dirs)))
    wall_s = time.perf_counter() - wall_start
    rss_after_mb, peak_rss_mb = get_ram_mb()
    _, py_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    report = format_report(
        results,
        model=args.model,
        input_format=args.input_format,
        wall_s=wall_s,
        rss_before_mb=rss_before_mb,
        rss_after_mb=rss_after_mb,
        peak_rss_mb=peak_rss_mb,
        py_peak_mb=py_peak_bytes / (1024 * 1024),
    )
    print(report)

    if not args.no_save:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
        print(f"Đã lưu báo cáo tại: {args.output}")

    if args.save_json:
        args.save_json.parent.mkdir(parents=True, exist_ok=True)
        args.save_json.write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"Đã lưu JSON chi tiết tại: {args.save_json}")


if __name__ == "__main__":
    asyncio.run(main())

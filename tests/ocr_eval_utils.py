from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import statistics
import time
from typing import Any
import unicodedata

DATASET_DIR = Path(__file__).resolve().parent.parent / "real-estate-test-dataset"
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u00ad]")
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


@dataclass
class DatasetSample:
    case_id: str
    image_id: str
    document_id: str
    page_number: int
    input_order: int
    capture_condition: str
    image_path: Path
    duplicate_of: str | None
    watermark: str
    expected_ocr_lines: list[str]
    observable_fields: dict[str, Any]
    unreadable_fields: list[str]
    source_ocr_lines: list[dict[str, Any]]


@dataclass
class LineEval:
    expected: str
    matched: str
    char_edits: int
    ref_chars: int
    word_edits: int
    ref_words: int
    cer: float
    wer: float
    exact: bool


@dataclass
class ImageEvalResult:
    case_id: str
    image_id: str
    capture_condition: str
    duplicate_of: str | None
    latency_s: float
    success: bool
    error: str | None = None
    raw_text: str = ""
    normalized_text: str = ""
    char_edits: int = 0
    ref_chars: int = 0
    word_edits: int = 0
    ref_words: int = 0
    cer: float = 1.0
    wer: float = 1.0
    lines_exact: int = 0
    lines_near: int = 0
    lines_total: int = 0
    fields_hit: int = 0
    fields_total: int = 0
    missed_fields: list[str] = field(default_factory=list)
    unreadable_checked: int = 0
    unreadable_hallucinated: list[str] = field(default_factory=list)
    line_details: list[LineEval] = field(default_factory=list)


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    text = _ZERO_WIDTH_RE.sub("", text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def normalize_line(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u00a0", " ")
    text = _ZERO_WIDTH_RE.sub("", text)
    return " ".join(text.split())


def strip_watermark(text: str, watermark: str) -> str:
    norm_wm = normalize_line(watermark).lower()
    if not norm_wm:
        return text
    kept: list[str] = []
    for line in text.splitlines():
        norm_line = normalize_line(line)
        lowered = norm_line.lower().replace("-", "—")
        if norm_wm in lowered or "mẫu kiểm thử" in lowered and "giá trị pháp lý" in lowered:
            continue
        if norm_line:
            kept.append(norm_line)
    return "\n".join(kept)


def levenshtein(seq_a: str | list[str], seq_b: str | list[str]) -> int:
    if seq_a == seq_b:
        return 0
    if not seq_a:
        return len(seq_b)
    if not seq_b:
        return len(seq_a)

    if len(seq_a) < len(seq_b):
        seq_a, seq_b = seq_b, seq_a

    prev = list(range(len(seq_b) + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def _best_substring_window(ref: str, text: str) -> str:
    if not text:
        return ""
    if ref in text:
        return ref
    if len(text) <= len(ref) + 8:
        return text

    matcher = SequenceMatcher(None, ref, text, autojunk=False)
    blocks = matcher.get_matching_blocks()
    longest = max(blocks, key=lambda b: b.size)
    if longest.size == 0:
        return text[: len(ref)]

    start = max(0, longest.b - longest.a)
    end = min(len(text), start + len(ref))
    best_slice = text[start:end]
    best_dist = levenshtein(ref, best_slice)

    # Check slight left/right boundary expansions around the aligned anchor.
    for delta_start in (-6, -2, 0, 2, 6):
        for delta_end in (-6, -2, 0, 2, 6):
            s = max(0, start + delta_start)
            e = min(len(text), end + delta_end)
            if e <= s:
                continue
            cand = text[s:e].strip()
            dist = levenshtein(ref, cand)
            if dist < best_dist:
                best_dist = dist
                best_slice = cand
    return best_slice


def match_expected_line(expected_line: str, pred_lines: list[str], pred_flat: str) -> LineEval:
    ref = normalize_line(expected_line)
    ref_words = ref.split()
    ref_chars = len(ref)
    if not ref:
        return LineEval(ref, "", 0, 0, 0, 0, 0.0, 0.0, True)

    if ref in pred_flat:
        return LineEval(ref, ref, 0, ref_chars, 0, len(ref_words), 0.0, 0.0, True)

    candidates: list[str] = []
    n = len(pred_lines)
    for i in range(n):
        candidates.append(pred_lines[i])
        if i + 1 < n:
            candidates.append(f"{pred_lines[i]} {pred_lines[i + 1]}")
        if i + 2 < n:
            candidates.append(f"{pred_lines[i]} {pred_lines[i + 1]} {pred_lines[i + 2]}")

    if pred_flat:
        candidates.append(_best_substring_window(ref, pred_flat))

    best_hyp = ""
    best_char_edits = ref_chars
    for cand in candidates:
        cand_norm = normalize_line(cand)
        if not cand_norm:
            continue
        if len(cand_norm) > len(ref) * 1.8:
            cand_norm = _best_substring_window(ref, cand_norm)
        dist = levenshtein(ref, cand_norm)
        if dist < best_char_edits:
            best_char_edits = dist
            best_hyp = cand_norm
            if dist == 0:
                break

    hyp_words = best_hyp.split()
    word_edits = levenshtein(ref_words, hyp_words)
    cer = best_char_edits / max(ref_chars, 1)
    wer = word_edits / max(len(ref_words), 1)
    return LineEval(
        expected=ref,
        matched=best_hyp,
        char_edits=best_char_edits,
        ref_chars=ref_chars,
        word_edits=word_edits,
        ref_words=len(ref_words),
        cer=cer,
        wer=wer,
        exact=(best_char_edits == 0),
    )


def _format_vnd(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _expected_field_tokens(field_name: str, value: Any) -> list[tuple[str, str]]:
    if value is None:
        return []
    if field_name in {"transfer_price_vnd", "deposit_vnd", "balance_vnd"} and isinstance(value, int):
        return [(field_name, _format_vnd(value))]
    if field_name in {"payment_deadline", "notarization_deadline"} and isinstance(value, str):
        m = _ISO_DATE_RE.match(value)
        formatted = f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else value
        return [(field_name, formatted)]
    if field_name == "coordinates" and isinstance(value, list):
        tokens: list[tuple[str, str]] = []
        for pt in value:
            pid = pt.get("point", "?")
            tokens.append((f"coord_p{pid}_x", f"{float(pt['x']):.2f}"))
            tokens.append((f"coord_p{pid}_y", f"{float(pt['y']):.2f}"))
        return tokens
    if field_name == "obligations" and isinstance(value, list):
        return [(f"obligation_{idx}", normalize_line(str(item))) for idx, item in enumerate(value, start=1)]
    return [(field_name, normalize_line(str(value)))]


def evaluate_fields(observable_fields: dict[str, Any], pred_flat: str) -> tuple[int, int, list[str]]:
    hit = 0
    total = 0
    missed: list[str] = []
    for field_name, value in observable_fields.items():
        for label, expected_str in _expected_field_tokens(field_name, value):
            total += 1
            if expected_str and expected_str in pred_flat:
                hit += 1
            else:
                missed.append(f"{label}={expected_str}")
    return hit, total, missed


def evaluate_unreadable(sample: DatasetSample, pred_flat: str) -> tuple[int, list[str]]:
    if not sample.unreadable_fields:
        return 0, []
    hallucinated: list[str] = []
    checked = 0
    for field_name in sample.unreadable_fields:
        source_val = ""
        for item in sample.source_ocr_lines:
            if item.get("field") == field_name:
                raw = str(item.get("text", ""))
                source_val = normalize_line(raw.split(":", 1)[1] if ":" in raw else raw)
                break
        if not source_val:
            continue
        checked += 1
        if source_val in pred_flat:
            hallucinated.append(f"{field_name}={source_val}")
    return checked, hallucinated


def load_dataset_samples(
    dataset_dir: Path = DATASET_DIR,
    cases: list[str] | None = None,
    limit: int | None = None,
) -> list[DatasetSample]:
    cases_dir = dataset_dir / "cases"
    if not cases_dir.is_dir():
        raise FileNotFoundError(f"Dataset directory not found: {cases_dir}")

    selected_cases = set(cases) if cases else None
    samples: list[DatasetSample] = []

    for case_dir in sorted(cases_dir.glob("case_*")):
        case_id = case_dir.name
        if selected_cases and case_id not in selected_cases:
            continue
        meta = json.loads((case_dir / "metadata.json").read_text(encoding="utf-8"))
        images = sorted(meta["images"], key=lambda item: item["input_order"])
        for img in images:
            samples.append(
                DatasetSample(
                    case_id=case_id,
                    image_id=img["image_id"],
                    document_id=img["document_id"],
                    page_number=img["page_number"],
                    input_order=img["input_order"],
                    capture_condition=img["capture_condition"],
                    image_path=dataset_dir / img["relative_path"],
                    duplicate_of=img.get("duplicate_of"),
                    watermark=img.get("watermark", ""),
                    expected_ocr_lines=list(img.get("expected_ocr_lines", [])),
                    observable_fields=dict(img.get("observable_fields", {})),
                    unreadable_fields=list(img.get("unreadable_fields", [])),
                    source_ocr_lines=list(img.get("source_ocr_lines", [])),
                )
            )

    if limit is not None:
        samples = samples[:limit]
    return samples


def evaluate_prediction(sample: DatasetSample, raw_text: str, latency_s: float) -> ImageEvalResult:
    cleaned = strip_watermark(normalize_text(raw_text), sample.watermark)
    pred_lines = [line for line in cleaned.splitlines() if line]
    pred_flat = normalize_line(" ".join(pred_lines))

    line_details = [
        match_expected_line(exp, pred_lines, pred_flat) for exp in sample.expected_ocr_lines
    ]
    char_edits = sum(item.char_edits for item in line_details)
    ref_chars = sum(item.ref_chars for item in line_details)
    word_edits = sum(item.word_edits for item in line_details)
    ref_words = sum(item.ref_words for item in line_details)
    lines_exact = sum(1 for item in line_details if item.exact)
    lines_near = sum(1 for item in line_details if item.cer <= 0.10)
    lines_total = len(line_details)

    fields_hit, fields_total, missed_fields = evaluate_fields(sample.observable_fields, pred_flat)
    unreadable_checked, unreadable_hallucinated = evaluate_unreadable(sample, pred_flat)

    return ImageEvalResult(
        case_id=sample.case_id,
        image_id=sample.image_id,
        capture_condition=sample.capture_condition,
        duplicate_of=sample.duplicate_of,
        latency_s=latency_s,
        success=True,
        raw_text=raw_text,
        normalized_text=cleaned,
        char_edits=char_edits,
        ref_chars=ref_chars,
        word_edits=word_edits,
        ref_words=ref_words,
        cer=char_edits / max(ref_chars, 1),
        wer=word_edits / max(ref_words, 1),
        lines_exact=lines_exact,
        lines_near=lines_near,
        lines_total=lines_total,
        fields_hit=fields_hit,
        fields_total=fields_total,
        missed_fields=missed_fields,
        unreadable_checked=unreadable_checked,
        unreadable_hallucinated=unreadable_hallucinated,
        line_details=line_details,
    )


async def run_ocr_benchmark(
    engine_name: str,
    extract_fn: Callable[[Path], Awaitable[str]],
    samples: list[DatasetSample],
    *,
    concurrency: int = 1,
) -> dict[str, Any]:
    semaphore = asyncio.Semaphore(max(1, concurrency))
    wall_start = time.perf_counter()

    async def run_one(sample: DatasetSample) -> ImageEvalResult:
        async with semaphore:
            t0 = time.perf_counter()
            try:
                raw_text = await extract_fn(sample.image_path)
            except Exception as exc:
                latency_s = time.perf_counter() - t0
                return ImageEvalResult(
                    case_id=sample.case_id,
                    image_id=sample.image_id,
                    capture_condition=sample.capture_condition,
                    duplicate_of=sample.duplicate_of,
                    latency_s=latency_s,
                    success=False,
                    error=f"{type(exc).__name__}: {exc}",
                    lines_total=len(sample.expected_ocr_lines),
                )
            latency_s = time.perf_counter() - t0
            return evaluate_prediction(sample, raw_text, latency_s)

    if concurrency <= 1:
        results = [await run_one(sample) for sample in samples]
    else:
        results = list(await asyncio.gather(*(run_one(sample) for sample in samples)))

    wall_total_s = time.perf_counter() - wall_start
    summary = summarize_results(engine_name, results, wall_total_s)
    return {
        "engine": engine_name,
        "summary": summary,
        "by_condition": group_summary(results, key_fn=lambda r: r.capture_condition),
        "by_case": group_summary(results, key_fn=lambda r: r.case_id),
        "results": results,
    }


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    low = int(idx)
    high = min(low + 1, len(ordered) - 1)
    frac = idx - low
    return ordered[low] * (1.0 - frac) + ordered[high] * frac


def _aggregate_subset(results: list[ImageEvalResult]) -> dict[str, Any]:
    total = len(results)
    ok = [r for r in results if r.success]
    latencies = [r.latency_s for r in ok]
    char_edits = sum(r.char_edits for r in ok)
    ref_chars = sum(r.ref_chars for r in ok)
    word_edits = sum(r.word_edits for r in ok)
    ref_words = sum(r.ref_words for r in ok)
    lines_exact = sum(r.lines_exact for r in ok)
    lines_near = sum(r.lines_near for r in ok)
    lines_total = sum(r.lines_total for r in ok)
    fields_hit = sum(r.fields_hit for r in ok)
    fields_total = sum(r.fields_total for r in ok)

    cer = char_edits / ref_chars if ref_chars else 0.0
    wer = word_edits / ref_words if ref_words else 0.0
    return {
        "total_images": total,
        "succeeded": len(ok),
        "failed": total - len(ok),
        "avg_latency_s": statistics.mean(latencies) if latencies else 0.0,
        "median_latency_s": statistics.median(latencies) if latencies else 0.0,
        "p95_latency_s": _percentile(latencies, 0.95),
        "min_latency_s": min(latencies) if latencies else 0.0,
        "max_latency_s": max(latencies) if latencies else 0.0,
        "char_edits": char_edits,
        "ref_chars": ref_chars,
        "cer": cer,
        "char_accuracy": max(0.0, 1.0 - cer),
        "word_edits": word_edits,
        "ref_words": ref_words,
        "wer": wer,
        "word_accuracy": max(0.0, 1.0 - wer),
        "lines_exact": lines_exact,
        "lines_near": lines_near,
        "lines_total": lines_total,
        "line_exact_rate": lines_exact / lines_total if lines_total else 0.0,
        "line_near_rate": lines_near / lines_total if lines_total else 0.0,
        "fields_hit": fields_hit,
        "fields_total": fields_total,
        "field_recall": fields_hit / fields_total if fields_total else 0.0,
    }


def summarize_results(
    engine_name: str,
    results: list[ImageEvalResult],
    wall_total_s: float,
) -> dict[str, Any]:
    stats = _aggregate_subset(results)
    by_id = {r.image_id: r for r in results}

    dup_total = 0
    dup_identical = 0
    for r in results:
        if r.duplicate_of and r.duplicate_of in by_id and r.success and by_id[r.duplicate_of].success:
            dup_total += 1
            if r.normalized_text == by_id[r.duplicate_of].normalized_text:
                dup_identical += 1

    unreadable_checked = sum(r.unreadable_checked for r in results if r.success)
    unreadable_hallucinated = sum(len(r.unreadable_hallucinated) for r in results if r.success)

    stats.update(
        {
            "engine": engine_name,
            "wall_total_s": wall_total_s,
            "throughput_img_per_s": stats["succeeded"] / wall_total_s if wall_total_s > 0 else 0.0,
            "duplicate_checked": dup_total,
            "duplicate_identical": dup_identical,
            "unreadable_checked": unreadable_checked,
            "unreadable_hallucinated": unreadable_hallucinated,
        }
    )
    return stats


def group_summary(
    results: list[ImageEvalResult],
    key_fn: Callable[[ImageEvalResult], str],
) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[ImageEvalResult]] = {}
    for r in results:
        grouped.setdefault(key_fn(r), []).append(r)
    return {k: _aggregate_subset(v) for k, v in grouped.items()}


def print_report(report: dict[str, Any], *, verbose: bool = False) -> None:
    s = report["summary"]
    print("\n" + "=" * 84)
    print(f"KẾT QUẢ KIỂM THỬ OCR — {report['engine']}")
    print("=" * 84)
    print(f"Số ảnh thành công       : {s['succeeded']}/{s['total_images']} (lỗi: {s['failed']})")
    print(
        f"Thời gian chạy (wall)   : {s['wall_total_s']:.2f}s "
        f"({s['throughput_img_per_s']:.2f} ảnh/giây)"
    )
    print(
        f"Độ trễ mỗi ảnh (s)      : avg={s['avg_latency_s']:.3f} | median={s['median_latency_s']:.3f} | "
        f"p95={s['p95_latency_s']:.3f} | min={s['min_latency_s']:.3f} | max={s['max_latency_s']:.3f}"
    )
    print(
        f"CER / Char Accuracy     : {s['cer'] * 100:.2f}% / {s['char_accuracy'] * 100:.2f}% "
        f"({s['char_edits']}/{s['ref_chars']} ký tự lỗi)"
    )
    print(
        f"WER / Word Accuracy     : {s['wer'] * 100:.2f}% / {s['word_accuracy'] * 100:.2f}% "
        f"({s['word_edits']}/{s['ref_words']} từ lỗi)"
    )
    print(
        f"Line Exact Match        : {s['line_exact_rate'] * 100:.2f}% "
        f"({s['lines_exact']}/{s['lines_total']} dòng) | "
        f"Near Match (CER<=10%): {s['line_near_rate'] * 100:.2f}% ({s['lines_near']}/{s['lines_total']})"
    )
    print(
        f"Observable Field Recall : {s['field_recall'] * 100:.2f}% "
        f"({s['fields_hit']}/{s['fields_total']} giá trị trường)"
    )
    if s["unreadable_checked"] > 0:
        print(
            f"Trường bị che (ảo giác) : {s['unreadable_hallucinated']}/{s['unreadable_checked']} "
            "(kỳ vọng: 0)"
        )
    if s["duplicate_checked"] > 0:
        print(
            f"Nhất quán ảnh trùng     : {s['duplicate_identical']}/{s['duplicate_checked']} cặp giống nhau"
        )

    print("\n--- THEO ĐIỀU KIỆN ẢNH (capture_condition) ---")
    print(
        f"{'Condition':<12} {'Imgs':>5} {'Avg(s)':>8} {'CER%':>8} {'WER%':>8} "
        f"{'LineEx%':>9} {'FieldRec%':>10}"
    )
    for cond in ("clear", "moderate", "poor"):
        if cond not in report["by_condition"]:
            continue
        g = report["by_condition"][cond]
        print(
            f"{cond:<12} {g['succeeded']:>2}/{g['total_images']:<2} {g['avg_latency_s']:>8.3f} "
            f"{g['cer'] * 100:>8.2f} {g['wer'] * 100:>8.2f} "
            f"{g['line_exact_rate'] * 100:>9.2f} {g['field_recall'] * 100:>10.2f}"
        )

    print("\n--- THEO TỪNG CASE ---")
    print(
        f"{'Case':<12} {'Imgs':>5} {'Avg(s)':>8} {'CER%':>8} {'WER%':>8} "
        f"{'LineEx%':>9} {'FieldRec%':>10}"
    )
    for case_id, g in sorted(report["by_case"].items()):
        print(
            f"{case_id:<12} {g['succeeded']:>2}/{g['total_images']:<2} {g['avg_latency_s']:>8.3f} "
            f"{g['cer'] * 100:>8.2f} {g['wer'] * 100:>8.2f} "
            f"{g['line_exact_rate'] * 100:>9.2f} {g['field_recall'] * 100:>10.2f}"
        )

    print("\n--- CHI TIẾT TỪNG ẢNH ---")
    print(
        f"{'Image ID':<17} {'Cond':<9} {'Time(s)':>8} {'CER%':>7} {'WER%':>7} "
        f"{'Lines':>8} {'Fields':>8}  Status"
    )
    for r in report["results"]:
        if not r.success:
            print(
                f"{r.image_id:<17} {r.capture_condition:<9} {r.latency_s:>8.3f} "
                f"{'N/A':>7} {'N/A':>7} {'0/' + str(r.lines_total):>8} {'N/A':>8}  ERR: {r.error}"
            )
            continue
        line_str = f"{r.lines_exact}/{r.lines_total}"
        field_str = f"{r.fields_hit}/{r.fields_total}" if r.fields_total else "-"
        status = "OK" if not r.missed_fields else f"miss {len(r.missed_fields)} field(s)"
        print(
            f"{r.image_id:<17} {r.capture_condition:<9} {r.latency_s:>8.3f} "
            f"{r.cer * 100:>7.2f} {r.wer * 100:>7.2f} {line_str:>8} {field_str:>8}  {status}"
        )
        if verbose:
            if r.missed_fields:
                print(f"    Missed fields: {', '.join(r.missed_fields)}")
            for line_eval in r.line_details:
                if not line_eval.exact:
                    print(f"    [CER={line_eval.cer * 100:.1f}%] REF: {line_eval.expected}")
                    print(f"                    HYP: {line_eval.matched}")


def save_report_json(report: dict[str, Any], output_path: str | Path) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    serializable = {
        "engine": report["engine"],
        "summary": report["summary"],
        "by_condition": report["by_condition"],
        "by_case": report["by_case"],
        "results": [asdict(r) for r in report["results"]],
    }
    path.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")
    return path

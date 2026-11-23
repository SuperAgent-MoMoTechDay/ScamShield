import argparse
import asyncio
import json
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.ocr_eval_utils import (
    DATASET_DIR,
    load_dataset_samples,
    print_report,
    run_ocr_benchmark,
)
from backend.document_extractor.ocr_llm import OCR_DEFAULT_MODEL, OCRLLM
from backend.document_extractor.ocr_local import LocalOCR


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="So sánh LocalOCR (PP-OCRv6 Small CPU) và OCRLLM trên real-estate-test-dataset."
    )
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--cases", nargs="*", help="Lọc theo case_id, vd: case_001 case_007")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số ảnh chạy thử")
    parser.add_argument("--cpu-threads", type=int, default=4, help="Số luồng CPU cho LocalOCR")
    parser.add_argument("--llm-model", default=OCR_DEFAULT_MODEL, help="Model cho OCRLLM")
    parser.add_argument("--llm-concurrency", type=int, default=2, help="Số request song song cho OCRLLM")
    parser.add_argument("--verbose", action="store_true", help="In chi tiết các dòng/trường lệch")
    parser.add_argument("--save-json", type=Path, default=None, help="Lưu bảng so sánh ra JSON")
    return parser.parse_args()


def print_comparison(local_report: dict[str, Any], llm_report: dict[str, Any]) -> None:
    a = local_report["summary"]
    b = llm_report["summary"]

    print("\n" + "=" * 84)
    print(f"SO SÁNH TỔNG HỢP: LocalOCR (PP-OCRv6 Small CPU) vs {llm_report['engine']}")
    print("=" * 84)
    rows = [
        ("Ảnh thành công", f"{a['succeeded']}/{a['total_images']}", f"{b['succeeded']}/{b['total_images']}"),
        ("Tổng thời gian (s)", f"{a['wall_total_s']:.2f}", f"{b['wall_total_s']:.2f}"),
        ("Độ trễ TB / ảnh (s)", f"{a['avg_latency_s']:.3f}", f"{b['avg_latency_s']:.3f}"),
        ("Độ trễ P95 (s)", f"{a['p95_latency_s']:.3f}", f"{b['p95_latency_s']:.3f}"),
        ("CER (%)", f"{a['cer'] * 100:.2f}%", f"{b['cer'] * 100:.2f}%"),
        ("WER (%)", f"{a['wer'] * 100:.2f}%", f"{b['wer'] * 100:.2f}%"),
        ("Line Exact Match (%)", f"{a['line_exact_rate'] * 100:.2f}%", f"{b['line_exact_rate'] * 100:.2f}%"),
        ("Line Near Match (%)", f"{a['line_near_rate'] * 100:.2f}%", f"{b['line_near_rate'] * 100:.2f}%"),
        ("Field Recall (%)", f"{a['field_recall'] * 100:.2f}%", f"{b['field_recall'] * 100:.2f}%"),
        (
            "Ảo giác vùng bị che",
            f"{a['unreadable_hallucinated']}/{a['unreadable_checked']}",
            f"{b['unreadable_hallucinated']}/{b['unreadable_checked']}",
        ),
    ]
    print(f"{'Chỉ số':<26} {'LocalOCR (CPU)':>24} {'OCRLLM':>24}")
    print("-" * 76)
    for metric, val_a, val_b in rows:
        print(f"{metric:<26} {val_a:>24} {val_b:>24}")

    print("\n--- CER (%) THEO ĐIỀU KIỆN ẢNH ---")
    print(f"{'Condition':<14} {'LocalOCR CER%':>18} {'OCRLLM CER%':>18} {'Local FieldRec%':>16} {'LLM FieldRec%':>16}")
    for cond in ("clear", "moderate", "poor"):
        ga = local_report["by_condition"].get(cond)
        gb = llm_report["by_condition"].get(cond)
        if not ga or not gb:
            continue
        print(
            f"{cond:<14} {ga['cer'] * 100:>17.2f}% {gb['cer'] * 100:>17.2f}% "
            f"{ga['field_recall'] * 100:>15.2f}% {gb['field_recall'] * 100:>15.2f}%"
        )


async def main() -> None:
    args = parse_args()
    samples = load_dataset_samples(args.dataset_dir, cases=args.cases, limit=args.limit)
    if not samples:
        raise SystemExit("Không tìm thấy ảnh nào trong dataset theo bộ lọc đã chọn.")

    local_ocr = LocalOCR(cpu_threads=args.cpu_threads)
    llm_ocr = OCRLLM(model=args.llm_model)

    print(f"Đang chạy LocalOCR trên {len(samples)} ảnh...")
    local_report = await run_ocr_benchmark(
        f"LocalOCR (PP-OCRv6 Small CPU, threads={args.cpu_threads})",
        local_ocr.extract,
        samples,
        concurrency=1,
    )

    print(f"Đang chạy OCRLLM ({args.llm_model}) trên {len(samples)} ảnh...")
    llm_report = await run_ocr_benchmark(
        f"OCRLLM ({args.llm_model}, concurrency={args.llm_concurrency})",
        llm_ocr.extract,
        samples,
        concurrency=args.llm_concurrency,
    )

    print_report(local_report, verbose=args.verbose)
    print_report(llm_report, verbose=args.verbose)
    print_comparison(local_report, llm_report)

    if args.save_json:
        args.save_json.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "local_ocr": {
                "summary": local_report["summary"],
                "by_condition": local_report["by_condition"],
                "by_case": local_report["by_case"],
            },
            "ocr_llm": {
                "summary": llm_report["summary"],
                "by_condition": llm_report["by_condition"],
                "by_case": llm_report["by_case"],
            },
        }
        args.save_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nĐã lưu báo cáo so sánh JSON tại: {args.save_json}")


if __name__ == "__main__":
    asyncio.run(main())

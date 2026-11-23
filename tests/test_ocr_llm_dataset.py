import argparse
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests.ocr_eval_utils import (
    DATASET_DIR,
    load_dataset_samples,
    print_report,
    run_ocr_benchmark,
    save_report_json,
)
from backend.document_extractor.ocr_llm import OCR_DEFAULT_MODEL, OCRLLM


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Kiểm thử OCRLLM (codex.fosta.app) trên real-estate-test-dataset."
    )
    parser.add_argument("--dataset-dir", type=Path, default=DATASET_DIR)
    parser.add_argument("--cases", nargs="*", help="Lọc theo case_id, vd: case_001 case_007")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số ảnh chạy thử")
    parser.add_argument("--model", default=OCR_DEFAULT_MODEL, help="Model vision (vd: gpt-6-luna, gpt-6.2-sol)")
    parser.add_argument("--concurrency", type=int, default=2, help="Số request song song tối đa")
    parser.add_argument("--timeout", type=float, default=180.0, help="HTTP timeout mỗi ảnh (giây)")
    parser.add_argument("--verbose", action="store_true", help="In chi tiết các dòng/trường lệch")
    parser.add_argument("--save-json", type=Path, default=None, help="Lưu báo cáo chi tiết ra JSON")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    samples = load_dataset_samples(args.dataset_dir, cases=args.cases, limit=args.limit)
    if not samples:
        raise SystemExit("Không tìm thấy ảnh nào trong dataset theo bộ lọc đã chọn.")

    ocr = OCRLLM(model=args.model, timeout=args.timeout)
    label = f"OCRLLM ({args.model}, concurrency={args.concurrency})"
    print(f"Đang chạy {label} trên {len(samples)} ảnh...")
    report = await run_ocr_benchmark(label, ocr.extract, samples, concurrency=args.concurrency)
    print_report(report, verbose=args.verbose)

    if args.save_json:
        saved = save_report_json(report, args.save_json)
        print(f"\nĐã lưu báo cáo JSON tại: {saved}")


if __name__ == "__main__":
    asyncio.run(main())

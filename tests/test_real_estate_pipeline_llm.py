import argparse
import asyncio
from datetime import datetime
import json
from pathlib import Path
import resource
import sys
import tracemalloc

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from backend.document_extractor.ocr_llm import OCR_DEFAULT_MODEL
from backend.document_extractor.pipeline.real_estate_pipeline_llm import RealEstatePipelineLLM

SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
DEFAULT_IMAGES_DIR = ROOT_DIR / "real-estate-test-dataset" / "cases" / "case_001" / "images"
DEFAULT_OUTPUT_TXT = ROOT_DIR / "results" / "real_estate_pipeline_llm_case_001.txt"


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
    """Return (current_rss_mb, peak_rss_mb)."""
    peak_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_mb = _read_proc_status_mb("VmHWM") or (peak_kb / 1024.0)
    current_mb = _read_proc_status_mb("VmRSS") or peak_mb
    return current_mb, peak_mb


def collect_images(images_dir: Path) -> list[Path]:
    if not images_dir.is_dir():
        raise FileNotFoundError(f"Images directory not found: {images_dir}")
    paths = [
        p
        for p in sorted(images_dir.iterdir())
        if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
    ]
    if not paths:
        raise ValueError(f"No supported images found in: {images_dir}")
    return paths


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Chạy test thật cho RealEstatePipelineLLM (Single-pass Multimodal) trên bộ ảnh bất động sản."
    )
    parser.add_argument(
        "--images-dir",
        type=Path,
        default=DEFAULT_IMAGES_DIR,
        help="Thư mục chứa ảnh đầu vào (mặc định: real-estate-test-dataset/cases/case_001/images)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_TXT,
        help="Đường dẫn file .txt xuất kết quả",
    )
    parser.add_argument(
        "--model",
        default=OCR_DEFAULT_MODEL,
        help="Model vision multimodal (vd: gpt-6-luna, gpt-6.2-sol)",
    )
    parser.add_argument(
        "--max-image-size",
        type=int,
        default=1280,
        help="Kích thước cạnh dài tối đa khi nén JPEG (mặc định: 1280)",
    )
    parser.add_argument(
        "--jpeg-quality",
        type=int,
        default=82,
        help="Chất lượng nén JPEG 1-100 (mặc định: 82)",
    )
    parser.add_argument(
        "--reasoning-effort",
        default=None,
        help="Tùy chọn reasoning_effort nếu endpoint hỗ trợ (vd: low, minimal, none)",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    image_paths = collect_images(args.images_dir)

    tracemalloc.start()
    rss_before_mb, _ = get_ram_mb()

    pipeline = RealEstatePipelineLLM(
        model=args.model,
        max_image_size=args.max_image_size,
        jpeg_quality=args.jpeg_quality,
        reasoning_effort=args.reasoning_effort,
    )
    details = await pipeline.analyze_with_details(image_paths)

    rss_after_mb, peak_rss_mb = get_ram_mb()
    py_current_bytes, py_peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    rss_delta_mb = rss_after_mb - rss_before_mb
    py_current_mb = py_current_bytes / (1024 * 1024)
    py_peak_mb = py_peak_bytes / (1024 * 1024)

    summary_json = json.dumps(details["summary"], ensure_ascii=False, indent=2)
    lines = [
        "=" * 80,
        f"KẾT QUẢ TEST REAL ESTATE PIPELINE — SINGLE-PASS MULTIMODAL ({details['model']})",
        "=" * 80,
        f"Thời điểm chạy          : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Thư mục ảnh             : {args.images_dir}",
        f"Số lượng ảnh            : {len(image_paths)} ({', '.join(p.name for p in image_paths)})",
        f"Tổng dung lượng ảnh gửi : {details['payload_kb']:.1f} KB (max_size={args.max_image_size}, jpeg_q={args.jpeg_quality})",
        f"Token usage             : {details['usage']}",
        "",
        "--- THÔNG SỐ HIỆU NĂNG (LATENCY & RAM) ---",
        f"Tổng latency            : {details['total_latency_s']:.3f} s",
        f"Preprocess/nén ảnh      : {details['preprocess_latency_s']:.3f} s",
        f"LLM Multimodal (1 call) : {details['llm_latency_s']:.3f} s",
        f"RAM RSS trước khi chạy  : {rss_before_mb:.2f} MB",
        f"RAM RSS sau khi chạy    : {rss_after_mb:.2f} MB (tăng {rss_delta_mb:+.2f} MB)",
        f"RAM RSS đỉnh (Peak HWM) : {peak_rss_mb:.2f} MB",
        f"Python heap (hiện/đỉnh) : {py_current_mb:.2f} MB / {py_peak_mb:.2f} MB",
        "",
        "--- KẾT QUẢ PHÂN TÍCH (JSON) ---",
        summary_json,
        "",
    ]
    report_text = "\n".join(lines)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report_text, encoding="utf-8")

    print(report_text)
    print(f"Đã xuất kết quả ra file: {args.output}")


if __name__ == "__main__":
    asyncio.run(main())

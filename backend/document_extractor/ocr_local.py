import asyncio
from pathlib import Path
import re
import threading
from typing import Any
import unicodedata

import cv2
import numpy as np
from paddleocr import PaddleOCR
import pymupdf


class LocalOCR:
    DET_MODEL_NAME = "PP-OCRv6_small_det"
    REC_MODEL_NAME = "PP-OCRv6_small_rec"
    SUPPORTED_IMAGE_EXTENSIONS = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".bmp",
        ".tif",
        ".tiff",
    }
    SUPPORTED_EXTENSIONS = SUPPORTED_IMAGE_EXTENSIONS | {".pdf"}

    def __init__(
        self,
        *,
        engine: str | None = "onnxruntime",
        cpu_threads: int = 4,
        use_doc_orientation_classify: bool = False,
        use_doc_unwarping: bool = False,
        use_textline_orientation: bool = False,
        min_score: float = 0.0,
        pdf_dpi: int = 200,
    ) -> None:
        self.engine = engine
        self.cpu_threads = cpu_threads
        self.use_doc_orientation_classify = use_doc_orientation_classify
        self.use_doc_unwarping = use_doc_unwarping
        self.use_textline_orientation = use_textline_orientation
        self.min_score = min_score
        self.pdf_dpi = pdf_dpi
        self._ocr: PaddleOCR | None = None
        self._lock = threading.Lock()

    def _get_ocr(self) -> PaddleOCR:
        if self._ocr is None:
            kwargs: dict[str, Any] = {
                "text_detection_model_name": self.DET_MODEL_NAME,
                "text_recognition_model_name": self.REC_MODEL_NAME,
                "device": "cpu",
                "cpu_threads": self.cpu_threads,
                "use_doc_orientation_classify": self.use_doc_orientation_classify,
                "use_doc_unwarping": self.use_doc_unwarping,
                "use_textline_orientation": self.use_textline_orientation,
            }
            if self.engine is not None:
                kwargs["engine"] = self.engine
            self._ocr = PaddleOCR(**kwargs)
        return self._ocr

    async def extract(self, file_path: str | Path) -> str:
        return await asyncio.to_thread(self._extract_sync, file_path)

    async def extract_bytes(self, data: bytes, filename: str) -> str:
        return await asyncio.to_thread(self._extract_bytes_sync, data, filename)

    async def extract_image(self, image: np.ndarray) -> str:
        return await asyncio.to_thread(self._extract_image_sync, image)

    async def predict_image(self, image: np.ndarray) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._predict_image_sync, image)

    def _extract_sync(self, file_path: str | Path) -> str:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"File not found: {path}")

        ext = path.suffix.lower()
        if ext == ".pdf":
            with pymupdf.open(path) as doc:
                return self._extract_pdf(doc)
        if ext in self.SUPPORTED_IMAGE_EXTENSIONS:
            return self._extract_image_bytes(path.read_bytes(), path.name)

        raise ValueError(
            f"Unsupported file format: {ext}. Supported: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
        )

    def _extract_bytes_sync(self, data: bytes, filename: str) -> str:
        ext = Path(filename).suffix.lower()
        if ext == ".pdf":
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                return self._extract_pdf(doc)
        if ext in self.SUPPORTED_IMAGE_EXTENSIONS:
            return self._extract_image_bytes(data, filename)

        raise ValueError(
            f"Unsupported file format: {ext}. Supported: {', '.join(sorted(self.SUPPORTED_EXTENSIONS))}"
        )

    def _extract_image_sync(self, image: np.ndarray) -> str:
        lines = [item["text"] for item in self._predict_image_sync(image)]
        return "\n".join(lines)

    def _predict_image_sync(self, image: np.ndarray) -> list[dict[str, Any]]:
        with self._lock:
            results = self._get_ocr().predict(image)
        items: list[dict[str, Any]] = []

        for res in results:
            payload = (
                res
                if hasattr(res, "get")
                else getattr(res, "json", {}).get("res", {})
            )
            texts = payload.get("rec_texts") or []
            scores = payload.get("rec_scores") or []
            polys = payload.get("rec_polys") or payload.get("dt_polys") or []

            for idx, raw_text in enumerate(texts):
                text = self._normalize_text(str(raw_text))
                if not text:
                    continue

                score = float(scores[idx]) if idx < len(scores) else 1.0
                if score < self.min_score:
                    continue

                raw_poly = polys[idx] if idx < len(polys) else []
                bbox = raw_poly.tolist() if hasattr(raw_poly, "tolist") else raw_poly
                items.append(
                    {
                        "text": text,
                        "score": score,
                        "bbox": bbox,
                    }
                )

        return items

    def _extract_image_bytes(self, data: bytes, filename: str) -> str:
        buffer = np.frombuffer(data, dtype=np.uint8)
        image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"Could not decode image: {filename}")
        return self._extract_image_sync(image)

    def _extract_pdf(self, doc: pymupdf.Document) -> str:
        pages: list[str] = []
        for page in doc:
            pix = page.get_pixmap(dpi=self.pdf_dpi, alpha=False)
            rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width, 3
            )
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            page_text = self._extract_image_sync(bgr)
            if page_text:
                pages.append(page_text)
        return "\n\n".join(pages)

    @staticmethod
    def _normalize_text(text: str) -> str:
        text = unicodedata.normalize("NFC", text)
        text = text.replace("\u00a0", " ")
        text = re.sub(r"[\u200b\u200c\u200d\ufeff\u00ad]", "", text)
        return " ".join(text.split())

import asyncio
import mimetypes
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DEEPSEEK_OCR_API_URL = "https://api.deepseek.com/v1/tools/ocr"


class OCRLLM:
    def __init__(
        self,
        api_key: str | None = None,
        timeout: float = 180.0,
    ) -> None:
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        if not self.api_key:
            raise ValueError("Missing LLM_API_KEY in .env")
        self.timeout = timeout

    async def extract(self, image_path: str | Path) -> str:
        """Send an image to DeepSeek OCR and return the raw recognized text."""
        path = Path(image_path)
        image = await asyncio.to_thread(path.read_bytes)
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                DEEPSEEK_OCR_API_URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                data={"purpose": "text_recognition"},
                files={"file": (path.name, image, content_type)},
            )
            response.raise_for_status()
            data = response.json()

        # Recognition can fail after the server has already sent HTTP 200.
        if "error" in data:
            raise RuntimeError(f"DeepSeek OCR failed: {data['error']['message']}")
        if any(page["finish_reason"] == "length" for page in data["pages"]):
            raise RuntimeError("DeepSeek OCR returned incomplete text (output limit reached)")

        return "\n\n".join(page["text"] for page in data["pages"])

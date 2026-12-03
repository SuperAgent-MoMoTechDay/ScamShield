import asyncio
import base64
import mimetypes
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

OCR_API_BASE_URL = "https://codex.fosta.app/v1"
OCR_API_URL = f"{OCR_API_BASE_URL}/chat/completions"
OCR_DEFAULT_MODEL = "gpt-6-luna"
OCR_PROMPT = (
    "Trích xuất nguyên văn toàn bộ văn bản nhìn thấy trong ảnh theo đúng thứ tự dòng. "
    "Không đoán hoặc tự điền phần bị che mờ; chỉ trả về văn bản trích xuất, không thêm giải thích hay Markdown."
)


def get_ocr_api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or os.getenv("OCR_API_KEY")


class OCRLLM:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = OCR_DEFAULT_MODEL,
        base_url: str = OCR_API_BASE_URL,
        timeout: float = 180.0,
        reasoning_effort: str | None = None,
    ) -> None:
        self.api_key = api_key or get_ocr_api_key()
        if not self.api_key:
            raise ValueError("Missing OPENAI_API_KEY in .env")
        self.model = model
        self.api_url = f"{base_url.rstrip('/')}/chat/completions"
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort

    async def extract(self, image_path: str | Path) -> str:
        """Send an image to the OpenAI-compatible vision endpoint and return recognized text."""
        path = Path(image_path)
        image_bytes = await asyncio.to_thread(path.read_bytes)
        content_type = mimetypes.guess_type(path.name)[0] or "image/png"
        image_b64 = base64.b64encode(image_bytes).decode("ascii")

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": OCR_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{content_type};base64,{image_b64}"},
                        },
                    ],
                }
            ],
        }

        if self.reasoning_effort is not None:
            payload["reasoning_effort"] = self.reasoning_effort

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                self.api_url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        if "error" in data:
            message = data["error"].get("message", str(data["error"])) if isinstance(data["error"], dict) else str(data["error"])
            raise RuntimeError(f"OCR LLM failed: {message}")

        choice = data["choices"][0]
        if choice.get("finish_reason") == "length":
            raise RuntimeError("OCR LLM returned incomplete text (output limit reached)")

        content = choice["message"]["content"]
        return content.strip() if isinstance(content, str) else str(content).strip()

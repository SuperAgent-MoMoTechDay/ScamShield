import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"


class RealEstateSummarizer:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEEPSEEK_MODEL,
        timeout: float = 120.0,
    ) -> None:
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        if not self.api_key:
            raise ValueError("Missing LLM_API_KEY in .env")
        self.model = model
        self.timeout = timeout
        self.prompt = Path(__file__).with_name("real_estate_prompt.md").read_text(
            encoding="utf-8"
        )

    async def summarize_real_estate(self, text: str) -> dict:
        """Summarize property text and return the parsed JSON object."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                DEEPSEEK_API_URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.prompt},
                        {"role": "user", "content": text},
                    ],
                    "response_format": {"type": "json_object"},
                },
            )
            response.raise_for_status()
            data = response.json()

        choice = data["choices"][0]
        if choice["finish_reason"] != "stop":
            raise RuntimeError("DeepSeek returned an incomplete summary")

        result = json.loads(choice["message"]["content"])
        if not isinstance(result, dict):
            raise ValueError("DeepSeek summary must be a JSON object")
        return result

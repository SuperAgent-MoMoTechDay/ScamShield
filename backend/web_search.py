import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-flash"


class WebSearch:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = DEEPSEEK_MODEL,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key or os.getenv("LLM_API_KEY")
        if not self.api_key:
            raise ValueError("Missing LLM_API_KEY in .env")
        self.model = model
        self.timeout = timeout

    async def _request(self, content: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "tools": [
                {
                    "type": "deepseek_web_search",
                    "name": "deepseek_web_search",
                }
            ],
            "messages": [
                {"role": "user", "content": content},
            ],
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                DEEPSEEK_API_URL, headers=headers, json=payload
            )
            response.raise_for_status()
            data = response.json()

        return data["choices"][0]["message"]["content"]

    async def search(self) -> str:
        prompt = "dentify current global developments that could impact gold prices. Provide a concise, bulleted list—no long-winded explanations."
        return await self._request(prompt)

    async def search_with_input(self, stock: str) -> str:
        prompt = f"Search for current information that could affect the price of stock {stock}. Provide a concise, bulleted list—no long-winded explanations."
        return await self._request(prompt)

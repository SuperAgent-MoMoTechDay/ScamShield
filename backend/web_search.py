from datetime import datetime
import os
from pathlib import Path
from zoneinfo import ZoneInfo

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

        print("[WebSearch] usage:", data.get("usage"))
        return data["choices"][0]["message"]["content"]

    async def search_query(self, prompt: str) -> str:
        """Send a custom search prompt through the configured provider."""
        return await self._request(prompt)

    async def search(self) -> str:
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
        prompt = (
            f"Today is {today} in Vietnam. Use web search to report today's gold prices "
            "with the market, currency, unit, source and quote time. "
            "Do not invent unavailable prices. Also identify the latest global developments "
            "from the last 14 days that could impact gold prices. "
            "Provide a concise, bulleted list with publication dates and sources—no long-winded explanations."
        )
        return await self._request(prompt)

    async def search_with_input(self, stock: str) -> str:
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date().isoformat()
        prompt = (
            f"Today is {today}. Use web search to find the latest news and developments "
            f"from the last 14 days that could affect the price of stock {stock}. "
            "Provide a concise, bulleted list with publication dates and sources—no long-winded explanations."
        )
        return await self._request(prompt)

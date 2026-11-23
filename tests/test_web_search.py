import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.web_search import WebSearch


async def main() -> None:
    ws = WebSearch()

    print("=== search() ===")
    result = await ws.search()
    print(result)

    print("\n=== search_with_input('AAPL') ===")
    stock_result = await ws.search_with_input("AAPL")
    print(stock_result)


if __name__ == "__main__":
    asyncio.run(main())

import json
from collections.abc import Iterable, Mapping
from typing import Protocol, TypedDict
from urllib.parse import urlsplit

import httpx

from ..web_search import WebSearch


class RealEstateSource(TypedDict):
    title: str
    url: str
    snippet: str


class RealEstateSearchResult(TypedDict):
    query: str
    results: list[RealEstateSource]


def _normalize_query(query: str) -> str:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    return query.strip()


def _is_source_url(url: str) -> bool:
    if any(char.isspace() or ord(char) < 32 for char in url):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme in ("http", "https") and bool(parsed.hostname)
    except ValueError:
        return False


def normalize_real_estate_results(
    query: str, source_items: Iterable[object]
) -> RealEstateSearchResult:
    """Keep complete sources in order, retaining the first valid item per URL."""
    query = _normalize_query(query)
    results: list[RealEstateSource] = []
    seen_urls: set[str] = set()
    for item in source_items:
        if not isinstance(item, Mapping):
            continue

        title = item.get("title")
        url = item.get("url")
        snippet = item.get("snippet")
        if not all(isinstance(value, str) and value.strip() for value in (title, url, snippet)):
            continue

        url = url.strip()
        if url in seen_urls or not _is_source_url(url):
            continue

        seen_urls.add(url)
        results.append({"title": title.strip(), "url": url, "snippet": snippet.strip()})

    return {"query": query, "results": results}


class RealEstateSearchError(RuntimeError):
    """The search service could not provide a readable result."""


class SearchClient(Protocol):
    async def search_query(self, prompt: str) -> str: ...


async def search_real_estate(
    query: str, *, client: SearchClient | None = None
) -> RealEstateSearchResult:
    """Search for property sources and return normalized results."""
    query = _normalize_query(query)
    prompt = (
        "Search the web for the specific real estate project or area in the query. "
        "For planning queries, prioritize the original approval decision, published plan, "
        "or official planning dossier from the government, local People's Committee, "
        "or planning authority. Distinguish approval of a planning assignment from "
        "approval of the plan itself. Rank primary documents first and use official "
        "announcements as supporting sources. Prefer direct document or agency record "
        "URLs. Return up to four distinct sources. If the source states a decision "
        "number and issue date, include them in its snippet. If the original decision "
        "cannot be found, use an official announcement and identify it as such. "
        "For each result, provide a title, "
        "the URL returned by web search, and a short snippet grounded in that source. "
        "Omit results without a source URL. Never invent or reconstruct URLs. "
        'Return only a JSON object with a "results" array. Each item must have '
        '"title", "url", and "snippet" string fields. If no sources are found, '
        'return {"results": []}.\n'
        f"Query: {query}"
    )

    if client is None:
        client = WebSearch()

    try:
        response = await client.search_query(prompt)
    except (httpx.TimeoutException, TimeoutError):
        raise RealEstateSearchError("Real estate search service timed out") from None
    except httpx.HTTPStatusError as exc:
        raise RealEstateSearchError(
            f"Real estate search service returned HTTP {exc.response.status_code}"
        ) from None
    except httpx.RequestError:
        raise RealEstateSearchError("Could not reach the real estate search service") from None
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise RealEstateSearchError("Invalid response from the real estate search service") from None

    if not isinstance(response, str):
        raise RealEstateSearchError("Real estate search response must contain JSON text")
    try:
        data = json.loads(response)
    except json.JSONDecodeError:
        raise RealEstateSearchError("Real estate search response contains invalid JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise RealEstateSearchError("Real estate search response must contain a results array")

    return normalize_real_estate_results(query, data["results"])


def _reject_json_constant(token: str) -> None:
    raise ValueError(f"Invalid real estate search JSON number: {token}")


async def search_real_estate_json(
    payload: str, *, client: SearchClient | None = None
) -> str:
    """Run real estate search from a JSON object containing a query."""
    if not isinstance(payload, str):
        raise ValueError("Real estate search input must be a JSON string")
    try:
        data = json.loads(payload, parse_constant=_reject_json_constant)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid real estate search JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("Real estate search JSON must contain an object")
    if "query" not in data:
        raise ValueError("Missing required field: query")

    result = await search_real_estate(data["query"], client=client)
    return json.dumps(result, ensure_ascii=False, allow_nan=False)

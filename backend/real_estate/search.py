from collections.abc import Iterable, Mapping
from typing import TypedDict
from urllib.parse import urlsplit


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

import asyncio
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
import re
import unicodedata
from urllib.parse import urlsplit

import httpx

from .search import RealEstateSearchResult

_MAX_PAGE_BYTES = 2_000_000
_MAX_PDF_TEXT_PAGES = 15


@dataclass(frozen=True)
class PlanningClaim:
    decision_number: str
    issue_date: date
    project_name: str


@dataclass(frozen=True)
class VerifiedPlanningSource:
    url: str
    claim: PlanningClaim


class _PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._hidden = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {"script", "style", "template"}:
            self._hidden = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "template"}:
            self._hidden = False

    def handle_data(self, data: str) -> None:
        if not self._hidden:
            self.parts.append(data)


def _normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _contains_claim(text: str, claim: PlanningClaim) -> bool:
    text = _normalized(text)
    number = re.escape(_normalized(claim.decision_number))
    name = _normalized(claim.project_name)
    day, month, year = claim.issue_date.day, claim.issue_date.month, claim.issue_date.year
    numeric_date = rf"(?<!\d)0?{day}\s*[-/.]\s*0?{month}\s*[-/.]\s*{year}(?!\d)"
    written_date = rf"(?<!\d)0?{day}\s+tháng\s+0?{month}\s+năm\s+{year}(?!\d)"
    return (
        bool(re.search(rf"(?<!\w){number}(?!\w)", text))
        and name in text
        and bool(re.search(rf"{numeric_date}|{written_date}", text))
    )


def _is_official_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        return (
            parts.scheme == "https"
            and (host == "chinhphu.vn" or host.endswith((".gov.vn", ".chinhphu.vn")))
            and parts.username is None
            and parts.password is None
            and parts.port in (None, 443)
        )
    except ValueError:
        return False


def _pdf_text(content: bytes) -> str:
    import pymupdf

    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass:
                return ""
            page_limit = min(document.page_count, _MAX_PDF_TEXT_PAGES)
            return " ".join(page.get_text() for page in document.pages(0, page_limit))
    except (ValueError, RuntimeError):
        return ""


async def _verify_source(
    url: str, claim: PlanningClaim, client: httpx.AsyncClient
) -> VerifiedPlanningSource | None:
    if not _is_official_url(url):
        return None
    try:
        async with client.stream("GET", url, follow_redirects=False) as response:
            response.raise_for_status()
            mime = response.headers.get("content-type", "").split(";", 1)[0].lower()
            if mime not in {"text/html", "text/plain", "application/pdf"}:
                return None
            content = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=16_384):
                content.extend(chunk)
                if len(content) > _MAX_PAGE_BYTES:
                    return None
            encoding = response.encoding or "utf-8"
    except httpx.HTTPError:
        return None

    if mime == "application/pdf":
        text = await asyncio.to_thread(_pdf_text, bytes(content))
    else:
        try:
            text = content.decode(encoding, errors="replace")
        except LookupError:
            return None

    if mime == "text/html":
        page = _PageText()
        page.feed(text)
        page.close()
        text = " ".join(page.parts)
    if _contains_claim(text, claim):
        return VerifiedPlanningSource(url=url, claim=claim)
    return None


async def verify_planning_sources(
    search_result: RealEstateSearchResult,
    claim: PlanningClaim,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[VerifiedPlanningSource]:
    """Return official sources whose page text supports the three claim fields."""
    if not claim.decision_number.strip() or not claim.project_name.strip():
        raise ValueError("decision_number and project_name must be non-empty")

    async with httpx.AsyncClient(timeout=8.0, trust_env=False, transport=transport) as client:
        sources = await asyncio.gather(
            *(_verify_source(source["url"], claim, client) for source in search_result["results"])
        )
    return [source for source in sources if source is not None]

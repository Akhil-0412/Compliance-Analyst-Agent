"""Web retrieval for domains without a local statute corpus (FDA), restricted to authoritative sites."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from app.config import settings

log = logging.getLogger(__name__)

AUTHORITATIVE_DOMAINS = [
    "fda.gov",
    "ecfr.gov",
    "federalregister.gov",
    "law.cornell.edu",
    "justice.gov",
    "regulations.gov",
    "uscode.house.gov",
]


def web_search_available() -> bool:
    return bool(settings.tavily_api_key)


def search(query: str, max_results: int = 5) -> list[dict]:
    """Returns [{title, url, content, site}] from Tavily, or [] if unavailable."""
    if not settings.tavily_api_key:
        return []
    try:
        from tavily import TavilyClient

        client = TavilyClient(api_key=settings.tavily_api_key)
        response = client.search(
            query=f"FDA regulation {query}",
            search_depth="advanced",
            max_results=max_results,
            include_domains=AUTHORITATIVE_DOMAINS,
        )
    except Exception as exc:
        log.warning("Web search failed: %s", exc)
        return []
    results = []
    for r in response.get("results", []):
        url = r.get("url", "")
        results.append({
            "title": (r.get("title") or url).strip(),
            "url": url,
            "content": (r.get("content") or "").strip(),
            "site": urlparse(url).netloc.removeprefix("www."),
        })
    return results

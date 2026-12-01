"""Optional web search integration with non-fatal provider failures."""

from __future__ import annotations

import logging

import httpx

from ai_team.agents.contracts import SearchResult
from ai_team.config import Settings

logger = logging.getLogger(__name__)


def search(query: str, max_results: int = 5, *, settings: Settings | None = None) -> list[SearchResult]:
    """Search the configured provider and return an empty list on provider errors."""
    if not query.strip() or max_results <= 0:
        return []
    config = settings or Settings.from_env()
    provider = config.search_provider.lower()
    if provider == "none":
        return []
    try:
        if provider == "tavily":
            if not config.tavily_api_key:
                logger.warning("Tavily search disabled: TAVILY_API_KEY is missing")
                return []
            response = httpx.post(
                "https://api.tavily.com/search",
                json={"api_key": config.tavily_api_key, "query": query, "max_results": max_results},
                timeout=15.0,
            )
            response.raise_for_status()
            payload = response.json()
            raw_results = payload.get("results", []) if isinstance(payload, dict) else []
            results = [SearchResult(str(item.get("title", "")), str(item.get("url", "")), str(item.get("content", ""))) for item in raw_results if isinstance(item, dict)]
        elif provider == "duckduckgo":
            response = httpx.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
                headers={"User-Agent": "ai-team/0.1"},
                timeout=15.0,
            )
            response.raise_for_status()
            payload = response.json()
            results = _duckduckgo_results(payload)
        else:
            logger.warning("Unsupported search provider %r; returning no results", provider)
            return []
        bounded = results[:max_results]
        for result in bounded:
            logger.info("Search source: %s", result.url)
        return bounded
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        logger.warning("Search provider %s failed: %s", provider, exc)
        return []


def _duckduckgo_results(payload: object) -> list[SearchResult]:
    """Extract DuckDuckGo instant-answer and related-topic sources."""
    if not isinstance(payload, dict):
        return []
    found: list[SearchResult] = []
    abstract_url = payload.get("AbstractURL")
    if abstract_url:
        found.append(SearchResult(str(payload.get("Heading", "")), str(abstract_url), str(payload.get("AbstractText", ""))))

    def collect(items: object) -> None:
        if not isinstance(items, list):
            return
        for item in items:
            if not isinstance(item, dict):
                continue
            if "Topics" in item:
                collect(item["Topics"])
                continue
            url = item.get("FirstURL")
            if url:
                found.append(SearchResult(str(item.get("Text", "")), str(url), str(item.get("Text", ""))))

    collect(payload.get("RelatedTopics"))
    return found

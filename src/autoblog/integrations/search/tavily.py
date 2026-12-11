"""Async Tavily web search client for grounded research."""

import httpx
from pydantic import BaseModel, Field

from autoblog.config.logging import get_logger
from autoblog.config.settings import Settings, get_settings

logger = get_logger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


class SearchResult(BaseModel):
    """Normalized web search result returned by Tavily."""

    title: str
    url: str
    content: str
    score: float = 0.0


class TavilySearchClient:
    """Thin async wrapper around the Tavily Search API."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def search(
        self,
        query: str,
        max_results: int = 5,
        search_depth: str = "basic",
    ) -> list[SearchResult]:
        """Execute a web search and return normalized results."""
        api_key = (
            self.settings.tavily_api_key.get_secret_value()
            if self.settings.tavily_api_key
            else None
        )
        if not api_key:
            raise ValueError("TAVILY_API_KEY is not configured in .env")

        payload = {
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "search_depth": search_depth,
            "include_answer": False,
        }

        logger.info("Searching Tavily query=%r max_results=%d", query, max_results)
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(TAVILY_SEARCH_URL, json=payload)
            response.raise_for_status()
            data = response.json()

        results = [
            SearchResult(
                title=item.get("title", "Untitled"),
                url=item.get("url", ""),
                content=item.get("content", ""),
                score=float(item.get("score", 0.0)),
            )
            for item in data.get("results", [])
            if item.get("url")
        ]
        logger.info("Tavily returned %d results", len(results))
        return results

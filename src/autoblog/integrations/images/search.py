"""Async image search using Unsplash (if configured) and Tavily image search fallback."""

import httpx
from pydantic import BaseModel

from autoblog.config.logging import get_logger
from autoblog.config.settings import Settings, get_settings

logger = get_logger(__name__)

UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"
TAVILY_SEARCH_URL = "https://api.tavily.com/search"


class ImageCandidate(BaseModel):
    """Normalized image candidate returned by search providers."""

    id: str
    url: str
    thumb_url: str
    description: str
    source_provider: str
    width: int | None = None
    height: int | None = None
    orientation: str = "landscape"


class ImageSearchClient:
    """Searches stock and web images for blog illustration."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def _search_unsplash(self, query: str, count: int) -> list[ImageCandidate]:
        key = (
            self.settings.unsplash_access_key.get_secret_value()
            if self.settings.unsplash_access_key
            else None
        )
        if not key:
            return []

        headers = {"Authorization": f"Client-ID {key}"}
        params = {"query": query, "per_page": count}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(UNSPLASH_SEARCH_URL, headers=headers, params=params)
            resp.raise_for_status()
            data = resp.json()

        candidates: list[ImageCandidate] = []
        for idx, item in enumerate(data.get("results", []), start=1):
            w = item.get("width")
            h = item.get("height")
            orient = "landscape" if (w and h and w >= h) else "portrait"
            if w and h and abs(w - h) < min(w, h) * 0.15:
                orient = "square"
            candidates.append(
                ImageCandidate(
                    id=f"unsplash_{idx}_{item.get('id', idx)}",
                    url=item["urls"]["regular"],
                    thumb_url=item["urls"]["small"],
                    description=item.get("alt_description") or item.get("description") or query,
                    source_provider="unsplash",
                    width=w,
                    height=h,
                    orientation=orient,
                )
            )
        return candidates

    async def _search_tavily_images(self, query: str, count: int) -> list[ImageCandidate]:
        key = (
            self.settings.tavily_api_key.get_secret_value()
            if self.settings.tavily_api_key
            else None
        )
        if not key:
            return []

        payload = {
            "api_key": key,
            "query": query,
            "max_results": count,
            "include_images": True,
            "include_image_descriptions": True,
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(TAVILY_SEARCH_URL, json=payload)
            resp.raise_for_status()
            data = resp.json()

        candidates: list[ImageCandidate] = []
        for idx, img in enumerate(data.get("images", [])[:count], start=1):
            if isinstance(img, dict):
                url = img.get("url", "")
                desc = img.get("description") or query
            else:
                url = str(img)
                desc = query
            if not url.startswith("http"):
                continue
            candidates.append(
                ImageCandidate(
                    id=f"tavily_{idx}",
                    url=url,
                    thumb_url=url,
                    description=desc,
                    source_provider="tavily",
                    orientation="landscape",
                )
            )
        return candidates

    async def search(self, query: str, max_results: int = 8) -> list[ImageCandidate]:
        """Search Unsplash first (if configured), then Tavily images as fallback/supplement."""
        results = await self._search_unsplash(query, max_results)
        if len(results) < max_results:
            tavily_hits = await self._search_tavily_images(query, max_results - len(results))
            seen = {r.url for r in results}
            for hit in tavily_hits:
                if hit.url not in seen:
                    results.append(hit)
                    seen.add(hit.url)

        logger.info("Image search query=%r returned %d candidates", query, len(results))
        return results[:max_results]

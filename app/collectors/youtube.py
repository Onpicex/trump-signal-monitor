from __future__ import annotations

from typing import Any

import feedparser
import httpx


WHITEHOUSE_YOUTUBE_RSS = "https://www.youtube.com/feeds/videos.xml?channel_id=UCYxRlFDqcWM4y7FfpiAN3KQ"


class YouTubeRssCollector:
    name = "youtube_rss"

    async def collect(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(WHITEHOUSE_YOUTUBE_RSS)
            response.raise_for_status()
        feed = feedparser.parse(response.text)
        items: list[dict[str, Any]] = []
        for entry in feed.entries[:20]:
            items.append(
                {
                    "source": "youtube_rss",
                    "source_id": entry.get("yt_videoid") or entry.get("id"),
                    "title": entry.get("title"),
                    "url": entry.get("link"),
                    "author": entry.get("author", "White House"),
                    "speaker": None,
                    "text": entry.get("title", ""),
                    "published_at": entry.get("published"),
                    "raw": dict(entry),
                }
            )
        return items


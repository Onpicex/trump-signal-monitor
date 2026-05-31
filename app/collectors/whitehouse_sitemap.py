from __future__ import annotations

import hashlib
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.collectors.speaker_segments import html_to_segments


SITEMAPS = [
    "https://www.whitehouse.gov/sitemap.xml",
    "https://www.whitehouse.gov/post-sitemap.xml",
    "https://www.whitehouse.gov/past_event-sitemap.xml",
    "https://www.whitehouse.gov/gallery-sitemap.xml",
    "https://www.whitehouse.gov/page-sitemap.xml",
]

SOURCE_PATTERNS = [
    ("/remarks/", "whitehouse_remarks"),
    ("/releases/", "whitehouse_release"),
    ("/fact-sheets/", "whitehouse_fact_sheet"),
    ("/presidential-actions/", "whitehouse_presidential_action"),
    ("/briefings-statements/", "whitehouse_briefing_statement"),
    ("/gallery/", "whitehouse_gallery"),
    ("/videos/", "youtube_rss"),
]


class WhiteHouseSitemapCollector:
    name = "whitehouse_sitemap"

    def __init__(self, max_pages: int = 80) -> None:
        self.max_pages = max_pages

    async def collect(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            urls = await self._collect_urls(client)
            items: list[dict[str, Any]] = []
            for url in urls[: self.max_pages]:
                page_items = await self._fetch_page(client, url)
                if isinstance(page_items, list):
                    items.extend(page_items)
                elif page_items:
                    items.append(page_items)
            return items

    async def _collect_urls(self, client: httpx.AsyncClient) -> list[str]:
        all_urls: dict[str, tuple[str, str | None]] = {}
        for sitemap_url in SITEMAPS:
            response = await client.get(sitemap_url)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "xml")
            for url_tag in soup.find_all("url"):
                loc = url_tag.find("loc")
                if not loc:
                    continue
                url = loc.get_text(strip=True)
                source = source_for_url(url)
                if source:
                    lastmod = None
                    lastmod_tag = url_tag.find("lastmod")
                    if lastmod_tag:
                        lastmod = lastmod_tag.get_text(strip=True)
                    all_urls[url] = (url, lastmod)
        return [
            url
            for url, _lastmod in sorted(
                all_urls.values(), key=lambda item: item[1] or "", reverse=True
            )
        ]

    async def _fetch_page(
        self, client: httpx.AsyncClient, url: str
    ) -> dict[str, Any] | list[dict[str, Any]] | None:
        source = source_for_url(url)
        if not source:
            return None
        response = await client.get(url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        title = page_title(soup)
        text = page_text(soup)
        speaker = infer_speaker(source, text)
        published_at = published_time(soup)
        source_id = stable_id(url)
        if source == "whitehouse_remarks":
            segments = html_to_segments(response.text)
            if segments:
                return [
                    {
                        "source": source,
                        "source_id": f"{source_id}:segment:{segment.index}",
                        "title": title,
                        "url": url,
                        "author": "White House",
                        "speaker": segment.speaker,
                        "text": segment.text,
                        "published_at": published_at,
                        "raw": {
                            "url": url,
                            "segment_index": segment.index,
                        },
                    }
                    for segment in segments
                ]
        return {
            "source": source,
            "source_id": source_id,
            "title": title,
            "url": url,
            "author": "White House",
            "speaker": speaker,
            "text": text,
            "published_at": published_at,
            "raw": {"url": url},
        }


def source_for_url(url: str) -> str | None:
    path = urlparse(url).path
    for pattern, source in SOURCE_PATTERNS:
        if pattern in path:
            return source
    return None


def stable_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]


def page_title(soup: BeautifulSoup) -> str:
    h1 = soup.find("h1")
    if h1:
        return h1.get_text(" ", strip=True)
    if soup.title:
        return soup.title.get_text(" ", strip=True)
    return "Untitled"


def page_text(soup: BeautifulSoup) -> str:
    candidates = soup.select("main, article, .entry-content, .post-content")
    root = candidates[0] if candidates else soup.body or soup
    for tag in root(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    return re.sub(r"\s+", " ", root.get_text(" ", strip=True)).strip()


def published_time(soup: BeautifulSoup) -> str | None:
    for selector in [
        "meta[property='article:published_time']",
        "meta[name='date']",
        "time[datetime]",
    ]:
        tag = soup.select_one(selector)
        if not tag:
            continue
        return tag.get("content") or tag.get("datetime")
    return None


def infer_speaker(source: str, text: str) -> str | None:
    if source == "whitehouse_remarks":
        if re.search(r"\bTHE PRESIDENT\b", text):
            return "THE PRESIDENT"
        if re.search(r"President Donald J\. Trump|President Trump", text, re.IGNORECASE):
            return "President Donald J. Trump"
    return None

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import settings


TRUTH_SOCIAL_PROFILE = "https://truthsocial.com/@realDonaldTrump"
TRUTH_SOCIAL_LOOKUP_URL = "https://truthsocial.com/api/v1/accounts/lookup"
TRUTH_SOCIAL_STATUSES_URL_TEMPLATE = "https://truthsocial.com/api/v1/accounts/{account_id}/statuses"
TRUTH_SOCIAL_HANDLE = "realDonaldTrump"
TRUTH_SOCIAL_USER_AGENT = "Mozilla/5.0 trump-signal-monitor"
TRUTH_SOCIAL_PUBLIC_API_LIMIT = 5


class TruthSocialPublicApiCollector:
    name = "truthsocial_public_api"

    async def collect(self) -> list[dict[str, Any]]:
        headers = {"User-Agent": TRUTH_SOCIAL_USER_AGENT}
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=headers) as client:
            lookup_response = await client.get(
                TRUTH_SOCIAL_LOOKUP_URL, params={"acct": TRUTH_SOCIAL_HANDLE}
            )
            lookup_response.raise_for_status()
            account = lookup_response.json()
            account_id = str(account["id"])
            statuses_response = await client.get(
                TRUTH_SOCIAL_STATUSES_URL_TEMPLATE.format(account_id=account_id),
                params={
                    "exclude_replies": "true",
                    "only_media": "false",
                    "limit": TRUTH_SOCIAL_PUBLIC_API_LIMIT,
                },
            )
            statuses_response.raise_for_status()
            statuses = statuses_response.json()

        if not isinstance(statuses, list):
            return []
        items: list[dict[str, Any]] = []
        for status in statuses[:TRUTH_SOCIAL_PUBLIC_API_LIMIT]:
            if not isinstance(status, dict):
                continue
            item = status_to_raw_item(status)
            if item:
                items.append(item)
        return items


class TruthSocialOfficialPageCollector:
    name = "truthsocial_official_page"

    async def collect(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            response = await client.get(
                TRUTH_SOCIAL_PROFILE,
                headers={"User-Agent": TRUTH_SOCIAL_USER_AGENT},
            )
            response.raise_for_status()
        posts = extract_posts(response.text)
        items: list[dict[str, Any]] = []
        for post in posts:
            text = post["text"]
            post_url = post.get("url") or TRUTH_SOCIAL_PROFILE
            items.append(
                {
                    "source": "truthsocial_official_page",
                    "source_id": hashlib.sha256(f"{post_url}:{text}".encode("utf-8")).hexdigest()[:24],
                    "title": "Truth Social post by @realDonaldTrump",
                    "url": post_url,
                    "author": "realDonaldTrump",
                    "speaker": "Donald J. Trump",
                    "text": text,
                    "published_at": post.get("published_at"),
                    "raw": {"profile": TRUTH_SOCIAL_PROFILE, "mode": "official_post_parse"},
                }
            )
        return items


class TruthSocialThirdPartyCollector:
    name = "truthsocial_third_party"

    async def collect(self) -> list[dict[str, Any]]:
        if not settings.truthsocial_api_base_url:
            return []
        headers = {}
        if settings.truthsocial_api_key:
            headers["Authorization"] = f"Bearer {settings.truthsocial_api_key}"
        async with httpx.AsyncClient(timeout=30, headers=headers) as client:
            response = await client.get(settings.truthsocial_api_base_url)
            response.raise_for_status()
            data = response.json()
        posts = data.get("posts") if isinstance(data, dict) else data
        if not isinstance(posts, list):
            return []
        items: list[dict[str, Any]] = []
        for post in posts[:20]:
            post_id = str(post.get("id") or post.get("post_id") or post.get("url"))
            text = post.get("text") or post.get("content") or ""
            url = post.get("url") or TRUTH_SOCIAL_PROFILE
            items.append(
                {
                    "source": "truthsocial_third_party",
                    "source_id": post_id,
                    "title": "Truth Social post by @realDonaldTrump",
                    "url": url,
                    "author": "realDonaldTrump",
                    "speaker": "Donald J. Trump",
                    "text": text,
                    "published_at": post.get("created_at") or post.get("published_at"),
                    "raw": post,
                }
            )
        return items


def extract_posts(html: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    posts: list[dict[str, str]] = []
    for article in soup.find_all("article"):
        text = article.get_text(" ", strip=True)
        if not text or len(text) < 20:
            continue
        link = article.find("a", href=True)
        url = link["href"] if link else TRUTH_SOCIAL_PROFILE
        if url.startswith("/"):
            url = "https://truthsocial.com" + url
        posts.append({"text": text, "url": url})
    if posts:
        return posts
    return extract_posts_from_embedded_json(html)


def extract_posts_from_embedded_json(html: str) -> list[dict[str, str]]:
    posts: list[dict[str, str]] = []
    seen: set[str] = set()
    for script_match in re.finditer(
        r'<script[^>]+type=["\']application/json["\'][^>]*>(.*?)</script>',
        html,
        re.DOTALL | re.IGNORECASE,
    ):
        text = BeautifulSoup(script_match.group(1), "html.parser").get_text()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            continue
        for status in _walk_status_objects(data):
            item = status_to_raw_item(status)
            if not item or item["source_id"] in seen:
                continue
            seen.add(item["source_id"])
            posts.append(
                {
                    "text": item["text"],
                    "url": item["url"],
                    "published_at": item.get("published_at"),
                }
            )
    return posts


def _walk_status_objects(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if value.get("id") and ("content" in value or "created_at" in value) and (
            value.get("account", {}).get("acct") == TRUTH_SOCIAL_HANDLE
            or value.get("account", {}).get("username") == TRUTH_SOCIAL_HANDLE
            or value.get("url", "").startswith(TRUTH_SOCIAL_PROFILE)
        ):
            found.append(value)
        for child in value.values():
            found.extend(_walk_status_objects(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_walk_status_objects(child))
    return found


def status_to_raw_item(status: dict[str, Any]) -> dict[str, Any] | None:
    post_id = str(status.get("id") or "")
    if not post_id:
        return None
    text = status_text(status)
    if not text and not status.get("media_attachments"):
        return None
    return {
        "source": "truthsocial_public_api",
        "source_id": post_id,
        "title": "Truth Social post by @realDonaldTrump",
        "url": status.get("url") or status.get("uri") or f"{TRUTH_SOCIAL_PROFILE}/{post_id}",
        "author": "realDonaldTrump",
        "speaker": "Donald J. Trump",
        "text": text,
        "published_at": status.get("created_at"),
        "raw": status,
    }


def status_text(status: dict[str, Any]) -> str:
    parts: list[str] = []
    content = html_to_text(status.get("content"))
    if content:
        parts.append(content)

    quote = status.get("quote")
    if isinstance(quote, dict):
        quote_content = html_to_text(quote.get("content"))
        if quote_content:
            parts.append(f"Quoted post: {quote_content}")

    card = status.get("card")
    if isinstance(card, dict):
        card_text = " ".join(
            str(card.get(field) or "").strip()
            for field in ("title", "description", "author_name", "provider_name")
            if card.get(field)
        )
        if card_text:
            parts.append(card_text)

    for attachment in status.get("media_attachments") or []:
        if not isinstance(attachment, dict):
            continue
        description = str(attachment.get("description") or "").strip()
        if description:
            parts.append(f"Media description: {description}")

    return "\n\n".join(_dedupe_text_parts(parts))


def html_to_text(value: Any) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(str(value), "html.parser")
    return soup.get_text(" ", strip=True)


def _dedupe_text_parts(parts: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for part in parts:
        normalized = " ".join(part.split())
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        deduped.append(part)
    return deduped

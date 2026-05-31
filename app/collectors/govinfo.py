from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.collectors.speaker_segments import html_to_segments


class GovInfoCollector:
    name = "govinfo_cpd"

    def __init__(self, page_size: int = 20, max_packages: int = 20) -> None:
        self.page_size = page_size
        self.max_packages = max_packages

    async def collect(self) -> list[dict[str, Any]]:
        if not settings.govinfo_api_key:
            return []
        url = f"https://api.govinfo.gov/collections/CPD/{self._start_date()}"
        items: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            packages = await self._collection_packages(client, url)

            for package in packages:
                package_id = package.get("packageId")
                title = package.get("title") or package_id
                detail = await self._package_summary(client, package_id)
                package_items = await self._package_items(client, package, detail)
                if package_items:
                    items.extend(package_items)
                else:
                    items.append(
                        {
                            "source": "govinfo_cpd",
                            "source_id": package_id,
                            "title": title,
                            "url": package.get("packageLink"),
                            "author": "GovInfo",
                            "speaker": None,
                            "text": " ".join(filter(None, [title, package.get("docClass")])),
                            "published_at": package.get("dateIssued"),
                            "raw": package,
                        }
                    )
        return items

    def _start_date(self) -> str:
        start = datetime.now(timezone.utc) - timedelta(days=45)
        return start.replace(hour=0, minute=0, second=0, microsecond=0).isoformat().replace(
            "+00:00", "Z"
        )

    async def _collection_packages(
        self, client: httpx.AsyncClient, url: str
    ) -> list[dict[str, Any]]:
        packages: list[dict[str, Any]] = []
        offset_mark = "*"
        while len(packages) < self.max_packages:
            params = {
                "api_key": settings.govinfo_api_key,
                "pageSize": min(self.page_size, self.max_packages - len(packages)),
                "offsetMark": offset_mark,
            }
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            page = data.get("packages", [])
            if not page:
                break
            packages.extend(package for package in page if isinstance(package, dict))
            next_offset = _next_offset_mark(data, offset_mark)
            if not next_offset or next_offset == offset_mark:
                break
            offset_mark = next_offset
        return packages[: self.max_packages]

    async def _package_summary(
        self, client: httpx.AsyncClient, package_id: str | None
    ) -> dict[str, Any]:
        if not package_id:
            return {}
        url = f"https://api.govinfo.gov/packages/{package_id}/summary"
        response = await client.get(url, params={"api_key": settings.govinfo_api_key})
        if response.status_code >= 400:
            return {}
        return response.json()

    async def _package_items(
        self,
        client: httpx.AsyncClient,
        package: dict[str, Any],
        detail: dict[str, Any],
    ) -> list[dict[str, Any]]:
        package_id = package.get("packageId")
        title = detail.get("title") or package.get("title") or package_id
        download = detail.get("download") or {}
        html_link = download.get("txtLink")
        if not html_link:
            return []
        response = await client.get(html_link, params={"api_key": settings.govinfo_api_key})
        if response.status_code >= 400:
            return []
        html = response.text
        segments = html_to_segments(html)
        if not segments:
            text = html_to_text(html)
            return [
                {
                    "source": "govinfo_cpd",
                    "source_id": package_id,
                    "title": title,
                    "url": detail.get("detailsLink") or package.get("packageLink"),
                    "author": "GovInfo",
                    "speaker": None,
                    "text": text or title,
                    "published_at": detail.get("dateIssued") or package.get("dateIssued"),
                    "raw": {"package": package, "detail": detail},
                }
            ]
        items = []
        for segment in segments:
            items.append(
                {
                    "source": "govinfo_cpd",
                    "source_id": f"{package_id}:segment:{segment.index}",
                    "title": title,
                    "url": detail.get("detailsLink") or package.get("packageLink"),
                    "author": "GovInfo",
                    "speaker": segment.speaker,
                    "text": segment.text,
                    "published_at": detail.get("dateIssued") or package.get("dateIssued"),
                    "raw": {
                        "package": package,
                        "detail": {
                            "packageId": detail.get("packageId"),
                            "detailsLink": detail.get("detailsLink"),
                            "title": title,
                        },
                        "segment_index": segment.index,
                    },
                }
            )
        return items


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return " ".join(soup.get_text(" ", strip=True).split())


def _next_offset_mark(data: dict[str, Any], current: str) -> str | None:
    direct = data.get("nextOffsetMark") or data.get("offsetMark")
    if direct and direct != current:
        return str(direct)
    next_page = data.get("nextPage")
    if not next_page:
        return None
    query = parse_qs(urlsplit(str(next_page)).query)
    values = query.get("offsetMark")
    if not values:
        return None
    return values[0]

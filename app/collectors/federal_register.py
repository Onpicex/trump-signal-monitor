from __future__ import annotations

from typing import Any

import httpx


class FederalRegisterCollector:
    name = "federal_register"

    async def collect(self) -> list[dict[str, Any]]:
        params = {
            "per_page": 20,
            "order": "newest",
            "conditions[presidential_document_type][]": [
                "executive_order",
                "proclamation",
                "memorandum",
                "notice",
                "determination",
            ],
            "conditions[president]": "donald-trump",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                "https://www.federalregister.gov/api/v1/documents.json",
                params=params,
            )
            response.raise_for_status()
            data = response.json()

        items: list[dict[str, Any]] = []
        for doc in data.get("results", []):
            doc_number = doc.get("document_number") or doc.get("html_url")
            title = doc.get("title") or "Federal Register presidential document"
            abstract = doc.get("abstract") or ""
            body = " ".join(
                filter(
                    None,
                    [
                        title,
                        abstract,
                        doc.get("type"),
                        doc.get("presidential_document_type"),
                    ],
                )
            )
            items.append(
                {
                    "source": "federal_register",
                    "source_id": doc_number,
                    "title": title,
                    "url": doc.get("html_url") or doc.get("pdf_url"),
                    "author": "Federal Register",
                    "speaker": "President Donald J. Trump",
                    "text": body,
                    "published_at": doc.get("publication_date"),
                    "raw": doc,
                }
            )
        return items


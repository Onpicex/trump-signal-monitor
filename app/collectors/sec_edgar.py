from __future__ import annotations

from typing import Any

import httpx

from app.config import settings
from app.engine.sec_companies import company_by_ticker
from app.storage import queries


FALLBACK_CIKS = {
    "DELL": "0001571996",
    "NVDA": "0001045810",
    "AAPL": "0000320193",
    "TSLA": "0001318605",
    "INTC": "0000050863",
    "DJT": "0001849635",
}

IMPORTANT_FORMS = {
    "3",
    "4",
    "5",
    "8-K",
    "SC 13D",
    "SC 13G",
}


def is_important_form(form: str | None) -> bool:
    if not form:
        return False
    normalized = form.strip().upper()
    if normalized.endswith("/A"):
        normalized = normalized[:-2]
    return normalized in IMPORTANT_FORMS


class SecEdgarCollector:
    name = "sec_edgar"

    async def collect(self) -> list[dict[str, Any]]:
        headers = {"User-Agent": settings.sec_user_agent}
        items: list[dict[str, Any]] = []
        targets = sec_targets()
        async with httpx.AsyncClient(timeout=30, headers=headers) as client:
            for target in targets:
                ticker = target["ticker"]
                cik = target["cik"]
                url = f"https://data.sec.gov/submissions/CIK{cik.zfill(10)}.json"
                response = await client.get(url)
                if response.status_code >= 400:
                    continue
                data = response.json()
                company = data.get("name") or ticker
                filings = data.get("filings", {}).get("recent", {})
                forms = filings.get("form", [])
                accession_numbers = filings.get("accessionNumber", [])
                filing_dates = filings.get("filingDate", [])
                primary_docs = filings.get("primaryDocument", [])
                for idx, form in enumerate(forms[:20]):
                    if not is_important_form(form):
                        continue
                    if idx >= len(accession_numbers):
                        continue
                    accession = accession_numbers[idx]
                    accession_path = accession.replace("-", "")
                    doc = primary_docs[idx] if idx < len(primary_docs) else ""
                    filing_url = (
                        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_path}/{doc}"
                    )
                    title = f"{company} {form} filing"
                    items.append(
                        {
                            "source": "sec_edgar",
                            "source_id": f"{ticker}-{accession}",
                            "title": title,
                            "url": filing_url,
                            "author": "SEC EDGAR",
                            "speaker": None,
                            "text": f"{company} {ticker} {form}",
                            "published_at": filing_dates[idx] if idx < len(filing_dates) else None,
                            "raw": {
                                "ticker": ticker,
                                "cik": cik,
                                "form": form,
                                "accession": accession,
                                "target_source": target.get("target_source"),
                            },
                        }
                    )
        return items


def sec_targets() -> list[dict[str, str]]:
    targets: dict[str, dict[str, str]] = {}
    for row in queries.sec_target_tickers(limit=500):
        ticker = (row.get("ticker") or "").strip().upper()
        if not ticker:
            continue
        company = company_by_ticker(ticker)
        if company:
            targets[ticker] = {
                "ticker": ticker,
                "cik": company.cik,
                "company": company.title,
                "target_source": row.get("target_source") or "database",
            }
        elif ticker in FALLBACK_CIKS:
            targets[ticker] = {
                "ticker": ticker,
                "cik": FALLBACK_CIKS[ticker],
                "company": row.get("entity") or ticker,
                "target_source": row.get("target_source") or "fallback",
            }
    if targets:
        return list(targets.values())
    return []

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings


CACHE_TTL_SECONDS = 24 * 60 * 60
EXCHANGE_TICKER_RE = re.compile(
    r"\b(?:NASDAQ|NYSE|AMEX|NYSEAMERICAN|OTC|OTCQB|OTCQX)\s*[:：]\s*(?P<ticker>[A-Z][A-Z0-9.-]{0,9})\b"
)
CASHTAG_RE = re.compile(r"(?<![A-Za-z0-9])\$(?P<ticker>[A-Z][A-Z0-9.-]{0,9})\b")
LEGAL_SUFFIX_PHRASES = (
    ("COMMON", "STOCK"),
    ("CLASS", "A"),
    ("CLASS", "B"),
    ("INCORPORATED",),
    ("CORPORATION",),
    ("COMPANY",),
    ("HOLDINGS",),
    ("HOLDING",),
    ("LIMITED",),
    ("GROUP",),
    ("CORP",),
    ("INC",),
    ("PLC",),
    ("LTD",),
    ("CO",),
)
PUNCT_RE = re.compile(r"[^A-Za-z0-9& ]+")
COMMON_SINGLE_WORDS = {
    "about",
    "above",
    "after",
    "again",
    "american",
    "america",
    "before",
    "capital",
    "china",
    "first",
    "general",
    "global",
    "great",
    "green",
    "hello",
    "house",
    "international",
    "national",
    "nasdaq",
    "north",
    "nyse",
    "amex",
    "otc",
    "people",
    "president",
    "prime",
    "public",
    "right",
    "south",
    "state",
    "states",
    "truth",
    "union",
    "united",
    "world",
}


@dataclass(frozen=True)
class SecCompany:
    cik: str
    ticker: str
    title: str


def company_by_ticker(ticker: str) -> SecCompany | None:
    ticker = ticker.strip().upper()
    if not ticker:
        return None
    return {company.ticker: company for company in load_companies()}.get(ticker)


def load_companies() -> list[SecCompany]:
    payload = _load_cached_payload()
    if payload is None:
        payload = _fetch_payload()
    if payload is None:
        return []
    companies: list[SecCompany] = []
    records = payload.values() if isinstance(payload, dict) else payload
    for record in records:
        if not isinstance(record, dict):
            continue
        ticker = str(record.get("ticker") or "").strip().upper()
        title = str(record.get("title") or "").strip()
        cik_raw = record.get("cik_str")
        if not ticker or not title or cik_raw is None:
            continue
        companies.append(SecCompany(cik=str(cik_raw).zfill(10), ticker=ticker, title=title))
    return companies


def discover_listed_companies(
    text: str | None,
    known_tickers: set[str] | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    if not text:
        return []
    known = {ticker.upper() for ticker in known_tickers or set() if ticker}
    companies = load_companies()
    by_ticker = {company.ticker: company for company in companies}
    found: dict[str, dict[str, Any]] = {}

    for match in CASHTAG_RE.finditer(text):
        ticker = match.group("ticker").upper()
        company = by_ticker.get(ticker)
        if company and ticker not in known:
            found[ticker] = _mention(company, match.group(0), "discovered_ticker")

    for match in EXCHANGE_TICKER_RE.finditer(text):
        ticker = match.group("ticker").upper()
        company = by_ticker.get(ticker)
        if company and ticker not in known:
            found[ticker] = _mention(company, match.group(0), "discovered_ticker")

    if len(found) >= limit:
        return list(found.values())[:limit]

    company_text = CASHTAG_RE.sub(" ", EXCHANGE_TICKER_RE.sub(" ", text))
    terms: list[tuple[str, SecCompany]] = []
    for company in companies:
        if company.ticker in known or company.ticker in found:
            continue
        for term in company_match_terms(company.title):
            terms.append((term, company))
    terms.sort(key=lambda item: len(item[0]), reverse=True)

    for term, company in terms:
        if len(found) >= limit:
            break
        if company.ticker in found:
            continue
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", re.IGNORECASE)
        match = pattern.search(company_text)
        if match:
            found[company.ticker] = _mention(company, match.group(0), "discovered_company")

    return list(found.values())[:limit]


def company_match_terms(title: str) -> tuple[str, ...]:
    cleaned = clean_company_title(title)
    terms = [cleaned]
    tokens = cleaned.split()
    while tokens:
        stripped = _strip_trailing_legal_suffix(tokens)
        if stripped == tokens:
            break
        tokens = stripped
        term = _format_company_tokens(tokens)
        if term:
            terms.append(term)
    deduped = []
    seen = set()
    for term in terms:
        key = term.lower()
        if key not in seen and _is_usable_company_term(term):
            seen.add(key)
            deduped.append(term)
    return tuple(deduped)


def clean_company_title(title: str) -> str:
    title = PUNCT_RE.sub(" ", title)
    return re.sub(r"\s+", " ", title).strip()


def _is_usable_company_term(term: str) -> bool:
    words = term.split()
    if not words:
        return False
    if len(term) < 5:
        return False
    if len(words) == 1:
        return False
    if len(words) == 1 and words[0].lower() in COMMON_SINGLE_WORDS:
        return False
    return True


def _strip_trailing_legal_suffix(tokens: list[str]) -> list[str]:
    upper_tokens = [token.upper() for token in tokens]
    for suffix in LEGAL_SUFFIX_PHRASES:
        suffix_len = len(suffix)
        if upper_tokens[-suffix_len:] == list(suffix):
            return tokens[:-suffix_len]
    return tokens


def _format_company_tokens(tokens: list[str]) -> str:
    if tokens and tokens[0].upper() == "THE":
        tokens = tokens[1:]
    return " ".join(tokens).strip()


def _mention(company: SecCompany, match_text: str, match_type: str) -> dict[str, Any]:
    return {
        "entity": company.title,
        "ticker": company.ticker,
        "match_text": match_text,
        "match_type": match_type,
    }


def _load_cached_payload() -> Any | None:
    path = settings.sec_company_tickers_cache_path
    if not os.path.exists(path):
        return None
    try:
        if time.time() - os.path.getmtime(path) > CACHE_TTL_SECONDS:
            return None
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _fetch_payload() -> Any | None:
    path = settings.sec_company_tickers_cache_path
    try:
        with httpx.Client(timeout=20, headers={"User-Agent": settings.sec_user_agent}) as client:
            response = client.get(settings.sec_company_tickers_url)
            response.raise_for_status()
            payload = response.json()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=True)
        return payload
    except Exception:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    return json.load(fh)
            except Exception:
                return None
        return None

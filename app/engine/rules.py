from __future__ import annotations

import re
from typing import Any


TRUTH_SOCIAL_SOURCES = {
    "truthsocial_official_page",
    "truthsocial_public_api",
    "truthsocial_third_party",
}
WHITEHOUSE_MAIN_SOURCES = {"whitehouse_remarks", "govinfo_cpd"}
WHITEHOUSE_AUXILIARY_SOURCES = {
    "whitehouse_release",
    "whitehouse_fact_sheet",
    "whitehouse_presidential_action",
    "whitehouse_briefing_statement",
    "whitehouse_gallery",
}
CRYPTO_SIGNAL_REASON = "Trump personally mentioned a monitored crypto asset."


def is_trump_author(item: dict[str, Any]) -> bool:
    author = (item.get("author") or "").lower()
    speaker = (item.get("speaker") or "").lower()
    source = item.get("source")
    if source in TRUTH_SOCIAL_SOURCES:
        return "realdonaldtrump" in author or "donald j. trump" in author
    if source in WHITEHOUSE_MAIN_SOURCES:
        return bool(
            re.search(r"\bthe president\b", speaker)
            or "donald j. trump" in speaker
            or "president trump" in speaker
        )
    return False


def text_for_matching(item: dict[str, Any]) -> str:
    if item.get("source") in WHITEHOUSE_MAIN_SOURCES and is_trump_author(item):
        return item.get("text") or ""
    return " ".join(filter(None, [item.get("title"), item.get("text")]))


def source_verification_status(item: dict[str, Any]) -> str:
    source = item.get("source")
    if source in {
        "truthsocial_official_page",
        "truthsocial_public_api",
        "whitehouse_remarks",
        "govinfo_cpd",
    }:
        return "official_confirmed"
    if source == "truthsocial_third_party":
        return "pending_official_page_confirmation"
    return "auxiliary"


def is_auxiliary_source(source: str) -> bool:
    return source in WHITEHOUSE_AUXILIARY_SOURCES or source in {
        "sec_edgar",
        "federal_register",
        "market_data",
        "youtube_rss",
    }


def signal_level_for_mention(is_trump_signal: bool, mention: dict[str, Any]) -> str:
    if not is_trump_signal:
        return "B"
    if mention.get("asset_class") == "crypto":
        return "A"
    if mention["match_type"].startswith("discovered_"):
        return "A"
    if mention["match_type"] in {"alias", "ticker"}:
        return "S"
    if mention["match_type"] == "ceo":
        return "A"
    return "A"


def quote_for_item(text: str | None, match_text: str, radius: int = 180) -> str:
    if not text:
        return ""
    lower = text.lower()
    idx = lower.find(match_text.lower())
    if idx < 0:
        return text[: radius * 2].strip()
    start = max(0, idx - radius)
    end = min(len(text), idx + len(match_text) + radius)
    quote = text[start:end].strip()
    if start:
        quote = "..." + quote
    if end < len(text):
        quote = quote + "..."
    return quote

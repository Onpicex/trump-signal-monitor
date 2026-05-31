from __future__ import annotations

from typing import Any

from app.engine.entities import is_blacklisted_mention, load_entity_blacklist, load_matcher
from app.engine.rules import is_trump_author, quote_for_item, text_for_matching
from app.engine.sec_companies import discover_listed_companies
from app.engine.validator import build_candidate, validate_candidate
from app.storage import db as storage
from app.storage import queries


DISCOVERY_SIGNAL_REASON = (
    "Trump personally mentioned a newly discovered listed company; entity needs confirmation."
)
DISCOVERY_WATCHLIST_REASON_PREFIX = "Trump personally mentioned newly discovered listed company"


def is_discovery_mention(mention: dict[str, Any]) -> bool:
    return (mention.get("match_type") or "").startswith("discovered_")


def discovery_watchlist_reason(mention: dict[str, Any]) -> str:
    return f"{DISCOVERY_WATCHLIST_REASON_PREFIX} {mention['match_text']}"


def is_discovery_signal(signal: dict[str, Any]) -> bool:
    return "newly discovered listed company" in (signal.get("rule_reason") or "")


def discovery_mentions_for_item(
    item: dict[str, Any], known_mentions: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    text = _text_for_item(item)
    known_tickers = {
        mention.get("ticker", "").upper()
        for mention in known_mentions or []
        if mention.get("ticker")
        and mention.get("asset_class") != "crypto"
    }
    crypto_cashtag_tickers = {
        mention.get("ticker", "").upper()
        for mention in known_mentions or []
        if mention.get("asset_class") == "crypto"
        and str(mention.get("match_text") or "").startswith("$")
        and mention.get("ticker")
    }
    blacklist = load_entity_blacklist()
    return [
        mention
        for mention in discover_listed_companies(text, known_tickers=known_tickers)
        if not (
            mention.get("match_type") == "discovered_ticker"
            and str(mention.get("match_text") or "").startswith("$")
            and (mention.get("ticker") or "").upper() in crypto_cashtag_tickers
        )
        if not is_blacklisted_mention(mention, blacklist)
    ]


def log_discovery_attempt(
    *,
    raw_item_id: int | None,
    item: dict[str, Any],
    status: str,
    reason: str,
    mention: dict[str, Any] | None = None,
) -> None:
    storage.insert_discovery_candidate(
        {
            "raw_item_id": raw_item_id,
            "entity": mention.get("entity") if mention else None,
            "ticker": mention.get("ticker") if mention else None,
            "match_text": mention.get("match_text") if mention else None,
            "match_type": mention.get("match_type") if mention else None,
            "source": item.get("source"),
            "source_url": item.get("url"),
            "status": status,
            "reason": reason,
            "text_preview": _text_for_item(item)[:500],
        }
    )


def scan_raw_item_for_discovery(raw_item_id: int, item: dict[str, Any]) -> list[int]:
    if not is_trump_author(item):
        log_discovery_attempt(
            raw_item_id=raw_item_id,
            item=item,
            status="skipped",
            reason="not_trump_personal_source",
        )
        return []

    matcher = load_matcher()
    known_mentions = matcher.find_mentions(_text_for_item(item))
    discovered = discovery_mentions_for_item(item, known_mentions)

    if known_mentions and not discovered:
        for mention in known_mentions[:10]:
            log_discovery_attempt(
                raw_item_id=raw_item_id,
                item=item,
                status="skipped",
                reason="already_matched_managed_entity",
                mention=mention,
            )
        return []

    if not discovered:
        log_discovery_attempt(
            raw_item_id=raw_item_id,
            item=item,
            status="no_match",
            reason="no_unmanaged_listed_company_found",
        )
        return []

    return persist_discovery_mentions(raw_item_id, item, discovered, status="accepted")


def persist_discovery_mentions(
    raw_item_id: int, item: dict[str, Any], mentions: list[dict[str, Any]], status: str
) -> list[int]:
    signal_ids: list[int] = []
    storage.add_mentions(raw_item_id, mentions)
    for mention in mentions:
        storage.upsert_watchlist(
            mention["entity"],
            mention.get("ticker"),
            discovery_watchlist_reason(mention),
            item["source"],
            item.get("url"),
        )
        signal_id = storage.create_signal(
            {
                "raw_item_id": raw_item_id,
                "level": "A",
                "entity": mention["entity"],
                "ticker": mention.get("ticker"),
                "speaker": item.get("speaker") or item.get("author"),
                "quote": quote_for_item(item.get("text") or item.get("title"), mention["match_text"]),
                "source": item["source"],
                "source_url": item.get("url"),
                "published_at": item.get("published_at"),
                "verification_status": "legacy_unvalidated",
                "is_trump_personal_signal": True,
                "rule_reason": DISCOVERY_SIGNAL_REASON,
            }
        )
        if signal_id:
            signal_ids.append(signal_id)
        log_discovery_attempt(
            raw_item_id=raw_item_id,
            item=item,
            status=status if signal_id else "accepted_existing",
            reason="created_discovery_signal" if signal_id else "discovery_signal_already_exists",
            mention=mention,
        )
    return signal_ids


def manual_test(text: str) -> list[dict[str, Any]]:
    item = {
        "source": "manual_discovery_test",
        "source_id": "manual",
        "title": "Manual discovery test",
        "url": None,
        "author": "Donald J. Trump",
        "speaker": "Donald J. Trump",
        "text": text,
        "published_at": None,
    }
    matcher = load_matcher()
    known_mentions = matcher.find_mentions(_text_for_item(item))
    discovered = discovery_mentions_for_item(item, known_mentions)
    for mention in known_mentions[:10]:
        log_discovery_attempt(
            raw_item_id=None,
            item=item,
            status="test_skipped",
            reason="already_matched_managed_entity",
            mention=mention,
        )
    if not discovered:
        log_discovery_attempt(
            raw_item_id=None,
            item=item,
            status="test_no_match",
            reason="no_unmanaged_listed_company_found",
        )
        return []
    for mention in discovered:
        log_discovery_attempt(
            raw_item_id=None,
            item=item,
            status="test_candidate",
            reason="manual_test_candidate",
            mention=mention,
        )
    return discovered


async def reprocess_recent_raw_items(limit: int = 1000) -> dict[str, Any]:
    from app.engine.processor import process_raw_item

    rows = queries.raw_items_for_discovery_reprocess(limit=limit)
    scanned = 0
    created_signal_ids: list[int] = []
    for row in rows:
        scanned += 1
        created_signal_ids.extend(await process_raw_item(row["id"], row))
    return {
        "scanned": scanned,
        "created_signals": len(created_signal_ids),
        "signal_ids": created_signal_ids,
    }


async def validate_legacy_discovery_signals(limit: int = 500) -> dict[str, Any]:
    rows = queries.legacy_unvalidated_discovery_signals(limit=limit)
    scanned = 0
    passed = 0
    rejected = 0
    needs_review = 0
    updated_signal_ids: list[int] = []
    for signal in rows:
        raw_item = queries.raw_item_by_id(signal["raw_item_id"])
        if not raw_item:
            continue
        mention = {
            "entity": signal["entity"],
            "ticker": signal.get("ticker"),
            "match_text": _match_text_for_legacy_signal(signal, raw_item),
            "match_type": _match_type_for_legacy_signal(signal),
        }
        candidate = build_candidate(signal["raw_item_id"], raw_item, mention)
        candidate_id = storage.upsert_signal_candidate(candidate)
        validation = await validate_candidate(candidate_id, candidate, raw_item)
        scanned += 1
        if validation.decision == "pass":
            passed += 1
            storage.update_signal_candidate_status(candidate_id, "passed", signal["id"])
            storage.update_signal(
                signal["id"],
                {
                    "verification_status": "context_validated",
                    "rule_reason": _validated_reason(signal["rule_reason"]),
                },
            )
            updated_signal_ids.append(signal["id"])
        elif validation.decision == "reject":
            rejected += 1
            storage.update_signal(
                signal["id"],
                {
                    "verification_status": "context_rejected",
                    "telegram_status": "blocked",
                    "rule_reason": _validation_reason(signal["rule_reason"], validation.reason),
                },
            )
        else:
            needs_review += 1
            storage.update_signal(
                signal["id"],
                {
                    "verification_status": "needs_review",
                    "telegram_status": "blocked",
                    "rule_reason": _validation_reason(signal["rule_reason"], validation.reason),
                },
            )
    return {
        "scanned": scanned,
        "passed": passed,
        "rejected": rejected,
        "needs_review": needs_review,
        "signal_ids": updated_signal_ids,
    }


def reject_title_only_needs_review_candidates(limit: int = 500) -> dict[str, Any]:
    rows = queries.signal_candidates(status="needs_review", limit=limit)
    scanned = 0
    rejected = 0
    for candidate in rows:
        raw_item = queries.raw_item_by_id(candidate["raw_item_id"])
        if not raw_item or raw_item.get("source") not in {"whitehouse_remarks", "govinfo_cpd"}:
            continue
        scanned += 1
        match_text = candidate.get("match_text") or ""
        body_text = _text_for_item(raw_item)
        if match_text and match_text.lower() in body_text.lower():
            continue
        reason = (
            "白宫/GovInfo 逐字稿分段只允许当前说话人的正文触发；该候选只来自页面标题或元数据。"
        )
        storage.insert_signal_validation(
            {
                "candidate_id": candidate["id"],
                "validator": "local_rule",
                "decision": "reject",
                "mention_type": "title_or_metadata",
                "confidence": 0.99,
                "reason": reason,
                "evidence": body_text[:500],
                "prompt_version": "speaker-segment-title-guard-v1",
                "context_hash": candidate["context_hash"],
                "raw_response": None,
            }
        )
        storage.update_signal_candidate_status(candidate["id"], "rejected")
        signal_id = candidate.get("signal_id") or storage.find_signal_id(
            candidate["raw_item_id"],
            "A",
            candidate["entity"],
            candidate.get("ticker"),
        )
        if signal_id:
            storage.update_signal(
                int(signal_id),
                {
                    "verification_status": "context_rejected",
                    "telegram_status": "blocked",
                    "rule_reason": _validation_reason(DISCOVERY_SIGNAL_REASON, reason),
                },
            )
        rejected += 1
    return {"scanned": scanned, "rejected": rejected}


def _match_type_for_legacy_signal(signal: dict[str, Any]) -> str:
    quote = signal.get("quote") or ""
    ticker = signal.get("ticker") or ""
    if ticker and (f"${ticker}" in quote or f": {ticker}" in quote or f":{ticker}" in quote):
        return "discovered_ticker"
    return "discovered_company"


def _match_text_for_legacy_signal(signal: dict[str, Any], raw_item: dict[str, Any]) -> str:
    text = _text_for_item(raw_item)
    ticker = signal.get("ticker") or ""
    if ticker:
        for term in (f"${ticker}", f"NASDAQ: {ticker}", f"NYSE: {ticker}", ticker):
            if term.lower() in text.lower():
                return term
    entity = signal.get("entity") or ""
    for term in _legacy_entity_terms(entity):
        if term.lower() in text.lower():
            return term
    quote = signal.get("quote") or ""
    if quote:
        return quote[:80].strip()
    return entity or ticker


def _legacy_entity_terms(entity: str) -> list[str]:
    cleaned = " ".join(entity.replace(",", " ").split())
    terms = [cleaned]
    suffixes = (
        " INCORPORATED",
        " CORPORATION",
        " COMPANY",
        " HOLDINGS",
        " HOLDING",
        " LIMITED",
        " GROUP",
        " CORP",
        " INC",
        " PLC",
        " LTD",
        " CO",
    )
    upper = cleaned.upper()
    for suffix in suffixes:
        if upper.endswith(suffix):
            terms.append(cleaned[: -len(suffix)].strip())
            break
    return [term for term in terms if term]


def _validated_reason(reason: str) -> str:
    marker = "Context validated by DeepSeek."
    return reason if marker in reason else f"{reason} {marker}".strip()


def _validation_reason(reason: str, validation_reason: str) -> str:
    marker = "Context validation did not pass"
    if marker in reason:
        return reason
    return f"{reason} {marker}: {validation_reason}".strip()


def _text_for_item(item: dict[str, Any]) -> str:
    return text_for_matching(item)

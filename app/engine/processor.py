from __future__ import annotations

from typing import Any

from app.engine.crypto_assets import load_crypto_matcher
from app.engine.entities import load_matcher
from app.engine.rules import (
    CRYPTO_SIGNAL_REASON,
    is_auxiliary_source,
    is_trump_author,
    quote_for_item,
    signal_level_for_mention,
    source_verification_status,
    text_for_matching,
)
from app.engine.discovery import (
    DISCOVERY_SIGNAL_REASON,
    discovery_mentions_for_item,
    discovery_watchlist_reason,
    is_discovery_mention,
    log_discovery_attempt,
)
from app.engine.validator import build_candidate, validate_candidate
from app.storage import db as storage


async def process_raw_item(raw_item_id: int, item: dict[str, Any]) -> list[int]:
    matcher = load_matcher()
    matching_text = text_for_matching(item)
    mentions = matcher.find_mentions(matching_text)
    source = item["source"]
    is_trump_signal = is_trump_author(item)
    if is_trump_signal:
        crypto_mentions = load_crypto_matcher().find_mentions(matching_text)
        mentions.extend(_dedupe_mentions(mentions, crypto_mentions))
    if is_trump_signal:
        discovered = discovery_mentions_for_item(item, mentions)
        if not discovered and not mentions:
            log_discovery_attempt(
                raw_item_id=raw_item_id,
                item=item,
                status="no_match",
                reason="no_unmanaged_listed_company_found",
            )
        elif not discovered:
            for known_mention in mentions[:10]:
                log_discovery_attempt(
                    raw_item_id=raw_item_id,
                    item=item,
                    status="skipped",
                    reason="already_matched_crypto_asset"
                    if known_mention.get("asset_class") == "crypto"
                    else "already_matched_managed_entity",
                    mention=known_mention,
                )
        mentions.extend(_dedupe_mentions(mentions, discovered))
    storage.replace_mentions(raw_item_id, mentions)

    if not mentions:
        storage.mark_raw_item_processed(raw_item_id)
        return []

    created_signal_ids: list[int] = []

    for mention in mentions:
        level = signal_level_for_mention(is_trump_signal, mention)
        quote = quote_for_item(item.get("text") or item.get("title"), mention["match_text"])

        if is_trump_signal:
            candidate = build_candidate(raw_item_id, item, mention)
            candidate_id = storage.upsert_signal_candidate(candidate)
            validation = await validate_candidate(candidate_id, candidate, item)
            if validation.decision != "pass":
                if is_discovery_mention(mention):
                    log_discovery_attempt(
                        raw_item_id=raw_item_id,
                        item=item,
                        status="skipped",
                        reason=f"validator_{validation.decision}: {validation.reason}",
                        mention=mention,
                    )
                continue

            if is_discovery_mention(mention):
                storage.upsert_watchlist(
                    mention["entity"],
                    mention.get("ticker"),
                    discovery_watchlist_reason(mention),
                    source,
                    item.get("url"),
                )
            signal_id = storage.create_signal(
                {
                    "raw_item_id": raw_item_id,
                    "level": level,
                    "entity": mention["entity"],
                    "ticker": mention.get("ticker"),
                    "speaker": item.get("speaker") or item.get("author"),
                    "quote": quote,
                    "source": source,
                    "source_url": item.get("url"),
                    "published_at": item.get("published_at"),
                    "verification_status": "context_validated"
                    if _requires_context_validation(mention)
                    else source_verification_status(item),
                    "is_trump_personal_signal": True,
                    "rule_reason": _rule_reason_for_mention(mention),
                }
            )
            if signal_id:
                created_signal_ids.append(signal_id)
                storage.update_signal_candidate_status(candidate_id, "passed", signal_id)
            else:
                existing_signal_id = storage.find_signal_id(
                    raw_item_id, level, mention["entity"], mention.get("ticker")
                )
                if existing_signal_id:
                    storage.update_signal_candidate_status(candidate_id, "passed", existing_signal_id)
            if is_discovery_mention(mention):
                log_discovery_attempt(
                    raw_item_id=raw_item_id,
                    item=item,
                    status="accepted" if signal_id else "accepted_existing",
                    reason="created_discovery_signal"
                    if signal_id
                    else "discovery_signal_already_exists",
                    mention=mention,
                )
            continue

        if is_auxiliary_source(source):
            storage.upsert_watchlist(
                mention["entity"],
                mention.get("ticker"),
                f"Auxiliary source mentioned {mention['match_text']}",
                source,
                item.get("url"),
            )
            signal_id = storage.create_signal(
                {
                    "raw_item_id": raw_item_id,
                    "level": "B",
                    "entity": mention["entity"],
                    "ticker": mention.get("ticker"),
                    "speaker": item.get("speaker") or item.get("author"),
                    "quote": quote,
                    "source": source,
                    "source_url": item.get("url"),
                    "published_at": item.get("published_at"),
                    "verification_status": "auxiliary",
                    "is_trump_personal_signal": False,
                    "rule_reason": "Auxiliary source mentioned a matched entity.",
                }
            )
            if signal_id:
                created_signal_ids.append(signal_id)

    storage.mark_raw_item_processed(raw_item_id)
    return created_signal_ids


def _dedupe_mentions(
    existing_mentions: list[dict[str, Any]], new_mentions: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    seen = {
        (
            (mention.get("entity") or "").lower(),
            (mention.get("ticker") or "").upper(),
            (mention.get("match_text") or "").lower(),
        )
        for mention in existing_mentions
    }
    deduped = []
    for mention in new_mentions:
        key = (
            (mention.get("entity") or "").lower(),
            (mention.get("ticker") or "").upper(),
            (mention.get("match_text") or "").lower(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(mention)
    return deduped


def _rule_reason_for_mention(mention: dict[str, Any]) -> str:
    if mention.get("asset_class") == "crypto":
        return CRYPTO_SIGNAL_REASON
    if is_discovery_mention(mention):
        return DISCOVERY_SIGNAL_REASON
    return "Trump personally mentioned a matched entity."


def _requires_context_validation(mention: dict[str, Any]) -> bool:
    return is_discovery_mention(mention) or mention.get("asset_class") == "crypto"

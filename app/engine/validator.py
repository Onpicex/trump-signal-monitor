from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings
from app.engine.rules import text_for_matching
from app.sanitization import sanitize_error
from app.storage import db as storage


PROMPT_VERSION = "candidate-context-v1"
VALIDATOR_NAME = "deepseek"
CONTEXT_RADIUS = 420
MAX_DAILY_VALIDATIONS = 3000
TICKER_TEXT_RE = re.compile(r"^\$?[A-Z][A-Z0-9.-]{0,9}$")
EXPLICIT_TICKER_RE = re.compile(
    r"\b(?:NASDAQ|NYSE|AMEX|NYSEAMERICAN|OTC|OTCQB|OTCQX)\s*[:：]\s*[A-Z][A-Z0-9.-]{0,9}\b"
)


@dataclass(frozen=True)
class ValidationResult:
    decision: str
    mention_type: str
    confidence: float
    reason: str
    evidence: str
    validator: str = VALIDATOR_NAME
    raw_response: str | None = None


def context_for_match(text: str, match_text: str, radius: int = CONTEXT_RADIUS) -> str:
    lower = text.lower()
    idx = lower.find(match_text.lower())
    if idx < 0:
        return text[: radius * 2].strip()
    start = max(0, idx - radius)
    end = min(len(text), idx + len(match_text) + radius)
    context = text[start:end].strip()
    if start:
        context = "..." + context
    if end < len(text):
        context = context + "..."
    return context


def context_hash(context: str) -> str:
    return hashlib.sha256(context.encode("utf-8")).hexdigest()[:32]


def candidate_type_for_mention(mention: dict[str, Any]) -> str:
    match_text = mention.get("match_text") or ""
    match_type = mention.get("match_type") or ""
    if mention.get("asset_class") == "crypto" or match_type.startswith("crypto_"):
        return "crypto_asset"
    if match_type == "ticker" or match_text.startswith("$") or EXPLICIT_TICKER_RE.search(match_text):
        return "ticker"
    if match_type == "ceo":
        return "ceo_or_founder"
    if match_type.startswith("discovered_"):
        return "discovery_company"
    if len(match_text.split()) == 1:
        return "short_company_name"
    return "full_company_or_brand"


def build_candidate(
    raw_item_id: int, item: dict[str, Any], mention: dict[str, Any]
) -> dict[str, Any]:
    text = text_for_matching(item)
    context = context_for_match(text, mention["match_text"])
    return {
        "raw_item_id": raw_item_id,
        "entity": mention["entity"],
        "ticker": mention.get("ticker"),
        "match_text": mention["match_text"],
        "match_type": mention["match_type"],
        "candidate_type": candidate_type_for_mention(mention),
        "context": context,
        "context_hash": context_hash(context),
        "source": item["source"],
        "speaker": item.get("speaker") or item.get("author"),
        "status": "pending",
    }


async def validate_candidate(
    candidate_id: int, candidate: dict[str, Any], item: dict[str, Any]
) -> ValidationResult:
    cached = storage.validation_for_candidate(candidate, VALIDATOR_NAME, PROMPT_VERSION)
    if not cached:
        cached = storage.validation_for_context(
            candidate_id, VALIDATOR_NAME, PROMPT_VERSION, candidate["context_hash"]
        )
    if cached:
        result = ValidationResult(
            decision=cached["decision"],
            mention_type=cached.get("mention_type") or "unknown",
            confidence=float(cached.get("confidence") or 0),
            reason=cached.get("reason") or "",
            evidence=cached.get("evidence") or "",
            raw_response=cached.get("raw_response"),
        )
        return _store_result(candidate_id, candidate, result)

    local = _local_high_confidence_decision(candidate)
    if local:
        return _store_result(candidate_id, candidate, local)

    if not _validator_configured():
        return _store_result(
            candidate_id,
            candidate,
            ValidationResult(
                decision="needs_review",
                mention_type="unknown",
                confidence=0,
                reason="DeepSeek validator is not configured.",
                evidence=candidate.get("context") or "",
            ),
        )

    if _daily_validation_count() >= MAX_DAILY_VALIDATIONS:
        return _store_result(
            candidate_id,
            candidate,
            ValidationResult(
                decision="needs_review",
                mention_type="budget_limited",
                confidence=0,
                reason="Daily validation budget reached.",
                evidence=candidate.get("context") or "",
            ),
        )

    result = await _call_deepseek(candidate, item)
    return _store_result(candidate_id, candidate, result)


def _validator_configured() -> bool:
    return bool(settings.deepseek_api_key or settings.translation_api_key)


def _daily_validation_count() -> int:
    with storage.db() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS count
            FROM signal_validations
            WHERE validator = ?
            AND created_at >= datetime('now', '-1 day')
            """,
            (VALIDATOR_NAME,),
        ).fetchone()
        return int(row["count"] if row else 0)


def _local_high_confidence_decision(candidate: dict[str, Any]) -> ValidationResult | None:
    match_text = (candidate.get("match_text") or "").strip()
    candidate_type = candidate.get("candidate_type") or ""
    match_type = candidate.get("match_type") or ""
    if candidate_type == "ticker" or match_type == "ticker" or match_text.startswith("$"):
        return ValidationResult(
            decision="pass",
            mention_type="ticker",
            confidence=0.99,
            reason="明确 ticker 或 cashtag 命中，按高置信公司语境通过。",
            evidence=match_text,
            validator="local_rule",
            raw_response=json.dumps(
                {
                    "decision": "pass",
                    "mention_type": "ticker",
                    "confidence": 0.99,
                    "reason": "明确 ticker 或 cashtag 命中，按高置信公司语境通过。",
                    "evidence": match_text,
                    "validator": "local_rule",
                },
                ensure_ascii=False,
                sort_keys=True,
            ),
        )
    if candidate_type == "crypto_asset":
        if _crypto_context_allowed(candidate):
            return ValidationResult(
                decision="pass",
                mention_type="crypto_asset",
                confidence=0.98,
                reason="明确命中加密资产名称、符号或加密主题，按高置信加密资产语境通过。",
                evidence=match_text,
                validator="local_rule",
                raw_response=json.dumps(
                    {
                        "decision": "pass",
                        "mention_type": "crypto_asset",
                        "confidence": 0.98,
                        "reason": "明确命中加密资产名称、符号或加密主题，按高置信加密资产语境通过。",
                        "evidence": match_text,
                        "validator": "local_rule",
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ),
            )
        return None
    if candidate_type == "full_company_or_brand":
        return ValidationResult(
            decision="pass",
            mention_type="company",
            confidence=0.96,
            reason="完整公司名或多词品牌命中，按高置信公司语境通过。",
            evidence=match_text,
            validator="local_rule",
            raw_response=json.dumps(
                {
                    "decision": "pass",
                    "mention_type": "company",
                    "confidence": 0.96,
                    "reason": "完整公司名或多词品牌命中，按高置信公司语境通过。",
                    "evidence": match_text,
                    "validator": "local_rule",
                },
                ensure_ascii=False,
                sort_keys=True,
            ),
        )
    return None


def _crypto_context_allowed(candidate: dict[str, Any]) -> bool:
    match_text = (candidate.get("match_text") or "").strip()
    match_type = candidate.get("match_type") or ""
    ticker = (candidate.get("ticker") or "").upper()
    entity = (candidate.get("entity") or "").casefold()
    context = (candidate.get("context") or "").lower()
    normalized_match = " ".join(match_text.casefold().split())
    normalized_entity = " ".join(entity.split())
    if match_text.startswith("$"):
        return True
    if match_type == "crypto_alias" and normalized_match == normalized_entity:
        return True
    if ticker in {"CRYPTO", "STABLECOIN"}:
        return True
    return False


async def _call_deepseek(candidate: dict[str, Any], item: dict[str, Any]) -> ValidationResult:
    base_url = settings.translation_api_base_url or "https://api.deepseek.com"
    api_key = settings.deepseek_api_key or settings.translation_api_key
    model = settings.translation_model or "deepseek-v4-flash"
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You validate candidate company mentions for a Trump monitoring system. "
                    "Return strict JSON only. Decide whether match_text in the provided context "
                    "refers to the candidate company, brand, ticker, CEO, founder, crypto asset, crypto symbol, "
                    "or crypto policy topic. Reject if it is a person surname, family name, country, ordinary word, "
                    "unrelated ticker-like word, or unrelated phrase."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "candidate_entity": candidate["entity"],
                        "ticker": candidate.get("ticker"),
                        "match_text": candidate["match_text"],
                        "candidate_type": candidate["candidate_type"],
                        "match_type": candidate["match_type"],
                        "speaker": item.get("speaker") or item.get("author"),
                        "source": item.get("source"),
                        "context": candidate.get("context") or "",
                        "decision_schema": {
                            "decision": "pass | reject | needs_review",
                            "mention_type": (
                                "company | brand | ticker | ceo_or_founder | person_or_family | "
                                "crypto_asset | crypto_symbol | crypto_topic | country_or_place | "
                                "ordinary_word | unrelated | unknown"
                            ),
                            "is_company_context": "boolean",
                            "confidence": "0.0-1.0",
                            "reason": "short Chinese explanation",
                            "evidence": "short exact evidence excerpt",
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                base_url.rstrip("/") + "/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
    except Exception as exc:
        return ValidationResult(
            decision="needs_review",
            mention_type="validator_error",
            confidence=0,
            reason=f"Validator error: {sanitize_error(exc)}",
            evidence=candidate.get("context") or "",
        )

    decision = str(parsed.get("decision") or "needs_review").lower()
    if decision not in {"pass", "reject", "needs_review"}:
        decision = "needs_review"
    try:
        confidence = float(parsed.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0
    return ValidationResult(
        decision=decision,
        mention_type=str(parsed.get("mention_type") or "unknown"),
        confidence=max(0, min(confidence, 1)),
        reason=str(parsed.get("reason") or ""),
        evidence=str(parsed.get("evidence") or ""),
        raw_response=json.dumps(parsed, ensure_ascii=False, sort_keys=True),
    )


def _store_result(
    candidate_id: int, candidate: dict[str, Any], result: ValidationResult
) -> ValidationResult:
    storage.insert_signal_validation(
        {
            "candidate_id": candidate_id,
            "validator": result.validator,
            "decision": result.decision,
            "mention_type": result.mention_type,
            "confidence": result.confidence,
            "reason": result.reason,
            "evidence": result.evidence,
            "prompt_version": PROMPT_VERSION,
            "context_hash": candidate["context_hash"],
            "raw_response": result.raw_response,
        }
    )
    status = {
        "pass": "passed",
        "reject": "rejected",
        "needs_review": "needs_review",
    }.get(result.decision, "needs_review")
    storage.update_signal_candidate_status(candidate_id, status)
    return result

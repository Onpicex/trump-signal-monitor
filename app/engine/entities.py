from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import yaml

from app.config import settings


@dataclass(frozen=True)
class Entity:
    company: str
    ticker: str
    aliases: tuple[str, ...]
    ceos: tuple[str, ...]
    sector: str


class EntityMatcher:
    def __init__(self, entities: list[Entity], blacklist: list[dict[str, Any]] | None = None) -> None:
        self.entities = entities
        self.blacklist = blacklist or []

    @classmethod
    def from_yaml(cls, path: str | None = None) -> "EntityMatcher":
        entity_path = path or settings.entities_path
        with open(entity_path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        entities = []
        for item in data.get("entities", []):
            entities.append(
                Entity(
                    company=item["company"],
                    ticker=item["ticker"],
                    aliases=tuple(item.get("aliases", [])),
                    ceos=tuple(item.get("ceos", [])),
                    sector=item.get("sector", ""),
                )
            )
        return cls(entities)

    @cached_property
    def patterns(self) -> list[tuple[re.Pattern[str], Entity, str, str]]:
        patterns: list[tuple[re.Pattern[str], Entity, str, str]] = []
        for entity in self.entities:
            terms: list[tuple[str, str]] = [(entity.ticker, "ticker")]
            terms.extend((alias, "alias") for alias in entity.aliases)
            terms.extend((ceo, "ceo") for ceo in entity.ceos)
            seen: set[tuple[str, str]] = set()
            for term, match_type in terms:
                key = (term.lower(), match_type)
                if key in seen:
                    continue
                seen.add(key)
                pattern = self._term_pattern(term)
                patterns.append((pattern, entity, term, match_type))
        return patterns

    def find_mentions(self, text: str | None) -> list[dict[str, Any]]:
        if not text:
            return []
        found: dict[tuple[str, str, str], dict[str, Any]] = {}
        for pattern, entity, term, match_type in self.patterns:
            for match in pattern.finditer(text):
                key = (entity.company, entity.ticker, term.lower(), match_type)
                found[key] = {
                    "entity": entity.company,
                    "ticker": entity.ticker,
                    "match_text": match.group(0),
                    "match_type": match_type,
                }
        return [mention for mention in found.values() if not is_blacklisted_mention(mention, self.blacklist)]

    @staticmethod
    def _term_pattern(term: str) -> re.Pattern[str]:
        escaped = re.escape(term)
        if re.fullmatch(r"[A-Z]{1,5}", term):
            return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])")
        return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)


def _split_terms(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(term.strip() for term in value.split(",") if term.strip())


def is_blacklisted_mention(
    mention: dict[str, Any], blacklist: list[dict[str, Any]] | None = None
) -> bool:
    rows = blacklist if blacklist is not None else load_entity_blacklist()
    entity = _normalize(mention.get("entity"))
    ticker = _normalize_ticker(mention.get("ticker"))
    match_text = _normalize(mention.get("match_text"))
    for row in rows:
        row_ticker = _normalize_ticker(row.get("ticker"))
        if row_ticker and ticker and row_ticker == ticker:
            return True
        terms = [_normalize(row.get("entity"))]
        terms.extend(_normalize(term) for term in _split_terms(row.get("aliases")))
        if any(term and term in {entity, match_text} for term in terms):
            return True
    return False


def load_entity_blacklist() -> list[dict[str, Any]]:
    try:
        from app.storage.queries import active_entity_blacklist

        return active_entity_blacklist(limit=1000)
    except Exception:
        return []


def _normalize(value: str | None) -> str:
    return " ".join(str(value or "").lower().split())


def _normalize_ticker(value: str | None) -> str:
    return str(value or "").strip().upper()


def load_matcher() -> EntityMatcher:
    try:
        from app.storage.queries import managed_entities

        managed = []
        for item in managed_entities(limit=1000, status="active"):
            managed.append(
                Entity(
                    company=item["company"],
                    ticker=item.get("ticker") or "",
                    aliases=_split_terms(item.get("aliases")),
                    ceos=_split_terms(item.get("ceos")),
                    sector=item.get("sector") or "",
                )
            )
        return EntityMatcher(managed, load_entity_blacklist())
    except Exception:
        return EntityMatcher(EntityMatcher.from_yaml().entities, load_entity_blacklist())


matcher = load_matcher()

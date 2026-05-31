from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from typing import Any

import yaml

from app.config import settings


@dataclass(frozen=True)
class CryptoAsset:
    asset: str
    symbol: str
    aliases: tuple[str, ...]
    category: str


class CryptoAssetMatcher:
    def __init__(self, assets: list[CryptoAsset]) -> None:
        self.assets = assets

    @classmethod
    def from_yaml(cls, path: str | None = None) -> "CryptoAssetMatcher":
        asset_path = path or settings.crypto_assets_path
        with open(asset_path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        assets = []
        for item in data.get("assets", []):
            assets.append(
                CryptoAsset(
                    asset=item["asset"],
                    symbol=str(item.get("symbol", "")).upper(),
                    aliases=tuple(item.get("aliases", [])),
                    category=item.get("category", ""),
                )
            )
        return cls(assets)

    @cached_property
    def patterns(self) -> list[tuple[re.Pattern[str], CryptoAsset, str, str]]:
        patterns: list[tuple[re.Pattern[str], CryptoAsset, str, str]] = []
        for asset in self.assets:
            terms: list[tuple[str, str]] = []
            if asset.symbol:
                terms.append((asset.symbol, "crypto_symbol"))
            terms.extend((alias, "crypto_alias") for alias in asset.aliases)
            seen: set[tuple[str, str]] = set()
            for term, match_type in terms:
                key = (term.lower(), match_type)
                if key in seen:
                    continue
                seen.add(key)
                patterns.append((self._term_pattern(term), asset, term, match_type))
        return patterns

    def find_mentions(self, text: str | None) -> list[dict[str, Any]]:
        if not text:
            return []
        found: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for pattern, asset, term, match_type in self.patterns:
            for match in pattern.finditer(text):
                key = (asset.asset, asset.symbol, term.lower(), match_type)
                found[key] = {
                    "entity": asset.asset,
                    "ticker": asset.symbol,
                    "match_text": match.group(0),
                    "match_type": match_type,
                    "asset_class": "crypto",
                    "category": asset.category,
                    "is_crypto_symbol": match_type == "crypto_symbol",
                    "is_exact_asset_name": _normalize(match.group(0)) == _normalize(asset.asset),
                    "is_topic": asset.category.lower() == "crypto topic",
                }
        return _prefer_specific_assets(list(found.values()))

    @staticmethod
    def _term_pattern(term: str) -> re.Pattern[str]:
        escaped = re.escape(term)
        if re.fullmatch(r"[A-Z0-9]{2,10}", term):
            return re.compile(rf"(?<![A-Za-z0-9$])\$?{escaped}(?![A-Za-z0-9])")
        return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)


def _split_terms(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(term.strip() for term in value.split(",") if term.strip())


def _normalize(value: str | None) -> str:
    return " ".join(str(value or "").casefold().split())


def _prefer_specific_assets(mentions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    has_specific_asset = any(
        (mention.get("ticker") or "").upper() not in {"CRYPTO"}
        for mention in mentions
    )
    if not has_specific_asset:
        return mentions
    return [
        mention
        for mention in mentions
        if (mention.get("ticker") or "").upper() != "CRYPTO"
    ]


def load_crypto_matcher() -> CryptoAssetMatcher:
    try:
        from app.storage.queries import crypto_assets

        managed = []
        for item in crypto_assets(limit=1000, status="active"):
            managed.append(
                CryptoAsset(
                    asset=item["asset"],
                    symbol=item.get("symbol") or "",
                    aliases=_split_terms(item.get("aliases")),
                    category=item.get("category") or "",
                )
            )
        return CryptoAssetMatcher(managed)
    except Exception:
        return CryptoAssetMatcher.from_yaml()

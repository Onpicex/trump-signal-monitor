from __future__ import annotations

from app.engine.crypto_assets import CryptoAssetMatcher
from app.engine.entities import EntityMatcher
from app.storage.db import upsert_crypto_asset, upsert_managed_entity


def seed_managed_entities() -> None:
    for entity in EntityMatcher.from_yaml().entities:
        upsert_managed_entity(
            {
                "company": entity.company,
                "ticker": entity.ticker,
                "aliases": ", ".join(entity.aliases),
                "ceos": ", ".join(entity.ceos),
                "sector": entity.sector,
            }
        )


def seed_crypto_assets() -> None:
    for asset in CryptoAssetMatcher.from_yaml().assets:
        upsert_crypto_asset(
            {
                "asset": asset.asset,
                "symbol": asset.symbol,
                "aliases": ", ".join(asset.aliases),
                "category": asset.category,
            },
            overwrite_existing=False,
        )

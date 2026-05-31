from __future__ import annotations

import csv
import hashlib
from io import StringIO
from typing import Any

import httpx

from app.config import settings
from app.storage import db as storage
from app.storage import queries


class MarketDataCollector:
    name = "market_data"

    async def collect(self) -> list[dict[str, Any]]:
        targets = queries.market_target_tickers(limit=500)
        if not targets:
            return []
        items: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for target in targets:
                snapshot = await self._fetch_snapshot(client, target)
                if not snapshot:
                    continue
                _snapshot_id, created = storage.insert_market_snapshot(snapshot)
                if created and is_market_move(snapshot):
                    items.append(market_snapshot_to_raw_item(snapshot))
        return items

    async def _fetch_snapshot(
        self, client: httpx.AsyncClient, target: dict[str, Any]
    ) -> dict[str, Any] | None:
        provider = settings.market_data_provider.lower()
        if provider not in {"", "stooq"}:
            return None
        ticker = (target.get("ticker") or "").strip().upper()
        if not ticker:
            return None
        symbol = stooq_symbol(ticker)
        response = await client.get(
            settings.market_data_base_url,
            params={"s": symbol, "f": "sd2t2ohlcv", "h": "", "e": "csv"},
        )
        response.raise_for_status()
        return parse_stooq_csv(response.text, target)


def stooq_symbol(ticker: str) -> str:
    return f"{ticker.lower()}.us"


def parse_stooq_csv(text: str, target: dict[str, Any]) -> dict[str, Any] | None:
    rows = list(csv.DictReader(StringIO(text)))
    if not rows:
        return None
    row = rows[0]
    close = _float_value(row.get("Close"))
    open_price = _float_value(row.get("Open"))
    if close is None or open_price in {None, 0}:
        return None
    change_pct = ((close - open_price) / open_price) * 100
    ticker = (target.get("ticker") or "").strip().upper()
    return {
        "provider": "stooq",
        "symbol": row.get("Symbol") or stooq_symbol(ticker),
        "ticker": ticker,
        "entity": target.get("entity") or ticker,
        "price": close,
        "open_price": open_price,
        "high_price": _float_value(row.get("High")),
        "low_price": _float_value(row.get("Low")),
        "volume": _int_value(row.get("Volume")),
        "change_pct": change_pct,
        "market_date": row.get("Date"),
        "market_time": row.get("Time"),
        "raw": row,
    }


def is_market_move(snapshot: dict[str, Any]) -> bool:
    change_pct = abs(float(snapshot.get("change_pct") or 0))
    volume = int(snapshot.get("volume") or 0)
    return (
        change_pct >= settings.market_data_move_threshold_pct
        and volume >= settings.market_data_volume_threshold
    )


def market_snapshot_to_raw_item(snapshot: dict[str, Any]) -> dict[str, Any]:
    direction = "up" if float(snapshot.get("change_pct") or 0) >= 0 else "down"
    ticker = snapshot["ticker"]
    entity = snapshot.get("entity") or ticker
    change_pct = float(snapshot.get("change_pct") or 0)
    source_id = hashlib.sha256(
        ":".join(
            [
                str(snapshot.get("provider")),
                str(snapshot.get("symbol")),
                str(snapshot.get("market_date")),
                str(snapshot.get("market_time")),
            ]
        ).encode("utf-8")
    ).hexdigest()[:24]
    title = f"Market move: {ticker} {change_pct:+.2f}% intraday"
    text = (
        f"{entity} ({ticker}) moved {direction} {change_pct:+.2f}% intraday. "
        f"Open {snapshot.get('open_price')}, close {snapshot.get('price')}, "
        f"high {snapshot.get('high_price')}, low {snapshot.get('low_price')}, "
        f"volume {snapshot.get('volume')}. "
        "This is an auxiliary market-data signal only."
    )
    return {
        "source": "market_data",
        "source_id": source_id,
        "title": title,
        "url": None,
        "author": "Market data",
        "speaker": None,
        "text": text,
        "published_at": f"{snapshot.get('market_date')}T{snapshot.get('market_time')}",
        "raw": snapshot,
    }


def _float_value(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int_value(value: Any) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None

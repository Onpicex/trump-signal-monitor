from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable

from app.config import settings
from app.sanitization import sanitize_error


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def utc_datetime_minus(days: int) -> str:
    from datetime import timedelta

    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def dict_factory(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    return {col[0]: row[idx] for idx, col in enumerate(cursor.description)}


def get_connection() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(settings.database_path), exist_ok=True)
    conn = sqlite3.connect(settings.database_path)
    conn.row_factory = dict_factory
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db() -> Iterable[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS collector_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                collector_name TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                duration_ms INTEGER,
                items_found INTEGER DEFAULT 0,
                items_created INTEGER DEFAULT 0,
                error_message TEXT
            );

            CREATE TABLE IF NOT EXISTS raw_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                source_id TEXT NOT NULL,
                title TEXT,
                url TEXT,
                author TEXT,
                speaker TEXT,
                text TEXT,
                published_at TEXT,
                collected_at TEXT NOT NULL,
                raw_json TEXT,
                processing_status TEXT NOT NULL DEFAULT 'new',
                UNIQUE(source, source_id)
            );

            CREATE TABLE IF NOT EXISTS entity_mentions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_item_id INTEGER NOT NULL,
                entity TEXT NOT NULL,
                ticker TEXT,
                match_text TEXT NOT NULL,
                match_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(raw_item_id) REFERENCES raw_items(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS watchlist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity TEXT NOT NULL,
                ticker TEXT,
                reason TEXT NOT NULL,
                source TEXT NOT NULL,
                source_url TEXT,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                UNIQUE(entity, ticker)
            );

            CREATE TABLE IF NOT EXISTS managed_entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company TEXT NOT NULL,
                ticker TEXT,
                aliases TEXT,
                ceos TEXT,
                sector TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(company, ticker)
            );

            CREATE TABLE IF NOT EXISTS crypto_assets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                asset TEXT NOT NULL,
                symbol TEXT,
                aliases TEXT,
                category TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(asset, symbol)
            );

            CREATE TABLE IF NOT EXISTS entity_blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity TEXT NOT NULL,
                ticker TEXT,
                aliases TEXT,
                reason TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(entity, ticker)
            );

            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_item_id INTEGER NOT NULL,
                level TEXT NOT NULL,
                entity TEXT NOT NULL,
                ticker TEXT,
                speaker TEXT,
                quote TEXT,
                source TEXT NOT NULL,
                source_url TEXT,
                published_at TEXT,
                created_at TEXT NOT NULL,
                verification_status TEXT NOT NULL,
                is_trump_personal_signal INTEGER NOT NULL,
                rule_reason TEXT NOT NULL,
                auxiliary_context TEXT,
                telegram_status TEXT NOT NULL DEFAULT 'not_sent',
                UNIQUE(raw_item_id, level, entity, ticker),
                FOREIGN KEY(raw_item_id) REFERENCES raw_items(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER NOT NULL,
                channel TEXT NOT NULL,
                recipient TEXT,
                message_preview TEXT,
                status TEXT NOT NULL,
                sent_at TEXT,
                error_message TEXT,
                retry_count INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS evidence_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_item_id INTEGER,
                signal_id INTEGER,
                source_url TEXT,
                snapshot_type TEXT NOT NULL,
                path TEXT,
                content TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(raw_item_id) REFERENCES raw_items(id) ON DELETE CASCADE,
                FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS market_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                symbol TEXT NOT NULL,
                ticker TEXT NOT NULL,
                entity TEXT,
                price REAL,
                open_price REAL,
                high_price REAL,
                low_price REAL,
                volume INTEGER,
                change_pct REAL,
                market_date TEXT,
                market_time TEXT,
                fetched_at TEXT NOT NULL,
                raw_json TEXT,
                UNIQUE(provider, symbol, market_date, market_time)
            );

            CREATE TABLE IF NOT EXISTS system_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                notification_type TEXT NOT NULL,
                dedupe_key TEXT NOT NULL UNIQUE,
                channel TEXT NOT NULL,
                recipient TEXT,
                message_preview TEXT,
                status TEXT NOT NULL,
                sent_at TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS discovery_candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_item_id INTEGER,
                entity TEXT,
                ticker TEXT,
                match_text TEXT,
                match_type TEXT,
                source TEXT,
                source_url TEXT,
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                text_preview TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(raw_item_id) REFERENCES raw_items(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS signal_candidates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                raw_item_id INTEGER NOT NULL,
                entity TEXT NOT NULL,
                ticker TEXT,
                match_text TEXT NOT NULL,
                match_type TEXT NOT NULL,
                candidate_type TEXT NOT NULL,
                context TEXT,
                context_hash TEXT NOT NULL,
                source TEXT NOT NULL,
                speaker TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                signal_id INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(raw_item_id, entity, ticker, match_text, match_type, context_hash),
                FOREIGN KEY(raw_item_id) REFERENCES raw_items(id) ON DELETE CASCADE,
                FOREIGN KEY(signal_id) REFERENCES signals(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS signal_validations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER NOT NULL,
                validator TEXT NOT NULL,
                decision TEXT NOT NULL,
                mention_type TEXT,
                confidence REAL,
                reason TEXT,
                evidence TEXT,
                prompt_version TEXT NOT NULL,
                context_hash TEXT NOT NULL,
                raw_response TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(candidate_id, validator, prompt_version, context_hash),
                FOREIGN KEY(candidate_id) REFERENCES signal_candidates(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_signal_candidates_cache
            ON signal_candidates(entity, ticker, match_text, match_type, context_hash);

            CREATE INDEX IF NOT EXISTS idx_signal_candidates_signal
            ON signal_candidates(signal_id);

            CREATE INDEX IF NOT EXISTS idx_signal_validations_cache
            ON signal_validations(validator, prompt_version, context_hash, candidate_id);

            CREATE INDEX IF NOT EXISTS idx_evidence_snapshots_raw_item
            ON evidence_snapshots(raw_item_id, snapshot_type);

            CREATE INDEX IF NOT EXISTS idx_evidence_snapshots_signal
            ON evidence_snapshots(signal_id, snapshot_type);

            CREATE INDEX IF NOT EXISTS idx_system_notifications_type
            ON system_notifications(notification_type, status, created_at);

            CREATE INDEX IF NOT EXISTS idx_market_snapshots_ticker
            ON market_snapshots(ticker, fetched_at);

            CREATE INDEX IF NOT EXISTS idx_crypto_assets_status
            ON crypto_assets(status, symbol);
            """
        )


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def insert_collector_run(
    collector_name: str,
    status: str,
    started_at: str,
    finished_at: str | None = None,
    duration_ms: int | None = None,
    items_found: int = 0,
    items_created: int = 0,
    error_message: str | None = None,
) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO collector_runs (
                collector_name, status, started_at, finished_at, duration_ms,
                items_found, items_created, error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                collector_name,
                status,
                started_at,
                finished_at,
                duration_ms,
                items_found,
                items_created,
                sanitize_error(error_message),
            ),
        )


def upsert_raw_item(item: dict[str, Any]) -> tuple[int, bool]:
    now = utc_now()
    raw_json = json_dumps(item.get("raw", {}))
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM raw_items WHERE source = ? AND source_id = ?",
            (item["source"], item["source_id"]),
        ).fetchone()
        if existing:
            return int(existing["id"]), False
        cursor = conn.execute(
            """
            INSERT INTO raw_items (
                source, source_id, title, url, author, speaker, text,
                published_at, collected_at, raw_json, processing_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new')
            """,
            (
                item["source"],
                item["source_id"],
                item.get("title"),
                item.get("url"),
                item.get("author"),
                item.get("speaker"),
                item.get("text"),
                item.get("published_at"),
                now,
                raw_json,
            ),
        )
        raw_item_id = int(cursor.lastrowid)
        _insert_raw_item_snapshots(conn, raw_item_id, item, now)
        return raw_item_id, True


def replace_mentions(raw_item_id: int, mentions: list[dict[str, Any]]) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute("DELETE FROM entity_mentions WHERE raw_item_id = ?", (raw_item_id,))
        for mention in mentions:
            conn.execute(
                """
                INSERT INTO entity_mentions (
                    raw_item_id, entity, ticker, match_text, match_type, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    raw_item_id,
                    mention["entity"],
                    mention.get("ticker"),
                    mention["match_text"],
                    mention["match_type"],
                    now,
                ),
            )


def add_mentions(raw_item_id: int, mentions: list[dict[str, Any]]) -> None:
    now = utc_now()
    with db() as conn:
        for mention in mentions:
            existing = conn.execute(
                """
                SELECT id
                FROM entity_mentions
                WHERE raw_item_id = ?
                AND entity = ?
                AND COALESCE(ticker, '') = COALESCE(?, '')
                AND match_text = ?
                AND match_type = ?
                """,
                (
                    raw_item_id,
                    mention["entity"],
                    mention.get("ticker"),
                    mention["match_text"],
                    mention["match_type"],
                ),
            ).fetchone()
            if existing:
                continue
            conn.execute(
                """
                INSERT INTO entity_mentions (
                    raw_item_id, entity, ticker, match_text, match_type, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    raw_item_id,
                    mention["entity"],
                    mention.get("ticker"),
                    mention["match_text"],
                    mention["match_type"],
                    now,
                ),
            )


def upsert_watchlist(
    entity: str,
    ticker: str | None,
    reason: str,
    source: str,
    source_url: str | None,
) -> None:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM watchlist WHERE entity = ? AND COALESCE(ticker, '') = COALESCE(?, '')",
            (entity, ticker),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE watchlist
                SET last_seen_at = ?, reason = ?, source = ?, source_url = ?
                WHERE id = ?
                """,
                (now, reason, source, source_url, existing["id"]),
            )
            return
        conn.execute(
            """
            INSERT INTO watchlist (
                entity, ticker, reason, source, source_url, first_seen_at, last_seen_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (entity, ticker, reason, source, source_url, now, now),
        )


def create_signal(signal: dict[str, Any]) -> int | None:
    now = utc_now()
    with db() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO signals (
                    raw_item_id, level, entity, ticker, speaker, quote, source,
                    source_url, published_at, created_at, verification_status,
                    is_trump_personal_signal, rule_reason, auxiliary_context
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal["raw_item_id"],
                    signal["level"],
                    signal["entity"],
                    signal.get("ticker"),
                    signal.get("speaker"),
                    signal.get("quote"),
                    signal["source"],
                    signal.get("source_url"),
                    signal.get("published_at"),
                    now,
                    signal["verification_status"],
                    1 if signal.get("is_trump_personal_signal") else 0,
                    signal["rule_reason"],
                    json_dumps(signal.get("auxiliary_context", [])),
                ),
            )
        except sqlite3.IntegrityError:
            return None
        signal_id = int(cursor.lastrowid)
        _insert_signal_snapshots(conn, signal_id, signal, now)
        return signal_id


def update_signal(signal_id: int, values: dict[str, Any]) -> None:
    allowed = {
        "level",
        "entity",
        "ticker",
        "speaker",
        "quote",
        "source",
        "source_url",
        "published_at",
        "verification_status",
        "is_trump_personal_signal",
        "rule_reason",
        "auxiliary_context",
        "telegram_status",
    }
    assignments = []
    params: list[Any] = []
    for key, value in values.items():
        if key not in allowed:
            continue
        assignments.append(f"{key} = ?")
        if key == "is_trump_personal_signal":
            params.append(1 if value else 0)
        elif key == "auxiliary_context":
            params.append(json_dumps(value))
        else:
            params.append(value)
    if not assignments:
        return
    params.append(signal_id)
    with db() as conn:
        conn.execute(
            f"UPDATE signals SET {', '.join(assignments)} WHERE id = ?",
            tuple(params),
        )


def find_signal_id(
    raw_item_id: int, level: str, entity: str, ticker: str | None
) -> int | None:
    with db() as conn:
        row = conn.execute(
            """
            SELECT id
            FROM signals
            WHERE raw_item_id = ?
            AND level = ?
            AND entity = ?
            AND COALESCE(ticker, '') = COALESCE(?, '')
            """,
            (raw_item_id, level, entity, ticker),
        ).fetchone()
        return int(row["id"]) if row else None


def mark_raw_item_processed(raw_item_id: int, status: str = "processed") -> None:
    with db() as conn:
        conn.execute(
            "UPDATE raw_items SET processing_status = ? WHERE id = ?",
            (status, raw_item_id),
        )


def raw_item_processing_status(raw_item_id: int) -> str | None:
    with db() as conn:
        row = conn.execute(
            "SELECT processing_status FROM raw_items WHERE id = ?",
            (raw_item_id,),
        ).fetchone()
        return row["processing_status"] if row else None


def update_signal_telegram_status(signal_id: int, status: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE signals SET telegram_status = ? WHERE id = ?",
            (status, signal_id),
        )


def upsert_signal_candidate(candidate: dict[str, Any]) -> int:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            """
            SELECT id
            FROM signal_candidates
            WHERE raw_item_id = ?
            AND entity = ?
            AND COALESCE(ticker, '') = COALESCE(?, '')
            AND match_text = ?
            AND match_type = ?
            AND context_hash = ?
            """,
            (
                candidate["raw_item_id"],
                candidate["entity"],
                candidate.get("ticker"),
                candidate["match_text"],
                candidate["match_type"],
                candidate["context_hash"],
            ),
        ).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE signal_candidates
                SET candidate_type = ?, context = ?, source = ?, speaker = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    candidate["candidate_type"],
                    candidate.get("context"),
                    candidate["source"],
                    candidate.get("speaker"),
                    now,
                    existing["id"],
                ),
            )
            return int(existing["id"])
        cursor = conn.execute(
            """
            INSERT INTO signal_candidates (
                raw_item_id, entity, ticker, match_text, match_type, candidate_type,
                context, context_hash, source, speaker, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                candidate["raw_item_id"],
                candidate["entity"],
                candidate.get("ticker"),
                candidate["match_text"],
                candidate["match_type"],
                candidate["candidate_type"],
                candidate.get("context"),
                candidate["context_hash"],
                candidate["source"],
                candidate.get("speaker"),
                candidate.get("status", "pending"),
                now,
                now,
            ),
        )
        return int(cursor.lastrowid)


def update_signal_candidate_status(
    candidate_id: int, status: str, signal_id: int | None = None
) -> None:
    with db() as conn:
        conn.execute(
            """
            UPDATE signal_candidates
            SET status = ?, signal_id = COALESCE(?, signal_id), updated_at = ?
            WHERE id = ?
            """,
            (status, signal_id, utc_now(), candidate_id),
        )


def insert_signal_validation(validation: dict[str, Any]) -> int:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            """
            SELECT id
            FROM signal_validations
            WHERE candidate_id = ?
            AND validator = ?
            AND prompt_version = ?
            AND context_hash = ?
            """,
            (
                validation["candidate_id"],
                validation["validator"],
                validation["prompt_version"],
                validation["context_hash"],
            ),
        ).fetchone()
        values = (
            validation["decision"],
            validation.get("mention_type"),
            validation.get("confidence"),
            validation.get("reason"),
            validation.get("evidence"),
            validation.get("raw_response"),
        )
        if existing:
            conn.execute(
                """
                UPDATE signal_validations
                SET decision = ?, mention_type = ?, confidence = ?, reason = ?,
                    evidence = ?, raw_response = ?, created_at = ?
                WHERE id = ?
                """,
                (*values, now, existing["id"]),
            )
            return int(existing["id"])
        cursor = conn.execute(
            """
            INSERT INTO signal_validations (
                candidate_id, validator, decision, mention_type, confidence,
                reason, evidence, prompt_version, context_hash, raw_response, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                validation["candidate_id"],
                validation["validator"],
                validation["decision"],
                validation.get("mention_type"),
                validation.get("confidence"),
                validation.get("reason"),
                validation.get("evidence"),
                validation["prompt_version"],
                validation["context_hash"],
                validation.get("raw_response"),
                now,
            ),
        )
        return int(cursor.lastrowid)


def validation_for_context(
    candidate_id: int, validator: str, prompt_version: str, context_hash: str
) -> dict[str, Any] | None:
    with db() as conn:
        return conn.execute(
            """
            SELECT *
            FROM signal_validations
            WHERE candidate_id = ?
            AND validator = ?
            AND prompt_version = ?
            AND context_hash = ?
            """,
            (candidate_id, validator, prompt_version, context_hash),
        ).fetchone()


def validation_for_candidate(
    candidate: dict[str, Any], validator: str, prompt_version: str
) -> dict[str, Any] | None:
    with db() as conn:
        return conn.execute(
            """
            SELECT signal_validations.*, signal_candidates.id AS cached_candidate_id
            FROM signal_validations
            JOIN signal_candidates ON signal_candidates.id = signal_validations.candidate_id
            WHERE signal_validations.validator = ?
            AND signal_validations.prompt_version = ?
            AND signal_validations.context_hash = ?
            AND signal_candidates.entity = ?
            AND COALESCE(signal_candidates.ticker, '') = COALESCE(?, '')
            AND LOWER(signal_candidates.match_text) = LOWER(?)
            AND signal_candidates.match_type = ?
            ORDER BY signal_validations.id DESC
            LIMIT 1
            """,
            (
                validator,
                prompt_version,
                candidate["context_hash"],
                candidate["entity"],
                candidate.get("ticker"),
                candidate["match_text"],
                candidate["match_type"],
            ),
        ).fetchone()


def insert_alert(alert: dict[str, Any]) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO alerts (
                signal_id, channel, recipient, message_preview, status,
                sent_at, error_message, retry_count
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                alert["signal_id"],
                alert["channel"],
                alert.get("recipient"),
                alert.get("message_preview"),
                alert["status"],
                alert.get("sent_at"),
                sanitize_error(alert.get("error_message")),
                alert.get("retry_count", 0),
            ),
        )


def insert_system_notification(notification: dict[str, Any]) -> int:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM system_notifications WHERE dedupe_key = ?",
            (notification["dedupe_key"],),
        ).fetchone()
        values = (
            notification["notification_type"],
            notification["dedupe_key"],
            notification.get("channel", "telegram"),
            notification.get("recipient"),
            notification.get("message_preview"),
            notification["status"],
            notification.get("sent_at"),
            sanitize_error(notification.get("error_message")),
            now,
        )
        if existing:
            conn.execute(
                """
                UPDATE system_notifications
                SET notification_type = ?, dedupe_key = ?, channel = ?, recipient = ?,
                    message_preview = ?, status = ?, sent_at = ?, error_message = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                values + (existing["id"],),
            )
            return int(existing["id"])
        cursor = conn.execute(
            """
            INSERT INTO system_notifications (
                notification_type, dedupe_key, channel, recipient, message_preview,
                status, sent_at, error_message, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            values[:8] + (now, now),
        )
        return int(cursor.lastrowid)


def system_notification_by_dedupe_key(dedupe_key: str) -> dict[str, Any] | None:
    with db() as conn:
        return conn.execute(
            "SELECT * FROM system_notifications WHERE dedupe_key = ?",
            (dedupe_key,),
        ).fetchone()


def insert_market_snapshot(snapshot: dict[str, Any]) -> tuple[int, bool]:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            """
            SELECT id
            FROM market_snapshots
            WHERE provider = ?
            AND symbol = ?
            AND COALESCE(market_date, '') = COALESCE(?, '')
            AND COALESCE(market_time, '') = COALESCE(?, '')
            """,
            (
                snapshot["provider"],
                snapshot["symbol"],
                snapshot.get("market_date"),
                snapshot.get("market_time"),
            ),
        ).fetchone()
        if existing:
            return int(existing["id"]), False
        cursor = conn.execute(
            """
            INSERT INTO market_snapshots (
                provider, symbol, ticker, entity, price, open_price, high_price,
                low_price, volume, change_pct, market_date, market_time,
                fetched_at, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot["provider"],
                snapshot["symbol"],
                snapshot["ticker"],
                snapshot.get("entity"),
                snapshot.get("price"),
                snapshot.get("open_price"),
                snapshot.get("high_price"),
                snapshot.get("low_price"),
                snapshot.get("volume"),
                snapshot.get("change_pct"),
                snapshot.get("market_date"),
                snapshot.get("market_time"),
                now,
                json_dumps(snapshot.get("raw", {})),
            ),
        )
        return int(cursor.lastrowid), True


def insert_discovery_candidate(candidate: dict[str, Any]) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            """
            INSERT INTO discovery_candidates (
                raw_item_id, entity, ticker, match_text, match_type, source,
                source_url, status, reason, text_preview, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                candidate.get("raw_item_id"),
                candidate.get("entity"),
                candidate.get("ticker"),
                candidate.get("match_text"),
                candidate.get("match_type"),
                candidate.get("source"),
                candidate.get("source_url"),
                candidate["status"],
                candidate["reason"],
                candidate.get("text_preview"),
                now,
            ),
        )


def upsert_managed_entity(entity: dict[str, Any]) -> int:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM managed_entities WHERE company = ? AND COALESCE(ticker, '') = COALESCE(?, '')",
            (entity["company"], entity.get("ticker")),
        ).fetchone()
        if existing:
            values = (
                entity["company"],
                entity.get("ticker"),
                entity.get("aliases", ""),
                entity.get("ceos", ""),
                entity.get("sector", ""),
                now,
            )
            conn.execute(
                """
                UPDATE managed_entities
                SET company = ?, ticker = ?, aliases = ?, ceos = ?, sector = ?, updated_at = ?
                WHERE id = ?
                """,
                values + (existing["id"],),
            )
            return int(existing["id"])
        values = (
            entity["company"],
            entity.get("ticker"),
            entity.get("aliases", ""),
            entity.get("ceos", ""),
            entity.get("sector", ""),
            entity.get("status", "active"),
            now,
        )
        cursor = conn.execute(
            """
            INSERT INTO managed_entities (
                company, ticker, aliases, ceos, sector, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            values[:6] + (now, now),
        )
        return int(cursor.lastrowid)


def update_managed_entity(entity_id: int, entity: dict[str, Any]) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            """
            UPDATE managed_entities
            SET company = ?, ticker = ?, aliases = ?, ceos = ?, sector = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                entity["company"],
                entity.get("ticker"),
                entity.get("aliases", ""),
                entity.get("ceos", ""),
                entity.get("sector", ""),
                entity.get("status", "active"),
                now,
                entity_id,
            ),
        )


def set_managed_entity_status(entity_id: int, status: str) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            "UPDATE managed_entities SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, entity_id),
        )


def upsert_crypto_asset(asset: dict[str, Any], *, overwrite_existing: bool = True) -> int:
    now = utc_now()
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM crypto_assets WHERE asset = ? AND COALESCE(symbol, '') = COALESCE(?, '')",
            (asset["asset"], asset.get("symbol")),
        ).fetchone()
        if existing:
            if not overwrite_existing:
                return int(existing["id"])
            values = (
                asset["asset"],
                asset.get("symbol"),
                asset.get("aliases", ""),
                asset.get("category", ""),
                now,
            )
            conn.execute(
                """
                UPDATE crypto_assets
                SET asset = ?, symbol = ?, aliases = ?, category = ?, updated_at = ?
                WHERE id = ?
                """,
                values + (existing["id"],),
            )
            return int(existing["id"])
        values = (
            asset["asset"],
            asset.get("symbol"),
            asset.get("aliases", ""),
            asset.get("category", ""),
            asset.get("status", "active"),
            now,
        )
        cursor = conn.execute(
            """
            INSERT INTO crypto_assets (
                asset, symbol, aliases, category, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            values[:5] + (now, now),
        )
        return int(cursor.lastrowid)


def update_crypto_asset(asset_id: int, asset: dict[str, Any]) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            """
            UPDATE crypto_assets
            SET asset = ?, symbol = ?, aliases = ?, category = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                asset["asset"],
                asset.get("symbol"),
                asset.get("aliases", ""),
                asset.get("category", ""),
                asset.get("status", "active"),
                now,
                asset_id,
            ),
        )


def set_crypto_asset_status(asset_id: int, status: str) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            "UPDATE crypto_assets SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, asset_id),
        )


def upsert_entity_blacklist_item(item: dict[str, Any]) -> int:
    now = utc_now()
    entity = item["entity"]
    ticker = item.get("ticker") or None
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM entity_blacklist WHERE entity = ? AND COALESCE(ticker, '') = COALESCE(?, '')",
            (entity, ticker),
        ).fetchone()
        values = (
            entity,
            ticker,
            item.get("aliases", ""),
            item.get("reason", ""),
            item.get("status", "active"),
            now,
        )
        if existing:
            conn.execute(
                """
                UPDATE entity_blacklist
                SET entity = ?, ticker = ?, aliases = ?, reason = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                values + (existing["id"],),
            )
            return int(existing["id"])
        cursor = conn.execute(
            """
            INSERT INTO entity_blacklist (
                entity, ticker, aliases, reason, status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            values[:5] + (now, now),
        )
        return int(cursor.lastrowid)


def update_entity_blacklist_item(item_id: int, item: dict[str, Any]) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            """
            UPDATE entity_blacklist
            SET entity = ?, ticker = ?, aliases = ?, reason = ?, status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                item["entity"],
                item.get("ticker") or None,
                item.get("aliases", ""),
                item.get("reason", ""),
                item.get("status", "active"),
                now,
                item_id,
            ),
        )


def set_entity_blacklist_status(item_id: int, status: str) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            "UPDATE entity_blacklist SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, item_id),
        )


def set_watchlist_status(watchlist_id: int, status: str) -> None:
    now = utc_now()
    with db() as conn:
        conn.execute(
            "UPDATE watchlist SET status = ?, last_seen_at = ? WHERE id = ?",
            (status, now, watchlist_id),
        )


def backfill_evidence_snapshots(limit: int = 5000) -> dict[str, int]:
    created = 0
    with db() as conn:
        raw_items = conn.execute(
            "SELECT * FROM raw_items ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        for item in raw_items:
            before = _snapshot_count(conn)
            _insert_raw_item_snapshots(conn, int(item["id"]), item, utc_now())
            created += _snapshot_count(conn) - before

        signals = conn.execute(
            "SELECT * FROM signals ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        for signal in signals:
            before = _snapshot_count(conn)
            _insert_signal_snapshots(conn, int(signal["id"]), signal, utc_now())
            created += _snapshot_count(conn) - before
    return {"created": created}


def _snapshot_count(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) AS count FROM evidence_snapshots").fetchone()
    return int(row["count"] if row else 0)


def _insert_raw_item_snapshots(
    conn: sqlite3.Connection, raw_item_id: int, item: dict[str, Any], now: str
) -> None:
    source_url = item.get("url")
    text_content = json_dumps(
        {
            "source": item.get("source"),
            "source_id": item.get("source_id"),
            "title": item.get("title"),
            "url": source_url,
            "author": item.get("author"),
            "speaker": item.get("speaker"),
            "published_at": item.get("published_at"),
            "text": item.get("text"),
        }
    )
    raw_content = item.get("raw_json") or json_dumps(item.get("raw", {}))
    _insert_evidence_snapshot(
        conn,
        raw_item_id=raw_item_id,
        signal_id=None,
        source_url=source_url,
        snapshot_type="raw_text",
        content=text_content,
        now=now,
    )
    _insert_evidence_snapshot(
        conn,
        raw_item_id=raw_item_id,
        signal_id=None,
        source_url=source_url,
        snapshot_type="raw_json",
        content=raw_content,
        now=now,
    )


def _insert_signal_snapshots(
    conn: sqlite3.Connection, signal_id: int, signal: dict[str, Any], now: str
) -> None:
    content = json_dumps(
        {
            "level": signal.get("level"),
            "entity": signal.get("entity"),
            "ticker": signal.get("ticker"),
            "speaker": signal.get("speaker"),
            "quote": signal.get("quote"),
            "source": signal.get("source"),
            "source_url": signal.get("source_url"),
            "published_at": signal.get("published_at"),
            "verification_status": signal.get("verification_status"),
            "is_trump_personal_signal": bool(signal.get("is_trump_personal_signal")),
            "rule_reason": signal.get("rule_reason"),
            "auxiliary_context": signal.get("auxiliary_context"),
        }
    )
    _insert_evidence_snapshot(
        conn,
        raw_item_id=signal.get("raw_item_id"),
        signal_id=signal_id,
        source_url=signal.get("source_url"),
        snapshot_type="signal_detail",
        content=content,
        now=now,
    )


def _insert_evidence_snapshot(
    conn: sqlite3.Connection,
    *,
    raw_item_id: int | None,
    signal_id: int | None,
    source_url: str | None,
    snapshot_type: str,
    content: str | None,
    now: str,
) -> None:
    if not content:
        return
    existing = conn.execute(
        """
        SELECT id
        FROM evidence_snapshots
        WHERE COALESCE(raw_item_id, 0) = COALESCE(?, 0)
        AND COALESCE(signal_id, 0) = COALESCE(?, 0)
        AND snapshot_type = ?
        LIMIT 1
        """,
        (raw_item_id, signal_id, snapshot_type),
    ).fetchone()
    if existing:
        return
    conn.execute(
        """
        INSERT INTO evidence_snapshots (
            raw_item_id, signal_id, source_url, snapshot_type, content, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (raw_item_id, signal_id, source_url, snapshot_type, content, now),
    )

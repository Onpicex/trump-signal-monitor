from __future__ import annotations

import os
from typing import Any

from app.storage.db import db
from app.config import settings


def fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with db() as conn:
        return conn.execute(query, params).fetchone()


def fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with db() as conn:
        return list(conn.execute(query, params).fetchall())


def dashboard_stats() -> dict[str, Any]:
    with db() as conn:
        context_case = _context_validation_case("signals")
        stats = {
            "raw_items": conn.execute("SELECT COUNT(*) AS count FROM raw_items").fetchone()["count"],
            "signals": conn.execute("SELECT COUNT(*) AS count FROM signals").fetchone()["count"],
            "formal_signals": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE is_trump_personal_signal = 1
                AND (
                    (
                        rule_reason NOT LIKE '%newly discovered listed company%'
                        AND rule_reason NOT LIKE '%monitored crypto asset%'
                    )
                    OR {context_case} = 'context_validated'
                )
                """
            ).fetchone()["count"],
            "discovery_signals": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE rule_reason LIKE '%newly discovered listed company%'
                AND {context_case} = 'context_validated'
                """
            ).fetchone()["count"],
            "crypto_signals": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE rule_reason LIKE '%monitored crypto asset%'
                AND {context_case} = 'context_validated'
                """
            ).fetchone()["count"],
            "watchlist": conn.execute(
                "SELECT COUNT(*) AS count FROM watchlist WHERE status = 'active'"
            ).fetchone()["count"],
            "alerts_sent": conn.execute(
                "SELECT COUNT(*) AS count FROM alerts WHERE status = 'sent'"
            ).fetchone()["count"],
            "market_snapshots": conn.execute(
                "SELECT COUNT(*) AS count FROM market_snapshots"
            ).fetchone()["count"],
            "market_signals": conn.execute(
                "SELECT COUNT(*) AS count FROM signals WHERE source = 'market_data'"
            ).fetchone()["count"],
            "collector_errors": conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM collector_runs cr
                JOIN (
                    SELECT collector_name, MAX(id) AS max_id
                    FROM collector_runs
                    GROUP BY collector_name
                ) latest ON latest.max_id = cr.id
                WHERE cr.status = 'failed'
                """
            ).fetchone()["count"],
        }
    return stats


def collector_status() -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT cr.*
        FROM collector_runs cr
        JOIN (
            SELECT collector_name, MAX(id) AS max_id
            FROM collector_runs
            GROUP BY collector_name
        ) latest ON latest.max_id = cr.id
        ORDER BY cr.collector_name
        """
    )


def _like(value: str) -> str:
    return f"%{value.strip()}%"


def _context_validation_case(alias: str = "signals") -> str:
    return f"""
        CASE
            WHEN {alias}.rule_reason LIKE '%monitored crypto asset%'
            AND {alias}.verification_status = 'context_validated' THEN 'context_validated'
            WHEN {alias}.rule_reason LIKE '%monitored crypto asset%'
            AND {alias}.verification_status = 'context_rejected' THEN 'context_rejected'
            WHEN {alias}.rule_reason LIKE '%monitored crypto asset%'
            AND EXISTS (
                SELECT 1 FROM signal_candidates sc
                WHERE sc.signal_id = {alias}.id
                AND sc.status = 'passed'
            ) THEN 'context_validated'
            WHEN {alias}.rule_reason LIKE '%monitored crypto asset%'
            AND EXISTS (
                SELECT 1 FROM signal_candidates sc
                WHERE sc.raw_item_id = {alias}.raw_item_id
                AND sc.entity = {alias}.entity
                AND COALESCE(sc.ticker, '') = COALESCE({alias}.ticker, '')
                AND sc.status = 'rejected'
            ) THEN 'context_rejected'
            WHEN {alias}.rule_reason LIKE '%monitored crypto asset%'
            AND EXISTS (
                SELECT 1 FROM signal_candidates sc
                WHERE sc.raw_item_id = {alias}.raw_item_id
                AND sc.entity = {alias}.entity
                AND COALESCE(sc.ticker, '') = COALESCE({alias}.ticker, '')
                AND sc.status = 'needs_review'
            ) THEN 'needs_review'
            WHEN {alias}.rule_reason LIKE '%newly discovered listed company%'
            AND {alias}.verification_status = 'context_validated' THEN 'context_validated'
            WHEN {alias}.rule_reason LIKE '%newly discovered listed company%'
            AND {alias}.verification_status = 'context_rejected' THEN 'context_rejected'
            WHEN {alias}.rule_reason LIKE '%newly discovered listed company%'
            AND EXISTS (
                SELECT 1 FROM signal_candidates sc
                WHERE sc.signal_id = {alias}.id
                AND sc.status = 'passed'
            ) THEN 'context_validated'
            WHEN {alias}.rule_reason LIKE '%newly discovered listed company%'
            AND EXISTS (
                SELECT 1 FROM signal_candidates sc
                WHERE sc.raw_item_id = {alias}.raw_item_id
                AND sc.entity = {alias}.entity
                AND COALESCE(sc.ticker, '') = COALESCE({alias}.ticker, '')
                AND sc.status = 'rejected'
            ) THEN 'context_rejected'
            WHEN {alias}.rule_reason LIKE '%newly discovered listed company%'
            AND EXISTS (
                SELECT 1 FROM signal_candidates sc
                WHERE sc.raw_item_id = {alias}.raw_item_id
                AND sc.entity = {alias}.entity
                AND COALESCE(sc.ticker, '') = COALESCE({alias}.ticker, '')
                AND sc.status = 'needs_review'
            ) THEN 'needs_review'
            WHEN {alias}.rule_reason LIKE '%newly discovered listed company%' THEN 'legacy_unvalidated'
            ELSE {alias}.verification_status
        END
    """


def recent_raw_items(
    limit: int = 50,
    source: str | None = None,
    status: str | None = None,
    q: str | None = None,
    entity: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if source:
        where.append("raw_items.source = ?")
        params.append(source)
    if status:
        where.append("raw_items.processing_status = ?")
        params.append(status)
    if q:
        where.append("(raw_items.title LIKE ? OR raw_items.text LIKE ? OR raw_items.url LIKE ?)")
        params.extend([_like(q), _like(q), _like(q)])
    if entity:
        where.append(
            "raw_items.id IN (SELECT raw_item_id FROM entity_mentions WHERE entity LIKE ? OR ticker LIKE ?)"
        )
        params.extend([_like(entity), _like(entity)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT
            raw_items.*,
            GROUP_CONCAT(DISTINCT entity_mentions.entity || ' (' || COALESCE(entity_mentions.ticker, '-') || ')') AS matched_entities
        FROM raw_items
        LEFT JOIN entity_mentions ON entity_mentions.raw_item_id = raw_items.id
        {where_sql}
        GROUP BY raw_items.id
        ORDER BY raw_items.id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def recent_signals(
    limit: int = 50,
    level: str | None = None,
    source: str | None = None,
    ticker: str | None = None,
    entity: str | None = None,
    trump: str | None = None,
    discovery: str | None = None,
    signal_kind: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if level:
        where.append("level = ?")
        params.append(level)
    if source:
        where.append("source = ?")
        params.append(source)
    if ticker:
        where.append("ticker = ?")
        params.append(ticker.upper())
    if entity:
        where.append("entity LIKE ?")
        params.append(_like(entity))
    if trump in {"yes", "no"}:
        where.append("is_trump_personal_signal = ?")
        params.append(1 if trump == "yes" else 0)
    if discovery in {"yes", "no"}:
        operator = "LIKE" if discovery == "yes" else "NOT LIKE"
        where.append(f"rule_reason {operator} ?")
        params.append("%newly discovered listed company%")
        if discovery == "yes":
            where.append(f"{_context_validation_case('signals')} = ?")
            params.append("context_validated")
    if signal_kind == "crypto":
        where.append("rule_reason LIKE ?")
        params.append("%monitored crypto asset%")
        where.append(f"{_context_validation_case('signals')} = ?")
        params.append("context_validated")
    if q:
        where.append("(entity LIKE ? OR ticker LIKE ? OR quote LIKE ? OR source_url LIKE ?)")
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    context_case = _context_validation_case("signals")
    return fetch_all(
        f"""
        SELECT
            *,
            CASE
                WHEN rule_reason LIKE '%monitored crypto asset%' THEN 1
                ELSE 0
            END AS is_crypto_signal,
            CASE
                WHEN rule_reason LIKE '%newly discovered listed company%' THEN 1
                ELSE 0
            END AS is_discovery_signal,
            {context_case} AS context_validation_status
        FROM signals
        {where_sql}
        ORDER BY id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def signal_detail(signal_id: int) -> dict[str, Any] | None:
    context_case = _context_validation_case("signals")
    return fetch_one(
        f"""
        SELECT
            *,
            CASE
                WHEN rule_reason LIKE '%monitored crypto asset%' THEN 1
                ELSE 0
            END AS is_crypto_signal,
            CASE
                WHEN rule_reason LIKE '%newly discovered listed company%' THEN 1
                ELSE 0
            END AS is_discovery_signal,
            {context_case} AS context_validation_status
        FROM signals
        WHERE id = ?
        """,
        (signal_id,),
    )


def raw_item_by_id(raw_item_id: int) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM raw_items WHERE id = ?", (raw_item_id,))


def evidence_snapshots_for_raw_item(raw_item_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT *
        FROM evidence_snapshots
        WHERE raw_item_id = ?
        ORDER BY id DESC
        """,
        (raw_item_id,),
    )


def raw_items_for_discovery_reprocess(limit: int = 1000) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT *
        FROM raw_items
        WHERE source IN (
            'truthsocial_official_page',
            'truthsocial_public_api',
            'truthsocial_third_party',
            'whitehouse_remarks',
            'govinfo_cpd'
        )
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    )


def signals_for_raw_item(raw_item_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT
            *,
            CASE
                WHEN rule_reason LIKE '%monitored crypto asset%' THEN 1
                ELSE 0
            END AS is_crypto_signal,
            CASE
                WHEN rule_reason LIKE '%newly discovered listed company%' THEN 1
                ELSE 0
            END AS is_discovery_signal
        FROM signals
        WHERE raw_item_id = ?
        ORDER BY id DESC
        """,
        (raw_item_id,),
    )


def mentions_for_raw_item(raw_item_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        "SELECT * FROM entity_mentions WHERE raw_item_id = ? ORDER BY id",
        (raw_item_id,),
    )


def watchlist_for_entity(entity: str, ticker: str | None) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT *
        FROM watchlist
        WHERE entity = ? OR COALESCE(ticker, '') = COALESCE(?, '')
        ORDER BY last_seen_at DESC
        LIMIT 20
        """,
        (entity, ticker),
    )


def watchlist_by_id(watchlist_id: int) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM watchlist WHERE id = ?", (watchlist_id,))


def alerts_for_signal(signal_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        "SELECT * FROM alerts WHERE signal_id = ? ORDER BY id DESC",
        (signal_id,),
    )


def evidence_snapshots_for_signal(signal_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT *
        FROM evidence_snapshots
        WHERE signal_id = ?
        ORDER BY id DESC
        """,
        (signal_id,),
    )


def watchlist(
    limit: int = 100,
    status: str | None = None,
    ticker: str | None = None,
    discovery: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    else:
        where.append("status NOT IN ('ignored', 'removed')")
    if ticker:
        where.append("ticker = ?")
        params.append(ticker.upper())
    if discovery in {"yes", "no"}:
        operator = "LIKE" if discovery == "yes" else "NOT LIKE"
        where.append(f"reason {operator} ?")
        params.append("Trump personally mentioned newly discovered listed company%")
    if q:
        where.append("(entity LIKE ? OR ticker LIKE ? OR reason LIKE ? OR source LIKE ?)")
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT
            *,
            CASE
                WHEN reason LIKE 'Trump personally mentioned newly discovered listed company%' THEN 1
                ELSE 0
            END AS is_discovery_item
        FROM watchlist
        {where_sql}
        ORDER BY last_seen_at DESC
        LIMIT ?
        """,
        tuple(params),
    )


def crypto_assets(
    limit: int = 200,
    status: str | None = None,
    symbol: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if symbol:
        where.append("symbol = ?")
        params.append(symbol.upper())
    if q:
        where.append("(asset LIKE ? OR symbol LIKE ? OR aliases LIKE ? OR category LIKE ?)")
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT *
        FROM crypto_assets
        {where_sql}
        ORDER BY status = 'active' DESC, asset
        LIMIT ?
        """,
        tuple(params),
    )


def sec_target_tickers(limit: int = 500) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT ticker, MAX(company) AS entity, 'managed_entities' AS target_source
        FROM (
            SELECT UPPER(TRIM(ticker)) AS ticker, company
            FROM managed_entities
            WHERE status = 'active' AND ticker IS NOT NULL AND TRIM(ticker) != ''
            UNION ALL
            SELECT UPPER(TRIM(ticker)) AS ticker, entity AS company
            FROM watchlist
            WHERE status = 'active' AND ticker IS NOT NULL AND TRIM(ticker) != ''
        )
        GROUP BY ticker
        ORDER BY ticker
        LIMIT ?
        """,
        (limit,),
    )


def market_target_tickers(limit: int = 500) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT ticker, MAX(company) AS entity, 'managed_entities' AS target_source
        FROM (
            SELECT UPPER(TRIM(ticker)) AS ticker, company
            FROM managed_entities
            WHERE status = 'active' AND ticker IS NOT NULL AND TRIM(ticker) != ''
            UNION ALL
            SELECT UPPER(TRIM(ticker)) AS ticker, entity AS company
            FROM watchlist
            WHERE status = 'active' AND ticker IS NOT NULL AND TRIM(ticker) != ''
        )
        GROUP BY ticker
        ORDER BY ticker
        LIMIT ?
        """,
        (limit,),
    )


def recent_market_snapshots(
    limit: int = 100,
    ticker: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if ticker:
        where.append("ticker = ?")
        params.append(ticker.upper())
    if q:
        where.append("(entity LIKE ? OR ticker LIKE ? OR symbol LIKE ? OR provider LIKE ?)")
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT *
        FROM market_snapshots
        {where_sql}
        ORDER BY id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def latest_market_snapshots(limit: int = 20) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT ms.*
        FROM market_snapshots ms
        JOIN (
            SELECT ticker, MAX(id) AS max_id
            FROM market_snapshots
            GROUP BY ticker
        ) latest ON latest.max_id = ms.id
        ORDER BY ABS(COALESCE(ms.change_pct, 0)) DESC, ms.id DESC
        LIMIT ?
        """,
        (limit,),
    )


def discovery_stats() -> dict[str, Any]:
    with db() as conn:
        prefix = "Trump personally mentioned newly discovered listed company%"
        context_case = _context_validation_case("signals")
        return {
            "total": conn.execute(
                """
                SELECT COUNT(*) AS count
                FROM watchlist
                WHERE reason LIKE ?
                AND status NOT IN ('ignored', 'disabled', 'removed')
                """,
                (prefix,),
            ).fetchone()["count"],
            "active": conn.execute(
                "SELECT COUNT(*) AS count FROM watchlist WHERE reason LIKE ? AND status = 'active'",
                (prefix,),
            ).fetchone()["count"],
            "confirmed": conn.execute(
                "SELECT COUNT(*) AS count FROM watchlist WHERE reason LIKE ? AND status = 'confirmed'",
                (prefix,),
            ).fetchone()["count"],
            "ignored": conn.execute(
                "SELECT COUNT(*) AS count FROM watchlist WHERE reason LIKE ? AND status = 'ignored'",
                (prefix,),
            ).fetchone()["count"],
            "candidate_logs": conn.execute(
                "SELECT COUNT(*) AS count FROM discovery_candidates"
            ).fetchone()["count"],
            "validated": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE rule_reason LIKE '%newly discovered listed company%'
                AND {context_case} = 'context_validated'
                """
            ).fetchone()["count"],
            "legacy_unvalidated": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE rule_reason LIKE '%newly discovered listed company%'
                AND {context_case} = 'legacy_unvalidated'
                """
            ).fetchone()["count"],
            "rejected": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE rule_reason LIKE '%newly discovered listed company%'
                AND {context_case} = 'context_rejected'
                """
            ).fetchone()["count"],
        }


def candidate_stats() -> dict[str, Any]:
    with db() as conn:
        return {
            "total": conn.execute(
                "SELECT COUNT(*) AS count FROM signal_candidates"
            ).fetchone()["count"],
            "pending": conn.execute(
                "SELECT COUNT(*) AS count FROM signal_candidates WHERE status = 'pending'"
            ).fetchone()["count"],
            "passed": conn.execute(
                "SELECT COUNT(*) AS count FROM signal_candidates WHERE status = 'passed'"
            ).fetchone()["count"],
            "rejected": conn.execute(
                "SELECT COUNT(*) AS count FROM signal_candidates WHERE status = 'rejected'"
            ).fetchone()["count"],
            "needs_review": conn.execute(
                "SELECT COUNT(*) AS count FROM signal_candidates WHERE status = 'needs_review'"
            ).fetchone()["count"],
        }


def signal_candidates(
    limit: int = 100,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("signal_candidates.status = ?")
        params.append(status)
    if ticker:
        where.append("signal_candidates.ticker = ?")
        params.append(ticker.upper())
    if q:
        where.append(
            """
            (
                signal_candidates.entity LIKE ?
                OR signal_candidates.ticker LIKE ?
                OR signal_candidates.match_text LIKE ?
                OR signal_candidates.context LIKE ?
                OR signal_validations.reason LIKE ?
                OR signal_validations.evidence LIKE ?
            )
            """
        )
        params.extend([_like(q), _like(q), _like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT
            signal_candidates.*,
            signal_validations.validator,
            signal_validations.decision,
            signal_validations.mention_type,
            signal_validations.confidence,
            signal_validations.reason,
            signal_validations.evidence,
            signal_validations.created_at AS validated_at
        FROM signal_candidates
        LEFT JOIN signal_validations ON signal_validations.id = (
            SELECT id
            FROM signal_validations sv
            WHERE sv.candidate_id = signal_candidates.id
            ORDER BY sv.id DESC
            LIMIT 1
        )
        {where_sql}
        ORDER BY signal_candidates.id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def signal_candidate_by_id(candidate_id: int) -> dict[str, Any] | None:
    return fetch_one(
        """
        SELECT
            signal_candidates.*,
            signal_validations.validator,
            signal_validations.decision,
            signal_validations.mention_type,
            signal_validations.confidence,
            signal_validations.reason,
            signal_validations.evidence,
            signal_validations.raw_response,
            signal_validations.created_at AS validated_at
        FROM signal_candidates
        LEFT JOIN signal_validations ON signal_validations.id = (
            SELECT id
            FROM signal_validations sv
            WHERE sv.candidate_id = signal_candidates.id
            ORDER BY sv.id DESC
            LIMIT 1
        )
        WHERE signal_candidates.id = ?
        """,
        (candidate_id,),
    )


def signal_candidates_for_signal(signal_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT
            signal_candidates.*,
            signal_validations.validator,
            signal_validations.decision,
            signal_validations.mention_type,
            signal_validations.confidence,
            signal_validations.reason,
            signal_validations.evidence,
            signal_validations.created_at AS validated_at
        FROM signal_candidates
        LEFT JOIN signal_validations ON signal_validations.id = (
            SELECT id
            FROM signal_validations sv
            WHERE sv.candidate_id = signal_candidates.id
            ORDER BY sv.id DESC
            LIMIT 1
        )
        WHERE signal_candidates.signal_id = ?
        ORDER BY signal_candidates.id DESC
        """,
        (signal_id,),
    )


def discovery_items(
    limit: int = 100,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = ["watchlist.reason LIKE ?"]
    params: list[Any] = ["Trump personally mentioned newly discovered listed company%"]
    if status:
        where.append("watchlist.status = ?")
        params.append(status)
    else:
        where.append("watchlist.status NOT IN ('ignored', 'disabled', 'removed')")
    if ticker:
        where.append("watchlist.ticker = ?")
        params.append(ticker.upper())
    if q:
        where.append(
            """
            (
                watchlist.entity LIKE ?
                OR watchlist.ticker LIKE ?
                OR watchlist.reason LIKE ?
                OR EXISTS (
                    SELECT 1
                    FROM signals s
                    WHERE s.rule_reason LIKE '%newly discovered listed company%'
                    AND (
                        COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                        OR s.entity = watchlist.entity
                    )
                    AND s.quote LIKE ?
                )
            )
            """
        )
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where)
    params.append(limit)
    return fetch_all(
        f"""
        SELECT
            watchlist.*,
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM managed_entities me
                    WHERE me.status = 'active'
                    AND (
                        me.company = watchlist.entity
                        OR (
                            watchlist.ticker IS NOT NULL
                            AND watchlist.ticker != ''
                            AND me.ticker = watchlist.ticker
                        )
                    )
                ) THEN 1
                ELSE 0
            END AS is_managed,
            (
                SELECT COUNT(*)
                FROM signals s
                WHERE s.rule_reason LIKE '%newly discovered listed company%'
                AND s.verification_status = 'context_validated'
                AND (
                    COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                    OR s.entity = watchlist.entity
                )
            ) AS signal_count,
            (
                SELECT s.id
                FROM signals s
                WHERE s.rule_reason LIKE '%newly discovered listed company%'
                AND s.verification_status = 'context_validated'
                AND (
                    COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                    OR s.entity = watchlist.entity
                )
                ORDER BY s.id DESC
                LIMIT 1
            ) AS latest_signal_id,
            (
                SELECT s.quote
                FROM signals s
                WHERE s.rule_reason LIKE '%newly discovered listed company%'
                AND s.verification_status = 'context_validated'
                AND (
                    COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                    OR s.entity = watchlist.entity
                )
                ORDER BY s.id DESC
                LIMIT 1
            ) AS latest_quote,
            (
                SELECT s.source
                FROM signals s
                WHERE s.rule_reason LIKE '%newly discovered listed company%'
                AND s.verification_status = 'context_validated'
                AND (
                    COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                    OR s.entity = watchlist.entity
                )
                ORDER BY s.id DESC
                LIMIT 1
            ) AS latest_source,
            (
                SELECT COUNT(*)
                FROM signals s
                WHERE s.rule_reason LIKE '%newly discovered listed company%'
                AND (
                    COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                    OR s.entity = watchlist.entity
                )
            ) AS legacy_signal_count,
            (
                SELECT COUNT(*)
                FROM signals s
                WHERE s.rule_reason LIKE '%newly discovered listed company%'
                AND s.verification_status = 'context_rejected'
                AND (
                    COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                    OR s.entity = watchlist.entity
                )
            ) AS rejected_signal_count,
            CASE
                WHEN EXISTS (
                    SELECT 1
                    FROM signals s
                    WHERE s.rule_reason LIKE '%newly discovered listed company%'
                    AND s.verification_status = 'context_validated'
                    AND (
                        COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                        OR s.entity = watchlist.entity
                    )
                ) THEN 'context_validated'
                WHEN EXISTS (
                    SELECT 1
                    FROM signals s
                    WHERE s.rule_reason LIKE '%newly discovered listed company%'
                    AND s.verification_status = 'context_rejected'
                    AND (
                        COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                        OR s.entity = watchlist.entity
                    )
                ) THEN 'context_rejected'
                WHEN EXISTS (
                    SELECT 1
                    FROM signals s
                    WHERE s.rule_reason LIKE '%newly discovered listed company%'
                    AND s.verification_status = 'needs_review'
                    AND (
                        COALESCE(s.ticker, '') = COALESCE(watchlist.ticker, '')
                        OR s.entity = watchlist.entity
                    )
                ) THEN 'needs_review'
                ELSE 'legacy_unvalidated'
            END AS context_validation_status
        FROM watchlist
        {where_sql}
        ORDER BY watchlist.last_seen_at DESC
        LIMIT ?
        """,
        tuple(params),
    )


def legacy_unvalidated_discovery_signals(limit: int = 500) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT signals.*
        FROM signals
        WHERE signals.rule_reason LIKE '%newly discovered listed company%'
        AND signals.verification_status NOT IN ('context_validated', 'context_rejected', 'needs_review')
        AND NOT EXISTS (
            SELECT 1
            FROM signal_candidates sc
            WHERE sc.signal_id = signals.id
            OR (
                sc.raw_item_id = signals.raw_item_id
                AND sc.entity = signals.entity
                AND COALESCE(sc.ticker, '') = COALESCE(signals.ticker, '')
            )
        )
        ORDER BY signals.id DESC
        LIMIT ?
        """,
        (limit,),
    )


def discovery_candidate_logs(
    limit: int = 100,
    status: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if q:
        where.append(
            """
            (
                entity LIKE ?
                OR ticker LIKE ?
                OR match_text LIKE ?
                OR reason LIKE ?
                OR text_preview LIKE ?
                OR source LIKE ?
            )
            """
        )
        params.extend([_like(q), _like(q), _like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT *
        FROM discovery_candidates
        {where_sql}
        ORDER BY id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def recent_alerts(
    limit: int = 100,
    status: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("alerts.status = ?")
        params.append(status)
    if q:
        where.append(
            "(alerts.message_preview LIKE ? OR alerts.error_message LIKE ? OR signals.entity LIKE ? OR signals.ticker LIKE ?)"
        )
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"""
        SELECT alerts.*, signals.entity, signals.ticker, signals.level
        FROM alerts
        LEFT JOIN signals ON signals.id = alerts.signal_id
        {where_sql}
        ORDER BY alerts.id DESC
        LIMIT ?
        """,
        tuple(params),
    )


def signal_by_id(signal_id: int) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM signals WHERE id = ?", (signal_id,))


def failed_telegram_signals(limit: int = 10) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT *
        FROM signals
        WHERE telegram_status = 'failed'
        AND is_trump_personal_signal = 1
        AND level IN ('S', 'A')
        ORDER BY id DESC
        LIMIT ?
        """,
        (limit,),
    )


def alert_attempt_count(signal_id: int) -> int:
    row = fetch_one(
        """
        SELECT COUNT(*) AS count
        FROM alerts
        WHERE signal_id = ?
        AND channel = 'telegram'
        """,
        (signal_id,),
    )
    return int(row["count"] if row else 0)


def recent_jobs(
    limit: int = 100,
    collector: str | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if collector:
        where.append("collector_name = ?")
        params.append(collector)
    if status:
        where.append("status = ?")
        params.append(status)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"SELECT * FROM collector_runs {where_sql} ORDER BY id DESC LIMIT ?",
        tuple(params),
    )


def collector_failure_streaks(limit: int = 100) -> list[dict[str, Any]]:
    return fetch_all(
        """
        WITH ranked AS (
            SELECT
                cr.*,
                ROW_NUMBER() OVER (
                    PARTITION BY cr.collector_name
                    ORDER BY cr.id DESC
                ) AS rn
            FROM collector_runs cr
        ),
        latest AS (
            SELECT *
            FROM ranked
            WHERE rn = 1
        ),
        last_success AS (
            SELECT collector_name, MAX(id) AS last_success_id
            FROM collector_runs
            WHERE status = 'success'
            GROUP BY collector_name
        )
        SELECT
            latest.collector_name,
            latest.id AS latest_run_id,
            latest.started_at AS latest_started_at,
            latest.finished_at AS latest_finished_at,
            latest.error_message AS latest_error,
            (
                SELECT MIN(cr2.id)
                FROM collector_runs cr2
                WHERE cr2.collector_name = latest.collector_name
                AND cr2.status = 'failed'
                AND cr2.id > COALESCE(last_success.last_success_id, 0)
            ) AS first_failure_id,
            (
                SELECT COUNT(*)
                FROM collector_runs cr2
                WHERE cr2.collector_name = latest.collector_name
                AND cr2.status = 'failed'
                AND cr2.id > COALESCE(last_success.last_success_id, 0)
            ) AS failure_streak
        FROM latest
        LEFT JOIN last_success ON last_success.collector_name = latest.collector_name
        WHERE latest.status = 'failed'
        ORDER BY failure_streak DESC, latest.id DESC
        LIMIT ?
        """,
        (limit,),
    )


def daily_summary() -> dict[str, Any]:
    with db() as conn:
        since_expr = "datetime('now', '-1 day')"
        context_case = _context_validation_case("signals")
        summary = {
            "raw_items": conn.execute(
                f"SELECT COUNT(*) AS count FROM raw_items WHERE datetime(collected_at) >= {since_expr}"
            ).fetchone()["count"],
            "signals": conn.execute(
                f"SELECT COUNT(*) AS count FROM signals WHERE datetime(created_at) >= {since_expr}"
            ).fetchone()["count"],
            "formal_signals": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE datetime(created_at) >= {since_expr}
                AND is_trump_personal_signal = 1
                AND (
                    rule_reason NOT LIKE '%newly discovered listed company%'
                    OR {context_case} = 'context_validated'
                )
                """
            ).fetchone()["count"],
            "discovery_signals": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE datetime(created_at) >= {since_expr}
                AND rule_reason LIKE '%newly discovered listed company%'
                AND {context_case} = 'context_validated'
                """
            ).fetchone()["count"],
            "market_snapshots": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM market_snapshots
                WHERE datetime(fetched_at) >= {since_expr}
                """
            ).fetchone()["count"],
            "market_signals": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signals
                WHERE datetime(created_at) >= {since_expr}
                AND source = 'market_data'
                """
            ).fetchone()["count"],
            "needs_review_candidates": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM signal_candidates
                WHERE datetime(updated_at) >= {since_expr}
                AND status = 'needs_review'
                """
            ).fetchone()["count"],
            "alerts_sent": conn.execute(
                f"""
                SELECT COUNT(*) AS count
                FROM alerts
                WHERE status = 'sent'
                AND datetime(sent_at) >= {since_expr}
                """
            ).fetchone()["count"],
            "alerts_failed": conn.execute(
                "SELECT COUNT(*) AS count FROM signals WHERE telegram_status = 'failed'"
            ).fetchone()["count"],
            "collector_errors": dashboard_stats()["collector_errors"],
        }
        summary["recent_formal_signals"] = list(
            conn.execute(
                f"""
                SELECT id, level, entity, ticker, source, source_url, created_at
                FROM signals
                WHERE datetime(created_at) >= {since_expr}
                AND is_trump_personal_signal = 1
                AND (
                    rule_reason NOT LIKE '%newly discovered listed company%'
                    OR {context_case} = 'context_validated'
                )
                ORDER BY id DESC
                LIMIT 5
                """
            ).fetchall()
        )
    return summary


def settings_status() -> dict[str, Any]:
    return {
        "telegram_configured": bool(settings.telegram_bot_token and settings.telegram_chat_id),
        "govinfo_configured": bool(settings.govinfo_api_key),
        "sec_company_dictionary_configured": bool(settings.sec_company_tickers_url),
        "sec_company_dictionary_cached": bool(
            settings.sec_company_tickers_cache_path
            and os.path.exists(settings.sec_company_tickers_cache_path)
        ),
        "truthsocial_public_api_configured": True,
        "truthsocial_third_party_configured": bool(settings.truthsocial_api_base_url),
        "youtube_rss_configured": True,
        "market_data_configured": bool(settings.market_data_provider),
        "market_data_provider": settings.market_data_provider,
        "market_data_move_threshold_pct": settings.market_data_move_threshold_pct,
        "market_data_volume_threshold": settings.market_data_volume_threshold,
        "backup_retention_days": settings.backup_retention_days,
        "collector_run_retention_days": settings.collector_run_retention_days,
        "discovery_log_retention_days": settings.discovery_log_retention_days,
        "translation_configured": bool(
            settings.translation_provider.lower() not in {"", "disabled", "none"}
            and settings.translation_api_base_url
            and (settings.translation_api_key or settings.deepseek_api_key)
        ),
        "dashboard_auth_configured": bool(
            settings.dashboard_basic_auth_user and settings.dashboard_basic_auth_password
        ),
        "database_path": settings.database_path,
        "dashboard_container_bind": f"{settings.dashboard_host}:{settings.dashboard_port}",
        "dashboard_public_bind": f"{settings.dashboard_bind_host}:{settings.dashboard_host_port}",
        "dashboard_public_url": "",
    }


def managed_entities(
    limit: int = 200,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if ticker:
        where.append("ticker = ?")
        params.append(ticker.upper())
    if q:
        where.append("(company LIKE ? OR ticker LIKE ? OR aliases LIKE ? OR ceos LIKE ? OR sector LIKE ?)")
        params.extend([_like(q), _like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"SELECT * FROM managed_entities {where_sql} ORDER BY updated_at DESC LIMIT ?",
        tuple(params),
    )


def managed_entity_by_id(entity_id: int) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM managed_entities WHERE id = ?", (entity_id,))


def entity_blacklist(
    limit: int = 200,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if status:
        where.append("status = ?")
        params.append(status)
    if ticker:
        where.append("ticker = ?")
        params.append(ticker.upper())
    if q:
        where.append("(entity LIKE ? OR ticker LIKE ? OR aliases LIKE ? OR reason LIKE ?)")
        params.extend([_like(q), _like(q), _like(q), _like(q)])
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    params.append(limit)
    return fetch_all(
        f"SELECT * FROM entity_blacklist {where_sql} ORDER BY updated_at DESC LIMIT ?",
        tuple(params),
    )


def active_entity_blacklist(limit: int = 1000) -> list[dict[str, Any]]:
    return fetch_all(
        """
        SELECT *
        FROM entity_blacklist
        WHERE status = 'active'
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (limit,),
    )


def entity_blacklist_by_id(item_id: int) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM entity_blacklist WHERE id = ?", (item_id,))

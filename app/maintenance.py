from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone

from app.config import settings
from app.storage import db as storage


def create_database_backup() -> dict[str, str | int]:
    storage.init_db()
    os.makedirs(settings.backup_dir, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = os.path.join(settings.backup_dir, f"trump_signal_monitor-{timestamp}.sqlite3")
    source = sqlite3.connect(settings.database_path)
    try:
        target = sqlite3.connect(backup_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    return {
        "path": backup_path,
        "bytes": os.path.getsize(backup_path),
        "removed_backups": prune_old_backups(),
    }


def prune_old_backups() -> int:
    retention = max(1, settings.backup_retention_days)
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention)
    removed = 0
    if not os.path.isdir(settings.backup_dir):
        return 0
    for name in os.listdir(settings.backup_dir):
        if not name.endswith(".sqlite3"):
            continue
        path = os.path.join(settings.backup_dir, name)
        try:
            modified = datetime.fromtimestamp(os.path.getmtime(path), tz=timezone.utc)
        except OSError:
            continue
        if modified >= cutoff:
            continue
        try:
            os.remove(path)
            removed += 1
        except OSError:
            continue
    return removed


def prune_runtime_tables() -> dict[str, int]:
    storage.init_db()
    collector_cutoff = storage.utc_datetime_minus(days=max(1, settings.collector_run_retention_days))
    discovery_cutoff = storage.utc_datetime_minus(days=max(1, settings.discovery_log_retention_days))
    with storage.db() as conn:
        collector_runs = conn.execute(
            "DELETE FROM collector_runs WHERE started_at < ?",
            (collector_cutoff,),
        ).rowcount
        discovery_candidates = conn.execute(
            "DELETE FROM discovery_candidates WHERE created_at < ?",
            (discovery_cutoff,),
        ).rowcount
    return {
        "collector_runs": max(0, collector_runs),
        "discovery_candidates": max(0, discovery_candidates),
    }

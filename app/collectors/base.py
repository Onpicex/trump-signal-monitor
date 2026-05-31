from __future__ import annotations

import time
from typing import Any, Protocol

from app.engine.processor import process_raw_item
from app.sanitization import sanitize_error
from app.storage import db as storage


class Collector(Protocol):
    name: str

    async def collect(self) -> list[dict[str, Any]]:
        ...


async def run_collector(collector: Collector) -> list[int]:
    started = storage.utc_now()
    start_time = time.perf_counter()
    items_found = 0
    items_created = 0
    signal_ids: list[int] = []
    try:
        items = await collector.collect()
        items_found = len(items)
    except Exception as exc:
        status = "failed"
        error_message = sanitize_error(exc)
    else:
        item_errors: list[str] = []
        for item in items:
            try:
                raw_item_id, created = storage.upsert_raw_item(item)
                if created:
                    items_created += 1
                    signal_ids.extend(await process_raw_item(raw_item_id, item))
                elif storage.raw_item_processing_status(raw_item_id) == "new":
                    signal_ids.extend(await process_raw_item(raw_item_id, item))
            except Exception as exc:
                raw_item_id = None
                try:
                    raw_item_id, _created = storage.upsert_raw_item(item)
                    storage.mark_raw_item_processed(raw_item_id, "failed_processing")
                except Exception:
                    pass
                label = f"{item.get('source')}:{item.get('source_id')}"
                if raw_item_id:
                    label = f"raw_item={raw_item_id} {label}"
                item_errors.append(f"{label}: {sanitize_error(exc)}")
        if item_errors:
            status = "failed"
            error_message = "; ".join(item_errors[:5])
        else:
            status = "success"
            error_message = None

    finished = storage.utc_now()
    duration_ms = int((time.perf_counter() - start_time) * 1000)
    storage.insert_collector_run(
        collector.name,
        status,
        started,
        finished,
        duration_ms,
        items_found,
        items_created,
        error_message,
    )
    return signal_ids

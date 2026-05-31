from __future__ import annotations

import asyncio
import logging
from typing import Iterable

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.collectors.base import run_collector
from app.collectors.govinfo import GovInfoCollector
from app.collectors.federal_register import FederalRegisterCollector
from app.collectors.market_data import MarketDataCollector
from app.collectors.sec_edgar import SecEdgarCollector
from app.collectors.truthsocial import (
    TruthSocialOfficialPageCollector,
    TruthSocialPublicApiCollector,
    TruthSocialThirdPartyCollector,
)
from app.collectors.whitehouse_sitemap import WhiteHouseSitemapCollector
from app.collectors.youtube import YouTubeRssCollector
from app.maintenance import create_database_backup, prune_runtime_tables
from app.notifiers.telegram import send_signal_alert
from app.notifiers.system import (
    retry_failed_telegram_alerts,
    send_collector_failure_notifications,
    send_daily_summary,
)
from app.storage.queries import signal_by_id

logger = logging.getLogger(__name__)


COLLECTORS = [
    (TruthSocialPublicApiCollector(), 60),
    (TruthSocialThirdPartyCollector(), 60),
    (TruthSocialOfficialPageCollector(), 180),
    (WhiteHouseSitemapCollector(), 300),
    (YouTubeRssCollector(), 300),
    (GovInfoCollector(), 1800),
    (FederalRegisterCollector(), 1800),
    (SecEdgarCollector(), 300),
    (MarketDataCollector(), 300),
]

COLLECTOR_BY_NAME = {collector.name: collector for collector, _interval in COLLECTORS}


async def run_and_notify(collector) -> None:
    signal_ids = await run_collector(collector)
    for signal_id in signal_ids:
        signal = signal_by_id(signal_id)
        if not signal:
            continue
        if (
            signal.get("rule_reason", "").find("newly discovered listed company") >= 0
            and signal.get("verification_status") != "context_validated"
        ):
            continue
        if (
            signal.get("rule_reason", "").find("monitored crypto asset") >= 0
            and signal.get("verification_status") != "context_validated"
        ):
            continue
        if signal["level"] in {"S", "A"} and signal["is_trump_personal_signal"]:
            await send_signal_alert(signal)


async def run_all_once(collectors: Iterable = None) -> None:
    for collector, _interval in collectors or COLLECTORS:
        await run_and_notify(collector)


async def run_collector_by_name(name: str) -> bool:
    collector = COLLECTOR_BY_NAME.get(name)
    if not collector:
        return False
    await run_and_notify(collector)
    return True


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    for collector, interval_seconds in COLLECTORS:
        scheduler.add_job(
            run_and_notify,
            args=[collector],
            trigger=IntervalTrigger(seconds=interval_seconds),
            id=collector.name,
            name=collector.name,
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
    scheduler.add_job(
        retry_failed_telegram_alerts,
        trigger=IntervalTrigger(seconds=300),
        id="telegram_failed_retry",
        name="telegram_failed_retry",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        send_collector_failure_notifications,
        trigger=IntervalTrigger(seconds=300),
        id="collector_failure_notifications",
        name="collector_failure_notifications",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        send_daily_summary,
        trigger=CronTrigger(hour=0, minute=30, timezone="UTC"),
        id="daily_summary",
        name="daily_summary",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        create_database_backup,
        trigger=CronTrigger(hour=19, minute=30, timezone="UTC"),
        id="database_backup",
        name="database_backup",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        prune_runtime_tables,
        trigger=CronTrigger(hour=20, minute=0, timezone="UTC"),
        id="runtime_retention",
        name="runtime_retention",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    return scheduler

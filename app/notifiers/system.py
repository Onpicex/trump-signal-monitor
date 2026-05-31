from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import settings
from app.notifiers.telegram import send_signal_alert, send_telegram_message
from app.storage import db as storage
from app.storage import queries


MAX_ALERT_RETRIES_PER_RUN = 10
MAX_ALERT_RETRY_ATTEMPTS = 3
COLLECTOR_FAILURE_THRESHOLD = 3


async def retry_failed_telegram_alerts(limit: int = MAX_ALERT_RETRIES_PER_RUN) -> dict[str, int]:
    retried = 0
    sent = 0
    failed = 0
    for signal in queries.failed_telegram_signals(limit=limit):
        retried += 1
        before = queries.alert_attempt_count(int(signal["id"]))
        if before >= MAX_ALERT_RETRY_ATTEMPTS:
            continue
        await send_signal_alert(signal)
        latest = queries.signal_by_id(int(signal["id"]))
        if latest and latest.get("telegram_status") == "sent":
            sent += 1
        else:
            failed += 1
    return {"retried": retried, "sent": sent, "failed": failed}


async def send_collector_failure_notifications() -> dict[str, int]:
    checked = 0
    sent = 0
    for row in queries.collector_failure_streaks(limit=100):
        checked += 1
        if int(row["failure_streak"]) < COLLECTOR_FAILURE_THRESHOLD:
            continue
        collector = row["collector_name"]
        dedupe_key = f"collector_failure:{collector}:{row['first_failure_id']}"
        if storage.system_notification_by_dedupe_key(dedupe_key):
            continue
        message = (
            "系统告警：采集器连续失败\n\n"
            f"采集器：{collector}\n"
            f"连续失败次数：{row['failure_streak']}\n"
            f"最近失败时间：{row['latest_finished_at'] or row['latest_started_at']}\n"
            f"错误：{row['latest_error'] or '-'}"
        )
        ok, error = await send_telegram_message(message)
        storage.insert_system_notification(
            {
                "notification_type": "collector_failure",
                "dedupe_key": dedupe_key,
                "channel": "telegram",
                "recipient": settings.telegram_chat_id,
                "message_preview": message[:300],
                "status": "sent" if ok else "failed",
                "sent_at": storage.utc_now() if ok else None,
                "error_message": error,
            }
        )
        sent += 1 if ok else 0
    return {"checked": checked, "sent": sent}


async def send_daily_summary() -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    day_key = now.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    dedupe_key = f"daily_summary:{day_key}"
    if storage.system_notification_by_dedupe_key(dedupe_key):
        return {"sent": False, "reason": "already_sent", "day": day_key}

    summary = queries.daily_summary()
    message = format_daily_summary(summary)
    ok, error = await send_telegram_message(message)
    storage.insert_system_notification(
        {
            "notification_type": "daily_summary",
            "dedupe_key": dedupe_key,
            "channel": "telegram",
            "recipient": settings.telegram_chat_id,
            "message_preview": message[:300],
            "status": "sent" if ok else "failed",
            "sent_at": storage.utc_now() if ok else None,
            "error_message": error,
        }
    )
    return {"sent": ok, "day": day_key, "error": error}


def format_daily_summary(summary: dict[str, Any]) -> str:
    top_lines = []
    for signal in summary.get("recent_formal_signals", [])[:5]:
        ticker = signal.get("ticker") or "-"
        entity = signal.get("entity") or "-"
        source = signal.get("source") or "-"
        top_lines.append(f"- {signal.get('level')} {ticker} / {entity}｜{source}")
    if not top_lines:
        top_lines.append("- 无")

    return (
        "每日摘要：Trump Signal Monitor\n\n"
        f"统计窗口：过去 24 小时\n"
        f"新增原始内容：{summary['raw_items']}\n"
        f"新增信号：{summary['signals']}\n"
        f"正式信号：{summary['formal_signals']}\n"
        f"发现层信号：{summary['discovery_signals']}\n"
        f"市场数据快照：{summary['market_snapshots']}\n"
        f"市场辅助信号：{summary['market_signals']}\n"
        f"候选需复核：{summary['needs_review_candidates']}\n"
        f"Telegram 已发送：{summary['alerts_sent']}\n"
        f"Telegram 失败：{summary['alerts_failed']}\n"
        f"采集器当前错误：{summary['collector_errors']}\n\n"
        "最近正式信号：\n"
        + "\n".join(top_lines)
    )

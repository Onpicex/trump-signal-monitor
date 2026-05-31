from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import settings
from app.engine.discovery import DISCOVERY_SIGNAL_REASON
from app.engine.rules import CRYPTO_SIGNAL_REASON
from app.notifiers.translation import translate_quote_to_zh
from app.sanitization import sanitize_error
from app.storage import db as storage


SOURCE_LABELS = {
    "truthsocial_official_page": "Truth Social 官方页面",
    "truthsocial_public_api": "Truth Social 公开接口",
    "truthsocial_third_party": "Truth Social 第三方 API",
    "whitehouse_remarks": "白宫 Remarks",
    "govinfo_cpd": "GovInfo CPD",
    "federal_register": "Federal Register",
    "market_data": "市场数据",
    "sec_edgar": "SEC EDGAR",
    "youtube_rss": "白宫 YouTube RSS",
    "whitehouse_release": "白宫新闻稿",
    "whitehouse_fact_sheet": "白宫 Fact Sheet",
    "whitehouse_presidential_action": "白宫 Presidential Action",
    "whitehouse_briefing_statement": "白宫声明",
    "whitehouse_gallery": "白宫图库",
}

VERIFICATION_LABELS = {
    "official_confirmed": "官方来源已确认",
    "pending_official_page_confirmation": "等待官方页面确认",
    "auxiliary": "辅助信号",
    "context_validated": "DeepSeek 语境已验证",
    "context_rejected": "DeepSeek 语境已拒绝",
    "needs_review": "需要复核",
}

LEVEL_LABELS = {
    "S": "S 级｜特朗普本人直接点名",
    "A": "A 级｜特朗普本人点名 CEO/产品",
    "B": "B 级｜辅助来源提及",
    "C": "C 级｜观察信号",
}


def format_signal_message(signal: dict[str, Any]) -> str:
    return format_signal_message_with_translation(signal, None)


def format_signal_message_with_translation(
    signal: dict[str, Any], translated_quote: str | None
) -> str:
    level = signal.get("level", "?")
    entity = signal.get("entity", "")
    ticker = signal.get("ticker") or "-"
    speaker = signal.get("speaker") or "-"
    source = SOURCE_LABELS.get(signal.get("source"), signal.get("source") or "-")
    verification = VERIFICATION_LABELS.get(
        signal.get("verification_status"), signal.get("verification_status") or "-"
    )
    url = signal.get("source_url") or "-"
    rule_reason = signal.get("rule_reason") or "-"
    level_label = LEVEL_LABELS.get(level, f"{level} 级")
    if rule_reason == CRYPTO_SIGNAL_REASON:
        level_label = f"{level} 级｜特朗普本人点名加密资产"
    content_snippet = translated_quote or signal.get("quote") or "-"
    entity_label = "资产名称" if rule_reason == CRYPTO_SIGNAL_REASON else "实体名称"
    ticker_label = "资产符号" if rule_reason == CRYPTO_SIGNAL_REASON else "股票代码"
    note = (
        "备注：加密资产被点名不等于投资建议，请结合上下文判断。"
        if rule_reason == CRYPTO_SIGNAL_REASON
        else "备注：公司/产品被点名不等于直接推荐股票，请结合上下文判断。"
    )

    return (
        f"[{level_label}] {ticker} / {entity}\n\n"
        f"{entity_label}：{entity or '-'}\n"
        f"{ticker_label}：{ticker}\n"
        f"来源：{source}\n"
        f"说话人：{speaker}\n"
        f"验证状态：{verification}\n"
        f"触发原因：{translate_reason(rule_reason)}\n\n"
        f"内容片段：\n{content_snippet}\n\n"
        f"链接：{url}\n\n"
        f"{note}"
    )


def translate_reason(reason: str) -> str:
    if reason == "Trump personally mentioned a matched entity.":
        return "特朗普本人提到了匹配实体。"
    if reason == DISCOVERY_SIGNAL_REASON:
        return "特朗普本人提到了新发现的上市公司；该实体需要确认。"
    if reason == CRYPTO_SIGNAL_REASON:
        return "特朗普本人提到了监控中的加密资产。"
    if reason == "Auxiliary source mentioned a matched entity.":
        return "辅助来源提到了匹配实体。"
    return reason or "-"


async def send_telegram_message(message: str) -> tuple[bool, str | None]:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False, "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID."

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": message,
        "disable_web_page_preview": True,
    }
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
    except Exception as exc:
        return False, sanitize_error(exc)
    return True, None


async def send_signal_alert(signal: dict[str, Any]) -> None:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        storage.update_signal_telegram_status(signal["id"], "not_configured")
        storage.insert_alert(
            {
                "signal_id": signal["id"],
                "channel": "telegram",
                "recipient": settings.telegram_chat_id,
                "message_preview": "Telegram is not configured.",
                "status": "not_configured",
                "error_message": "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.",
            }
        )
        return

    translated_quote = await translate_quote_to_zh(signal.get("quote"))
    message = format_signal_message_with_translation(signal, translated_quote)
    ok, error = await send_telegram_message(message)
    if not ok:
        storage.update_signal_telegram_status(signal["id"], "failed")
        storage.insert_alert(
            {
                "signal_id": signal["id"],
                "channel": "telegram",
                "recipient": settings.telegram_chat_id,
                "message_preview": message[:300],
                "status": "failed",
                "error_message": error,
                "retry_count": 1,
            }
        )
        return

    storage.update_signal_telegram_status(signal["id"], "sent")
    storage.insert_alert(
        {
            "signal_id": signal["id"],
            "channel": "telegram",
            "recipient": settings.telegram_chat_id,
            "message_preview": message[:300],
            "status": "sent",
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }
    )


async def send_test_message() -> tuple[bool, str]:
    message = "Telegram 测试：Trump Signal Monitor 推送通道正常。"
    ok, error = await send_telegram_message(message)
    return ok, "sent" if ok else (error or "failed")

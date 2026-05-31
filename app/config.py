from __future__ import annotations

import os
from dataclasses import dataclass


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Trump Signal Monitor")
    app_env: str = os.getenv("APP_ENV", "development")
    database_path: str = os.getenv(
        "DATABASE_PATH", os.path.join(os.getcwd(), "runtime", "trump_signal_monitor.sqlite3")
    )
    dashboard_host: str = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    dashboard_port: int = _int_env("DASHBOARD_PORT", 8080)
    dashboard_bind_host: str = os.getenv("DASHBOARD_BIND_HOST", "127.0.0.1")
    dashboard_host_port: int = _int_env("DASHBOARD_HOST_PORT", 8080)
    dashboard_basic_auth_user: str = os.getenv("DASHBOARD_BASIC_AUTH_USER", "")
    dashboard_basic_auth_password: str = os.getenv("DASHBOARD_BASIC_AUTH_PASSWORD", "")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")
    govinfo_api_key: str = os.getenv("GOVINFO_API_KEY", "")
    sec_user_agent: str = os.getenv(
        "SEC_USER_AGENT", "trump-signal-monitor contact@example.com"
    )
    sec_company_tickers_url: str = os.getenv(
        "SEC_COMPANY_TICKERS_URL", "https://www.sec.gov/files/company_tickers.json"
    )
    sec_company_tickers_cache_path: str = os.getenv(
        "SEC_COMPANY_TICKERS_CACHE_PATH",
        os.path.join(os.getcwd(), "runtime", "sec_company_tickers.json"),
    )
    truthsocial_api_key: str = os.getenv("TRUTHSOCIAL_THIRD_PARTY_API_KEY", "")
    truthsocial_api_base_url: str = os.getenv("TRUTHSOCIAL_THIRD_PARTY_API_BASE_URL", "")
    youtube_api_key: str = os.getenv("YOUTUBE_API_KEY", "")
    market_data_api_key: str = os.getenv("MARKET_DATA_API_KEY", "")
    market_data_provider: str = os.getenv("MARKET_DATA_PROVIDER", "stooq")
    market_data_base_url: str = os.getenv(
        "MARKET_DATA_BASE_URL", "https://stooq.com/q/l/"
    )
    market_data_move_threshold_pct: float = _float_env("MARKET_DATA_MOVE_THRESHOLD_PCT", 3.0)
    market_data_volume_threshold: int = _int_env("MARKET_DATA_VOLUME_THRESHOLD", 5_000_000)
    backup_dir: str = os.getenv("BACKUP_DIR", os.path.join(os.getcwd(), "runtime", "backups"))
    backup_retention_days: int = _int_env("BACKUP_RETENTION_DAYS", 14)
    collector_run_retention_days: int = _int_env("COLLECTOR_RUN_RETENTION_DAYS", 30)
    discovery_log_retention_days: int = _int_env("DISCOVERY_LOG_RETENTION_DAYS", 30)
    translation_provider: str = os.getenv("TRANSLATION_PROVIDER", "disabled")
    translation_api_base_url: str = os.getenv("TRANSLATION_API_BASE_URL", "")
    translation_api_key: str = os.getenv("TRANSLATION_API_KEY", "")
    deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    translation_model: str = os.getenv("TRANSLATION_MODEL", "")
    entities_path: str = os.getenv("ENTITIES_PATH", os.path.join(os.getcwd(), "data", "entities.yaml"))
    crypto_assets_path: str = os.getenv(
        "CRYPTO_ASSETS_PATH", os.path.join(os.getcwd(), "data", "crypto_assets.yaml")
    )


settings = Settings()

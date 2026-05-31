from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SENSITIVE_QUERY_KEYS = {
    "api_key",
    "apikey",
    "key",
    "token",
    "access_token",
    "auth_token",
    "password",
    "secret",
}

TELEGRAM_BOT_TOKEN_RE = re.compile(r"(https://api\.telegram\.org/bot)[^/\s]+", re.IGNORECASE)
BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|token|password|secret|chat[_-]?id)=([^&\s]+)"
)
DEEPSEEK_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9]{12,}\b")


def sanitize_error(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    text = TELEGRAM_BOT_TOKEN_RE.sub(r"\1[REDACTED]", text)
    text = BEARER_TOKEN_RE.sub(r"\1[REDACTED]", text)
    text = DEEPSEEK_KEY_RE.sub("sk-[REDACTED]", text)
    text = SECRET_ASSIGNMENT_RE.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)
    return _sanitize_urls(text)


def _sanitize_urls(text: str) -> str:
    def replace(match: re.Match[str]) -> str:
        url = match.group(0)
        try:
            parts = urlsplit(url)
        except ValueError:
            return url
        query = parse_qsl(parts.query, keep_blank_values=True)
        if not query:
            return url
        sanitized_query = urlencode(
            [
                (key, "[REDACTED]" if key.lower() in SENSITIVE_QUERY_KEYS else value)
                for key, value in query
            ],
            doseq=True,
        )
        return urlunsplit((parts.scheme, parts.netloc, parts.path, sanitized_query, parts.fragment))

    return re.sub(r"https?://[^\s<>'\")]+", replace, text)

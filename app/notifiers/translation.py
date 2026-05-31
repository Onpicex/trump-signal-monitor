from __future__ import annotations

import httpx

from app.config import settings


async def translate_quote_to_zh(text: str | None) -> str | None:
    if not text or not text.strip():
        return None
    provider = settings.translation_provider.lower()
    if provider in {"", "disabled", "none"}:
        return None
    if provider == "deepseek":
        return await translate_openai_compatible(
            text.strip(),
            base_url=settings.translation_api_base_url or "https://api.deepseek.com",
            api_key=settings.translation_api_key or settings.deepseek_api_key,
            model=settings.translation_model or "deepseek-v4-flash",
        )
    if provider == "openai_compatible":
        return await translate_openai_compatible(
            text.strip(),
            base_url=settings.translation_api_base_url,
            api_key=settings.translation_api_key,
            model=settings.translation_model or "gpt-4.1-mini",
        )
    return None


async def translate_openai_compatible(
    text: str, base_url: str, api_key: str, model: str
) -> str | None:
    if not base_url or not api_key:
        return None
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "Translate the user's English quote into concise Simplified Chinese. Preserve company names, tickers, URLs, and speaker labels. Output only the translation.",
            },
            {"role": "user", "content": text[:4000]},
        ],
        "temperature": 0,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
    except Exception:
        return None
    try:
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None

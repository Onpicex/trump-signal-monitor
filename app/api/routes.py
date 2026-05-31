from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.notifiers.telegram import send_signal_alert, send_test_message
from app.security import validate_csrf
from app.scheduler import run_all_once, run_collector_by_name
from app.engine.discovery import (
    manual_test,
    reject_title_only_needs_review_candidates,
    reprocess_recent_raw_items,
    validate_legacy_discovery_signals,
)
from app.storage.db import (
    set_crypto_asset_status,
    set_entity_blacklist_status,
    set_managed_entity_status,
    set_watchlist_status,
    update_crypto_asset,
    update_entity_blacklist_item,
    update_managed_entity,
    upsert_crypto_asset,
    upsert_entity_blacklist_item,
    upsert_managed_entity,
)
from app.storage import queries

router = APIRouter(prefix="/api")


def _lang_param(request: Request) -> str:
    lang = request.query_params.get("lang", "zh")
    return lang if lang in {"zh", "en"} else "zh"


def _html_redirect(request: Request, path: str, suffix: str | None = None):
    accept = request.headers.get("accept", "")
    if "text/html" not in accept:
        return None
    query = f"lang={_lang_param(request)}"
    if suffix:
        query = f"{query}&{suffix}"
    return RedirectResponse(url=f"{path}?{query}", status_code=303)


def _html_redirect_back(request: Request, default_path: str, suffix: str | None = None):
    accept = request.headers.get("accept", "")
    if "text/html" not in accept:
        return None
    referer = request.headers.get("referer", "")
    path = default_path
    if "/blacklist" in referer:
        path = "/blacklist"
    elif "/entities" in referer:
        path = "/entities"
    return _html_redirect(request, path, suffix)


@router.get("/health")
def health():
    return {"status": "ok", "stats": queries.dashboard_stats()}


@router.get("/collectors")
def collectors():
    return queries.collector_status()


@router.get("/raw-items")
def raw_items(
    limit: int = 50,
    source: str | None = None,
    status: str | None = None,
    q: str | None = None,
    entity: str | None = None,
):
    return queries.recent_raw_items(limit, source=source, status=status, q=q, entity=entity)


@router.get("/signals")
def signals(
    limit: int = 50,
    level: str | None = None,
    source: str | None = None,
    ticker: str | None = None,
    entity: str | None = None,
    trump: str | None = None,
    discovery: str | None = None,
    kind: str | None = None,
    q: str | None = None,
):
    return queries.recent_signals(
        limit,
        level=level,
        source=source,
        ticker=ticker,
        entity=entity,
        trump=trump,
        discovery=discovery,
        signal_kind=kind,
        q=q,
    )


@router.get("/signals/{signal_id}")
def signal(signal_id: int):
    row = queries.signal_detail(signal_id)
    if not row:
        raise HTTPException(status_code=404, detail="Signal not found")
    return row


@router.get("/raw-items/{raw_item_id}")
def raw_item(raw_item_id: int):
    row = queries.raw_item_by_id(raw_item_id)
    if not row:
        raise HTTPException(status_code=404, detail="Raw item not found")
    return row


@router.get("/watchlist")
def watchlist(
    limit: int = 100,
    status: str | None = None,
    ticker: str | None = None,
    discovery: str | None = None,
    q: str | None = None,
):
    return queries.watchlist(limit, status=status, ticker=ticker, discovery=discovery, q=q)


@router.get("/discovery")
def discovery(
    limit: int = 100,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
):
    return queries.discovery_items(limit, status=status, ticker=ticker, q=q)


@router.get("/discovery/logs")
def discovery_logs(limit: int = 100, status: str | None = None, q: str | None = None):
    return queries.discovery_candidate_logs(limit, status=status, q=q)


@router.get("/candidates")
def candidates(
    limit: int = 100,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
):
    return queries.signal_candidates(limit, status=status, ticker=ticker, q=q)


@router.get("/alerts")
def alerts(limit: int = 100, status: str | None = None, q: str | None = None):
    return queries.recent_alerts(limit, status=status, q=q)


@router.get("/jobs")
def jobs(limit: int = 100, collector: str | None = None, status: str | None = None):
    return queries.recent_jobs(limit, collector=collector, status=status)


@router.get("/market")
def market(limit: int = 100, ticker: str | None = None, q: str | None = None):
    return queries.recent_market_snapshots(limit, ticker=ticker, q=q)


@router.get("/settings")
def settings_status():
    return queries.settings_status()


@router.get("/entities")
def entities(
    limit: int = 200,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
):
    return queries.managed_entities(limit, status=status, ticker=ticker, q=q)


@router.get("/crypto-assets")
def crypto_assets(
    limit: int = 200,
    status: str | None = None,
    symbol: str | None = None,
    q: str | None = None,
):
    return queries.crypto_assets(limit, status=status, symbol=symbol, q=q)


@router.get("/entity-blacklist")
def entity_blacklist(
    limit: int = 200,
    status: str | None = None,
    ticker: str | None = None,
    q: str | None = None,
):
    return queries.entity_blacklist(limit, status=status, ticker=ticker, q=q)


@router.post("/entities")
async def create_entity(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    upsert_managed_entity(
        {
            "company": form.get("company", "").strip(),
            "ticker": form.get("ticker", "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "ceos": form.get("ceos", "").strip(),
            "sector": form.get("sector", "").strip(),
            "status": form.get("status", "active"),
        }
    )
    redirect = _html_redirect_back(request, "/entities")
    if redirect:
        return redirect
    return {"status": "saved"}


@router.post("/entities/{entity_id}")
async def update_entity(entity_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    update_managed_entity(
        entity_id,
        {
            "company": form.get("company", "").strip(),
            "ticker": form.get("ticker", "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "ceos": form.get("ceos", "").strip(),
            "sector": form.get("sector", "").strip(),
            "status": form.get("status", "active"),
        },
    )
    redirect = _html_redirect_back(request, "/entities")
    if redirect:
        return redirect
    return {"status": "saved"}


@router.post("/entities/{entity_id}/status")
async def update_entity_status(entity_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    status_value = form.get("status", "active")
    set_managed_entity_status(entity_id, status_value)
    redirect = _html_redirect_back(request, "/entities")
    if redirect:
        return redirect
    return {"status": "saved", "entity_id": entity_id}


@router.post("/crypto-assets")
async def create_crypto_asset(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    upsert_crypto_asset(
        {
            "asset": form.get("asset", "").strip(),
            "symbol": form.get("symbol", "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "category": form.get("category", "").strip(),
            "status": form.get("status", "active"),
        }
    )
    redirect = _html_redirect(request, "/crypto-assets")
    if redirect:
        return redirect
    return {"status": "saved"}


@router.post("/crypto-assets/{asset_id}")
async def update_crypto_asset_item(asset_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    update_crypto_asset(
        asset_id,
        {
            "asset": form.get("asset", "").strip(),
            "symbol": form.get("symbol", "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "category": form.get("category", "").strip(),
            "status": form.get("status", "active"),
        },
    )
    redirect = _html_redirect(request, "/crypto-assets")
    if redirect:
        return redirect
    return {"status": "saved", "asset_id": asset_id}


@router.post("/crypto-assets/{asset_id}/status")
async def update_crypto_asset_status(asset_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    status_value = form.get("status", "active")
    set_crypto_asset_status(asset_id, status_value)
    redirect = _html_redirect(request, "/crypto-assets")
    if redirect:
        return redirect
    return {"status": "saved", "asset_id": asset_id}


@router.post("/entity-blacklist")
async def create_entity_blacklist_item(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    upsert_entity_blacklist_item(
        {
            "entity": form.get("entity", "").strip(),
            "ticker": form.get("ticker", "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "reason": form.get("reason", "").strip(),
            "status": form.get("status", "active"),
        }
    )
    redirect = _html_redirect_back(request, "/blacklist")
    if redirect:
        return redirect
    return {"status": "saved"}


@router.post("/entity-blacklist/{item_id}")
async def update_entity_blacklist(item_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    update_entity_blacklist_item(
        item_id,
        {
            "entity": form.get("entity", "").strip(),
            "ticker": form.get("ticker", "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "reason": form.get("reason", "").strip(),
            "status": form.get("status", "active"),
        },
    )
    redirect = _html_redirect_back(request, "/blacklist")
    if redirect:
        return redirect
    return {"status": "saved", "item_id": item_id}


@router.post("/entity-blacklist/{item_id}/status")
async def update_entity_blacklist_status(item_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    status_value = form.get("status", "active")
    set_entity_blacklist_status(item_id, status_value)
    redirect = _html_redirect_back(request, "/blacklist")
    if redirect:
        return redirect
    return {"status": "saved", "item_id": item_id}


@router.post("/watchlist/{watchlist_id}/status")
async def update_watchlist_status(watchlist_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    status_value = form.get("status", "active")
    set_watchlist_status(watchlist_id, status_value)
    redirect = _html_redirect(request, "/watchlist")
    if redirect:
        return redirect
    return {"status": "saved", "watchlist_id": watchlist_id}


@router.post("/discovery/{watchlist_id}/confirm")
async def confirm_discovery(watchlist_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    item = queries.watchlist_by_id(watchlist_id)
    if not item:
        raise HTTPException(status_code=404, detail="Discovery item not found")
    upsert_managed_entity(
        {
            "company": (form.get("company") or item["entity"]).strip(),
            "ticker": (form.get("ticker") or item.get("ticker") or "").strip().upper(),
            "aliases": form.get("aliases", "").strip(),
            "ceos": form.get("ceos", "").strip(),
            "sector": form.get("sector", "").strip(),
            "status": "active",
        }
    )
    set_watchlist_status(watchlist_id, "confirmed")
    redirect = _html_redirect(request, "/discovery")
    if redirect:
        return redirect
    return {"status": "confirmed", "watchlist_id": watchlist_id}


@router.post("/discovery/{watchlist_id}/status")
async def update_discovery_status(watchlist_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    status_value = form.get("status", "active")
    set_watchlist_status(watchlist_id, status_value)
    redirect = _html_redirect(request, "/discovery")
    if redirect:
        return redirect
    return {"status": "saved", "watchlist_id": watchlist_id}


@router.post("/discovery/test")
async def test_discovery(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    text = (form.get("text") or "").strip()
    if not text:
        redirect = _html_redirect(request, "/discovery", "test=empty")
        if redirect:
            return redirect
        return {"status": "empty", "matches": []}
    matches = manual_test(text)
    redirect = _html_redirect(request, "/discovery", f"test=done&matches={len(matches)}")
    if redirect:
        return redirect
    return {"status": "completed", "matches": matches}


@router.post("/discovery/reprocess")
async def reprocess_discovery(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    raw_limit = form.get("limit", "1000")
    try:
        limit = max(1, min(int(raw_limit), 5000))
    except ValueError:
        limit = 1000
    result = await reprocess_recent_raw_items(limit=limit)
    redirect = _html_redirect(
        request,
        "/discovery",
        f"reprocess=done&scanned={result['scanned']}&created={result['created_signals']}",
    )
    if redirect:
        return redirect
    return {"status": "completed", **result}


@router.post("/discovery/validate-legacy")
async def validate_legacy_discovery(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    raw_limit = form.get("limit", "500")
    try:
        limit = max(1, min(int(raw_limit), 2000))
    except ValueError:
        limit = 500
    result = await validate_legacy_discovery_signals(limit=limit)
    title_guard_result = reject_title_only_needs_review_candidates(limit=limit)
    redirect = _html_redirect(
        request,
        "/discovery",
        (
            "legacy_validation=done"
            f"&scanned={result['scanned']}"
            f"&passed={result['passed']}"
            f"&rejected={result['rejected']}"
            f"&needs_review={result['needs_review']}"
            f"&title_rejected={title_guard_result['rejected']}"
        ),
    )
    if redirect:
        return redirect
    return {"status": "completed", **result, "title_guard": title_guard_result}


def _redirect_after_form(request: Request):
    return _html_redirect(request, "/collectors")


@router.post("/collectors/{collector_name}/run")
async def run_collector(collector_name: str, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    ok = await run_collector_by_name(collector_name)
    if not ok:
        raise HTTPException(status_code=404, detail="Collector not found")
    redirect = _redirect_after_form(request)
    if redirect:
        return redirect
    return {"status": "completed", "collector": collector_name}


@router.post("/collectors/run-all")
async def run_all_collectors(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    await run_all_once()
    redirect = _redirect_after_form(request)
    if redirect:
        return redirect
    return {"status": "completed"}


@router.post("/alerts/{signal_id}/resend")
async def resend_alert(signal_id: int, request: Request):
    form = await request.form()
    validate_csrf(request, form)
    row = queries.signal_by_id(signal_id)
    if not row:
        raise HTTPException(status_code=404, detail="Signal not found")
    await send_signal_alert(row)
    latest = queries.signal_by_id(signal_id) or row
    telegram_status = latest.get("telegram_status", "unknown")
    redirect = _html_redirect(
        request,
        "/alerts",
        "resend=sent" if telegram_status == "sent" else "resend=failed",
    )
    if redirect:
        return redirect
    return {"status": telegram_status, "signal_id": signal_id}


@router.post("/telegram/test")
async def telegram_test(request: Request):
    form = await request.form()
    validate_csrf(request, form)
    ok, message = await send_test_message()
    redirect = _html_redirect(
        request,
        "/settings",
        "telegram_test=sent" if ok else "telegram_test=failed",
    )
    if redirect:
        return redirect
    return {"ok": ok, "message": message}

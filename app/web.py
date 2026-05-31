from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.i18n import template_context
from app.storage import queries

templates = Jinja2Templates(directory="app/templates")
router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def overview(request: Request):
    return templates.TemplateResponse(
        "overview.html",
        template_context(
            request,
            settings=settings,
            stats=queries.dashboard_stats(),
            collectors=queries.collector_status(),
            signals=queries.recent_signals(10),
            market_snapshots=queries.latest_market_snapshots(10),
        ),
    )


@router.get("/collectors", response_class=HTMLResponse)
def collectors(request: Request):
    return templates.TemplateResponse(
        "collectors.html",
        template_context(request, settings=settings, collectors=queries.collector_status()),
    )


@router.get("/raw-items", response_class=HTMLResponse)
def raw_items(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "raw_items.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            items=queries.recent_raw_items(
                100,
                source=params.get("source") or None,
                status=params.get("status") or None,
                q=params.get("q") or None,
                entity=params.get("entity") or None,
            ),
        ),
    )


@router.get("/raw-items/{raw_item_id}", response_class=HTMLResponse)
def raw_item_detail(request: Request, raw_item_id: int):
    raw_item = queries.raw_item_by_id(raw_item_id)
    return templates.TemplateResponse(
        "raw_item_detail.html",
        template_context(
            request,
            settings=settings,
            raw_item=raw_item,
            mentions=queries.mentions_for_raw_item(raw_item_id) if raw_item else [],
            signals=queries.signals_for_raw_item(raw_item_id) if raw_item else [],
            evidence_snapshots=queries.evidence_snapshots_for_raw_item(raw_item_id)
            if raw_item
            else [],
        ),
    )


@router.get("/signals", response_class=HTMLResponse)
def signals(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "signals.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            signals=queries.recent_signals(
                100,
                level=params.get("level") or None,
                source=params.get("source") or None,
                ticker=params.get("ticker") or None,
                entity=params.get("entity") or None,
                trump=params.get("trump") or None,
                discovery=params.get("discovery") or None,
                signal_kind=params.get("kind") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/signals/{signal_id}", response_class=HTMLResponse)
def signal_detail(request: Request, signal_id: int):
    signal = queries.signal_detail(signal_id)
    raw_item = queries.raw_item_by_id(signal["raw_item_id"]) if signal else None
    return templates.TemplateResponse(
        "signal_detail.html",
        template_context(
            request,
            settings=settings,
            signal=signal,
            raw_item=raw_item,
            mentions=queries.mentions_for_raw_item(raw_item["id"]) if raw_item else [],
            related_watchlist=queries.watchlist_for_entity(signal["entity"], signal["ticker"])
            if signal
            else [],
            candidate_validations=queries.signal_candidates_for_signal(signal_id) if signal else [],
            signal_alerts=queries.alerts_for_signal(signal_id) if signal else [],
            evidence_snapshots=queries.evidence_snapshots_for_signal(signal_id) if signal else [],
        ),
    )


@router.get("/watchlist", response_class=HTMLResponse)
def watchlist(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "watchlist.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            watchlist=queries.watchlist(
                status=params.get("status") or None,
                ticker=params.get("ticker") or None,
                discovery=params.get("discovery") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/market", response_class=HTMLResponse)
def market(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "market.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            snapshots=queries.recent_market_snapshots(
                200,
                ticker=params.get("ticker") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/discovery", response_class=HTMLResponse)
def discovery(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "discovery.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            stats=queries.discovery_stats(),
            items=queries.discovery_items(
                status=params.get("status") or None,
                ticker=params.get("ticker") or None,
                q=params.get("q") or None,
            ),
            logs=queries.discovery_candidate_logs(
                status=params.get("log_status") or None,
                q=params.get("log_q") or params.get("q") or None,
            ),
        ),
    )


@router.get("/candidates", response_class=HTMLResponse)
def candidates(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "candidates.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            stats=queries.candidate_stats(),
            candidates=queries.signal_candidates(
                status=params.get("status") or None,
                ticker=params.get("ticker") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/alerts", response_class=HTMLResponse)
def alerts(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "alerts.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            alerts=queries.recent_alerts(
                status=params.get("status") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/jobs", response_class=HTMLResponse)
def jobs(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "jobs.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            jobs=queries.recent_jobs(
                collector=params.get("collector") or None,
                status=params.get("status") or None,
            ),
        ),
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request):
    return templates.TemplateResponse(
        "settings.html",
        template_context(request, settings=settings, config_status=queries.settings_status()),
    )


@router.get("/entities", response_class=HTMLResponse)
def entities_page(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "entities.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            entities=queries.managed_entities(
                status=params.get("status") or None,
                ticker=params.get("ticker") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/crypto-assets", response_class=HTMLResponse)
def crypto_assets_page(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "crypto_assets.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            assets=queries.crypto_assets(
                status=params.get("status") or None,
                symbol=params.get("symbol") or None,
                q=params.get("q") or None,
            ),
        ),
    )


@router.get("/blacklist", response_class=HTMLResponse)
def blacklist_page(request: Request):
    params = dict(request.query_params)
    return templates.TemplateResponse(
        "blacklist.html",
        template_context(
            request,
            settings=settings,
            filters=params,
            blacklist=queries.entity_blacklist(
                status=params.get("status") or None,
                ticker=params.get("ticker") or None,
                q=params.get("q") or None,
            ),
        ),
    )

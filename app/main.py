from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import secrets

import uvicorn
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

load_dotenv()

from app.api.routes import router as api_router
from app.config import settings
from app.scheduler import create_scheduler, run_all_once
from app.engine.entity_seed import seed_crypto_assets, seed_managed_entities
from app.engine.discovery import reject_title_only_needs_review_candidates
from app.security import attach_csrf_cookie, csrf_token_for_request
from app.storage.db import backfill_evidence_snapshots, init_db
from app.web import router as web_router

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)
security = HTTPBasic(auto_error=False)


class CsrfCookieMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        csrf_token_for_request(request)
        response = await call_next(request)
        attach_csrf_cookie(request, response)
        return response


def require_auth(credentials: HTTPBasicCredentials | None = Depends(security)) -> None:
    if not settings.dashboard_basic_auth_user and not settings.dashboard_basic_auth_password:
        return
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Basic"},
        )
    valid_user = secrets.compare_digest(credentials.username, settings.dashboard_basic_auth_user)
    valid_password = secrets.compare_digest(
        credentials.password, settings.dashboard_basic_auth_password
    )
    if not (valid_user and valid_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = create_scheduler()
    scheduler.start()
    backfill_evidence_snapshots()
    reject_title_only_needs_review_candidates()
    asyncio.create_task(run_all_once())
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    init_db()
    seed_managed_entities()
    seed_crypto_assets()
    app = FastAPI(
        title=settings.app_name,
        dependencies=[Depends(require_auth)],
        lifespan=lifespan,
    )
    app.add_middleware(CsrfCookieMiddleware)
    app.include_router(api_router)
    app.include_router(web_router)
    app.mount("/static", StaticFiles(directory="app/static"), name="static")
    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.dashboard_host,
        port=settings.dashboard_port,
        reload=False,
    )

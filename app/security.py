from __future__ import annotations

import secrets
from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException, Request, status
from starlette.datastructures import FormData
from starlette.responses import Response

CSRF_COOKIE_NAME = "tsm_csrf"
CSRF_FORM_FIELD = "csrf_token"
CSRF_HEADER_NAME = "x-csrf-token"


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_token_for_request(request: Request) -> str:
    token = getattr(request.state, "csrf_token", None)
    if token:
        return str(token)
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    if cookie_token:
        request.state.csrf_token = cookie_token
        return cookie_token
    token = new_csrf_token()
    request.state.csrf_token = token
    return token


def attach_csrf_cookie(request: Request, response: Response) -> None:
    token = csrf_token_for_request(request)
    if request.cookies.get(CSRF_COOKIE_NAME) == token:
        return
    response.set_cookie(
        CSRF_COOKIE_NAME,
        token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
    )


def validate_csrf(request: Request, form: FormData | Mapping[str, Any] | None = None) -> None:
    expected = request.cookies.get(CSRF_COOKIE_NAME) or getattr(request.state, "csrf_token", "")
    provided = request.headers.get(CSRF_HEADER_NAME)
    if not provided and form is not None:
        value = form.get(CSRF_FORM_FIELD)
        provided = str(value) if value is not None else None
    if not expected or not provided or not secrets.compare_digest(str(expected), str(provided)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid CSRF token",
        )

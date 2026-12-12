"""Cookie tabanlı oturum ve CSRF doğrulama bağımlılıkları.

Oturum stateful'dur: sunucu tarafında iptal edilebilir. Ham token yalnızca
HttpOnly cookie'de tutulur; veritabanında SHA-256 özeti saklanır.
"""

from __future__ import annotations

import hmac
import re
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from . import crud, security
from .database import get_db
from .models import Session as UserSession
from .models import User
from .settings import settings

TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

UNAUTHORIZED_MESSAGE = "Oturum açmanız gerekiyor."
CSRF_MESSAGE = "CSRF doğrulaması başarısız. Lütfen sayfayı yenileyip tekrar deneyin."


def is_valid_token(value: Optional[str]) -> bool:
    return bool(value and TOKEN_PATTERN.fullmatch(value))


def session_cookie(request: Request) -> Optional[str]:
    return request.cookies.get(settings.session_cookie_name)


def csrf_cookie(request: Request) -> Optional[str]:
    return request.cookies.get(settings.csrf_cookie_name)


def _cookie_kwargs() -> dict:
    return {
        "path": "/",
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
    }


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        **_cookie_kwargs(),
    )


def set_csrf_cookie(response: Response, token: str) -> None:
    # JavaScript'in header'a ekleyebilmesi için HttpOnly DEĞİL.
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=token,
        max_age=settings.session_ttl_seconds,
        httponly=False,
        **_cookie_kwargs(),
    )


def set_auth_cookies(response: Response, token: str, csrf_token: str) -> None:
    set_session_cookie(response, token)
    set_csrf_cookie(response, csrf_token)


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(key=settings.session_cookie_name, **_cookie_kwargs())
    response.delete_cookie(key=settings.csrf_cookie_name, **_cookie_kwargs())


def resolve_session(request: Request, db: Session) -> Optional[UserSession]:
    token = session_cookie(request)
    if not is_valid_token(token):
        return None
    return crud.get_active_session(db, security.hash_token(token), security.utcnow())


def verify_csrf_pair(request: Request) -> None:
    """Giriş/kayıt öncesi çift gönderim (double-submit) CSRF kontrolü."""
    cookie = csrf_cookie(request)
    header = request.headers.get("X-CSRF-Token")
    if (
        not is_valid_token(cookie)
        or not is_valid_token(header)
        or not hmac.compare_digest(cookie, header)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=CSRF_MESSAGE)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Tüm korumalı endpoint'lerde oturum ve (unsafe metodlarda) CSRF zorunluluğu."""
    session = resolve_session(request, db)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=UNAUTHORIZED_MESSAGE,
            headers={"WWW-Authenticate": "Cookie"},
        )

    if not session.user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu hesap devre dışı.",
        )

    if request.method in UNSAFE_METHODS:
        cookie = csrf_cookie(request)
        header = request.headers.get("X-CSRF-Token")
        expected = session.csrf_token
        if (
            not is_valid_token(cookie)
            or not is_valid_token(header)
            or not hmac.compare_digest(cookie, expected)
            or not hmac.compare_digest(header, expected)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=CSRF_MESSAGE
            )

    return session.user

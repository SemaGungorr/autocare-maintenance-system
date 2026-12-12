"""Kayıt, giriş, çıkış ve oturum bilgisi endpoint'leri."""

from __future__ import annotations

import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import auth, crud, ratelimit, schemas, security
from ..database import get_db
from ..settings import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])
logger = logging.getLogger("autocare.auth")

# Kullanıcı bulunamadığında da aynı maliyetli doğrulama yapılarak
# giriş zamanlamasından hesap varlığı sızdırılması zorlaştırılır.
_DUMMY_HASH = security.hash_password("zamanlama-dengeleme-parolasi")

INVALID_CREDENTIALS = "E-posta veya parola hatalı."
DUPLICATE_EMAIL = "Bu e-posta adresi zaten kayıtlı."


def _open_session(db: Session, user, response: Response) -> str:
    token = security.generate_token()
    csrf_token = security.generate_token()
    expires_at = security.utcnow() + timedelta(
        seconds=settings.session_ttl_seconds
    )
    crud.create_session(
        db,
        user_id=user.id,
        token_hash=security.hash_token(token),
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    auth.set_auth_cookies(response, token, csrf_token)
    return csrf_token


def _log_failed_attempt(request: Request, guard: ratelimit.AuthGuard) -> None:
    """Yalnızca tuzlanmış anahtar özetlerini loglar; e-posta/IP ham haliyle yazılmaz."""
    request_id = getattr(request.state, "request_id", "-")
    logger.warning(
        "Başarısız kimlik doğrulama denemesi: request_id=%s ip=%s account=%s",
        request_id,
        guard.short_ip,
        guard.short_account,
        extra={
            "request_id": request_id,
            "ip_key": guard.short_ip,
            "account_key": guard.short_account,
        },
    )


@router.get("/csrf", response_model=schemas.CsrfOut)
def csrf_token(
    request: Request, response: Response, db: Session = Depends(get_db)
):
    """CSRF token'ını döndürür ve cookie'ye yazar.

    Giriş yapılmışsa oturumun token'ı döner; böylece sayfa yenilendiğinde
    cookie ile sunucu tarafındaki değer senkronize kalır.
    """
    session = auth.resolve_session(request, db)
    if session is not None:
        token = session.csrf_token
    else:
        candidate = auth.csrf_cookie(request)
        token = candidate if auth.is_valid_token(candidate) else security.generate_token()
    auth.set_csrf_cookie(response, token)
    return schemas.CsrfOut(csrf_token=token)


@router.post(
    "/register", response_model=schemas.AuthOut, status_code=status.HTTP_201_CREATED
)
def register(
    payload: schemas.RegisterIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(auth.verify_csrf_pair),
):
    guard = ratelimit.build_guard(request, payload.email)
    ratelimit.enforce_auth_limit(guard)
    try:
        user = crud.create_user(
            db, payload.email, security.hash_password(payload.password)
        )
    except IntegrityError:
        db.rollback()
        ratelimit.record_auth_failure(guard)
        _log_failed_attempt(request, guard)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=DUPLICATE_EMAIL,
        )

    ratelimit.clear_auth_failures(guard)
    csrf_token = _open_session(db, user, response)
    return schemas.AuthOut(
        user=schemas.UserOut.model_validate(user), csrf_token=csrf_token
    )


@router.post("/login", response_model=schemas.AuthOut)
def login(
    payload: schemas.LoginIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _csrf: None = Depends(auth.verify_csrf_pair),
):
    guard = ratelimit.build_guard(request, payload.email)
    ratelimit.enforce_auth_limit(guard)

    user = crud.get_user_by_email(db, payload.email)
    verified = security.verify_password(
        payload.password,
        user.password_hash if user is not None else _DUMMY_HASH,
    )
    if user is None or not verified:
        ratelimit.record_auth_failure(guard)
        _log_failed_attempt(request, guard)
        # Bilinmeyen hesap ve hatalı parola aynı durum/mesajı üretir.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
        )
    if not user.is_active:
        ratelimit.record_auth_failure(guard)
        _log_failed_attempt(request, guard)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu hesap devre dışı.",
        )

    ratelimit.clear_auth_failures(guard)
    crud.delete_expired_sessions(db, security.utcnow())
    csrf_token = _open_session(db, user, response)
    return schemas.AuthOut(
        user=schemas.UserOut.model_validate(user), csrf_token=csrf_token
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    _user=Depends(auth.get_current_user),
):
    session = auth.resolve_session(request, db)
    if session is not None:
        crud.revoke_session(db, session, security.utcnow())
    auth.clear_auth_cookies(response)
    return {"detail": "Oturum kapatıldı."}


@router.get("/me", response_model=schemas.UserOut)
def me(user=Depends(auth.get_current_user)):
    return user

"""Aşama 4: rate limiting, brute-force koruması ve güvenli loglama."""

from __future__ import annotations

import dataclasses

import pytest

from app import crud, main as main_module, ratelimit
from app import settings as settings_module
from app.routers import auth as auth_router_module
from app.settings import settings

TEST_EMAIL = "test@autocare.local"  # conftest ile aynı test hesabı


def apply_limits(monkeypatch, **overrides):
    patched = dataclasses.replace(settings, **overrides)
    monkeypatch.setattr(ratelimit, "settings", patched)
    monkeypatch.setattr(main_module, "settings", patched)
    monkeypatch.setattr(auth_router_module, "settings", patched)
    monkeypatch.setattr(settings_module, "settings", patched)
    return patched


def csrf_for(anonymous_client) -> str:
    return anonymous_client.get("/api/auth/csrf").json()["csrf_token"]


def login(client, email, password, csrf):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )


def test_sliding_window_limiter_enforces_window_and_reset(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(
        ratelimit.SlidingWindowLimiter,
        "_now",
        staticmethod(lambda: clock[0]),
    )
    limiter = ratelimit.SlidingWindowLimiter("test")

    assert limiter.consume("key", 2, 10) == (True, 0)
    assert limiter.consume("key", 2, 10) == (True, 0)
    allowed, retry_after = limiter.peek("key", 2, 10)
    assert allowed is False
    assert 1 <= retry_after <= 10
    assert limiter.count("key", 10) == 2

    clock[0] += 11
    assert limiter.consume("key", 2, 10) == (True, 0)
    assert limiter.count("key", 10) == 1

    limiter.reset("key")
    assert limiter.count("key", 10) == 0


def test_general_rate_limit_returns_standard_429_and_ignores_health_and_options(
    monkeypatch, anonymous_client
):
    apply_limits(monkeypatch, rate_limit_per_minute=2)
    ratelimit.reset_all()

    assert anonymous_client.get("/healthz").status_code == 200
    assert anonymous_client.get("/api/auth/csrf").status_code == 200
    assert anonymous_client.get("/api/meta/maintenance-types").status_code == 200

    blocked = anonymous_client.get("/api/auth/csrf")
    assert blocked.status_code == 429
    body = blocked.json()
    assert body["detail"] == ratelimit.GENERAL_BUSY_MESSAGE
    assert body["code"] == "rate_limited"
    assert body["request_id"] == blocked.headers["x-request-id"]
    assert int(blocked.headers["retry-after"]) >= 1

    assert anonymous_client.get("/healthz").status_code == 200
    preflight = anonymous_client.options(
        "/api/vehicles",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 200
    assert anonymous_client.get("/api/vehicles").status_code == 429


def test_general_limit_is_session_scoped_for_authenticated_requests(
    monkeypatch, client
):
    apply_limits(monkeypatch, rate_limit_per_minute=1)
    ratelimit.reset_all()

    assert client.get("/api/vehicles").status_code == 200
    assert client.get("/api/vehicles").status_code == 429

    # Aynı IP'den farklı (biçim olarak geçerli) oturum token'i yeni kovaya düşer.
    client.cookies.clear()
    client.cookies.set(settings.session_cookie_name, "b" * 43)
    response = client.get("/api/vehicles")
    assert response.status_code == 401, "Oturum geçersiz ama hız sınırı aşılmamalı."


def test_auth_account_limit_blocks_existing_and_missing_accounts_identically(
    monkeypatch, client, anonymous_client, credentials
):
    apply_limits(monkeypatch, auth_account_limit=2, auth_ip_limit=200)
    ratelimit.reset_all()
    csrf = csrf_for(anonymous_client)

    unknown_email = "kayitli-olmayan@autocare.local"
    for _ in range(2):
        assert login(anonymous_client, unknown_email, "YanlisParola123!", csrf).status_code == 401
    blocked_unknown = login(anonymous_client, unknown_email, "YanlisParola123!", csrf)
    assert blocked_unknown.status_code == 429

    for _ in range(2):
        assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 401
    blocked_known = login(anonymous_client, credentials["email"], "YanlisParola123!", csrf)
    assert blocked_known.status_code == 429

    for response in (blocked_unknown, blocked_known):
        assert response.json()["detail"] == ratelimit.AUTH_BUSY_MESSAGE
        assert response.json()["code"] == "rate_limited"
        assert int(response.headers["retry-after"]) >= 1
    assert (
        blocked_unknown.json()["detail"] == blocked_known.json()["detail"]
    ), "Hesap varlığı 429 yanıtından ayırt edilebilmemeli."
    assert anonymous_client.get("/api/auth/me").status_code == 401


def test_auth_ip_limit_catches_many_different_account_names(
    monkeypatch, anonymous_client
):
    apply_limits(monkeypatch, auth_ip_limit=3, auth_account_limit=10)
    ratelimit.reset_all()
    csrf = csrf_for(anonymous_client)

    for index in range(3):
        response = login(
            anonymous_client, f"deneme{index}@autocare.local", "YanlisParola123!", csrf
        )
        assert response.status_code == 401
    blocked = login(
        anonymous_client, "yeni@autocare.local", "YanlisParola123!", csrf
    )
    assert blocked.status_code == 429


def test_successful_login_clears_failed_attempt_history(
    monkeypatch, client, anonymous_client, credentials
):
    apply_limits(monkeypatch, auth_account_limit=2, auth_ip_limit=50)
    ratelimit.reset_all()
    csrf = csrf_for(anonymous_client)

    assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 401
    success = login(anonymous_client, credentials["email"], credentials["password"], csrf)
    assert success.status_code == 200
    # Başarılı giriş CSRF token'ını döndürür; sonraki denemeler yeni token'ı kullanır.
    csrf = success.json()["csrf_token"]
    assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 401
    assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 401
    assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 429


def test_failed_attempts_are_stored_only_as_hashed_keys(client, anonymous_client):
    ratelimit.reset_all()
    csrf = csrf_for(anonymous_client)
    assert login(anonymous_client, TEST_EMAIL, "YanlisParola123!", csrf).status_code == 401

    account_keys = ratelimit.auth_account_limiter.keys()
    ip_keys = ratelimit.auth_ip_limiter.keys()
    assert ratelimit.account_identifier(TEST_EMAIL) in account_keys
    assert TEST_EMAIL not in " ".join(account_keys)
    assert all(len(key) == 64 for key in account_keys + ip_keys)


def test_csrf_failure_does_not_consume_brute_force_budget(
    monkeypatch, client, anonymous_client, credentials
):
    apply_limits(monkeypatch, auth_account_limit=1, auth_ip_limit=50)
    ratelimit.reset_all()
    csrf = csrf_for(anonymous_client)

    missing_csrf = anonymous_client.post(
        "/api/auth/login",
        json={"email": credentials["email"], "password": "YanlisParola123!"},
    )
    assert missing_csrf.status_code == 403
    assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 401
    assert login(anonymous_client, credentials["email"], "YanlisParola123!", csrf).status_code == 429


def test_failed_login_log_masks_email_and_password(
    client, anonymous_client, credentials, caplog
):
    ratelimit.reset_all()
    csrf = csrf_for(anonymous_client)
    secret_password = "GizliParola987654!"

    with caplog.at_level("WARNING", logger="autocare.auth"):
        response = login(anonymous_client, credentials["email"], secret_password, csrf)

    assert response.status_code == 401
    assert "Başarısız kimlik doğrulama denemesi" in caplog.text
    assert credentials["email"] not in caplog.text
    assert secret_password not in caplog.text
    assert ratelimit.account_identifier(credentials["email"])[:12] in caplog.text


def test_unexpected_error_log_masks_secrets(client, monkeypatch, caplog):
    secret = "sifre=SirliParola555 email=sema@example.com token=" + "a" * 48

    def boom(_db):
        raise RuntimeError(secret)

    monkeypatch.setattr(crud, "get_vehicles", boom)
    with caplog.at_level("ERROR", logger="autocare"):
        response = client.get("/api/vehicles")

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert "SirliParola555" not in caplog.text
    assert "sema@example.com" not in caplog.text
    assert "a" * 48 not in caplog.text

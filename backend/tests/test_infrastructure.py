"""Aşama 5: güvenilir proxy sınırı ve DB URL yapılandırması."""

from __future__ import annotations

import dataclasses

from starlette.requests import Request

from app import ratelimit
from app.settings import load_settings


def make_request(peer: str, headers: dict[str, str] | None = None) -> Request:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/vehicles",
        "raw_path": b"/api/vehicles",
        "query_string": b"",
        "headers": [
            (key.lower().encode(), value.encode())
            for key, value in (headers or {}).items()
        ],
        "client": (peer, 40000),
        "server": ("testserver", 80),
    }
    return Request(scope)


def patch_proxy(monkeypatch, **overrides):
    patched = dataclasses.replace(ratelimit.settings, **overrides)
    monkeypatch.setattr(ratelimit, "settings", patched)
    return patched


def test_forwarded_for_ignored_when_proxy_trust_disabled(monkeypatch):
    patch_proxy(
        monkeypatch,
        trust_proxy_headers=False,
        trusted_proxy_hosts=("172.28.0.10",),
    )
    request = make_request(
        "172.28.0.10", {"X-Forwarded-For": "203.0.113.7"}
    )

    assert ratelimit.peer_is_trusted(request) is False
    expected = ratelimit._digest("ip:172.28.0.10")
    assert ratelimit.client_identifier(request) == expected


def test_forwarded_for_used_only_from_allowlisted_peer(monkeypatch):
    patch_proxy(
        monkeypatch,
        trust_proxy_headers=True,
        trusted_proxy_hosts=("172.28.0.10",),
    )
    trusted = make_request(
        "172.28.0.10", {"X-Forwarded-For": "203.0.113.7, 10.0.0.1"}
    )
    untrusted = make_request(
        "10.0.0.5", {"X-Forwarded-For": "203.0.113.7"}
    )

    assert ratelimit.peer_is_trusted(trusted) is True
    assert ratelimit.peer_is_trusted(untrusted) is False
    assert ratelimit.client_identifier(trusted) == ratelimit._digest(
        "ip:203.0.113.7"
    )
    assert ratelimit.client_identifier(untrusted) == ratelimit._digest("ip:10.0.0.5")


def test_cidr_allowlist_and_invalid_entry_do_not_widen_trust(monkeypatch):
    patch_proxy(
        monkeypatch,
        trust_proxy_headers=True,
        trusted_proxy_hosts=("gecersiz-deger", "172.28.0.0/24"),
    )
    assert ratelimit.peer_is_trusted(
        make_request("172.28.0.42", {"X-Forwarded-For": "198.51.100.9"})
    )
    assert not ratelimit.peer_is_trusted(
        make_request("172.29.0.42", {"X-Forwarded-For": "198.51.100.9"})
    )


def test_empty_trusted_proxy_list_fails_closed(monkeypatch):
    patch_proxy(monkeypatch, trust_proxy_headers=True, trusted_proxy_hosts=())
    request = make_request("172.28.0.10", {"X-Forwarded-For": "203.0.113.7"})

    assert ratelimit.peer_is_trusted(request) is False
    assert ratelimit.client_identifier(request) == ratelimit._digest("ip:172.28.0.10")


def test_database_url_alias_and_precedence(monkeypatch):
    monkeypatch.delenv("AUTOCARE_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:////data/autocare.db")
    assert load_settings().database_url == "sqlite:////data/autocare.db"

    monkeypatch.setenv("AUTOCARE_DATABASE_URL", "sqlite:///./oncelikli.db")
    assert load_settings().database_url == "sqlite:///./oncelikli.db"


def test_trusted_proxy_hosts_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_HOSTS", " 172.28.0.10 , 10.0.0.0/8 ")
    assert load_settings().trusted_proxy_hosts == ("172.28.0.10", "10.0.0.0/8")

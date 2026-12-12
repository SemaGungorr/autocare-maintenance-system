"""Ortam değişkenlerinden okunan uygulama ayarları.

Ek bağımlılık kullanılmaz; varsayılanlar mevcut geliştirme davranışını korur.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        parsed = int(value.strip())
    except ValueError:
        return default
    return max(minimum, min(maximum, parsed))


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return tuple(item.strip() for item in value.split(",") if item.strip())


COOKIE_SAMESITE_VALUES = frozenset({"lax", "strict", "none"})


@dataclass(frozen=True)
class Settings:
    environment: str
    database_url: str
    cors_origins: tuple[str, ...]
    cors_allow_credentials: bool
    log_level: str
    request_id_header: str
    session_ttl_seconds: int
    cookie_secure: bool
    cookie_samesite: str
    session_cookie_name: str
    csrf_cookie_name: str
    rate_limit_enabled: bool
    rate_limit_per_minute: int
    auth_ip_limit: int
    auth_account_limit: int
    auth_window_seconds: int
    trust_proxy_headers: bool
    # X-Forwarded-For yalnızca bu CIDR/IP listesindeki doğrudan peer'den gelirse okunur.
    # Boş liste + trust_proxy_headers=true = fail-closed (kimse güvenilmez).
    trusted_proxy_hosts: tuple[str, ...]
    # Bellekteki rate limit anahtarlarında ham IP/e-posta tutulmaz.
    # Süreç başına rastgele tuz; aynı değer istenirse ortamdan verilebilir.
    rate_limit_key_salt: str = field(default_factory=lambda: secrets.token_hex(16))

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    # Production'da Swagger/ReDoc/OpenAPI erişimi kapatılır.
    @property
    def docs_url(self) -> str | None:
        return None if self.is_production else "/docs"

    @property
    def redoc_url(self) -> str | None:
        return None if self.is_production else "/redoc"

    @property
    def openapi_url(self) -> str | None:
        return None if self.is_production else "/openapi.json"


def load_settings() -> Settings:
    environment = _env("APP_ENV", "development")
    is_production = environment.lower() in {"production", "prod"}

    samesite = _env("COOKIE_SAMESITE", "lax").lower()
    if samesite not in COOKIE_SAMESITE_VALUES:
        samesite = "lax"

    return Settings(
        environment=environment,
        # AUTOCARE_DATABASE_URL önceliklidir; DATABASE_URL genel ad için takip edilir.
        database_url=_env(
            "AUTOCARE_DATABASE_URL",
            _env("DATABASE_URL", "sqlite:///./autocare.db"),
        ),
        cors_origins=_env_list(
            "CORS_ALLOWED_ORIGINS",
            ("http://localhost:5173", "http://127.0.0.1:5173"),
        ),
        cors_allow_credentials=_env_bool("CORS_ALLOW_CREDENTIALS", True),
        log_level=_env("LOG_LEVEL", "INFO").upper(),
        request_id_header=_env("REQUEST_ID_HEADER", "X-Request-ID"),
        session_ttl_seconds=_env_int("SESSION_TTL_SECONDS", 8 * 60 * 60, 60, 7 * 24 * 60 * 60),
        # Secure varsayılanı production'da açılır; geliştirmede localhost HTTP için kapalıdır.
        cookie_secure=_env_bool("COOKIE_SECURE", is_production),
        cookie_samesite=samesite,
        session_cookie_name=_env("SESSION_COOKIE_NAME", "autocare_session"),
        csrf_cookie_name=_env("CSRF_COOKIE_NAME", "autocare_csrf"),
        rate_limit_enabled=_env_bool("RATE_LIMIT_ENABLED", True),
        # Genel sınır bilinçli olarak geniş tutuldu; ana brute-force koruması
        # auth_ip_limit ve auth_account_limit ile yapılır (yanlış pozitif azaltma).
        rate_limit_per_minute=_env_int("RATE_LIMIT_PER_MINUTE", 300, 1, 10_000),
        auth_ip_limit=_env_int("AUTH_IP_LIMIT", 30, 1, 1_000),
        auth_account_limit=_env_int("AUTH_ACCOUNT_LIMIT", 5, 1, 100),
        auth_window_seconds=_env_int("AUTH_WINDOW_SECONDS", 15 * 60, 60, 24 * 60 * 60),
        # Yalnızca güvenilir bir ters proxy varsa açılır; aksi halde
        # X-Forwarded-For taklidiyle sınırlar atlatılamaz.
        trust_proxy_headers=_env_bool("TRUST_PROXY_HEADERS", False),
        trusted_proxy_hosts=_env_list("TRUSTED_PROXY_HOSTS", ()),
        rate_limit_key_salt=_env("RATE_LIMIT_KEY_SALT", secrets.token_hex(16)),
    )


settings = load_settings()

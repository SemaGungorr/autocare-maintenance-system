"""Bağımlılıksız, süreç içi rate limiting ve başarısız giriş takibi.

Kayıtlar yalnızca bellekte tutulur ve anahtarlar tuzlanmış özetlerdir; ham IP,
e-posta veya parola ne bellekte ne de loglarda saklanır. Saat değişimlerinden
etkilenmemek için pencereler ``time.monotonic()`` ile ölçülür.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import math
import threading
import time
from collections import deque
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

from .settings import settings

GENERAL_WINDOW_SECONDS = 60
AUTH_BUSY_MESSAGE = "Çok fazla deneme yapıldı. Lütfen biraz sonra tekrar deneyin."
GENERAL_BUSY_MESSAGE = "Çok fazla istek gönderildi. Lütfen biraz sonra tekrar deneyin."


class SlidingWindowLimiter:
    """Kayan pencere sayacı. Eşzamanlı isteklerde thread-safe çalışır."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    @staticmethod
    def _now() -> float:
        return time.monotonic()

    def _prune(self, key: str, window: int) -> deque[float]:
        """Sözlükteki deque'i temizler; ``lock`` altında çağrılmalıdır."""
        events = self._events.setdefault(key, deque())
        cutoff = self._now() - window
        while events and events[0] <= cutoff:
            events.popleft()
        return events

    def peek(self, key: str, limit: int, window: int) -> tuple[bool, int]:
        """Sayacı artırmadan izin durumunu ve bekleme süresini döndürür."""
        with self._lock:
            events = self._prune(key, window)
            if not events:
                self._events.pop(key, None)
                return True, 0
            if len(events) < limit:
                return True, 0
            retry_after = max(1, math.ceil(window - (self._now() - events[0])))
            return False, retry_after

    def consume(self, key: str, limit: int, window: int) -> tuple[bool, int]:
        """İzin varsa bu isteği de sayara kaydeder (genel API sınırı)."""
        with self._lock:
            events = self._prune(key, window)
            if len(events) >= limit:
                retry_after = max(1, math.ceil(window - (self._now() - events[0])))
                return False, retry_after
            events.append(self._now())
            return True, 0

    def hit(self, key: str, window: int) -> None:
        """Bir başarısız denemeyi kaydeder (çalışma süresi dolan kayıtlar silinir)."""
        with self._lock:
            self._prune(key, window).append(self._now())

    def count(self, key: str, window: int) -> int:
        with self._lock:
            events = self._prune(key, window)
            if not events:
                self._events.pop(key, None)
            return len(events)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._events.clear()

    def keys(self) -> list[str]:
        with self._lock:
            return list(self._events)


general_limiter = SlidingWindowLimiter("general")
auth_ip_limiter = SlidingWindowLimiter("auth-ip")
auth_account_limiter = SlidingWindowLimiter("auth-account")


def reset_all() -> None:
    """Testler ve yönetim komutları için tüm sayaçları sıfırlar."""
    for limiter in (general_limiter, auth_ip_limiter, auth_account_limiter):
        limiter.reset_all()


def _digest(value: str) -> str:
    return hmac.new(
        settings.rate_limit_key_salt.encode("utf-8"),
        value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def peer_is_trusted(request: Request) -> bool:
    """Doğrudan TCP peer güvenilir proxy listesinde mi?

    ``X-Forwarded-For`` yalnızca hem ``TRUST_PROXY_HEADERS`` açık hem de
    isteği getiren peer ``TRUSTED_PROXY_HOSTS`` içindeyse okunur. Liste boşsa
    fail-closed davranılır: hiçbir başlığa güvenilmez.
    """
    if not settings.trust_proxy_headers or not settings.trusted_proxy_hosts:
        return False
    peer = request.client.host if request.client is not None else ""
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return False
    for entry in settings.trusted_proxy_hosts:
        try:
            if address in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            # Hatalı yapılandırma satırı sessizce güven genişletmez.
            continue
    return False


def client_identifier(request: Request) -> str:
    """İstemci IP'sinden tuzlanmış, geri döndürülemez bir anahtar üretir.

    Nginx ``X-Forwarded-For``'u ``$remote_addr`` ile ezerek gönderir; yalnızca
    güvenilir peer'den gelen değer kullanılır, aksi hâlde TCP peer esas alınır.
    """
    candidate = ""
    if peer_is_trusted(request):
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            candidate = forwarded.split(",", 1)[0].strip()
    if not candidate and request.client is not None:
        candidate = request.client.host or ""
    return _digest("ip:" + (candidate or "unknown"))


def session_identifier(token: str) -> str:
    """Oturum token'ından tuzlanmış anahtar üretir (ham token saklanmaz).

    Aynı NAT arkasındaki farklı oturumların genel sınırı paylaşmasını önler.
    """
    return _digest("session:" + token)


def account_identifier(email: str) -> str:
    """E-postadan tuzlanmış, hesap varlığını sızdırmayan anahtar üretir."""
    return _digest("account:" + email.strip().lower())


@dataclass(frozen=True)
class AuthGuard:
    """Bir giriş/kayıt denemesinin izlenebilir (ama anonim) anahtarları."""

    ip_key: str
    account_key: str

    @property
    def short_ip(self) -> str:
        return self.ip_key[:12]

    @property
    def short_account(self) -> str:
        return self.account_key[:12]


def build_guard(request: Request, email: str) -> AuthGuard:
    """İstek ve normalize e-postadan anonim izleme anahtarları üretir."""
    return AuthGuard(
        ip_key=client_identifier(request),
        account_key=account_identifier(email),
    )


def _auth_pairs(guard: AuthGuard):
    return (
        (auth_ip_limiter, guard.ip_key, settings.auth_ip_limit),
        (auth_account_limiter, guard.account_key, settings.auth_account_limit),
    )


def enforce_auth_limit(guard: AuthGuard) -> None:
    """Sınır aşıldıysa aynı 429 mesajıyla durdurur; hesap varlığı belli olmaz."""
    for limiter, key, limit in _auth_pairs(guard):
        allowed, retry_after = limiter.peek(key, limit, settings.auth_window_seconds)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=AUTH_BUSY_MESSAGE,
                headers={"Retry-After": str(retry_after)},
            )


def record_auth_failure(guard: AuthGuard) -> None:
    """Başarısız denemeyi IP ve hesap bazında güvenli biçimde kaydeder."""
    for limiter, key, _limit in _auth_pairs(guard):
        limiter.hit(key, settings.auth_window_seconds)


def clear_auth_failures(guard: AuthGuard) -> None:
    """Başarılı giriş sonrası hesaba ait başarısız deneme geçmişini temizler."""
    auth_account_limiter.reset(guard.account_key)


def failure_count(guard: AuthGuard) -> tuple[int, int]:
    """İzleme/test için (IP, hesap) başarısız deneme sayıları."""
    return (
        auth_ip_limiter.count(guard.ip_key, settings.auth_window_seconds),
        auth_account_limiter.count(guard.account_key, settings.auth_window_seconds),
    )

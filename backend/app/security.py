"""Parola ve oturum token'ları için kriptografik yardımcılar.

Yalnızca Python standart kütüphanesi kullanılır; ek bağımlılık gerekmez.
Parolalar asla düz metin saklanmaz; her kayıt için rastgele salt üretilir.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
from datetime import datetime, timezone

try:
    # hashlib.scrypt her Python derlemesinde bulunmaz (OpenSSL desteği gerekir).
    # cryptography, scrypt KDF'i için taşınabilir ve bakımlı bir yedek sağlar.
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt as _CryptographyScrypt
except ImportError:  # pragma: no cover - yalnızca eksik bağımlılıkta
    _CryptographyScrypt = None

# scrypt parametreleri: OWASP önerisi (N=2^14, r=8, p=1).
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16

# Daha zayıf parametrelerle üretilmiş hash'ler kabul edilmez.
MIN_SCRYPT_N = 2**14
MIN_SCRYPT_R = 8
MIN_SCRYPT_P = 1


def utcnow() -> datetime:
    """Veritabanında saklanan naive UTC zamanı üretir."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _scrypt(
    password: bytes, salt: bytes, n: int, r: int, p: int, dklen: int
) -> bytes:
    if hasattr(hashlib, "scrypt"):
        return hashlib.scrypt(
            password, salt=salt, n=n, r=r, p=p, dklen=dklen
        )
    if _CryptographyScrypt is None:
        raise RuntimeError(
            "scrypt desteklenmiyor: cryptography bağımlılığı yüklü değil."
        )
    return _CryptographyScrypt(
        salt=salt, length=dklen, n=n, r=r, p=p
    ).derive(password)


def hash_password(password: str) -> str:
    """scrypt ile tuzlanmış parola hash'i döndürür.

    Biçim: ``scrypt$N$r$p$salt$hash`` (salt ve hash URL-safe base64).
    """
    salt = secrets.token_bytes(SALT_BYTES)
    derived = _scrypt(
        password.encode("utf-8"), salt, SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_DKLEN
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64encode(salt)}${_b64encode(derived)}"


def verify_password(password: str, stored: str) -> bool:
    """Saklanan hash'i sabit zamanlı karşılaştırma ile doğrular."""
    try:
        algorithm, n_value, r_value, p_value, salt_value, digest_value = stored.split("$")
        if algorithm != "scrypt":
            return False
        n, r, p = int(n_value), int(r_value), int(p_value)
        if n < MIN_SCRYPT_N or r < MIN_SCRYPT_R or p < MIN_SCRYPT_P:
            return False
        salt = _b64decode(salt_value)
        expected = _b64decode(digest_value)
        if len(salt) != SALT_BYTES or len(expected) != SCRYPT_DKLEN:
            return False
        actual = _scrypt(
            password.encode("utf-8"), salt, n, r, p, len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, binascii.Error):
        return False


def generate_token() -> str:
    """Oturum/CSRF için yüksek entropili, URL-safe rastgele değer."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Oturum token'ını veritabanında saklamak için tek yönlü özetler."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

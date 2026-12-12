"""Log kayıtlarına hassas veri sızmasını engelleyen maskeleme yardımcıları.

İstek gövdesi, cookie veya header ham haliyle asla loglanmaz. Hata mesajları
ve özetler bu modülden geçirilerek parola, token ve e-posta gibi değerler
maskelenir.
"""

from __future__ import annotations

import re

_SECRET_PAIR = re.compile(
    r"(?i)\b(password|parola|sifre|şifre|token|csrf|secret|api[_-]?key|authorization|cookie)"
    r"\b\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;}\]]+)"
)
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_LONG_TOKEN = re.compile(r"\b[A-Za-z0-9_-]{32,}\b")
MAX_LOG_LENGTH = 500


def redact(value: object) -> str:
    """Hassas değerleri maskeler, uzun log mesajlarını kısaltır."""
    text = str(value)
    text = _SECRET_PAIR.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)
    text = _BEARER.sub("Bearer [REDACTED]", text)
    text = _EMAIL.sub("[REDACTED_EMAIL]", text)
    text = _LONG_TOKEN.sub("[REDACTED_TOKEN]", text)
    if len(text) > MAX_LOG_LENGTH:
        text = text[:MAX_LOG_LENGTH] + "...[KISALTILDI]"
    return text


def safe_exception(exc: Exception) -> str:
    """Traceback yerine tür ve maskelenmiş kısa mesaj üretir."""
    return f"{type(exc).__name__}: {redact(exc)}"

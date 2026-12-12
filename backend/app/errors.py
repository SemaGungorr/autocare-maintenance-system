"""Tüm API hata yanıtları için tek gövde biçimi.

``detail`` alanı korunur; mevcut frontend bu alanı okur. ``code`` ve
``request_id`` ek alanları istemci sözleşmesini bozmadan standardize eder.
"""

from __future__ import annotations

from fastapi import Request

ERROR_CODES: dict[int, str] = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
    503: "service_unavailable",
}

INTERNAL_MESSAGE = "Sunucuda beklenmeyen bir hata oluştu."
VALIDATION_CODE = "validation_error"


def error_code(status_code: int) -> str:
    return ERROR_CODES.get(status_code, "error")


def error_payload(
    request: Request | None,
    status_code: int,
    detail: object,
    code: str | None = None,
) -> dict:
    request_id = getattr(getattr(request, "state", None), "request_id", "-") or "-"
    return {
        "detail": detail,
        "code": code or error_code(status_code),
        "request_id": request_id,
    }

import logging
import re
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import errors, logging_utils, ratelimit
from .auth import is_valid_token
from .database import Base, engine, get_db
from .routers import auth, maintenances, meta, reports, stats, vehicles
from .settings import settings

class RequestIdFilter(logging.Filter):
    """request_id taşımayan log kayıtlarına güvenli bir varsayılan ekler."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = "-"
        return True


logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s",
)
for handler in logging.getLogger().handlers:
    handler.addFilter(RequestIdFilter())
logger = logging.getLogger("autocare")

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AutoCare API",
    version="0.1.0",
    description="Araç bakım takip sistemi REST API'si",
    docs_url=settings.docs_url,
    redoc_url=settings.redoc_url,
    openapi_url=settings.openapi_url,
)

# Cookie tabanlı oturum için joker origin kullanılamaz; allow_credentials
# yalnızca açıkça listelenen origin'lerle birlikte güvenlidir.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
    expose_headers=[settings.request_id_header],
)

REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
RATE_LIMITED_PATH_PREFIX = "/api/"


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Request ID, güvenlik header'ları ve genel API hız sınırı."""
    supplied = request.headers.get(settings.request_id_header, "")
    request_id = supplied if REQUEST_ID_PATTERN.fullmatch(supplied) else uuid.uuid4().hex
    request.state.request_id = request_id

    retry_after = 0
    rate_limited = False
    if (
        settings.rate_limit_enabled
        and request.method != "OPTIONS"
        and request.url.path.startswith(RATE_LIMITED_PATH_PREFIX)
    ):
        session_token = request.cookies.get(settings.session_cookie_name, "")
        # Geçerli oturum varsa sınır oturum bazlıdır; aksi hâlde IP bazlı.
        # Böylece aynı NAT arkasındaki kullanıcılar birbirini bloke etmez.
        key = (
            ratelimit.session_identifier(session_token)
            if is_valid_token(session_token)
            else ratelimit.client_identifier(request)
        )
        allowed, retry_after = ratelimit.general_limiter.consume(
            key,
            settings.rate_limit_per_minute,
            ratelimit.GENERAL_WINDOW_SECONDS,
        )
        rate_limited = not allowed

    if rate_limited:
        response = JSONResponse(
            status_code=429,
            content=errors.error_payload(
                request, 429, ratelimit.GENERAL_BUSY_MESSAGE
            ),
            headers={"Retry-After": str(retry_after)},
        )
    else:
        try:
            response = await call_next(request)
        except Exception as exc:
            # 500 yanıtı ServerErrorMiddleware'de üretilirse bu middleware'in
            # header'ları eklenemez; aynı handler ile burada üretiyoruz.
            response = await unexpected_error_handler(request, exc)
    response.headers[settings.request_id_header] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


app.include_router(auth.router)
app.include_router(vehicles.router)
app.include_router(maintenances.router)
app.include_router(stats.router)
app.include_router(meta.router)
app.include_router(reports.router)


@app.get("/healthz", tags=["health"])
def healthz():
    """Liveness: süreç ayakta mı? Veritabanına dokunmaz."""
    return {"status": "ok", "service": "autocare"}


@app.get("/readyz", tags=["health"])
def readyz(request: Request, db: Session = Depends(get_db)):
    """Readiness: veritabanı sorgu kabul ediyor mu?"""
    request_id = getattr(request.state, "request_id", "-")
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error(
            "Veritabanı readiness kontrolü başarısız: request_id=%s hata=%s",
            request_id,
            logging_utils.safe_exception(exc),
            extra={"request_id": request_id},
        )
        return JSONResponse(
            status_code=503,
            content={"status": "unready", "database": "error"},
        )
    return {"status": "ready", "database": "ok"}


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    """FastAPI/Starlette hatalarını standart gövdeye sarar."""
    return JSONResponse(
        status_code=exc.status_code,
        content=errors.error_payload(request, exc.status_code, exc.detail),
        headers=dict(exc.headers or {}),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    validation_errors = []
    for error in exc.errors():
        location = [
            str(part)
            for part in error.get("loc", [])
            if part not in ("body", "query", "path")
        ]
        validation_errors.append(
            {
                "field": ".".join(location),
                "message": error.get("msg", "Geçersiz değer."),
            }
        )
    return JSONResponse(
        status_code=422,
        content=errors.error_payload(
            request, 422, validation_errors, errors.VALIDATION_CODE
        ),
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "-")
    # Ham exception/traceback loglanmaz; hassas değerler maskelenir.
    logger.error(
        "Beklenmeyen bir API hatası oluştu: request_id=%s hata=%s",
        request_id,
        logging_utils.safe_exception(exc),
        extra={"request_id": request_id},
    )
    return JSONResponse(
        status_code=500,
        content=errors.error_payload(request, 500, errors.INTERNAL_MESSAGE),
    )

import dataclasses
import re
from datetime import date, timedelta

from fastapi import Response
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import auth, crud, models, security
from app.crud import shift_month
from app.config import (
    DEFAULT_INTERVAL,
    MAINTENANCE_TYPES,
    SERVICE_INTERVALS,
    get_interval,
)
from app.main import app
from app.database import DATABASE_URL, SessionLocal, get_db
from app.settings import load_settings, settings


def vehicle_payload(plate="34 ABC 123", mileage=100_000, **overrides):
    payload = {
        "plate": plate,
        "brand": "Toyota",
        "model": "Corolla",
        "year": 2019,
        "mileage": mileage,
    }
    payload.update(overrides)
    return payload


def maintenance_payload(mileage=100_000, **overrides):
    payload = {
        "type": "Yağ Değişimi",
        "date": (date.today() - timedelta(days=400)).isoformat(),
        "mileage": mileage,
        "cost": 1250.5,
    }
    payload.update(overrides)
    return payload


def add_vehicle(client, **overrides):
    response = client.post("/api/vehicles", json=vehicle_payload(**overrides))
    assert response.status_code == 201
    return response.json()


def add_maintenance(client, vehicle_id, **overrides):
    response = client.post(
        f"/api/vehicles/{vehicle_id}/maintenances",
        json=maintenance_payload(**overrides),
    )
    assert response.status_code == 201
    return response.json()


def test_settings_defaults_env_overrides_and_single_db_source(monkeypatch):
    base = load_settings()
    assert base.environment == "development"
    assert base.database_url.startswith("sqlite:///")
    assert base.cors_origins == (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )
    assert base.cors_allow_credentials is True
    assert base.docs_url == "/docs"
    assert base.redoc_url == "/redoc"
    assert base.openapi_url == "/openapi.json"
    assert DATABASE_URL == settings.database_url

    monkeypatch.setenv("APP_ENV", "production")
    production = load_settings()
    assert production.is_production
    assert production.docs_url is None
    assert production.redoc_url is None
    assert production.openapi_url is None

    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://app.example, https://admin.example")
    monkeypatch.setenv("CORS_ALLOW_CREDENTIALS", "false")
    custom = load_settings()
    assert custom.cors_origins == ("https://app.example", "https://admin.example")
    assert custom.cors_allow_credentials is False


def test_cors_allows_credentials_only_for_configured_origins(client):
    preflight = client.options(
        "/api/vehicles",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert preflight.headers["access-control-allow-credentials"] == "true"
    assert "GET" in preflight.headers["access-control-allow-methods"]
    assert "x-csrf-token" in preflight.headers["access-control-allow-headers"].lower()

    blocked = client.options(
        "/api/vehicles",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert blocked.status_code == 400
    assert "access-control-allow-origin" not in blocked.headers


def test_docs_available_in_development_and_disabled_in_production_settings(client):
    assert app.docs_url == settings.docs_url == "/docs"
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_healthz_liveness_and_readyz_readiness_are_separate(client):
    alive = client.get("/healthz")
    assert alive.status_code == 200
    assert alive.json() == {"status": "ok", "service": "autocare"}

    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "ok"}


def test_readyz_returns_503_without_leaking_database_error():
    class BrokenSession:
        def execute(self, _statement):
            raise RuntimeError("gizli-veritabani-detayi")

    def broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db
    try:
        with TestClient(app) as error_client:
            response = error_client.get("/readyz")
        assert response.status_code == 503
        assert response.json() == {"status": "unready", "database": "error"}
        assert "gizli-veritabani-detayi" not in response.text
    finally:
        app.dependency_overrides.clear()


def test_security_headers_and_request_id_on_success_and_error(client):
    ok = client.get("/healthz")
    assert ok.headers["x-content-type-options"] == "nosniff"
    assert ok.headers["x-frame-options"] == "DENY"
    assert ok.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in ok.headers["permissions-policy"]
    assert ok.headers["cache-control"] == "no-store"
    assert re.fullmatch(r"[0-9a-f]{32}", ok.headers["x-request-id"])

    error = client.post("/api/vehicles", json={"plate": ""})
    assert error.status_code == 422
    assert error.headers["x-content-type-options"] == "nosniff"
    assert re.fullmatch(r"[0-9a-f]{32}", error.headers["x-request-id"])


def test_request_id_header_is_validated_before_echo(client):
    echoed = client.get("/healthz", headers={"X-Request-ID": "trace-123"})
    assert echoed.headers["x-request-id"] == "trace-123"

    replaced = client.get("/healthz", headers={"X-Request-ID": "bad id / trace"})
    assert replaced.headers["x-request-id"] != "bad id / trace"
    assert re.fullmatch(r"[0-9a-f]{32}", replaced.headers["x-request-id"])


def test_request_id_is_written_to_error_logs(client, caplog, monkeypatch):
    def boom(_db):
        raise RuntimeError("beklenmeyen test hatası")

    monkeypatch.setattr(crud, "get_vehicles", boom)
    with caplog.at_level("ERROR", logger="autocare"):
        response = client.get("/api/vehicles")

    assert response.status_code == 500
    assert response.json()["detail"] == "Sunucuda beklenmeyen bir hata oluştu."
    assert response.headers["x-request-id"] in caplog.text


def test_password_hashing_uses_salted_scrypt_and_rejects_weak_stored_hashes():
    password = "GuvenliBirParola123!"
    first = security.hash_password(password)
    second = security.hash_password(password)

    assert first != second, "Aynı parola için farklı salt üretilmeli."
    assert password not in first
    parts = first.split("$")
    assert parts[0] == "scrypt"
    assert int(parts[1]) >= 2**14 and int(parts[2]) >= 8 and int(parts[3]) >= 1

    assert security.verify_password(password, first) is True
    assert security.verify_password(password, second) is True
    assert security.verify_password("yanlis-parola", first) is False
    assert security.verify_password(password, "bozuk") is False
    assert security.verify_password(password, "scrypt$1$1$1$a$b") is False


def test_session_tokens_are_random_and_hashed_for_storage():
    first = security.generate_token()
    second = security.generate_token()
    assert first != second
    assert len(first) >= 40
    assert security.hash_token(first) == security.hash_token(first)
    assert security.hash_token(first) != security.hash_token(second)
    assert first not in security.hash_token(first)


def test_settings_cookie_and_session_defaults(monkeypatch):
    base = load_settings()
    assert base.session_ttl_seconds == 8 * 60 * 60
    assert base.cookie_secure is False
    assert base.cookie_samesite == "lax"
    assert base.session_cookie_name == "autocare_session"
    assert base.csrf_cookie_name == "autocare_csrf"

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    assert load_settings().cookie_secure is True

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("COOKIE_SAMESITE", "strict")
    monkeypatch.setenv("SESSION_TTL_SECONDS", "60")
    custom = load_settings()
    assert custom.cookie_secure is True
    assert custom.cookie_samesite == "strict"
    assert custom.session_ttl_seconds == 60


def _cookie_headers(response) -> list[str]:
    headers = response.headers
    for name in ("get_list", "getlist"):
        getter = getattr(headers, name, None)
        if getter is not None:
            return getter("set-cookie")
    value = headers.get("set-cookie")
    return [value] if value else []


def test_unauthenticated_api_requests_are_rejected(anonymous_client):
    assert anonymous_client.get("/api/vehicles").status_code == 401
    assert anonymous_client.get("/api/dashboard").status_code == 401
    assert anonymous_client.get("/api/reports/monthly-costs").status_code == 401
    assert (
        anonymous_client.post("/api/vehicles", json=vehicle_payload()).status_code
        == 401
    )
    assert anonymous_client.get("/api/auth/me").status_code == 401
    # Statik meta veri ve health endpoint'leri kimlik doğrulamasız erişilebilir.
    assert anonymous_client.get("/api/meta/maintenance-types").status_code == 200
    assert anonymous_client.get("/healthz").status_code == 200


def test_invalid_session_cookie_is_rejected(anonymous_client):
    anonymous_client.cookies.set(settings.session_cookie_name, "sahte-oturum-tokeni")
    response = anonymous_client.get("/api/vehicles")
    assert response.status_code == 401
    assert response.json()["detail"] == "Oturum açmanız gerekiyor."


def test_login_with_wrong_password_does_not_create_session(
    anonymous_client, client, credentials
):
    csrf_token = anonymous_client.get("/api/auth/csrf").json()["csrf_token"]
    response = anonymous_client.post(
        "/api/auth/login",
        json={"email": credentials["email"], "password": "YanlisParola123!"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "E-posta veya parola hatalı."
    assert anonymous_client.get("/api/auth/me").status_code == 401
    assert all(
        not header.startswith(settings.session_cookie_name + "=")
        for header in _cookie_headers(response)
    )


def test_login_and_state_changes_require_csrf(anonymous_client, client, credentials):
    anonymous_client.get("/api/auth/csrf")
    missing = anonymous_client.post("/api/auth/login", json=credentials)
    assert missing.status_code == 403
    assert "CSRF" in missing.json()["detail"]

    wrong = client.post(
        "/api/vehicles", json=vehicle_payload(), headers={"X-CSRF-Token": "yanlis"}
    )
    assert wrong.status_code == 403
    assert "CSRF" in wrong.json()["detail"]

    saved = client.csrf_token
    client.csrf_token = ""
    try:
        absent = client.post("/api/vehicles", json=vehicle_payload())
        assert absent.status_code == 403
    finally:
        client.csrf_token = saved


def test_csrf_token_is_bound_to_session_and_rotated_on_login(
    anonymous_client, client, credentials
):
    before = anonymous_client.get("/api/auth/csrf").json()["csrf_token"]
    login = anonymous_client.post(
        "/api/auth/login",
        json=credentials,
        headers={"X-CSRF-Token": before},
    )
    assert login.status_code == 200
    after = login.json()["csrf_token"]
    assert after != before

    stale = anonymous_client.post(
        "/api/vehicles", json=vehicle_payload(), headers={"X-CSRF-Token": before}
    )
    assert stale.status_code == 403

    created = anonymous_client.post(
        "/api/vehicles", json=vehicle_payload(), headers={"X-CSRF-Token": after}
    )
    assert created.status_code == 201


def test_logout_revokes_session_and_clears_cookies(client):
    assert client.get("/api/vehicles").status_code == 200
    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200
    assert client.get("/api/vehicles").status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert settings.session_cookie_name not in client.cookies
    assert settings.csrf_cookie_name not in client.cookies


def test_session_cookie_flags_and_env_based_secure(
    anonymous_client, client, credentials, monkeypatch
):
    csrf_token = anonymous_client.get("/api/auth/csrf").json()["csrf_token"]
    login = anonymous_client.post(
        "/api/auth/login", json=credentials, headers={"X-CSRF-Token": csrf_token}
    )
    assert login.status_code == 200

    cookies = _cookie_headers(login)
    session_header = next(
        header
        for header in cookies
        if header.startswith(settings.session_cookie_name + "=")
    )
    csrf_header = next(
        header for header in cookies if header.startswith(settings.csrf_cookie_name + "=")
    )
    assert "httponly" in session_header.lower()
    assert "httponly" not in csrf_header.lower()
    assert "samesite=lax" in session_header.lower()
    assert "samesite=lax" in csrf_header.lower()
    assert f"Max-Age={settings.session_ttl_seconds}" in session_header
    assert "secure" not in session_header.lower()

    monkeypatch.setattr(auth, "settings", dataclasses.replace(settings, cookie_secure=True))
    production = Response()
    auth.set_auth_cookies(production, "ornek-token", "ornek-csrf")
    assert all("secure" in header.lower() for header in _cookie_headers(production))


def test_expired_session_is_rejected(client):
    with SessionLocal() as db:
        stored = db.scalars(
            select(models.Session).order_by(models.Session.id.desc())
        ).first()
        assert stored is not None
        stored.expires_at = security.utcnow() - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/vehicles").status_code == 401


def test_deactivated_user_cannot_use_existing_session(client):
    with SessionLocal() as db:
        user = db.scalars(select(models.User).limit(1)).first()
        assert user is not None
        user.is_active = False
        db.commit()
    response = client.get("/api/vehicles")
    assert response.status_code == 403
    assert response.json()["detail"] == "Bu hesap devre dışı."


def test_me_returns_current_user(client, credentials):
    response = client.get("/api/auth/me")
    assert response.status_code == 200
    assert response.json()["email"] == credentials["email"]


def test_vehicle_crud_and_duplicate_plate(client):
    created = add_vehicle(client, plate="34 abc 123")
    assert created["plate"] == "34 ABC 123"
    assert set(created) == {"id", "plate", "brand", "model", "year", "mileage", "created_at"}

    listing = client.get("/api/vehicles")
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [created["id"]]

    detail = client.get(f"/api/vehicles/{created['id']}")
    assert detail.status_code == 200
    assert detail.json()["brand"] == "Toyota"

    duplicate = client.post("/api/vehicles", json=vehicle_payload(plate="34 ABC 123"))
    assert duplicate.status_code == 409

    updated = client.put(
        f"/api/vehicles/{created['id']}",
        json=vehicle_payload(plate="34 ABC 123", year=2020, mileage=110_000),
    )
    assert updated.status_code == 200
    assert updated.json()["year"] == 2020

    deleted = client.delete(f"/api/vehicles/{created['id']}")
    assert deleted.status_code == 200
    assert client.get(f"/api/vehicles/{created['id']}").status_code == 404


def test_maintenance_creation_updates_vehicle_mileage(client):
    vehicle = add_vehicle(client, mileage=100_000)

    record = add_maintenance(client, vehicle["id"], mileage=120_000)
    assert set(record) == {"id", "vehicle_id", "type", "date", "mileage", "cost"}
    assert record["mileage"] == 120_000

    refreshed = client.get(f"/api/vehicles/{vehicle['id']}").json()
    assert refreshed["mileage"] == 120_000

    # Daha düşük km'li bakım araç kilometresini düşürmemeli.
    add_maintenance(client, vehicle["id"], mileage=90_000)
    assert client.get(f"/api/vehicles/{vehicle['id']}").json()["mileage"] == 120_000


def test_vehicle_mileage_cannot_be_below_maintenance_mileage(client):
    vehicle = add_vehicle(client, mileage=100_000)
    add_maintenance(client, vehicle["id"], mileage=120_000)

    too_low = client.put(
        f"/api/vehicles/{vehicle['id']}",
        json=vehicle_payload(mileage=110_000),
    )
    assert too_low.status_code == 422
    assert "120.000" in too_low.json()["detail"]
    assert client.get(f"/api/vehicles/{vehicle['id']}").json()["mileage"] == 120_000

    allowed = client.put(
        f"/api/vehicles/{vehicle['id']}",
        json=vehicle_payload(mileage=130_000),
    )
    assert allowed.status_code == 200
    assert allowed.json()["mileage"] == 130_000


def test_maintenance_update_and_delete(client):
    vehicle = add_vehicle(client, mileage=50_000)
    record = add_maintenance(client, vehicle["id"], mileage=60_000, cost=1000)
    assert client.get(f"/api/vehicles/{vehicle['id']}").json()["mileage"] == 60_000

    url = f"/api/vehicles/{vehicle['id']}/maintenances/{record['id']}"
    updated = client.put(
        url,
        json=maintenance_payload(
            type="Fren Bakımı",
            date=(date.today() - timedelta(days=5)).isoformat(),
            mileage=80_000,
            cost=2450.75,
        ),
    )
    assert updated.status_code == 200
    assert updated.json()["type"] == "Fren Bakımı"
    assert updated.json()["mileage"] == 80_000
    assert updated.json()["cost"] == 2450.75
    assert client.get(f"/api/vehicles/{vehicle['id']}").json()["mileage"] == 80_000

    history = client.get(f"/api/vehicles/{vehicle['id']}/maintenances").json()
    assert len(history) == 1
    assert history[0]["type"] == "Fren Bakımı"

    deleted = client.delete(url)
    assert deleted.status_code == 200
    # Silme aracın kilometresini düşürmez.
    assert client.get(f"/api/vehicles/{vehicle['id']}").json()["mileage"] == 80_000
    assert client.get(f"/api/vehicles/{vehicle['id']}/maintenances").json() == []
    assert client.delete(url).status_code == 404


def test_maintenance_endpoints_return_404_for_missing_records(client):
    assert client.put(
        "/api/vehicles/9999/maintenances/1", json=maintenance_payload()
    ).status_code == 404
    assert client.delete("/api/vehicles/9999/maintenances/1").status_code == 404

    vehicle = add_vehicle(client)
    assert client.put(
        f"/api/vehicles/{vehicle['id']}/maintenances/9999",
        json=maintenance_payload(),
    ).status_code == 404
    assert client.delete(
        f"/api/vehicles/{vehicle['id']}/maintenances/9999"
    ).status_code == 404


def test_dashboard_regression_and_no_history_count(client):
    overdue_car = add_vehicle(client, plate="34 AAA 111", mileage=150_000)
    upcoming_car = add_vehicle(client, plate="06 BBB 222", mileage=68_000)
    add_vehicle(client, plate="35 CCC 333", mileage=10_000)

    add_maintenance(
        client,
        overdue_car["id"],
        type="Yağ Değişimi",
        mileage=140_000,
        date=(date.today() - timedelta(days=400)).isoformat(),
        cost=1500,
    )
    add_maintenance(
        client,
        upcoming_car["id"],
        type="Yağ Değişimi",
        mileage=60_000,
        date=(date.today() - timedelta(days=10)).isoformat(),
        cost=800,
    )

    response = client.get("/api/dashboard")
    assert response.status_code == 200
    data = response.json()

    assert data["total_vehicles"] == 3
    assert data["total_maintenances"] == 2
    assert data["total_cost"] == 2300
    assert data["no_history"] == 1
    assert [item["plate"] for item in data["overdue"]] == ["34 AAA 111"]
    assert [item["plate"] for item in data["upcoming"]] == ["06 BBB 222"]
    assert data["overdue"][0]["status"] == "overdue"
    assert data["upcoming"][0]["status"] == "upcoming"


def test_dashboard_uses_maintenance_type_specific_intervals(client):
    # Yağ: 11.000 km / 400 gün -> gecikmiş (10.000 km / 365 gün)
    # Fren: 17.000 km / 600 gün -> yaklaşan (16.000 km / 584 gün)
    # Lastik: 9.000 km / 300 gün -> eşik altında (24.000 km / 1.168 gün)
    oil = add_vehicle(client, plate="34 OIL 100", mileage=111_000)
    brakes = add_vehicle(client, plate="34 BRK 200", mileage=117_000)
    tires = add_vehicle(client, plate="34 TIR 300", mileage=109_000)

    add_maintenance(
        client,
        oil["id"],
        type="Yağ Değişimi",
        mileage=100_000,
        date=(date.today() - timedelta(days=400)).isoformat(),
    )
    brakes_date = (date.today() - timedelta(days=600)).isoformat()
    add_maintenance(
        client, brakes["id"], type="Fren Bakımı", mileage=100_000, date=brakes_date
    )
    recent = (date.today() - timedelta(days=300)).isoformat()
    add_maintenance(
        client, tires["id"], type="Lastik Değişimi", mileage=100_000, date=recent
    )

    data = client.get("/api/dashboard").json()

    by_plate = {item["plate"]: item for item in data["overdue"] + data["upcoming"]}
    assert by_plate["34 OIL 100"]["status"] == "overdue"
    assert "+1.000 km" in by_plate["34 OIL 100"]["reason"]
    assert "+35 gün" in by_plate["34 OIL 100"]["reason"]
    assert by_plate["34 BRK 200"]["status"] == "upcoming"
    assert "17.000 / 20.000 km" in by_plate["34 BRK 200"]["reason"]
    assert "600 / 730 gün" in by_plate["34 BRK 200"]["reason"]
    assert "34 TIR 300" not in by_plate


def test_dashboard_falls_back_to_default_for_unknown_type(client):
    vehicle = add_vehicle(client, plate="34 OTH 400", mileage=111_000)
    add_maintenance(
        client,
        vehicle["id"],
        type="Bilinmeyen Bakım",
        mileage=100_000,
        date=(date.today() - timedelta(days=400)).isoformat(),
    )

    data = client.get("/api/dashboard").json()
    assert len(data["overdue"]) == 1
    assert data["overdue"][0]["type"] == "Bilinmeyen Bakım"
    assert "+1.000 km" in data["overdue"][0]["reason"]


def test_meta_maintenance_types_matches_config(client):
    response = client.get("/api/meta/maintenance-types")
    assert response.status_code == 200
    assert response.json() == list(MAINTENANCE_TYPES)
    assert len(set(response.json())) == len(response.json())


def test_config_intervals_are_consistent():
    assert list(SERVICE_INTERVALS) == list(MAINTENANCE_TYPES)
    for name, interval in SERVICE_INTERVALS.items():
        assert interval.km > 0 and interval.days > 0, name
        assert interval.upcoming_km < interval.km, name
        assert interval.upcoming_days < interval.days, name

    assert get_interval("  Fren Bakımı  ") == SERVICE_INTERVALS["Fren Bakımı"]
    assert get_interval("Bilinmeyen Bakım") == DEFAULT_INTERVAL
    assert get_interval(None) == DEFAULT_INTERVAL


def test_validation_errors_have_field_and_message(client):
    response = client.post(
        "/api/vehicles",
        json={
            "plate": "",
            "brand": "Test",
            "model": "Araba",
            "year": 1800,
            "mileage": -1,
        },
    )
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, list)
    fields = {item["field"] for item in detail}
    assert {"plate", "year", "mileage"} <= fields
    assert all("message" in item for item in detail)


def test_unexpected_error_handler_returns_turkish_message(client, monkeypatch):
    def boom(_db):
        raise RuntimeError("test hatası")

    monkeypatch.setattr(crud, "get_vehicles", boom)
    response = client.get("/api/vehicles")

    assert response.status_code == 500
    assert response.json()["detail"] == "Sunucuda beklenmeyen bir hata oluştu."


def test_shift_month_handles_year_boundary():
    assert shift_month(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert shift_month(date(2025, 12, 1), 1) == date(2026, 1, 1)
    assert shift_month(date(2026, 11, 1), -11) == date(2025, 12, 1)
    assert shift_month(date(2026, 1, 1), 12) == date(2027, 1, 1)


def test_vehicle_cost_totals_include_vehicles_without_history(client):
    first = add_vehicle(client, plate="34 CST 100")
    second = add_vehicle(client, plate="06 CST 200")
    add_maintenance(client, first["id"], cost=1000.10)
    add_maintenance(client, first["id"], cost=2500.25)

    response = client.get("/api/reports/vehicle-costs")
    assert response.status_code == 200
    rows = {item["vehicle_id"]: item for item in response.json()}
    assert rows[first["id"]]["total_cost"] == 3500.35
    assert rows[first["id"]]["maintenance_count"] == 2
    assert rows[second["id"]]["total_cost"] == 0
    assert rows[second["id"]]["maintenance_count"] == 0
    assert client.get("/api/dashboard").json()["total_cost"] == 3500.35


def test_cost_totals_use_decimal_precision(client):
    vehicle = add_vehicle(client, plate="34 DEC 100")
    add_maintenance(client, vehicle["id"], cost=0.1)
    add_maintenance(client, vehicle["id"], cost=0.2)

    assert client.get("/api/dashboard").json()["total_cost"] == 0.3
    report = client.get(f"/api/vehicles/{vehicle['id']}/report").json()
    assert report["total_cost"] == 0.3


def test_monthly_costs_cover_last_12_months_and_ignore_older_records(client):
    vehicle = add_vehicle(client, plate="34 MON 100")
    today = date.today()
    current = today.replace(day=min(today.day, 5))
    previous = shift_month(current.replace(day=1), -1).replace(day=5)
    too_old = shift_month(current.replace(day=1), -12).replace(day=5)

    add_maintenance(client, vehicle["id"], cost=100, date=current.isoformat())
    add_maintenance(client, vehicle["id"], cost=250.75, date=previous.isoformat())
    add_maintenance(client, vehicle["id"], cost=999, date=too_old.isoformat())

    response = client.get("/api/reports/monthly-costs")
    assert response.status_code == 200
    data = response.json()
    months = [item["month"] for item in data["months"]]

    assert len(months) == 12
    assert months == sorted(months)
    assert months[0] == shift_month(current.replace(day=1), -11).isoformat()[:7]
    assert months[-1] == current.isoformat()[:7]
    assert data["total_cost"] == 350.75
    assert data["maintenance_count"] == 2
    by_month = {item["month"]: item for item in data["months"]}
    assert by_month[current.isoformat()[:7]]["total_cost"] == 100
    assert by_month[previous.isoformat()[:7]]["total_cost"] == 250.75


def test_vehicle_report_summary_by_type_and_history(client):
    vehicle = add_vehicle(client, plate="34 RPT 100")
    add_maintenance(client, vehicle["id"], type="Yağ Değişimi", cost=100.5)
    add_maintenance(client, vehicle["id"], type="Yağ Değişimi", cost=200.25)
    add_maintenance(client, vehicle["id"], type="Fren Bakımı", cost=400)

    response = client.get(f"/api/vehicles/{vehicle['id']}/report")
    assert response.status_code == 200
    data = response.json()

    assert data["vehicle"]["plate"] == "34 RPT 100"
    assert data["total_cost"] == 700.75
    assert data["maintenance_count"] == 3
    assert data["average_cost"] == 233.58
    # Tutar azalan sıralanır: 400 > 300,75
    assert [(item["type"], item["total_cost"], item["maintenance_count"]) for item in data["by_type"]] == [
        ("Fren Bakımı", 400, 1),
        ("Yağ Değişimi", 300.75, 2),
    ]
    assert len(data["maintenances"]) == 3
    assert client.get("/api/vehicles/9999/report").status_code == 404

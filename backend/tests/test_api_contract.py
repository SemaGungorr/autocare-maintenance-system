"""Aşama 4: pagination uyumluluğu, girdi doğrulama ve standart hata gövdesi."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.schemas import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE

TEST_EMAIL = "test@autocare.local"
TEST_PASSWORD = "GuvenliTestParolasi123!"


def vehicle_payload(plate, **overrides):
    payload = {
        "plate": plate,
        "brand": "Toyota",
        "model": "Corolla",
        "year": 2019,
        "mileage": 100_000,
    }
    payload.update(overrides)
    return payload


def maintenance_payload(day, cost=1000, **overrides):
    payload = {
        "type": "Yağ Değişimi",
        "date": (date.today() - timedelta(days=day)).isoformat(),
        "mileage": 100_000,
        "cost": cost,
    }
    payload.update(overrides)
    return payload


def add_vehicle(client, plate, **overrides):
    response = client.post("/api/vehicles", json=vehicle_payload(plate, **overrides))
    assert response.status_code == 201, response.text
    return response.json()


def add_maintenance(client, vehicle_id, day, **overrides):
    response = client.post(
        f"/api/vehicles/{vehicle_id}/maintenances",
        json=maintenance_payload(day, **overrides),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_vehicle_list_keeps_array_by_default_and_adds_optional_page(client):
    plates = ["34 AAA 111", "06 BBB 222", "35 CCC 333"]
    for plate in plates:
        add_vehicle(client, plate)

    legacy = client.get("/api/vehicles")
    assert legacy.status_code == 200
    assert isinstance(legacy.json(), list)
    assert len(legacy.json()) == 3

    first = client.get("/api/vehicles?page=1&page_size=2")
    assert first.status_code == 200
    data = first.json()
    assert set(data) == {"items", "total", "page", "page_size", "pages"}
    assert data["total"] == 3
    assert data["page"] == 1
    assert data["page_size"] == 2
    assert data["pages"] == 2
    assert len(data["items"]) == 2

    second = client.get("/api/vehicles?page=2&page_size=2").json()
    assert second["total"] == 3
    assert second["pages"] == 2
    assert len(second["items"]) == 1
    first_ids = {item["id"] for item in data["items"]}
    assert first_ids.isdisjoint({item["id"] for item in second["items"]})

    empty = client.get("/api/vehicles?page=3&page_size=2").json()
    assert empty["items"] == []
    assert empty["total"] == 3
    assert empty["pages"] == 2

    default_size = client.get("/api/vehicles?page=1").json()
    assert default_size["page_size"] == DEFAULT_PAGE_SIZE


def test_pagination_parameters_are_validated_with_standard_error(client):
    for query in ("page=0", "page=-1", "page_size=0", f"page_size={MAX_PAGE_SIZE + 1}", "page=abc"):
        response = client.get(f"/api/vehicles?{query}")
        assert response.status_code == 422, query
        body = response.json()
        assert body["code"] == "validation_error"
        assert body["request_id"]
        assert isinstance(body["detail"], list)


def test_maintenance_pagination_is_owner_scoped_and_keeps_legacy_array(
    client, other_client
):
    mine = add_vehicle(client, "34 MTN 111")
    theirs = add_vehicle(other_client, "06 MTN 222")
    for day in (10, 20, 30):
        add_maintenance(client, mine["id"], day)
    add_maintenance(other_client, theirs["id"], 40)

    legacy = client.get(f"/api/vehicles/{mine['id']}/maintenances")
    assert isinstance(legacy.json(), list)
    assert len(legacy.json()) == 3

    page = client.get(
        f"/api/vehicles/{mine['id']}/maintenances?page=1&page_size=2"
    )
    assert page.status_code == 200
    data = page.json()
    assert data["total"] == 3
    assert data["pages"] == 2
    assert data["page_size"] == 2
    assert len(data["items"]) == 2

    own_page = other_client.get(
        f"/api/vehicles/{theirs['id']}/maintenances?page=1&page_size=5"
    ).json()
    assert own_page["total"] == 1
    assert [item["vehicle_id"] for item in own_page["items"]] == [theirs["id"]]

    foreign = other_client.get(
        f"/api/vehicles/{mine['id']}/maintenances?page=1&page_size=2"
    )
    assert foreign.status_code == 404
    assert foreign.json()["detail"] == "Araç bulunamadı."
    assert foreign.json()["code"] == "not_found"


def test_vehicle_pagination_cannot_leak_other_users_rows(client, other_client):
    for plate in ("34 PAG 111", "34 PAG 222"):
        add_vehicle(client, plate)
    for plate in ("06 PAG 333", "06 PAG 444"):
        add_vehicle(other_client, plate)

    mine = client.get("/api/vehicles?page=1&page_size=10").json()
    theirs = other_client.get("/api/vehicles?page=1&page_size=10").json()
    assert {item["plate"] for item in mine["items"]} == {"34 PAG 111", "34 PAG 222"}
    assert {item["plate"] for item in theirs["items"]} == {"06 PAG 333", "06 PAG 444"}
    assert mine["total"] == theirs["total"] == 2


def test_unknown_fields_are_rejected_on_all_write_endpoints(client, anonymous_client):
    csrf = anonymous_client.get("/api/auth/csrf").json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf}

    register = anonymous_client.post(
        "/api/auth/register",
        json={
            "email": "ekstra@autocare.local",
            "password": "GuvenliParola123!",
            "is_admin": True,
        },
        headers=headers,
    )
    assert register.status_code == 422

    login = anonymous_client.post(
        "/api/auth/login",
        json={"email": TEST_EMAIL, "password": TEST_PASSWORD, "role": "admin"},
        headers=headers,
    )
    assert login.status_code == 422

    vehicle = client.post(
        "/api/vehicles",
        json=vehicle_payload("34 EXT 100", owner_id=999),
    )
    assert vehicle.status_code == 422

    created = add_vehicle(client, "34 EXT 200")
    maintenance = client.post(
        f"/api/vehicles/{created['id']}/maintenances",
        json=maintenance_payload(1, vehicle_id=999),
    )
    assert maintenance.status_code == 422


def test_password_email_plate_date_and_cost_validation(client, anonymous_client):
    csrf = anonymous_client.get("/api/auth/csrf").json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf}

    weak = anonymous_client.post(
        "/api/auth/register",
        json={"email": "zayif@autocare.local", "password": "sadeceharflerburada"},
        headers=headers,
    )
    assert weak.status_code == 422

    bad_email = anonymous_client.post(
        "/api/auth/register",
        json={"email": "gecersiz@...", "password": "GuvenliParola123!"},
        headers=headers,
    )
    assert bad_email.status_code == 422

    bad_plate = client.post("/api/vehicles", json=vehicle_payload("34?? 123"))
    assert bad_plate.status_code == 422

    control_char = client.post(
        "/api/vehicles", json=vehicle_payload("34 CHR 100", brand="Toyota\nScript")
    )
    assert control_char.status_code == 422

    created = add_vehicle(client, "34 VAL 100")
    future = client.post(
        f"/api/vehicles/{created['id']}/maintenances",
        json=maintenance_payload(-10),
    )
    assert future.status_code == 422

    decimals = client.post(
        f"/api/vehicles/{created['id']}/maintenances",
        json=maintenance_payload(1, cost=100.123),
    )
    assert decimals.status_code == 422


def test_standard_error_body_for_common_statuses(client, anonymous_client):
    cases = [
        (client.get("/api/vehicles/999999"), "not_found"),
        (anonymous_client.get("/api/vehicles"), "unauthorized"),
        (client.post("/api/vehicles", json=vehicle_payload("")), "validation_error"),
    ]
    add_vehicle(client, "34 ERR 100")
    cases.append(
        (client.post("/api/vehicles", json=vehicle_payload("34 ERR 100")), "conflict")
    )

    for response, expected_code in cases:
        assert response.status_code in {401, 404, 409, 422}
        body = response.json()
        assert "detail" in body, "Mevcut frontend detail alanını okur."
        assert body["code"] == expected_code
        assert body["request_id"] == response.headers["x-request-id"]

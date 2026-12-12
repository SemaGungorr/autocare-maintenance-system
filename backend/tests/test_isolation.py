"""Aşama 3: kullanıcı bazlı veri izolasyonu ve sahiplik testleri."""

from datetime import date, timedelta

from sqlalchemy import select

from app import crud, models
from app.database import SessionLocal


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


def maintenance_payload(mileage=100_000, cost=1250.5, **overrides):
    payload = {
        "type": "Yağ Değişimi",
        "date": date.today().isoformat(),
        "mileage": mileage,
        "cost": cost,
    }
    payload.update(overrides)
    return payload


def add_vehicle(client, **overrides):
    response = client.post("/api/vehicles", json=vehicle_payload(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def add_maintenance(client, vehicle_id, **overrides):
    response = client.post(
        f"/api/vehicles/{vehicle_id}/maintenances",
        json=maintenance_payload(**overrides),
    )
    assert response.status_code == 201, response.text
    return response.json()


def user_id(client):
    return client.get("/api/auth/me").json()["id"]


def test_two_users_can_register_and_have_separate_sessions(client, other_client):
    first = client.get("/api/auth/me").json()
    second = other_client.get("/api/auth/me").json()

    assert first["id"] != second["id"]
    assert first["email"] == "test@autocare.local"
    assert second["email"] == "ikinci@autocare.local"


def test_user_only_sees_own_vehicles(client, other_client):
    first_a = add_vehicle(client, plate="34 AAA 111")
    second_a = add_vehicle(client, plate="06 AAA 222")
    first_b = add_vehicle(other_client, plate="35 BBB 333")

    list_a = client.get("/api/vehicles").json()
    list_b = other_client.get("/api/vehicles").json()

    assert {item["id"] for item in list_a} == {first_a["id"], second_a["id"]}
    assert [item["id"] for item in list_b] == [first_b["id"]]
    assert client.get(f"/api/vehicles/{first_b['id']}").status_code == 404
    assert other_client.get(f"/api/vehicles/{first_a['id']}").status_code == 404


def test_cross_user_vehicle_access_returns_404(client, other_client):
    vehicle = add_vehicle(client, plate="34 OWN 100")
    add_maintenance(client, vehicle["id"])

    base = f"/api/vehicles/{vehicle['id']}"
    assert other_client.get(base).status_code == 404
    assert other_client.put(base, json=vehicle_payload(plate="06 CAL 999")).status_code == 404
    assert other_client.delete(base).status_code == 404
    assert other_client.get(f"{base}/maintenances").status_code == 404
    assert other_client.get(f"{base}/report").status_code == 404
    assert (
        other_client.post(f"{base}/maintenances", json=maintenance_payload()).status_code
        == 404
    )

    # 404 yanıtları hiçbir veri değiştirmedi.
    assert client.get(base).json()["plate"] == "34 OWN 100"
    assert len(client.get(f"{base}/maintenances").json()) == 1


def test_cross_user_cannot_modify_or_delete_maintenance(client, other_client):
    vehicle = add_vehicle(client, plate="34 MTN 200")
    record = add_maintenance(client, vehicle["id"], cost=1000)
    url = f"/api/vehicles/{vehicle['id']}/maintenances/{record['id']}"

    changed = maintenance_payload(type="Fren Bakımı", cost=9999)
    assert other_client.put(url, json=changed).status_code == 404
    assert other_client.delete(url).status_code == 404

    remaining = client.get(f"/api/vehicles/{vehicle['id']}/maintenances").json()
    assert len(remaining) == 1
    assert remaining[0]["id"] == record["id"]
    assert remaining[0]["type"] == "Yağ Değişimi"
    assert remaining[0]["cost"] == 1000


def test_dashboard_and_reports_are_owner_scoped(client, other_client):
    mine = add_vehicle(client, plate="34 DSH 300")
    theirs = add_vehicle(other_client, plate="06 DSH 400")
    add_maintenance(client, mine["id"], cost=1000)
    add_maintenance(other_client, theirs["id"], cost=2500)

    dashboard_a = client.get("/api/dashboard").json()
    dashboard_b = other_client.get("/api/dashboard").json()

    assert dashboard_a["total_vehicles"] == 1
    assert dashboard_a["total_maintenances"] == 1
    assert dashboard_a["total_cost"] == 1000
    assert dashboard_b["total_vehicles"] == 1
    assert dashboard_b["total_maintenances"] == 1
    assert dashboard_b["total_cost"] == 2500

    all_plates = [item["plate"] for item in dashboard_a["overdue"] + dashboard_a["upcoming"]]
    assert "06 DSH 400" not in all_plates

    costs_a = client.get("/api/reports/vehicle-costs").json()
    costs_b = other_client.get("/api/reports/vehicle-costs").json()
    assert [item["plate"] for item in costs_a] == ["34 DSH 300"]
    assert [item["plate"] for item in costs_b] == ["06 DSH 400"]
    assert costs_a[0]["total_cost"] == 1000
    assert costs_b[0]["total_cost"] == 2500

    monthly_a = client.get("/api/reports/monthly-costs").json()
    monthly_b = other_client.get("/api/reports/monthly-costs").json()
    assert monthly_a["total_cost"] == 1000
    assert monthly_a["maintenance_count"] == 1
    assert monthly_b["total_cost"] == 2500
    assert monthly_b["maintenance_count"] == 1


def test_pdf_report_source_excludes_other_users_data(client, other_client):
    mine = add_vehicle(client, plate="34 PDF 500")
    theirs = add_vehicle(other_client, plate="06 PDF 600")
    add_maintenance(client, mine["id"], type="GizliBakimA", cost=7777)
    add_maintenance(other_client, theirs["id"], type="GizliBakimB", cost=3333)

    own = client.get(f"/api/vehicles/{mine['id']}/report")
    assert own.status_code == 200
    data = own.json()
    assert data["vehicle"]["plate"] == "34 PDF 500"
    assert data["total_cost"] == 7777
    assert [item["type"] for item in data["maintenances"]] == ["GizliBakimA"]
    assert "GizliBakimB" not in own.text
    assert "06 PDF 600" not in own.text
    assert "3333" not in own.text

    assert client.get(f"/api/vehicles/{theirs['id']}/report").status_code == 404
    assert other_client.get(f"/api/vehicles/{mine['id']}/report").status_code == 404


def test_same_plate_can_be_used_by_different_users(client, other_client):
    first = add_vehicle(client, plate="34 ORT 700")
    second = add_vehicle(other_client, plate="34 ORT 700")

    assert first["id"] != second["id"]
    assert [item["id"] for item in client.get("/api/vehicles").json()] == [first["id"]]
    assert [item["id"] for item in other_client.get("/api/vehicles").json()] == [
        second["id"]
    ]

    # Aynı kullanıcı için çakışma hâlâ 409.
    duplicate = client.post("/api/vehicles", json=vehicle_payload(plate="34 ORT 700"))
    assert duplicate.status_code == 409


def test_crud_layer_enforces_owner_filter(client, other_client):
    vehicle = add_vehicle(client, plate="34 CRUD 800")
    record = add_maintenance(client, vehicle["id"])
    owner_a = user_id(client)
    owner_b = user_id(other_client)

    with SessionLocal() as db:
        assert crud.get_vehicle(db, vehicle["id"], owner_a) is not None
        assert crud.get_vehicle(db, vehicle["id"], owner_b) is None
        assert crud.get_vehicle_by_plate(db, "34 CRUD 800", owner_b) is None
        assert crud.get_vehicles(db, owner_b) == []
        assert crud.get_maintenances(db, vehicle["id"], owner_b) == []
        assert crud.get_maintenance(db, vehicle["id"], record["id"], owner_b) is None
        assert crud.get_max_maintenance_mileage(db, vehicle["id"], owner_b) is None
        assert (
            crud.create_maintenance(
                db, vehicle["id"], maintenance_payload(cost=1), owner_b
            )
            is None
        )
        assert crud.get_vehicle_report(db, vehicle["id"], owner_b) is None
        assert crud.get_dashboard_stats(db, owner_b).total_vehicles == 0
        assert crud.get_vehicle_cost_totals(db, owner_b) == []
        assert crud.get_monthly_costs(db, owner_b).total_cost == 0


def test_owner_foreign_key_cascades_only_own_rows(client, other_client):
    mine = add_vehicle(client, plate="34 CAS 900")
    theirs = add_vehicle(other_client, plate="06 CAS 910")
    add_maintenance(client, mine["id"])
    add_maintenance(other_client, theirs["id"])
    owner_a = user_id(client)

    with SessionLocal() as db:
        user = db.scalars(select(models.User).where(models.User.id == owner_a)).first()
        assert user is not None
        db.delete(user)
        db.commit()

    assert client.get("/api/vehicles").status_code == 401
    remaining_plates = [item["plate"] for item in other_client.get("/api/vehicles").json()]
    assert remaining_plates == ["06 CAS 910"]
    assert other_client.get(f"/api/vehicles/{mine['id']}").status_code == 404

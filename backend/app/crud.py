"""Veritabanı işlemleri.

Tüm araç/bakım/rapor sorguları `owner_id` ile filtrelenir; sahiplik kontrolü
yalnızca router'larda değil, veri erişim katmanında da zorunludur.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models, schemas
from .config import ServiceInterval, get_interval


def get_user_by_email(db: Session, email: str) -> models.User | None:
    return db.scalars(select(models.User).where(models.User.email == email)).first()


def count_users(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(models.User)) or 0


def create_user(db: Session, email: str, password_hash: str) -> models.User:
    user = models.User(email=email, password_hash=password_hash)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_session(
    db: Session,
    user_id: int,
    token_hash: str,
    csrf_token: str,
    expires_at: datetime,
) -> models.Session:
    session = models.Session(
        user_id=user_id,
        token_hash=token_hash,
        csrf_token=csrf_token,
        expires_at=expires_at,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_active_session(db: Session, token_hash: str, now: datetime) -> models.Session | None:
    """Süresi dolmamış ve iptal edilmemiş oturumu döndürür."""
    return db.scalars(
        select(models.Session).where(
            models.Session.token_hash == token_hash,
            models.Session.revoked_at.is_(None),
            models.Session.expires_at > now,
        )
    ).first()


def revoke_session(db: Session, session: models.Session, now: datetime) -> None:
    session.revoked_at = now
    db.commit()


def delete_expired_sessions(db: Session, now: datetime) -> int:
    """Eski/iptal edilmiş oturumları temizler; aktif oturumlara dokunmaz."""
    result = db.query(models.Session).filter(
        (models.Session.expires_at <= now) | (models.Session.revoked_at.is_not(None))
    )
    count = result.count()
    result.delete(synchronize_session=False)
    db.commit()
    return count


def _format_number(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def _money(value: object) -> float:
    """Decimal toplamlarını güvenli biçimde 2 haneli float'a çevirir."""
    return float(Decimal(str(value or 0)).quantize(Decimal("0.01")))


def shift_month(value: date, months: int) -> date:
    """Verilen ayın ilk gününden `months` kadar ileri/geri gider.

    Yıl geçişlerini elle hesaplamaz; Ocak - 1 = Aralık (önceki yıl) olur.
    """
    index = value.year * 12 + value.month - 1 + months
    year, month_index = divmod(index, 12)
    return date(year, month_index + 1, 1)


# ------------------------------------------------------------------- sahiplik
def _vehicles_for(owner_id: int):
    return select(models.Vehicle).where(models.Vehicle.owner_id == owner_id)


def _maintenances_for(owner_id: int):
    return (
        select(models.Maintenance)
        .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
        .where(models.Vehicle.owner_id == owner_id)
    )


def get_vehicles(
    db: Session,
    owner_id: int,
    limit: int | None = None,
    offset: int | None = None,
) -> list[models.Vehicle]:
    """Sahip araçları; sayfalamailterisini SQL'e uygular (bellekte dilimleme yok)."""
    statement = _vehicles_for(owner_id).order_by(models.Vehicle.id.desc())
    if limit is not None:
        statement = statement.limit(limit)
    if offset is not None:
        statement = statement.offset(offset)
    return list(db.scalars(statement).all())


def count_vehicles(db: Session, owner_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(models.Vehicle)
            .where(models.Vehicle.owner_id == owner_id)
        )
        or 0
    )


def get_vehicle(db: Session, vehicle_id: int, owner_id: int) -> models.Vehicle | None:
    """Başka kullanıcıya ait araç sorgudan görünmez (404 ile aynı davranış)."""
    return db.scalars(
        _vehicles_for(owner_id).where(models.Vehicle.id == vehicle_id)
    ).first()


def get_vehicle_by_plate(
    db: Session, plate: str, owner_id: int, exclude_id: int | None = None
) -> models.Vehicle | None:
    stmt = _vehicles_for(owner_id).where(
        func.upper(models.Vehicle.plate) == plate.upper()
    )
    if exclude_id is not None:
        stmt = stmt.where(models.Vehicle.id != exclude_id)
    return db.scalars(stmt).first()


def create_vehicle(
    db: Session, payload: schemas.VehicleCreate, owner_id: int
) -> models.Vehicle:
    vehicle = models.Vehicle(**payload.model_dump(), owner_id=owner_id)
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle


def update_vehicle(
    db: Session, vehicle: models.Vehicle, payload: schemas.VehicleUpdate
) -> models.Vehicle:
    for field, value in payload.model_dump().items():
        setattr(vehicle, field, value)
    db.commit()
    db.refresh(vehicle)
    return vehicle


def delete_vehicle(db: Session, vehicle: models.Vehicle) -> None:
    db.delete(vehicle)
    db.commit()


def get_maintenances(
    db: Session,
    vehicle_id: int,
    owner_id: int,
    limit: int | None = None,
    offset: int | None = None,
) -> list[models.Maintenance]:
    statement = (
        _maintenances_for(owner_id)
        .where(models.Maintenance.vehicle_id == vehicle_id)
        .order_by(models.Maintenance.date.desc(), models.Maintenance.id.desc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    if offset is not None:
        statement = statement.offset(offset)
    return list(db.scalars(statement).all())


def count_maintenances(db: Session, vehicle_id: int, owner_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(models.Maintenance)
            .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
            .where(
                models.Vehicle.owner_id == owner_id,
                models.Maintenance.vehicle_id == vehicle_id,
            )
        )
        or 0
    )


def get_maintenance(
    db: Session, vehicle_id: int, maintenance_id: int, owner_id: int
) -> models.Maintenance | None:
    return db.scalars(
        _maintenances_for(owner_id).where(
            models.Maintenance.id == maintenance_id,
            models.Maintenance.vehicle_id == vehicle_id,
        )
    ).first()


def get_max_maintenance_mileage(
    db: Session, vehicle_id: int, owner_id: int
) -> int | None:
    """Aracın kayıtlı bakımlarındaki en yüksek kilometresi."""
    return db.scalar(
        select(func.max(models.Maintenance.mileage))
        .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
        .where(
            models.Vehicle.owner_id == owner_id,
            models.Maintenance.vehicle_id == vehicle_id,
        )
    )


def create_maintenance(
    db: Session, vehicle_id: int, payload: schemas.MaintenanceCreate, owner_id: int
) -> models.Maintenance | None:
    """Bakımı ekler; km yüksekse aracın kilometresini de yükseltir.

    İki değişiklik aynı transaction'da kaydedilir; biri başarısız olursa
    ikisi birlikte geri alınır. Araç başka kullanıcıya aitse ``None`` döner.
    """
    vehicle = get_vehicle(db, vehicle_id, owner_id)
    if vehicle is None:
        return None
    try:
        values = payload.model_dump()
        values["cost"] = Decimal(str(values["cost"])).quantize(Decimal("0.01"))
        maintenance = models.Maintenance(vehicle_id=vehicle_id, **values)
        db.add(maintenance)
        if payload.mileage > vehicle.mileage:
            vehicle.mileage = payload.mileage
        db.commit()
        db.refresh(maintenance)
        return maintenance
    except Exception:
        db.rollback()
        raise


def update_maintenance(
    db: Session,
    maintenance: models.Maintenance,
    payload: schemas.MaintenanceCreate,
    owner_id: int,
) -> models.Maintenance | None:
    """Bakımı günceller; yeni km araç kilometresinden yüksekse onu da günceller."""
    vehicle = get_vehicle(db, maintenance.vehicle_id, owner_id)
    if vehicle is None:
        return None
    try:
        values = payload.model_dump()
        values["cost"] = Decimal(str(values["cost"])).quantize(Decimal("0.01"))
        for field, value in values.items():
            setattr(maintenance, field, value)
        if payload.mileage > vehicle.mileage:
            vehicle.mileage = payload.mileage
        db.commit()
        db.refresh(maintenance)
        return maintenance
    except Exception:
        db.rollback()
        raise


def delete_maintenance(db: Session, maintenance: models.Maintenance) -> None:
    """Sadece bakım kaydını siler; aracın kilometresini düşürmez."""
    try:
        db.delete(maintenance)
        db.commit()
    except Exception:
        db.rollback()
        raise


def _last_maintenance(
    db: Session, vehicle_id: int, owner_id: int
) -> models.Maintenance | None:
    return db.scalars(
        _maintenances_for(owner_id)
        .where(models.Maintenance.vehicle_id == vehicle_id)
        .order_by(models.Maintenance.date.desc(), models.Maintenance.id.desc())
        .limit(1)
    ).first()


def _build_reason(
    km_diff: int, days_diff: int, overdue: bool, interval: ServiceInterval
) -> str:
    if overdue:
        parts = []
        if km_diff >= interval.km:
            parts.append(
                f"Km eşiği aşıldı (+{_format_number(km_diff - interval.km)} km)"
            )
        if days_diff >= interval.days:
            parts.append(
                f"Süre eşiği aşıldı (+{_format_number(days_diff - interval.days)} gün)"
            )
        return " • ".join(parts)

    parts = []
    if km_diff >= interval.upcoming_km:
        parts.append(f"{_format_number(km_diff)} / {_format_number(interval.km)} km")
    if days_diff >= interval.upcoming_days:
        parts.append(f"{_format_number(days_diff)} / {interval.days} gün")
    return "Yaklaşıyor: " + " • ".join(parts)


def get_dashboard_stats(db: Session, owner_id: int) -> schemas.DashboardOut:
    total_vehicles = (
        db.scalar(
            select(func.count())
            .select_from(models.Vehicle)
            .where(models.Vehicle.owner_id == owner_id)
        )
        or 0
    )
    total_maintenances = (
        db.scalar(
            select(func.count())
            .select_from(models.Maintenance)
            .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
            .where(models.Vehicle.owner_id == owner_id)
        )
        or 0
    )
    total_cost = (
        db.scalar(
            select(func.coalesce(func.sum(models.Maintenance.cost), 0))
            .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
            .where(models.Vehicle.owner_id == owner_id)
        )
        or 0
    )

    today = date.today()
    overdue: list[schemas.DueMaintenance] = []
    upcoming: list[schemas.DueMaintenance] = []
    no_history = 0

    for vehicle in get_vehicles(db, owner_id):
        last = _last_maintenance(db, vehicle.id, owner_id)
        if last is None:
            no_history += 1
            continue

        km_diff = max(vehicle.mileage - last.mileage, 0)
        days_diff = max((today - last.date).days, 0)
        interval = get_interval(last.type)

        is_overdue = km_diff >= interval.km or days_diff >= interval.days
        is_upcoming = (
            km_diff >= interval.upcoming_km or days_diff >= interval.upcoming_days
        )
        if not is_overdue and not is_upcoming:
            continue

        item = schemas.DueMaintenance(
            maintenance_id=last.id,
            vehicle_id=vehicle.id,
            plate=vehicle.plate,
            vehicle_name=f"{vehicle.brand} {vehicle.model}",
            type=last.type,
            last_date=last.date,
            last_mileage=last.mileage,
            current_mileage=vehicle.mileage,
            status="overdue" if is_overdue else "upcoming",
            reason=_build_reason(km_diff, days_diff, is_overdue, interval),
        )
        (overdue if is_overdue else upcoming).append(item)

    overdue.sort(key=lambda item: item.current_mileage - item.last_mileage, reverse=True)
    upcoming.sort(key=lambda item: item.current_mileage - item.last_mileage, reverse=True)

    return schemas.DashboardOut(
        total_vehicles=total_vehicles,
        total_maintenances=total_maintenances,
        total_cost=_money(total_cost),
        no_history=no_history,
        overdue=overdue,
        upcoming=upcoming,
    )


def get_vehicle_cost_totals(
    db: Session, owner_id: int
) -> list[schemas.VehicleCostSummary]:
    """Kullanıcının her aracının toplam bakım giderini döndürür."""
    rows = db.execute(
        select(
            models.Vehicle.id,
            models.Vehicle.plate,
            func.coalesce(func.sum(models.Maintenance.cost), 0),
            func.count(models.Maintenance.id),
        )
        .outerjoin(
            models.Maintenance, models.Maintenance.vehicle_id == models.Vehicle.id
        )
        .where(models.Vehicle.owner_id == owner_id)
        .group_by(models.Vehicle.id)
        .order_by(models.Vehicle.id.desc())
    ).all()
    return [
        schemas.VehicleCostSummary(
            vehicle_id=vehicle_id,
            plate=plate,
            total_cost=_money(total),
            maintenance_count=count,
        )
        for vehicle_id, plate, total, count in rows
    ]


def get_monthly_costs(
    db: Session, owner_id: int, today: date | None = None
) -> schemas.MonthlyCostReport:
    """Son 12 ayı (içinde bulunulan ay dahil) boş aylarla birlikte döndürür."""
    today = today or date.today()
    first_month = shift_month(today.replace(day=1), -11)
    next_month = shift_month(today.replace(day=1), 1)

    rows = db.execute(
        select(
            func.strftime("%Y-%m", models.Maintenance.date),
            func.coalesce(func.sum(models.Maintenance.cost), 0),
            func.count(models.Maintenance.id),
        )
        .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
        .where(
            models.Vehicle.owner_id == owner_id,
            models.Maintenance.date >= first_month,
            models.Maintenance.date < next_month,
        )
        .group_by(func.strftime("%Y-%m", models.Maintenance.date))
    ).all()
    by_month = {month: (total, count) for month, total, count in rows}

    months: list[schemas.MonthlyCost] = []
    for offset in range(12):
        month = shift_month(first_month, offset).isoformat()[:7]
        total, count = by_month.get(month, (0, 0))
        months.append(
            schemas.MonthlyCost(
                month=month,
                total_cost=_money(total),
                maintenance_count=count,
            )
        )

    return schemas.MonthlyCostReport(
        months=months,
        total_cost=_money(sum(item.total_cost for item in months)),
        maintenance_count=sum(item.maintenance_count for item in months),
    )


def get_vehicle_report(
    db: Session, vehicle_id: int, owner_id: int
) -> schemas.VehicleReportOut | None:
    """Araç detayı için backend tarafında hesaplanmış maliyet özeti."""
    vehicle = get_vehicle(db, vehicle_id, owner_id)
    if vehicle is None:
        return None

    maintenances = get_maintenances(db, vehicle_id, owner_id)
    total = (
        db.scalar(
            select(func.coalesce(func.sum(models.Maintenance.cost), 0))
            .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
            .where(
                models.Vehicle.owner_id == owner_id,
                models.Maintenance.vehicle_id == vehicle_id,
            )
        )
        or 0
    )
    by_type_rows = db.execute(
        select(
            models.Maintenance.type,
            func.coalesce(func.sum(models.Maintenance.cost), 0),
            func.count(models.Maintenance.id),
        )
        .join(models.Vehicle, models.Maintenance.vehicle_id == models.Vehicle.id)
        .where(
            models.Vehicle.owner_id == owner_id,
            models.Maintenance.vehicle_id == vehicle_id,
        )
        .group_by(models.Maintenance.type)
        .order_by(func.sum(models.Maintenance.cost).desc(), models.Maintenance.type)
    ).all()

    count = len(maintenances)
    return schemas.VehicleReportOut(
        vehicle=schemas.VehicleOut.model_validate(vehicle),
        total_cost=_money(total),
        maintenance_count=count,
        average_cost=_money(Decimal(str(total)) / count) if count else 0.0,
        by_type=[
            schemas.CostByType(
                type=name,
                total_cost=_money(type_total),
                maintenance_count=type_count,
            )
            for name, type_total, type_count in by_type_rows
        ],
        maintenances=[
            schemas.MaintenanceOut.model_validate(item) for item in maintenances
        ],
    )

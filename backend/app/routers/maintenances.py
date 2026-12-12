import math
from typing import Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import auth, crud, models, schemas
from ..database import get_db

router = APIRouter(
    prefix="/api/vehicles/{vehicle_id}/maintenances", tags=["maintenances"]
)

VEHICLE_NOT_FOUND = "Araç bulunamadı."
MAINTENANCE_NOT_FOUND = "Bakım kaydı bulunamadı."


def _require_vehicle(db: Session, vehicle_id: int, user_id: int):
    """Başka kullanıcının aracı da yok sayılır; aynı 404 mesajı döner."""
    vehicle = crud.get_vehicle(db, vehicle_id, user_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail=VEHICLE_NOT_FOUND)
    return vehicle


@router.get(
    "", response_model=Union[list[schemas.MaintenanceOut], schemas.MaintenancePage]
)
def list_maintenances(
    vehicle_id: int,
    page: Optional[int] = Query(default=None, ge=1),
    page_size: Optional[int] = Query(
        default=None, ge=1, le=schemas.MAX_PAGE_SIZE
    ),
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _require_vehicle(db, vehicle_id, user.id)
    if page is None and page_size is None:
        return crud.get_maintenances(db, vehicle_id, user.id)

    current_page = page or 1
    size = page_size or schemas.DEFAULT_PAGE_SIZE
    total = crud.count_maintenances(db, vehicle_id, user.id)
    items = crud.get_maintenances(
        db, vehicle_id, user.id, limit=size, offset=(current_page - 1) * size
    )
    return schemas.MaintenancePage(
        items=items,
        total=total,
        page=current_page,
        page_size=size,
        pages=math.ceil(total / size),
    )


@router.post(
    "", response_model=schemas.MaintenanceOut, status_code=status.HTTP_201_CREATED
)
def create_maintenance(
    vehicle_id: int,
    payload: schemas.MaintenanceCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _require_vehicle(db, vehicle_id, user.id)
    created = crud.create_maintenance(db, vehicle_id, payload, user.id)
    if created is None:
        raise HTTPException(status_code=404, detail=VEHICLE_NOT_FOUND)
    return created


@router.put("/{maintenance_id}", response_model=schemas.MaintenanceOut)
def update_maintenance(
    vehicle_id: int,
    maintenance_id: int,
    payload: schemas.MaintenanceCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _require_vehicle(db, vehicle_id, user.id)
    maintenance = crud.get_maintenance(db, vehicle_id, maintenance_id, user.id)
    if maintenance is None:
        raise HTTPException(status_code=404, detail=MAINTENANCE_NOT_FOUND)
    updated = crud.update_maintenance(db, maintenance, payload, user.id)
    if updated is None:
        raise HTTPException(status_code=404, detail=MAINTENANCE_NOT_FOUND)
    return updated


@router.delete("/{maintenance_id}")
def delete_maintenance(
    vehicle_id: int,
    maintenance_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    _require_vehicle(db, vehicle_id, user.id)
    maintenance = crud.get_maintenance(db, vehicle_id, maintenance_id, user.id)
    if maintenance is None:
        raise HTTPException(status_code=404, detail=MAINTENANCE_NOT_FOUND)
    crud.delete_maintenance(db, maintenance)
    return {"detail": "Bakım kaydı silindi."}

import math
from typing import Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import auth, crud, models, schemas
from ..database import get_db

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])

NOT_FOUND = "Araç bulunamadı."
DUPLICATE_PLATE = "Bu plaka ile kayıtlı bir araç zaten var."


@router.get("", response_model=Union[list[schemas.VehicleOut], schemas.VehiclePage])
def list_vehicles(
    page: Optional[int] = Query(default=None, ge=1),
    page_size: Optional[int] = Query(
        default=None, ge=1, le=schemas.MAX_PAGE_SIZE
    ),
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    """Parametresiz çağrıda eski dizi biçimi; sayfalama istenirse envelope döner."""
    if page is None and page_size is None:
        return crud.get_vehicles(db, user.id)

    current_page = page or 1
    size = page_size or schemas.DEFAULT_PAGE_SIZE
    total = crud.count_vehicles(db, user.id)
    items = crud.get_vehicles(
        db, user.id, limit=size, offset=(current_page - 1) * size
    )
    return schemas.VehiclePage(
        items=items,
        total=total,
        page=current_page,
        page_size=size,
        pages=math.ceil(total / size),
    )


@router.post("", response_model=schemas.VehicleOut, status_code=status.HTTP_201_CREATED)
def create_vehicle(
    payload: schemas.VehicleCreate,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    if crud.get_vehicle_by_plate(db, payload.plate, user.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=DUPLICATE_PLATE,
        )
    try:
        return crud.create_vehicle(db, payload, user.id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=DUPLICATE_PLATE,
        )


@router.get("/{vehicle_id}", response_model=schemas.VehicleOut)
def get_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    vehicle = crud.get_vehicle(db, vehicle_id, user.id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return vehicle


@router.put("/{vehicle_id}", response_model=schemas.VehicleOut)
def update_vehicle(
    vehicle_id: int,
    payload: schemas.VehicleUpdate,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    vehicle = crud.get_vehicle(db, vehicle_id, user.id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    if crud.get_vehicle_by_plate(db, payload.plate, user.id, exclude_id=vehicle_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=DUPLICATE_PLATE,
        )
    max_mileage = crud.get_max_maintenance_mileage(db, vehicle_id, user.id)
    if max_mileage is not None and payload.mileage < max_mileage:
        formatted = f"{max_mileage:,}".replace(",", ".")
        raise HTTPException(
            status_code=422,
            detail=(
                "Kilometre, mevcut bakım kayıtlarındaki en yüksek "
                f"kilometreden ({formatted} km) düşük olamaz."
            ),
        )
    return crud.update_vehicle(db, vehicle, payload)


@router.delete("/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    vehicle = crud.get_vehicle(db, vehicle_id, user.id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    crud.delete_vehicle(db, vehicle)
    return {"detail": "Araç ve bakım kayıtları silindi."}

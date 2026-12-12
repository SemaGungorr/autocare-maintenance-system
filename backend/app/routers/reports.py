from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import auth, crud, models, schemas
from ..database import get_db

router = APIRouter(tags=["reports"])


@router.get("/api/reports/vehicle-costs", response_model=list[schemas.VehicleCostSummary])
def vehicle_costs(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    return crud.get_vehicle_cost_totals(db, user.id)


@router.get("/api/reports/monthly-costs", response_model=schemas.MonthlyCostReport)
def monthly_costs(
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    return crud.get_monthly_costs(db, user.id)


@router.get("/api/vehicles/{vehicle_id}/report", response_model=schemas.VehicleReportOut)
def vehicle_report(
    vehicle_id: int,
    db: Session = Depends(get_db),
    user: models.User = Depends(auth.get_current_user),
):
    report = crud.get_vehicle_report(db, vehicle_id, user.id)
    if report is None:
        raise HTTPException(status_code=404, detail="Araç bulunamadı.")
    return report

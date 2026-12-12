"""Bakım türleri gibi istemcinin ihtiyaç duyduğu statik meta veriler."""

from fastapi import APIRouter

from ..config import MAINTENANCE_TYPES

router = APIRouter(prefix="/api/meta", tags=["meta"])


@router.get("/maintenance-types", response_model=list[str])
def maintenance_types() -> list[str]:
    return list(MAINTENANCE_TYPES)

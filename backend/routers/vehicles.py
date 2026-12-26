from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.enums import UserRole
from backend.models.user import User
from backend.schemas.dto import VehicleCreate, VehicleOut
from backend.services.security import require_roles
from backend.services.vehicle_service import VehicleService

router = APIRouter(prefix="/api/vehicles", tags=["Vehicles (FR-02)"])


@router.get("", response_model=list[VehicleOut])
def list_my_vehicles(
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    return VehicleService(db).list_customer_vehicles(current_user.user_id)


@router.post("", response_model=VehicleOut, status_code=status.HTTP_201_CREATED)
def add_vehicle(
    payload: VehicleCreate,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
):
    return VehicleService(db).add_vehicle(
        owner_id=current_user.user_id,
        plate_number=payload.plate_number,
        model=payload.model,
        year=payload.year,
    )

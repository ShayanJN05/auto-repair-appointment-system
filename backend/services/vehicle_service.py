from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.models.vehicle import Vehicle
from backend.repositories.vehicle_repo import VehicleRepository


class VehicleService:
    """Implements FR-02 / UC02: Manage Vehicle Info with global plate uniqueness."""

    def __init__(self, db: Session):
        self.repo = VehicleRepository(db)

    def list_customer_vehicles(self, owner_id: int) -> list[Vehicle]:
        return self.repo.list_by_owner(owner_id)

    def add_vehicle(self, owner_id: int, plate_number: str, model: str, year: int) -> Vehicle:
        normalized_plate = plate_number.strip()
        if self.repo.get_by_plate(normalized_plate):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="این شماره پلاک قبلاً در سیستم ثبت شده است.",
            )
        vehicle = Vehicle(
            owner_id=owner_id,
            plate_number=normalized_plate,
            model=model.strip(),
            year=year,
        )
        return self.repo.add(vehicle)

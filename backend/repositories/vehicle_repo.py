from sqlalchemy.orm import Session
from backend.models.vehicle import Vehicle


class VehicleRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, vehicle_id: int) -> Vehicle | None:
        return self.db.query(Vehicle).filter(Vehicle.vehicle_id == vehicle_id).first()

    def get_by_plate(self, plate_number: str) -> Vehicle | None:
        return self.db.query(Vehicle).filter(Vehicle.plate_number == plate_number).first()

    def list_by_owner(self, owner_id: int) -> list[Vehicle]:
        return self.db.query(Vehicle).filter(Vehicle.owner_id == owner_id).order_by(Vehicle.vehicle_id.desc()).all()

    def add(self, vehicle: Vehicle) -> Vehicle:
        self.db.add(vehicle)
        self.db.commit()
        self.db.refresh(vehicle)
        return vehicle

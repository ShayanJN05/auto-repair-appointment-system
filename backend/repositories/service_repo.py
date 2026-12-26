from sqlalchemy.orm import Session
from backend.models.service import Service


class ServiceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, service_id: int) -> Service | None:
        return self.db.query(Service).filter(Service.service_id == service_id).first()

    def list_all(self) -> list[Service]:
        return self.db.query(Service).order_by(Service.service_id.asc()).all()

    def add(self, service: Service) -> Service:
        self.db.add(service)
        self.db.commit()
        self.db.refresh(service)
        return service

    def save(self, service: Service) -> Service:
        self.db.commit()
        self.db.refresh(service)
        return service

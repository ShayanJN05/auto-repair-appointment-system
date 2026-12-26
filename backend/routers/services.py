from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.repositories.service_repo import ServiceRepository
from backend.repositories.user_repo import UserRepository
from backend.schemas.dto import ServiceOut, UserOut

router = APIRouter(prefix="/api/services", tags=["Services & Mechanics"])


@router.get("", response_model=list[ServiceOut])
def list_services(db: Session = Depends(get_db)):
    return ServiceRepository(db).list_all()


@router.get("/mechanics", response_model=list[UserOut])
def list_mechanics(available_only: bool = False, db: Session = Depends(get_db)):
    return UserRepository(db).list_mechanics(available_only=available_only)

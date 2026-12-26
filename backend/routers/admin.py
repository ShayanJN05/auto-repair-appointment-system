from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.enums import UserRole
from backend.models.user import User
from backend.repositories.payment_repo import NotificationRepository
from backend.repositories.user_repo import UserRepository
from backend.schemas.dto import (
    AdminReportOut,
    NotificationOut,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
    UserOut,
)
from backend.services.admin_service import AdminService
from backend.services.security import require_roles

router = APIRouter(prefix="/api/admin", tags=["Admin & Reports (FR-08)"])


@router.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminService(db).create_service(
        service_name=payload.service_name,
        duration_minutes=payload.duration_minutes,
        price=payload.price,
        description=payload.description,
    )


@router.patch("/services/{service_id}", response_model=ServiceOut)
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminService(db).update_service(service_id, **payload.model_dump(exclude_unset=True))


@router.get("/users", response_model=list[UserOut])
def list_users(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    return UserRepository(db).list_all()


@router.get("/reports", response_model=AdminReportOut)
def get_reports(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminService(db).generate_report()


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.RECEPTIONIST)),
    db: Session = Depends(get_db),
):
    return NotificationRepository(db).list_recent(limit=100)

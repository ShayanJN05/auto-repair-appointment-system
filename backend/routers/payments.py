from fastapi import APIRouter, BackgroundTasks, Depends, Header, status
from sqlalchemy.orm import Session

from backend.database import get_db, get_session_factory
from backend.models.enums import UserRole
from backend.models.user import User
from backend.schemas.dto import PaymentCreate, PaymentOut
from backend.services.payment_service import PaymentService
from backend.services.security import require_roles

router = APIRouter(prefix="/api/payments", tags=["Payments (FR-07)"])


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED)
def make_payment(
    payload: PaymentCreate,
    bg: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.RECEPTIONIST, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    return PaymentService(db, session_factory).process_payment(
        appointment_id=payload.appointment_id,
        method=payload.method,
        current_user=current_user,
        idempotency_key=idempotency_key,
        bg=bg,
    )

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from backend.database import get_db, get_session_factory
from backend.models.enums import UserRole
from backend.models.user import User
from backend.repositories.appointment_repo import AppointmentRepository
from backend.schemas.dto import (
    AppointmentConfirmAssign,
    AppointmentCreate,
    AppointmentOut,
    AppointmentReject,
    AppointmentReschedule,
    CancelResponse,
    CapacityQuery,
    CapacityResponse,
    ExtraCostDecision,
    ExtraCostRequest,
    RepairStatusUpdate,
)
from backend.services.appointment_service import AppointmentService, to_appointment_out
from backend.services.security import get_current_user, require_roles

router = APIRouter(prefix="/api/appointments", tags=["Appointments (FR-03..FR-06)"])


@router.post("/check-capacity", response_model=CapacityResponse)
def check_capacity(
    payload: CapacityQuery,
    db: Session = Depends(get_db),
):
    return AppointmentService(db).check_capacity(
        appointment_date=payload.appointment_date,
        time_slot=payload.time_slot,
        mechanic_id=payload.mechanic_id,
    )


@router.get("", response_model=list[AppointmentOut])
def list_appointments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repo = AppointmentRepository(db)
    if current_user.role == UserRole.CUSTOMER:
        items = repo.list_by_customer(current_user.user_id)
    elif current_user.role == UserRole.MECHANIC:
        items = repo.list_by_mechanic(current_user.user_id)
    else:
        items = repo.list_all()
    return [to_appointment_out(a) for a in items]


@router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def book_appointment(
    payload: AppointmentCreate,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).book_appointment(
        customer=current_user,
        vehicle_id=payload.vehicle_id,
        service_id=payload.service_id,
        appointment_date=payload.appointment_date,
        time_slot=payload.time_slot,
        problem_description=payload.problem_description,
        mechanic_id=payload.mechanic_id,
        bg=bg,
    )
    return to_appointment_out(ap)


@router.post("/{appointment_id}/cancel", response_model=CancelResponse)
def cancel_appointment(
    appointment_id: int,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.RECEPTIONIST, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap, warning = AppointmentService(db, session_factory).cancel_appointment(appointment_id, current_user, bg=bg)
    return CancelResponse(appointment=to_appointment_out(ap), warning=warning)


@router.patch("/{appointment_id}/reschedule", response_model=AppointmentOut)
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentReschedule,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER, UserRole.RECEPTIONIST)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).reschedule_appointment(
        appointment_id, payload.new_date, payload.new_time_slot, current_user, bg=bg
    )
    return to_appointment_out(ap)


@router.post("/{appointment_id}/confirm", response_model=AppointmentOut)
def confirm_and_assign_mechanic(
    appointment_id: int,
    payload: AppointmentConfirmAssign,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).confirm_and_assign(
        appointment_id, payload.mechanic_id, bg=bg
    )
    return to_appointment_out(ap)


@router.post("/{appointment_id}/reject", response_model=AppointmentOut)
def reject_appointment(
    appointment_id: int,
    payload: AppointmentReject,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.RECEPTIONIST, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).reject_appointment(
        appointment_id, payload.reason, payload.suggested_time_slot, bg=bg
    )
    return to_appointment_out(ap)


@router.patch("/{appointment_id}/status", response_model=AppointmentOut)
def update_repair_status(
    appointment_id: int,
    payload: RepairStatusUpdate,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.MECHANIC, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).update_repair_status(
        appointment_id, payload.status, current_user, bg=bg
    )
    return to_appointment_out(ap)


@router.post("/{appointment_id}/extra-cost", response_model=AppointmentOut)
def request_extra_cost(
    appointment_id: int,
    payload: ExtraCostRequest,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.MECHANIC)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).request_extra_cost(
        appointment_id, payload.extra_cost, payload.description, current_user, bg=bg
    )
    return to_appointment_out(ap)


@router.post("/{appointment_id}/extra-cost/decision", response_model=AppointmentOut)
def decide_extra_cost(
    appointment_id: int,
    payload: ExtraCostDecision,
    bg: BackgroundTasks,
    current_user: User = Depends(require_roles(UserRole.CUSTOMER)),
    db: Session = Depends(get_db),
    session_factory=Depends(get_session_factory),
):
    ap = AppointmentService(db, session_factory).decide_extra_cost(
        appointment_id, payload.approved, current_user, bg=bg
    )
    return to_appointment_out(ap)

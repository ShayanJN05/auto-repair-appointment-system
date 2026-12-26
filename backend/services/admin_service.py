from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models.enums import AppointmentStatus, UserRole
from backend.models.service import Service
from backend.repositories.appointment_repo import AppointmentRepository
from backend.repositories.payment_repo import NotificationRepository, PaymentRepository
from backend.repositories.service_repo import ServiceRepository
from backend.repositories.user_repo import UserRepository
from backend.schemas.dto import AdminReportOut


class AdminService:
    """Implements FR-08: Service Management, User Overview & Financial Reports."""

    def __init__(self, db: Session):
        self.service_repo = ServiceRepository(db)
        self.user_repo = UserRepository(db)
        self.appt_repo = AppointmentRepository(db)
        self.pay_repo = PaymentRepository(db)
        self.notif_repo = NotificationRepository(db)

    def create_service(self, service_name: str, duration_minutes: int, price: Decimal, description: str | None) -> Service:
        svc = Service(
            service_name=service_name,
            duration_minutes=duration_minutes,
            price=price,
            description=description,
        )
        return self.service_repo.add(svc)

    def update_service(self, service_id: int, **kwargs) -> Service:
        svc = self.service_repo.get_by_id(service_id)
        if not svc:
            raise HTTPException(status_code=404, detail="سرویس یافت نشد.")
        if kwargs.get("service_name") is not None:
            svc.service_name = kwargs["service_name"]
        if kwargs.get("duration_minutes") is not None:
            svc.duration_minutes = kwargs["duration_minutes"]
        if kwargs.get("price") is not None:
            svc.update_price(kwargs["price"])
        if kwargs.get("description") is not None:
            svc.description = kwargs["description"]
        return self.service_repo.save(svc)

    def generate_report(self) -> AdminReportOut:
        users = self.user_repo.list_all()
        appts = self.appt_repo.list_all()
        payments = self.pay_repo.list_all()

        breakdown = {s.value: 0 for s in AppointmentStatus}
        for a in appts:
            breakdown[a.status.value] = breakdown.get(a.status.value, 0) + 1

        total_revenue = sum((Decimal(p.amount) for p in payments), Decimal("0.00"))
        return AdminReportOut(
            total_users=len(users),
            total_customers=sum(1 for u in users if u.role == UserRole.CUSTOMER),
            total_mechanics=sum(1 for u in users if u.role == UserRole.MECHANIC),
            total_appointments=len(appts),
            completed_appointments=breakdown[AppointmentStatus.COMPLETED.value],
            cancelled_appointments=breakdown[AppointmentStatus.CANCELLED.value],
            pending_appointments=breakdown[AppointmentStatus.PENDING.value],
            total_revenue=total_revenue,
            status_breakdown=breakdown,
        )

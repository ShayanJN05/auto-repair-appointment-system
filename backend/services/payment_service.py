from datetime import datetime
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.orm import Session

from backend.gateways.payment_gateway import AbstractPaymentGateway, MockPaymentGateway
from backend.gateways.sms_gateway import dispatch_notification_task
from backend.models.enums import AppointmentStatus, PaymentMethod, UserRole
from backend.models.payment import Payment
from backend.models.user import User
from backend.repositories.appointment_repo import AppointmentRepository
from backend.repositories.payment_repo import PaymentRepository


class PaymentService:
    """Implements FR-07 / UC07: Invoice Settlement, Payment Processing & Delivery."""

    def __init__(
        self,
        db: Session,
        session_factory=None,
        gateway: AbstractPaymentGateway | None = None,
    ):
        self.db = db
        self.session_factory = session_factory
        self.gateway = gateway or MockPaymentGateway()
        self.appt_repo = AppointmentRepository(db)
        self.pay_repo = PaymentRepository(db)

    def process_payment(
        self,
        appointment_id: int,
        method: PaymentMethod,
        current_user: User,
        bg: BackgroundTasks | None = None,
    ) -> Payment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if current_user.role == UserRole.CUSTOMER and ap.customer_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="دسترسی غیرمجاز.")
        if ap.status != AppointmentStatus.READY:
            raise HTTPException(status_code=400, detail="پرداخت فقط پس از آماده شدن خودرو (READY) مجاز است.")
        if self.pay_repo.get_by_appointment(appointment_id):
            raise HTTPException(status_code=400, detail="صورتحساب این نوبت قبلاً پرداخت شده است.")

        total_amount = ap.calculate_total_amount()
        ok, tx_ref = self.gateway.charge(total_amount, ap.tracking_code)
        if not ok:
            raise HTTPException(status_code=502, detail="خطا در ارتباط با درگاه پرداخت بانکی.")

        payment = Payment(
            appointment_id=ap.appointment_id,
            amount=total_amount,
            payment_date=datetime.utcnow(),
            method=method,
        )
        payment = self.pay_repo.add(payment)

        ap.status = AppointmentStatus.COMPLETED
        self.appt_repo.save(ap)

        if self.session_factory:
            msg = f"پرداخت مبلغ {total_amount:,.0f} تومان ({method.value}) با موفقیت انجام شد. رسید: {tx_ref}. خودرو تحویل و پرونده {ap.tracking_code} بسته شد."
            if bg is not None:
                bg.add_task(dispatch_notification_task, self.session_factory, ap.appointment_id, ap.customer.mobile, msg)
            else:
                dispatch_notification_task(self.session_factory, ap.appointment_id, ap.customer.mobile, msg)

        return payment

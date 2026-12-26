from datetime import datetime
import threading
from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.gateways.payment_gateway import AbstractPaymentGateway, MockPaymentGateway
from backend.gateways.sms_gateway import dispatch_notification_task
from backend.models.enums import AppointmentStatus, PaymentMethod, UserRole
from backend.models.payment import Payment
from backend.models.user import User
from backend.repositories.appointment_repo import AppointmentRepository
from backend.repositories.payment_repo import PaymentRepository


class PaymentLockManager:
    """Per-appointment lock ensuring atomic payment settlement & preventing double charges."""

    def __init__(self):
        self._guard = threading.Lock()
        self._locks: dict[int, threading.Lock] = {}

    def get_lock(self, appointment_id: int) -> threading.Lock:
        with self._guard:
            if appointment_id not in self._locks:
                self._locks[appointment_id] = threading.Lock()
            return self._locks[appointment_id]


payment_lock_manager = PaymentLockManager()


class PaymentService:
    """Implements FR-07 / UC07: Atomic Invoice Settlement, Idempotency-Key & Role-Guarded IN_PERSON."""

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
        idempotency_key: str | None = None,
        bg: BackgroundTasks | None = None,
    ) -> Payment:
        # Role guard: only RECEPTIONIST or ADMIN may record IN_PERSON cash/POS settlement
        if method == PaymentMethod.IN_PERSON and current_user.role == UserRole.CUSTOMER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="ثبت پرداخت حضوری فقط توسط پذیرشگر یا مدیر سیستم مجاز است.",
            )

        lock = payment_lock_manager.get_lock(appointment_id)
        with lock:
            # Idempotency check
            if idempotency_key:
                existing_by_key = self.pay_repo.get_by_idempotency_key(idempotency_key)
                if existing_by_key:
                    if existing_by_key.appointment_id != appointment_id:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="کلید یکتای پرداخت (Idempotency-Key) قبلاً برای نوبت دیگری استفاده شده است.",
                        )
                    return existing_by_key

            ap = self.appt_repo.get_by_id(appointment_id)
            if not ap:
                raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
            if current_user.role == UserRole.CUSTOMER and ap.customer_id != current_user.user_id:
                raise HTTPException(status_code=403, detail="دسترسی غیرمجاز.")
            if self.pay_repo.get_by_appointment(appointment_id):
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="صورتحساب این نوبت قبلاً پرداخت شده است.")
            if ap.status != AppointmentStatus.READY:
                raise HTTPException(status_code=400, detail="پرداخت فقط پس از آماده شدن خودرو (READY) مجاز است.")

            total_amount = ap.calculate_total_amount()
            ok, tx_ref = self.gateway.charge(total_amount, ap.tracking_code)
            if not ok:
                raise HTTPException(status_code=502, detail="خطا در ارتباط با درگاه پرداخت بانکی.")

            # Single atomic transaction for Payment creation + Appointment COMPLETED transition
            payment = Payment(
                appointment_id=ap.appointment_id,
                amount=total_amount,
                payment_date=datetime.utcnow(),
                method=method,
                transaction_ref=tx_ref,
                idempotency_key=idempotency_key,
            )
            try:
                self.db.add(payment)
                ap.status = AppointmentStatus.COMPLETED
                self.db.commit()
                self.db.refresh(payment)
            except IntegrityError as exc:
                self.db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="تراکنش تکراری تشخیص داده شد.",
                ) from exc

            customer_mobile = ap.customer.mobile
            tracking_code = ap.tracking_code

        if self.session_factory:
            msg = (
                f"پرداخت مبلغ {total_amount:,.0f} تومان ({method.value}) با موفقیت انجام شد. "
                f"شماره پیگیری: {tx_ref}. خودرو تحویل و پرونده {tracking_code} بسته شد."
            )
            if bg is not None:
                bg.add_task(dispatch_notification_task, self.session_factory, appointment_id, customer_mobile, msg)
            else:
                dispatch_notification_task(self.session_factory, appointment_id, customer_mobile, msg)

        return payment

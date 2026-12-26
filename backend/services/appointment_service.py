from datetime import date, datetime, timedelta
from decimal import Decimal
import threading
import uuid
from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.orm import Session

from backend.config import settings
from backend.gateways.sms_gateway import dispatch_notification_task
from backend.models.appointment import Appointment
from backend.models.enums import AppointmentStatus, UserRole
from backend.models.user import Mechanic, User
from backend.repositories.appointment_repo import AppointmentRepository
from backend.repositories.service_repo import ServiceRepository
from backend.repositories.user_repo import UserRepository
from backend.repositories.vehicle_repo import VehicleRepository
from backend.schemas.dto import AppointmentOut, CapacityResponse

STANDARD_TIME_SLOTS = [
    "08:00-10:00",
    "09:00-11:00",
    "11:00-12:00",
    "13:00-15:00",
    "15:00-17:00",
]


class SlotLockManager:
    """
    Concurrency Control (NFR-02): Per-slot lock preventing Race Conditions
    when multiple customers book the same (date, time_slot) simultaneously.
    """

    def __init__(self):
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    def get_lock(self, appointment_date: date, time_slot: str) -> threading.Lock:
        key = f"{appointment_date.isoformat()}::{time_slot}"
        with self._guard:
            if key not in self._locks:
                self._locks[key] = threading.Lock()
            return self._locks[key]


slot_lock_manager = SlotLockManager()


def to_appointment_out(ap: Appointment) -> AppointmentOut:
    return AppointmentOut(
        appointment_id=ap.appointment_id,
        tracking_code=ap.tracking_code,
        customer_id=ap.customer_id,
        customer_name=ap.customer.full_name if ap.customer else None,
        vehicle_id=ap.vehicle_id,
        vehicle_label=f"{ap.vehicle.model} ({ap.vehicle.plate_number})" if ap.vehicle else None,
        service_id=ap.service_id,
        service_name=ap.service.service_name if ap.service else None,
        service_price=ap.service.price if ap.service else None,
        mechanic_id=ap.mechanic_id,
        mechanic_name=ap.mechanic.full_name if ap.mechanic else None,
        appointment_date=ap.appointment_date,
        time_slot=ap.time_slot,
        status=ap.status,
        problem_description=ap.problem_description,
        extra_cost=ap.extra_cost or Decimal("0.00"),
        extra_cost_description=ap.extra_cost_description,
        extra_cost_approved=ap.extra_cost_approved,
        total_amount=ap.calculate_total_amount(),
        is_paid=ap.payment is not None,
    )


class AppointmentService:
    """Implements FR-03, FR-04, FR-05, FR-06 & NFR-01, NFR-02."""

    def __init__(self, db: Session, session_factory=None):
        self.db = db
        self.session_factory = session_factory
        self.appt_repo = AppointmentRepository(db)
        self.vehicle_repo = VehicleRepository(db)
        self.service_repo = ServiceRepository(db)
        self.user_repo = UserRepository(db)

    def _enqueue_sms(self, bg: BackgroundTasks | None, appointment_id: int, recipient: str, message: str):
        if not self.session_factory:
            return
        if bg is not None:
            bg.add_task(dispatch_notification_task, self.session_factory, appointment_id, recipient, message)
        else:
            dispatch_notification_task(self.session_factory, appointment_id, recipient, message)

    def check_capacity(
        self,
        appointment_date: date,
        time_slot: str,
        mechanic_id: int | None = None,
    ) -> CapacityResponse:
        if mechanic_id is not None:
            mech = self.user_repo.get_by_id(mechanic_id)
            if not mech or mech.role != UserRole.MECHANIC:
                raise HTTPException(status_code=404, detail="مکانیک انتخاب‌شده یافت نشد.")
            taken = self.appt_repo.count_active_in_slot(appointment_date, time_slot, mechanic_id=mechanic_id)
            cap = 1 if mech.is_available else 0
            remaining = max(0, cap - taken)
        else:
            taken = self.appt_repo.count_active_in_slot(appointment_date, time_slot)
            remaining = max(0, settings.SHOP_CAPACITY_PER_SLOT - taken)

        suggested = []
        if remaining == 0:
            for slot in STANDARD_TIME_SLOTS:
                if slot == time_slot:
                    continue
                cnt = self.appt_repo.count_active_in_slot(appointment_date, slot, mechanic_id=mechanic_id)
                limit = 1 if mechanic_id is not None else settings.SHOP_CAPACITY_PER_SLOT
                if cnt < limit:
                    suggested.append(slot)

        return CapacityResponse(available=remaining > 0, remaining_capacity=remaining, suggested_slots=suggested)

    def book_appointment(
        self,
        customer: User,
        vehicle_id: int,
        service_id: int,
        appointment_date: date,
        time_slot: str,
        problem_description: str | None = None,
        mechanic_id: int | None = None,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        vehicle = self.vehicle_repo.get_by_id(vehicle_id)
        if not vehicle or vehicle.owner_id != customer.user_id:
            raise HTTPException(status_code=404, detail="خودروی انتخاب‌شده متعلق به شما نیست یا یافت نشد.")

        service = self.service_repo.get_by_id(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="سرویس درخواستی یافت نشد.")

        # Acquire per-slot lock (NFR-02 Concurrency Control)
        lock = slot_lock_manager.get_lock(appointment_date, time_slot)
        with lock:
            cap = self.check_capacity(appointment_date, time_slot, mechanic_id=mechanic_id)
            if not cap.available:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "message": "ظرفیت بازه زمانی انتخابی تکمیل شده است.",
                        "suggested_slots": cap.suggested_slots,
                    },
                )

            tracking_code = f"TRK-{datetime.utcnow().year}-{uuid.uuid4().hex[:6].upper()}"
            ap = Appointment(
                tracking_code=tracking_code,
                customer_id=customer.user_id,
                vehicle_id=vehicle.vehicle_id,
                service_id=service.service_id,
                mechanic_id=mechanic_id,
                appointment_date=appointment_date,
                time_slot=time_slot,
                status=AppointmentStatus.PENDING,
                problem_description=problem_description,
            )
            ap = self.appt_repo.add(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            customer.mobile,
            f"درخواست نوبت شما با کد رهگیری {ap.tracking_code} ثبت شد و در انتظار بررسی پذیرشگر است.",
        )
        return ap

    def cancel_appointment(
        self,
        appointment_id: int,
        current_user: User,
        bg: BackgroundTasks | None = None,
    ) -> tuple[Appointment, str | None]:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if current_user.role == UserRole.CUSTOMER and ap.customer_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="دسترسی غیرمجاز به نوبت کاربر دیگر.")

        if ap.status in (AppointmentStatus.COMPLETED, AppointmentStatus.IN_PROGRESS, AppointmentStatus.READY):
            raise HTTPException(
                status_code=400,
                detail="نوبت‌های در حال تعمیر، آماده تحویل یا تکمیل‌شده قابل لغو نیستند.",
            )
        if ap.status == AppointmentStatus.CANCELLED:
            raise HTTPException(status_code=400, detail="این نوبت قبلاً لغو شده است.")

        # FR-04: Warn if cancelling less than 24 hours before appointment
        warning = None
        try:
            start_hour = int(ap.time_slot.split("-")[0].split(":")[0])
        except (ValueError, IndexError):
            start_hour = 9
        appt_dt = datetime(ap.appointment_date.year, ap.appointment_date.month, ap.appointment_date.day, start_hour, 0)
        if appt_dt - datetime.utcnow() < timedelta(hours=24):
            warning = "هشدار: این نوبت در فاصله کمتر از ۲۴ ساعت مانده به زمان مراجعه لغو شد."

        ap.status = AppointmentStatus.CANCELLED
        ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"نوبت با کد رهگیری {ap.tracking_code} لغو شد و ظرفیت تعمیرگاه آزاد گردید.",
        )
        return ap, warning

    def reschedule_appointment(
        self,
        appointment_id: int,
        new_date: date,
        new_time_slot: str,
        current_user: User,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if current_user.role == UserRole.CUSTOMER and ap.customer_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="دسترسی غیرمجاز.")
        if ap.status not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
            raise HTTPException(status_code=400, detail="امکان جابجایی نوبت در این وضعیت وجود ندارد.")

        lock = slot_lock_manager.get_lock(new_date, new_time_slot)
        with lock:
            cap = self.check_capacity(new_date, new_time_slot, mechanic_id=ap.mechanic_id)
            if not cap.available:
                raise HTTPException(status_code=409, detail="بازه زمانی جدید ظرفیت خالی ندارد.")
            ap.appointment_date = new_date
            ap.time_slot = new_time_slot
            ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"زمان نوبت {ap.tracking_code} به تاریخ {new_date} سانس {new_time_slot} تغییر یافت.",
        )
        return ap

    def confirm_and_assign(
        self,
        appointment_id: int,
        mechanic_id: int,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if ap.status != AppointmentStatus.PENDING:
            raise HTTPException(status_code=400, detail="فقط نوبت‌های در انتظار تایید قابل پذیرش هستند.")

        mech = self.user_repo.get_by_id(mechanic_id)
        if not mech or not isinstance(mech, Mechanic):
            raise HTTPException(status_code=404, detail="مکانیک یافت نشد.")
        if not mech.check_availability():
            raise HTTPException(status_code=400, detail="مکانیک انتخاب‌شده در حال حاضر آزاد نیست.")

        ap.mechanic_id = mech.user_id
        ap.status = AppointmentStatus.CONFIRMED
        ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"مشتری گرامی، نوبت شما با کد رهگیری {ap.tracking_code} تایید و به مکانیک {mech.full_name} تخصیص یافت.",
        )
        self._enqueue_sms(
            bg,
            ap.appointment_id,
            mech.mobile,
            f"نوبت جدید {ap.tracking_code} برای تاریخ {ap.appointment_date} ({ap.time_slot}) به شما تخصیص یافت.",
        )
        return ap

    def reject_appointment(
        self,
        appointment_id: int,
        reason: str,
        suggested_time_slot: str | None = None,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if ap.status != AppointmentStatus.PENDING:
            raise HTTPException(status_code=400, detail="فقط نوبت‌های PENDING قابل رد شدن هستند.")

        note = f"دلیل رد: {reason}"
        if suggested_time_slot:
            note += f" | زمان پیشنهادی: {suggested_time_slot}"
        ap.problem_description = note
        ap.status = AppointmentStatus.CANCELLED
        ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"نوبت {ap.tracking_code} رد شد. {note}",
        )
        return ap

    def update_repair_status(
        self,
        appointment_id: int,
        new_status: AppointmentStatus,
        mechanic: User,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if mechanic.role == UserRole.MECHANIC and ap.mechanic_id != mechanic.user_id:
            raise HTTPException(status_code=403, detail="این نوبت به شما تخصیص داده نشده است.")

        allowed_transitions = {
            AppointmentStatus.CONFIRMED: [AppointmentStatus.IN_PROGRESS],
            AppointmentStatus.IN_PROGRESS: [AppointmentStatus.READY],
        }
        if new_status not in allowed_transitions.get(ap.status, []):
            raise HTTPException(
                status_code=400,
                detail=f"تغییر وضعیت از {ap.status.value} به {new_status.value} مجاز نیست.",
            )

        # FR-06: Block marking READY if an extra cost request is still pending customer approval
        if new_status == AppointmentStatus.READY and ap.extra_cost > 0 and ap.extra_cost_approved is None:
            raise HTTPException(
                status_code=400,
                detail="هزینه اضافی ثبت‌شده هنوز توسط مشتری تایید یا رد نشده است.",
            )

        ap.status = new_status
        ap = self.appt_repo.save(ap)

        msg = (
            f"خودروی شما (کد رهگیری {ap.tracking_code}) وارد مرحله تعمیر شد."
            if new_status == AppointmentStatus.IN_PROGRESS
            else f"خودروی شما (کد رهگیری {ap.tracking_code}) آماده تحویل است. لطفاً نسبت به تسویه فاکتور اقدام فرمایید."
        )
        self._enqueue_sms(bg, ap.appointment_id, ap.customer.mobile, msg)
        return ap

    def request_extra_cost(
        self,
        appointment_id: int,
        extra_cost: Decimal,
        description: str,
        mechanic: User,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if mechanic.role == UserRole.MECHANIC and ap.mechanic_id != mechanic.user_id:
            raise HTTPException(status_code=403, detail="این نوبت به شما تخصیص داده نشده است.")
        if ap.status != AppointmentStatus.IN_PROGRESS:
            raise HTTPException(status_code=400, detail="ثبت هزینه اضافی فقط در مرحله IN_PROGRESS مجاز است.")

        ap.extra_cost = extra_cost
        ap.extra_cost_description = description
        ap.extra_cost_approved = None
        ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"درخواست قطعه/هزینه اضافی به مبلغ {extra_cost:,.0f} تومان برای نوبت {ap.tracking_code} ثبت شد ({description}). لطفاً در پنل تایید نمایید.",
        )
        return ap

    def decide_extra_cost(
        self,
        appointment_id: int,
        approved: bool,
        customer: User,
        bg: BackgroundTasks | None = None,
    ) -> Appointment:
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap or ap.customer_id != customer.user_id:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if ap.extra_cost <= 0:
            raise HTTPException(status_code=400, detail="هزینه اضافی برای این نوبت ثبت نشده است.")

        ap.extra_cost_approved = approved
        ap = self.appt_repo.save(ap)

        if ap.mechanic:
            decision_text = "تایید" if approved else "رد"
            self._enqueue_sms(
                bg,
                ap.appointment_id,
                ap.mechanic.mobile,
                f"مشتری هزینه اضافی نوبت {ap.tracking_code} را {decision_text} کرد.",
            )
        return ap

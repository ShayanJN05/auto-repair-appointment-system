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
from backend.schemas.dto import AppointmentOut, CapacityResponse, parse_and_normalize_time_slot

STANDARD_TIME_SLOTS = [
    "08:00-10:00",
    "09:00-11:00",
    "11:00-12:00",
    "13:00-15:00",
    "15:00-17:00",
]


class SlotLockManager:
    """
    Concurrency Control (NFR-02): Per-date lock preventing Race Conditions
    even across overlapping time slots (e.g. 08:00-10:00 vs 09:00-11:00).
    """

    def __init__(self):
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    def get_date_lock(self, appointment_date: date) -> threading.Lock:
        key = appointment_date.isoformat()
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
        service_price=ap.service_price_snapshot,
        mechanic_id=ap.mechanic_id,
        mechanic_name=ap.mechanic.full_name if ap.mechanic else None,
        appointment_date=ap.appointment_date,
        time_slot=ap.time_slot,
        start_time=ap.start_time,
        end_time=ap.end_time,
        status=ap.status,
        problem_description=ap.problem_description,
        rejection_reason=ap.rejection_reason,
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
        exclude_appointment_id: int | None = None,
    ) -> CapacityResponse:
        normalized_slot, start_t, end_t = parse_and_normalize_time_slot(time_slot)

        shop_taken = self.appt_repo.count_overlapping_active(
            appointment_date, start_t, end_t, exclude_appointment_id=exclude_appointment_id
        )
        shop_remaining = max(0, settings.SHOP_CAPACITY_PER_SLOT - shop_taken)

        if mechanic_id is not None:
            mech = self.user_repo.get_by_id(mechanic_id)
            if not mech or mech.role != UserRole.MECHANIC:
                raise HTTPException(status_code=404, detail="مکانیک انتخاب‌شده یافت نشد.")
            mech_taken = self.appt_repo.count_overlapping_active(
                appointment_date, start_t, end_t, mechanic_id=mechanic_id, exclude_appointment_id=exclude_appointment_id
            )
            mech_remaining = max(0, (1 if mech.is_available else 0) - mech_taken)
            remaining = min(shop_remaining, mech_remaining)
        else:
            remaining = shop_remaining

        suggested = []
        if remaining == 0:
            for slot in STANDARD_TIME_SLOTS:
                if slot == normalized_slot:
                    continue
                _, s_t, e_t = parse_and_normalize_time_slot(slot)
                s_taken = self.appt_repo.count_overlapping_active(
                    appointment_date, s_t, e_t, exclude_appointment_id=exclude_appointment_id
                )
                if s_taken >= settings.SHOP_CAPACITY_PER_SLOT:
                    continue
                if mechanic_id is not None:
                    m_taken = self.appt_repo.count_overlapping_active(
                        appointment_date, s_t, e_t, mechanic_id=mechanic_id, exclude_appointment_id=exclude_appointment_id
                    )
                    if m_taken >= 1:
                        continue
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
        normalized_slot, start_t, end_t = parse_and_normalize_time_slot(time_slot)

        vehicle = self.vehicle_repo.get_by_id(vehicle_id)
        if not vehicle or vehicle.owner_id != customer.user_id:
            raise HTTPException(status_code=404, detail="خودروی انتخاب‌شده متعلق به شما نیست یا یافت نشد.")

        service = self.service_repo.get_by_id(service_id)
        if not service:
            raise HTTPException(status_code=404, detail="سرویس درخواستی یافت نشد.")

        # Acquire per-date lock (NFR-02 Concurrency Control across overlapping intervals)
        lock = slot_lock_manager.get_date_lock(appointment_date)
        with lock:
            cap = self.check_capacity(appointment_date, normalized_slot, mechanic_id=mechanic_id)
            if not cap.available:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "message": "ظرفیت بازه زمانی انتخابی (یا هم‌پوشانی آن) تکمیل شده است.",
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
                time_slot=normalized_slot,
                start_time=start_t,
                end_time=end_t,
                service_price_snapshot=Decimal(service.price),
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
        appt_dt = datetime.combine(ap.appointment_date, ap.start_time)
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
        normalized_slot, start_t, end_t = parse_and_normalize_time_slot(new_time_slot)
        ap = self.appt_repo.get_by_id(appointment_id)
        if not ap:
            raise HTTPException(status_code=404, detail="نوبت یافت نشد.")
        if current_user.role == UserRole.CUSTOMER and ap.customer_id != current_user.user_id:
            raise HTTPException(status_code=403, detail="دسترسی غیرمجاز.")
        if ap.status not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
            raise HTTPException(status_code=400, detail="امکان جابجایی نوبت در این وضعیت وجود ندارد.")

        lock = slot_lock_manager.get_date_lock(new_date)
        with lock:
            cap = self.check_capacity(
                new_date, normalized_slot, mechanic_id=ap.mechanic_id, exclude_appointment_id=ap.appointment_id
            )
            if not cap.available:
                raise HTTPException(status_code=409, detail="بازه زمانی جدید ظرفیت خالی ندارد یا با نوبت دیگری هم‌پوشانی دارد.")
            ap.appointment_date = new_date
            ap.time_slot = normalized_slot
            ap.start_time = start_t
            ap.end_time = end_t
            ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"زمان نوبت {ap.tracking_code} به تاریخ {new_date} سانس {normalized_slot} تغییر یافت.",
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

        # Check mechanic overlap conflict atomically under per-date lock
        lock = slot_lock_manager.get_date_lock(ap.appointment_date)
        with lock:
            conflict = self.appt_repo.count_overlapping_active(
                ap.appointment_date,
                ap.start_time,
                ap.end_time,
                mechanic_id=mech.user_id,
                exclude_appointment_id=ap.appointment_id,
            )
            if conflict > 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="این مکانیک در بازه زمانی هم‌پوشان، نوبت فعال دیگری دارد.",
                )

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

        note = reason.strip()
        if suggested_time_slot:
            note += f" | زمان پیشنهادی: {suggested_time_slot}"

        # Preserve customer's original problem_description; store rejection reason separately
        ap.rejection_reason = note
        ap.status = AppointmentStatus.CANCELLED
        ap = self.appt_repo.save(ap)

        self._enqueue_sms(
            bg,
            ap.appointment_id,
            ap.customer.mobile,
            f"نوبت {ap.tracking_code} رد شد. علت: {note}",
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
        if ap.status != AppointmentStatus.IN_PROGRESS:
            raise HTTPException(
                status_code=400,
                detail="تصمیم‌گیری درباره هزینه اضافی فقط در وضعیت IN_PROGRESS مجاز است.",
            )
        if ap.extra_cost <= 0:
            raise HTTPException(status_code=400, detail="هزینه اضافی برای این نوبت ثبت نشده است.")
        if ap.extra_cost_approved is not None:
            raise HTTPException(status_code=400, detail="وضعیت این هزینه اضافی قبلاً ثبت شده است.")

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

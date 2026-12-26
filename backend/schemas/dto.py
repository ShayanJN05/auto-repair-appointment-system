import re
from datetime import date, datetime, time
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict, field_validator

from backend.models.enums import AppointmentStatus, NotificationStatus, PaymentMethod, UserRole

MOBILE_REGEX = re.compile(r"^09\d{9}$")
OTP_REGEX = re.compile(r"^\d{6}$")
TIME_SLOT_REGEX = re.compile(r"^(\d{2}):(\d{2})-(\d{2}):(\d{2})$")


def parse_and_normalize_time_slot(raw: str) -> tuple[str, time, time]:
    cleaned = re.sub(r"\s+", "", raw or "")
    match = TIME_SLOT_REGEX.match(cleaned)
    if not match:
        raise ValueError("فرمت بازه زمانی نامعتبر است. فرمت صحیح: HH:MM-HH:MM (مثلاً 09:00-11:00)")
    h1, m1, h2, m2 = map(int, match.groups())
    try:
        start_t = time(h1, m1)
        end_t = time(h2, m2)
    except ValueError as exc:
        raise ValueError("ساعت یا دقیقه واردشده در بازه زمانی نامعتبر است.") from exc
    if end_t <= start_t:
        raise ValueError("ساعت پایان بازه زمانی باید بعد از ساعت شروع باشد.")
    normalized = f"{start_t.strftime('%H:%M')}-{end_t.strftime('%H:%M')}"
    return normalized, start_t, end_t


# --- Auth ---
class OTPRequest(BaseModel):
    mobile: str = Field(..., examples=["09121111111"])

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        v = v.strip()
        if not MOBILE_REGEX.match(v):
            raise ValueError("شماره موبایل باید ۱۱ رقم و با 09 شروع شود (مثلاً 09121111111).")
        return v


class OTPVerifyRequest(BaseModel):
    mobile: str
    otp_code: str
    full_name: Optional[str] = Field(None, min_length=2, max_length=100)
    address: Optional[str] = Field(None, max_length=300)

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        v = v.strip()
        if not MOBILE_REGEX.match(v):
            raise ValueError("شماره موبایل نامعتبر است.")
        return v

    @field_validator("otp_code")
    @classmethod
    def validate_otp(cls, v: str) -> str:
        v = v.strip()
        if not OTP_REGEX.match(v):
            raise ValueError("کد تایید باید دقیقاً ۶ رقم عددی باشد.")
        return v


class DemoLoginRequest(BaseModel):
    role: UserRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    full_name: str
    mobile: str
    role: UserRole
    address: Optional[str] = None
    specialization: Optional[str] = None
    is_available: bool = True
    shift_or_access: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --- Vehicles ---
class VehicleCreate(BaseModel):
    plate_number: str = Field(..., min_length=4, max_length=20)
    model: str = Field(..., min_length=2, max_length=80)
    year: int = Field(..., ge=1350, le=2100)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    vehicle_id: int
    owner_id: int
    plate_number: str
    model: str
    year: int


# --- Services ---
class ServiceCreate(BaseModel):
    service_name: str = Field(..., min_length=2, max_length=100)
    duration_minutes: int = Field(..., gt=0, le=1440)
    price: Decimal = Field(..., ge=0)
    description: Optional[str] = None


class ServiceUpdate(BaseModel):
    service_name: Optional[str] = Field(None, min_length=2, max_length=100)
    duration_minutes: Optional[int] = Field(None, gt=0, le=1440)
    price: Optional[Decimal] = Field(None, ge=0)
    description: Optional[str] = None


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    service_id: int
    service_name: str
    duration_minutes: int
    price: Decimal
    description: Optional[str] = None


# --- Appointments ---
class CapacityQuery(BaseModel):
    appointment_date: date
    time_slot: str
    mechanic_id: Optional[int] = None

    @field_validator("appointment_date")
    @classmethod
    def validate_not_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("تاریخ مراجعه نمی‌تواند در گذشته باشد.")
        return v

    @field_validator("time_slot")
    @classmethod
    def validate_slot(cls, v: str) -> str:
        normalized, _, _ = parse_and_normalize_time_slot(v)
        return normalized


class CapacityResponse(BaseModel):
    available: bool
    remaining_capacity: int
    suggested_slots: List[str] = []


class AppointmentCreate(BaseModel):
    vehicle_id: int
    service_id: int
    appointment_date: date
    time_slot: str = Field(..., examples=["09:00-11:00"])
    problem_description: Optional[str] = Field(None, max_length=1000)
    mechanic_id: Optional[int] = None

    @field_validator("appointment_date")
    @classmethod
    def validate_not_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("تاریخ رزرو نوبت نمی‌تواند در گذشته باشد.")
        return v

    @field_validator("time_slot")
    @classmethod
    def validate_slot(cls, v: str) -> str:
        normalized, _, _ = parse_and_normalize_time_slot(v)
        return normalized


class AppointmentConfirmAssign(BaseModel):
    mechanic_id: int


class AppointmentReject(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)
    suggested_time_slot: Optional[str] = None

    @field_validator("suggested_time_slot")
    @classmethod
    def validate_suggested(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        normalized, _, _ = parse_and_normalize_time_slot(v)
        return normalized


class AppointmentReschedule(BaseModel):
    new_date: date
    new_time_slot: str

    @field_validator("new_date")
    @classmethod
    def validate_not_past(cls, v: date) -> date:
        if v < date.today():
            raise ValueError("تاریخ جدید نوبت نمی‌تواند در گذشته باشد.")
        return v

    @field_validator("new_time_slot")
    @classmethod
    def validate_slot(cls, v: str) -> str:
        normalized, _, _ = parse_and_normalize_time_slot(v)
        return normalized


class RepairStatusUpdate(BaseModel):
    status: AppointmentStatus


class ExtraCostRequest(BaseModel):
    extra_cost: Decimal = Field(..., gt=0)
    description: str = Field(..., min_length=3, max_length=500)


class ExtraCostDecision(BaseModel):
    approved: bool


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    appointment_id: int
    tracking_code: str
    customer_id: int
    customer_name: Optional[str] = None
    vehicle_id: int
    vehicle_label: Optional[str] = None
    service_id: int
    service_name: Optional[str] = None
    service_price: Optional[Decimal] = None
    mechanic_id: Optional[int] = None
    mechanic_name: Optional[str] = None
    appointment_date: date
    time_slot: str
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    status: AppointmentStatus
    problem_description: Optional[str] = None
    rejection_reason: Optional[str] = None
    extra_cost: Decimal = Decimal("0.00")
    extra_cost_description: Optional[str] = None
    extra_cost_approved: Optional[bool] = None
    total_amount: Decimal = Decimal("0.00")
    is_paid: bool = False


class CancelResponse(BaseModel):
    appointment: AppointmentOut
    warning: Optional[str] = None


# --- Payments ---
class PaymentCreate(BaseModel):
    appointment_id: int
    method: PaymentMethod


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    payment_id: int
    appointment_id: int
    amount: Decimal
    payment_date: datetime
    method: PaymentMethod
    transaction_ref: Optional[str] = None
    idempotency_key: Optional[str] = None


# --- Notifications & Reports ---
class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    notification_id: int
    appointment_id: int
    recipient: str
    message: str
    sent_at: datetime
    status: NotificationStatus


class AdminReportOut(BaseModel):
    total_users: int
    total_customers: int
    total_mechanics: int
    total_appointments: int
    completed_appointments: int
    cancelled_appointments: int
    pending_appointments: int
    total_revenue: Decimal
    status_breakdown: dict[str, int]

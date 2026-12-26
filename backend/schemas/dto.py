from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict

from backend.models.enums import AppointmentStatus, NotificationStatus, PaymentMethod, UserRole


# --- Auth ---
class OTPRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15, examples=["09121111111"])


class OTPVerifyRequest(BaseModel):
    mobile: str = Field(..., min_length=10, max_length=15)
    otp_code: str = Field(..., min_length=4, max_length=6)
    full_name: Optional[str] = Field(None, max_length=100)
    address: Optional[str] = None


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


class CapacityResponse(BaseModel):
    available: bool
    remaining_capacity: int
    suggested_slots: List[str] = []


class AppointmentCreate(BaseModel):
    vehicle_id: int
    service_id: int
    appointment_date: date
    time_slot: str = Field(..., examples=["09:00-11:00"])
    problem_description: Optional[str] = None
    mechanic_id: Optional[int] = None


class AppointmentConfirmAssign(BaseModel):
    mechanic_id: int


class AppointmentReject(BaseModel):
    reason: str = Field(..., min_length=3)
    suggested_time_slot: Optional[str] = None


class AppointmentReschedule(BaseModel):
    new_date: date
    new_time_slot: str


class RepairStatusUpdate(BaseModel):
    status: AppointmentStatus


class ExtraCostRequest(BaseModel):
    extra_cost: Decimal = Field(..., gt=0)
    description: str = Field(..., min_length=3)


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
    status: AppointmentStatus
    problem_description: Optional[str] = None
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

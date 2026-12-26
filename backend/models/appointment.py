from datetime import date, time
from decimal import Decimal
from sqlalchemy import Boolean, Date, Enum, ForeignKey, Integer, Numeric, String, Text, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from backend.models.enums import AppointmentStatus


class Appointment(Base):
    """Maps to `appointments` table (Section 6-4) with overlap times, price snapshot, and FR-06 fields."""
    __tablename__ = "appointments"

    appointment_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tracking_code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True, index=True)
    customer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="RESTRICT", onupdate="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.vehicle_id", ondelete="RESTRICT", onupdate="CASCADE"), nullable=False
    )
    service_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("services.service_id", ondelete="RESTRICT", onupdate="CASCADE"), nullable=False
    )
    mechanic_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL", onupdate="CASCADE"), nullable=True
    )
    appointment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    time_slot: Mapped[str] = mapped_column(String(20), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False, index=True)
    end_time: Mapped[time] = mapped_column(Time, nullable=False, index=True)

    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus), nullable=False, default=AppointmentStatus.PENDING
    )
    problem_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Immutable snapshot of service base price at booking time
    service_price_snapshot: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    # FR-06: Extra parts / repair cost approval workflow
    extra_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    extra_cost_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_cost_approved: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    customer = relationship("Customer", foreign_keys=[customer_id], back_populates="appointments")
    mechanic = relationship("Mechanic", foreign_keys=[mechanic_id], back_populates="assigned_appointments")
    vehicle = relationship("Vehicle", back_populates="appointments")
    service = relationship("Service", back_populates="appointments")
    payment = relationship("Payment", back_populates="appointment", uselist=False)
    notifications = relationship("Notification", back_populates="appointment", cascade="all, delete-orphan")

    def get_status(self) -> AppointmentStatus:
        return self.status

    def calculate_total_amount(self) -> Decimal:
        base = Decimal(self.service_price_snapshot)
        extra = Decimal(self.extra_cost) if self.extra_cost_approved else Decimal("0.00")
        return base + extra

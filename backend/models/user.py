from sqlalchemy import Boolean, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base
from backend.models.enums import UserRole


class User(Base):
    """
    Abstract Base Class mapped via Single-Table Inheritance to `users` table
    (SRS Section 4 Class Diagram & Section 6-1 RDBMS Schema).
    """
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    mobile: Mapped[str] = mapped_column(String(15), nullable=False, unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    specialization: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    shift_or_access: Mapped[str | None] = mapped_column(String(50), nullable=True)

    __mapper_args__ = {
        "polymorphic_on": "role",
        "polymorphic_identity": "USER",
    }

    def update_profile(self, full_name: str | None = None, address: str | None = None) -> None:
        if full_name:
            self.full_name = full_name
        if address is not None:
            self.address = address


class Customer(User):
    """Customer subclass (is-a User) owning 1..* Vehicles and booking Appointments."""
    __mapper_args__ = {"polymorphic_identity": UserRole.CUSTOMER}

    vehicles = relationship("Vehicle", back_populates="owner", cascade="all, delete-orphan")
    appointments = relationship(
        "Appointment",
        foreign_keys="Appointment.customer_id",
        back_populates="customer",
    )


class Receptionist(User):
    """Receptionist subclass (is-a User) managing bookings and assigning mechanics."""
    __mapper_args__ = {"polymorphic_identity": UserRole.RECEPTIONIST}

    @property
    def shift(self) -> str | None:
        return self.shift_or_access


class Mechanic(User):
    """Mechanic subclass (is-a User) performing inspections and updating repair status."""
    __mapper_args__ = {"polymorphic_identity": UserRole.MECHANIC}

    assigned_appointments = relationship(
        "Appointment",
        foreign_keys="Appointment.mechanic_id",
        back_populates="mechanic",
    )

    def check_availability(self) -> bool:
        return bool(self.is_available)


class Admin(User):
    """Admin subclass (is-a User) managing services, users, and analytical reports."""
    __mapper_args__ = {"polymorphic_identity": UserRole.ADMIN}

    @property
    def access_level(self) -> str | None:
        return self.shift_or_access

from decimal import Decimal
from sqlalchemy import Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.database import Base


class Service(Base):
    """Maps to `services` table (Section 6-3)."""
    __tablename__ = "services"

    service_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(100), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    appointments = relationship("Appointment", back_populates="service")

    def calculate_estimated_cost(self, extra_cost: Decimal = Decimal("0.00")) -> Decimal:
        return Decimal(self.price) + Decimal(extra_cost)

    def update_price(self, new_price: Decimal) -> None:
        if new_price < 0:
            raise ValueError("Service price cannot be negative.")
        self.price = new_price

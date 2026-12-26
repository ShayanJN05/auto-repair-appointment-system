from datetime import date, time
from sqlalchemy.orm import Session, joinedload
from backend.models.appointment import Appointment
from backend.models.enums import AppointmentStatus


ACTIVE_STATUSES = [
    AppointmentStatus.PENDING,
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.IN_PROGRESS,
    AppointmentStatus.READY,
]


class AppointmentRepository:
    def __init__(self, db: Session):
        self.db = db

    def _base_query(self):
        return self.db.query(Appointment).options(
            joinedload(Appointment.customer),
            joinedload(Appointment.vehicle),
            joinedload(Appointment.service),
            joinedload(Appointment.mechanic),
            joinedload(Appointment.payment),
        )

    def get_by_id(self, appointment_id: int) -> Appointment | None:
        return self._base_query().filter(Appointment.appointment_id == appointment_id).first()

    def list_all(self) -> list[Appointment]:
        return self._base_query().order_by(Appointment.appointment_id.desc()).all()

    def list_by_customer(self, customer_id: int) -> list[Appointment]:
        return (
            self._base_query()
            .filter(Appointment.customer_id == customer_id)
            .order_by(Appointment.appointment_id.desc())
            .all()
        )

    def list_by_mechanic(self, mechanic_id: int) -> list[Appointment]:
        return (
            self._base_query()
            .filter(Appointment.mechanic_id == mechanic_id)
            .order_by(Appointment.appointment_id.desc())
            .all()
        )

    def count_overlapping_active(
        self,
        appointment_date: date,
        start_time: time,
        end_time: time,
        mechanic_id: int | None = None,
        exclude_appointment_id: int | None = None,
    ) -> int:
        """
        Counts active appointments overlapping [start_time, end_time) on appointment_date.
        Overlap condition: existing.start_time < end_time AND existing.end_time > start_time.
        """
        q = self.db.query(Appointment).filter(
            Appointment.appointment_date == appointment_date,
            Appointment.status.in_(ACTIVE_STATUSES),
            Appointment.start_time < end_time,
            Appointment.end_time > start_time,
        )
        if mechanic_id is not None:
            q = q.filter(Appointment.mechanic_id == mechanic_id)
        if exclude_appointment_id is not None:
            q = q.filter(Appointment.appointment_id != exclude_appointment_id)
        return q.count()

    def add(self, appointment: Appointment) -> Appointment:
        self.db.add(appointment)
        self.db.commit()
        self.db.refresh(appointment)
        return self.get_by_id(appointment.appointment_id)

    def save(self, appointment: Appointment) -> Appointment:
        self.db.commit()
        self.db.refresh(appointment)
        return self.get_by_id(appointment.appointment_id)

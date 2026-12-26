from sqlalchemy.orm import Session
from backend.models.payment import Payment
from backend.models.notification import Notification


class PaymentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_appointment(self, appointment_id: int) -> Payment | None:
        return self.db.query(Payment).filter(Payment.appointment_id == appointment_id).first()

    def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        return self.db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()

    def list_all(self) -> list[Payment]:
        return self.db.query(Payment).order_by(Payment.payment_id.desc()).all()

    def add(self, payment: Payment) -> Payment:
        self.db.add(payment)
        self.db.commit()
        self.db.refresh(payment)
        return payment


class NotificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_recent(self, limit: int = 50) -> list[Notification]:
        return (
            self.db.query(Notification)
            .order_by(Notification.notification_id.desc())
            .limit(limit)
            .all()
        )

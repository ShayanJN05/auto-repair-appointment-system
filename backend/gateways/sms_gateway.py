from abc import ABC, abstractmethod
from datetime import datetime
from sqlalchemy.orm import Session

from backend.models.notification import Notification
from backend.models.enums import NotificationStatus


class AbstractSMSGateway(ABC):
    @abstractmethod
    def send_sms(self, recipient: str, message: str) -> NotificationStatus:
        """Send an SMS message via external telecom web service."""


class MockSMSGateway(AbstractSMSGateway):
    """Mock SMS Gateway for local development and automated testing (NFR-01)."""

    def send_sms(self, recipient: str, message: str) -> NotificationStatus:
        if not recipient:
            return NotificationStatus.FAILED
        return NotificationStatus.SENT


def dispatch_notification_task(
    session_factory,
    appointment_id: int,
    recipient: str,
    message: str,
    gateway: AbstractSMSGateway | None = None,
) -> None:
    """
    Asynchronous background task (NFR-01) so SMS dispatch never blocks the main request thread.
    """
    gw = gateway or MockSMSGateway()
    status = gw.send_sms(recipient, message)
    db: Session = session_factory()
    try:
        notif = Notification(
            appointment_id=appointment_id,
            recipient=recipient,
            message=message,
            sent_at=datetime.utcnow(),
            status=status,
        )
        db.add(notif)
        db.commit()
    finally:
        db.close()

from abc import ABC, abstractmethod
from decimal import Decimal
import uuid


class AbstractPaymentGateway(ABC):
    @abstractmethod
    def charge(self, amount: Decimal, reference_code: str) -> tuple[bool, str]:
        """Process payment and return (success, transaction_ref)."""


class MockPaymentGateway(AbstractPaymentGateway):
    """Mock Bank Payment Gateway for ONLINE and IN_PERSON settlement (UC07)."""

    def charge(self, amount: Decimal, reference_code: str) -> tuple[bool, str]:
        if amount < 0:
            return False, "INVALID_AMOUNT"
        tx_id = f"TX-{uuid.uuid4().hex[:10].upper()}"
        return True, tx_id

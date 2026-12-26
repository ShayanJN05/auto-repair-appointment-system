from datetime import date, timedelta
from decimal import Decimal

from backend.models.enums import AppointmentStatus, UserRole
from backend.models.user import Admin, Customer, Mechanic, Receptionist, User
from backend.services.security import hash_password, verify_password
from tests.conftest import auth_header


def test_single_table_inheritance_polymorphism(test_session_factory):
    """Verifies Class Diagram Single-Table Inheritance mapping (User -> 4 Subclasses)."""
    db = test_session_factory()
    try:
        users = db.query(User).all()
        by_role = {u.role: u for u in users}
        assert isinstance(by_role[UserRole.CUSTOMER], Customer)
        assert isinstance(by_role[UserRole.RECEPTIONIST], Receptionist)
        assert isinstance(by_role[UserRole.MECHANIC], Mechanic)
        assert isinstance(by_role[UserRole.ADMIN], Admin)
        assert by_role[UserRole.MECHANIC].check_availability() is True
    finally:
        db.close()


def test_password_hashing_nfr03():
    """Verifies one-way salted password hashing (NFR-03)."""
    hashed = hash_password("Secret@123")
    assert hashed != "Secret@123"
    assert verify_password("Secret@123", hashed) is True
    assert verify_password("WrongPass", hashed) is False


def test_duplicate_plate_rejected_fr02(client):
    """FR-02 / UC02: Duplicate vehicle plate must be rejected with 409 Conflict."""
    headers = auth_header(client, "CUSTOMER")
    payload = {"plate_number": "99د888-ایران22", "model": "تارا اتوماتیک", "year": 1403}

    r1 = client.post("/api/vehicles", json=payload, headers=headers)
    assert r1.status_code == 201

    r2 = client.post("/api/vehicles", json=payload, headers=headers)
    assert r2.status_code == 409


def test_cancel_under_24h_warning_fr04(client):
    """FR-04 / UC04: Cancelling within 24 hours returns a system warning."""
    headers = auth_header(client, "CUSTOMER")
    vehicles = client.get("/api/vehicles", headers=headers).json()
    services = client.get("/api/services").json()

    today = date.today()
    book = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": today.isoformat(),
            "time_slot": "15:00-17:00",
            "problem_description": "تست هشدار زیر ۲۴ ساعت",
        },
        headers=headers,
    )
    assert book.status_code == 201
    appt_id = book.json()["appointment_id"]

    cancel_resp = client.post(f"/api/appointments/{appt_id}/cancel", headers=headers)
    assert cancel_resp.status_code == 200
    body = cancel_resp.json()
    assert body["appointment"]["status"] == AppointmentStatus.CANCELLED.value
    assert body["warning"] is not None

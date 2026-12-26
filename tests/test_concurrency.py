from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from backend.config import settings
from tests.conftest import auth_header


def test_concurrent_slot_booking_prevents_overbooking_nfr02(client):
    """
    NFR-02 Concurrency Control Test:
    Fires 5 simultaneous booking requests for the exact same (date, time_slot).
    Only `SHOP_CAPACITY_PER_SLOT` requests must succeed (201) and the rest must fail (409).
    """
    headers = auth_header(client, "CUSTOMER")
    vehicles = client.get("/api/vehicles", headers=headers).json()
    services = client.get("/api/services").json()

    target_date = (date.today() + timedelta(days=10)).isoformat()
    payload = {
        "vehicle_id": vehicles[0]["vehicle_id"],
        "service_id": services[0]["service_id"],
        "appointment_date": target_date,
        "time_slot": "13:00-15:00",
        "problem_description": "تست هم‌روندی رزرو سانس",
    }

    def attempt_book(_):
        resp = client.post("/api/appointments", json=payload, headers=headers)
        return resp.status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(attempt_book, range(5)))

    assert results.count(201) == settings.SHOP_CAPACITY_PER_SLOT
    assert results.count(409) == 5 - settings.SHOP_CAPACITY_PER_SLOT

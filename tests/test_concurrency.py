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


def test_concurrent_overlapping_slots_prevent_overbooking(client):
    """
    Verifies that overlapping intervals (08:00-10:00 and 09:00-11:00) share the
    per-date lock and respect SHOP_CAPACITY_PER_SLOT without race conditions.
    """
    headers = auth_header(client, "CUSTOMER")
    vehicles = client.get("/api/vehicles", headers=headers).json()
    services = client.get("/api/services").json()
    target_date = (date.today() + timedelta(days=12)).isoformat()

    slots = ["08:00-10:00", "09:00-11:00", "08:30 - 10:30", "09:00-11:00"]

    def attempt(slot):
        resp = client.post(
            "/api/appointments",
            json={
                "vehicle_id": vehicles[0]["vehicle_id"],
                "service_id": services[0]["service_id"],
                "appointment_date": target_date,
                "time_slot": slot,
            },
            headers=headers,
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(attempt, slots))

    assert results.count(201) == settings.SHOP_CAPACITY_PER_SLOT
    assert results.count(409) == len(slots) - settings.SHOP_CAPACITY_PER_SLOT


def test_concurrent_duplicate_payments_and_idempotency(client):
    """
    Verifies atomic payment settlement:
    - Firing 4 concurrent ONLINE payment requests without the same key allows ONLY 1 success (201)
      and rejects the rest (409).
    - Re-sending with the SAME Idempotency-Key returns the exact same payment_id & transaction_ref.
    """
    cust_h = auth_header(client, "CUSTOMER")
    rec_h = auth_header(client, "RECEPTIONIST")
    mech_h = auth_header(client, "MECHANIC")

    vehicles = client.get("/api/vehicles", headers=cust_h).json()
    services = client.get("/api/services").json()
    mechanics = client.get("/api/services/mechanics?available_only=true").json()

    target_date = (date.today() + timedelta(days=15)).isoformat()
    ap = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": target_date,
            "time_slot": "09:00-11:00",
        },
        headers=cust_h,
    ).json()
    ap_id = ap["appointment_id"]

    client.post(f"/api/appointments/{ap_id}/confirm", json={"mechanic_id": mechanics[0]["user_id"]}, headers=rec_h)
    client.patch(f"/api/appointments/{ap_id}/status", json={"status": "IN_PROGRESS"}, headers=mech_h)
    client.patch(f"/api/appointments/{ap_id}/status", json={"status": "READY"}, headers=mech_h)

    def attempt_pay(i):
        return client.post(
            "/api/payments",
            json={"appointment_id": ap_id, "method": "ONLINE"},
            headers={**cust_h, "Idempotency-Key": f"concurrent-key-{i}"},
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(attempt_pay, range(4)))

    statuses = [r.status_code for r in responses]
    assert statuses.count(201) == 1
    assert statuses.count(409) == 3

    winner = [r for r in responses if r.status_code == 201][0].json()
    assert winner["transaction_ref"] is not None
    winner_key = winner["idempotency_key"]

    # Replay with the same Idempotency-Key must return the identical payment record
    replay = client.post(
        "/api/payments",
        json={"appointment_id": ap_id, "method": "ONLINE"},
        headers={**cust_h, "Idempotency-Key": winner_key},
    )
    assert replay.status_code == 201
    assert replay.json()["payment_id"] == winner["payment_id"]
    assert replay.json()["transaction_ref"] == winner["transaction_ref"]

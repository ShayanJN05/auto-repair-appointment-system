from datetime import date, timedelta
import jwt
import pytest

from backend.config import settings
from tests.conftest import auth_header


def test_demo_login_and_otp_debug_blocked_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "ALLOW_DEMO_LOGIN", False)

    demo_resp = client.post("/api/auth/demo-login", json={"role": "ADMIN"})
    assert demo_resp.status_code == 403

    otp_resp = client.post("/api/auth/request-otp", json={"mobile": "09121111111"})
    assert otp_resp.status_code == 200
    body = otp_resp.json()
    assert "otp_debug_code" not in body
    assert "is_registered" not in body


def test_otp_rate_limit_and_lockout(client):
    mobile = "09128887766"
    r1 = client.post("/api/auth/request-otp", json={"mobile": mobile})
    assert r1.status_code == 200

    # Immediate resend must be rate-limited (429)
    r2 = client.post("/api/auth/request-otp", json={"mobile": mobile})
    assert r2.status_code == 429

    # Repeated failed verification attempts trigger lockout (429)
    for _ in range(settings.OTP_MAX_ATTEMPTS - 1):
        bad = client.post("/api/auth/verify-otp", json={"mobile": mobile, "otp_code": "000000"})
        assert bad.status_code == 400

    locked = client.post("/api/auth/verify-otp", json={"mobile": mobile, "otp_code": "000000"})
    assert locked.status_code == 429


def test_malformed_jwt_sub_returns_401_not_500(client):
    bad_token = jwt.encode({"sub": "not-an-integer", "role": "CUSTOMER"}, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad_token}"})
    assert resp.status_code == 401


def test_customer_cannot_use_in_person_payment(client):
    cust_h = auth_header(client, "CUSTOMER")
    rec_h = auth_header(client, "RECEPTIONIST")
    mech_h = auth_header(client, "MECHANIC")

    vehicles = client.get("/api/vehicles", headers=cust_h).json()
    services = client.get("/api/services").json()
    mechanics = client.get("/api/services/mechanics?available_only=true").json()

    ap = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": (date.today() + timedelta(days=4)).isoformat(),
            "time_slot": "08:00-10:00",
        },
        headers=cust_h,
    ).json()
    ap_id = ap["appointment_id"]

    client.post(f"/api/appointments/{ap_id}/confirm", json={"mechanic_id": mechanics[0]["user_id"]}, headers=rec_h)
    client.patch(f"/api/appointments/{ap_id}/status", json={"status": "IN_PROGRESS"}, headers=mech_h)
    client.patch(f"/api/appointments/{ap_id}/status", json={"status": "READY"}, headers=mech_h)

    # Customer attempting IN_PERSON settlement must get 403 Forbidden
    cust_in_person = client.post(
        "/api/payments",
        json={"appointment_id": ap_id, "method": "IN_PERSON"},
        headers=cust_h,
    )
    assert cust_in_person.status_code == 403

    # Receptionist CAN record IN_PERSON settlement
    rec_in_person = client.post(
        "/api/payments",
        json={"appointment_id": ap_id, "method": "IN_PERSON"},
        headers=rec_h,
    )
    assert rec_in_person.status_code == 201


def test_mechanic_overlap_blocked_in_confirm_and_assign(client):
    cust_h = auth_header(client, "CUSTOMER")
    rec_h = auth_header(client, "RECEPTIONIST")
    vehicles = client.get("/api/vehicles", headers=cust_h).json()
    services = client.get("/api/services").json()
    mechanics = client.get("/api/services/mechanics?available_only=true").json()
    mech_id = mechanics[0]["user_id"]

    target_date = (date.today() + timedelta(days=6)).isoformat()

    ap1 = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": target_date,
            "time_slot": "08:00-10:00",
        },
        headers=cust_h,
    ).json()
    ap2 = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": target_date,
            "time_slot": "09:00-11:00",
        },
        headers=cust_h,
    ).json()

    c1 = client.post(f"/api/appointments/{ap1['appointment_id']}/confirm", json={"mechanic_id": mech_id}, headers=rec_h)
    assert c1.status_code == 200

    # Assigning the SAME mechanic to an overlapping slot must fail with 409 Conflict
    c2 = client.post(f"/api/appointments/{ap2['appointment_id']}/confirm", json={"mechanic_id": mech_id}, headers=rec_h)
    assert c2.status_code == 409


def test_service_price_snapshot_and_extra_cost_status_guard(client):
    cust_h = auth_header(client, "CUSTOMER")
    rec_h = auth_header(client, "RECEPTIONIST")
    mech_h = auth_header(client, "MECHANIC")
    admin_h = auth_header(client, "ADMIN")

    vehicles = client.get("/api/vehicles", headers=cust_h).json()
    services = client.get("/api/services").json()
    mechanics = client.get("/api/services/mechanics?available_only=true").json()
    svc = services[0]
    original_price = float(svc["price"])

    ap = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": svc["service_id"],
            "appointment_date": (date.today() + timedelta(days=7)).isoformat(),
            "time_slot": "11:00-12:00",
        },
        headers=cust_h,
    ).json()
    ap_id = ap["appointment_id"]

    # Admin raises service price AFTER booking -> existing appointment price must NOT change
    client.patch(f"/api/admin/services/{svc['service_id']}", json={"price": original_price + 999000}, headers=admin_h)
    ap_list = client.get("/api/appointments", headers=cust_h).json()
    matched = [x for x in ap_list if x["appointment_id"] == ap_id][0]
    assert float(matched["service_price"]) == original_price
    assert float(matched["total_amount"]) == original_price

    # Move to IN_PROGRESS -> request extra cost -> approve -> READY
    client.post(f"/api/appointments/{ap_id}/confirm", json={"mechanic_id": mechanics[0]["user_id"]}, headers=rec_h)
    client.patch(f"/api/appointments/{ap_id}/status", json={"status": "IN_PROGRESS"}, headers=mech_h)
    client.post(f"/api/appointments/{ap_id}/extra-cost", json={"extra_cost": 100000, "description": "فیلتر بنزین"}, headers=mech_h)
    client.post(f"/api/appointments/{ap_id}/extra-cost/decision", json={"approved": True}, headers=cust_h)
    client.patch(f"/api/appointments/{ap_id}/status", json={"status": "READY"}, headers=mech_h)

    # Attempting to change extra cost decision after READY must fail (400)
    tamper = client.post(f"/api/appointments/{ap_id}/extra-cost/decision", json={"approved": False}, headers=cust_h)
    assert tamper.status_code == 400


def test_rejection_preserves_customer_problem_description(client):
    cust_h = auth_header(client, "CUSTOMER")
    rec_h = auth_header(client, "RECEPTIONIST")
    vehicles = client.get("/api/vehicles", headers=cust_h).json()
    services = client.get("/api/services").json()

    ap = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": (date.today() + timedelta(days=8)).isoformat(),
            "time_slot": "15:00-17:00",
            "problem_description": "لرزش فرمان در سرعت ۸۰",
        },
        headers=cust_h,
    ).json()

    rej = client.post(
        f"/api/appointments/{ap['appointment_id']}/reject",
        json={"reason": "تکمیل ظرفیت دستگاه میزان فرمان", "suggested_time_slot": "09:00-11:00"},
        headers=rec_h,
    )
    assert rej.status_code == 200
    body = rej.json()
    assert body["problem_description"] == "لرزش فرمان در سرعت ۸۰"
    assert "تکمیل ظرفیت دستگاه میزان فرمان" in body["rejection_reason"]


def test_dto_validation_rejects_invalid_mobile_otp_and_past_date(client):
    assert client.post("/api/auth/request-otp", json={"mobile": "12345"}).status_code == 422
    assert client.post("/api/auth/verify-otp", json={"mobile": "09121111111", "otp_code": "123"}).status_code == 422

    cust_h = auth_header(client, "CUSTOMER")
    vehicles = client.get("/api/vehicles", headers=cust_h).json()
    services = client.get("/api/services").json()
    yesterday = (date.today() - timedelta(days=1)).isoformat()

    past_resp = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicles[0]["vehicle_id"],
            "service_id": services[0]["service_id"],
            "appointment_date": yesterday,
            "time_slot": "09:00-11:00",
        },
        headers=cust_h,
    )
    assert past_resp.status_code == 422

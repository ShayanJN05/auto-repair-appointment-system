from datetime import date, timedelta
from tests.conftest import auth_header


def test_full_end_to_end_lifecycle(client):
    """
    End-to-End Integration Test covering UC01 through UC07 & FR-08:
    OTP Login -> Add Vehicle -> Check Capacity -> Book -> Confirm & Assign Mechanic ->
    Start Repair -> Request Extra Cost -> Customer Approves -> Mark READY ->
    Online Payment -> COMPLETED -> Admin Financial Report & SMS Log.
    """
    # 1. UC01: OTP registration & login for a new customer
    mobile = "09129998877"
    otp_req = client.post("/api/auth/request-otp", json={"mobile": mobile})
    assert otp_req.status_code == 200
    otp_code = otp_req.json()["otp_debug_code"]

    verify = client.post(
        "/api/auth/verify-otp",
        json={"mobile": mobile, "otp_code": otp_code, "full_name": "نگار نادری", "address": "تهران، ونک"},
    )
    assert verify.status_code == 200
    cust_headers = {"Authorization": f"Bearer {verify.json()['access_token']}"}

    # 2. UC02: Register vehicle
    v_resp = client.post(
        "/api/vehicles",
        json={"plate_number": "77ه111-ایران44", "model": "شاهین G", "year": 1403},
        headers=cust_headers,
    )
    assert v_resp.status_code == 201
    vehicle_id = v_resp.json()["vehicle_id"]

    # 3. UC03: Check capacity & book appointment
    services = client.get("/api/services").json()
    service_id = services[0]["service_id"]
    base_price = float(services[0]["price"])
    target_date = (date.today() + timedelta(days=5)).isoformat()

    cap = client.post(
        "/api/appointments/check-capacity",
        json={"appointment_date": target_date, "time_slot": "08:00-10:00"},
    )
    assert cap.status_code == 200 and cap.json()["available"] is True

    book = client.post(
        "/api/appointments",
        json={
            "vehicle_id": vehicle_id,
            "service_id": service_id,
            "appointment_date": target_date,
            "time_slot": "08:00-10:00",
            "problem_description": "نشتی روغن موتور",
        },
        headers=cust_headers,
    )
    assert book.status_code == 201
    appt_id = book.json()["appointment_id"]
    assert book.json()["status"] == "PENDING"

    # 4. UC05: Receptionist confirms & assigns available mechanic
    rec_headers = auth_header(client, "RECEPTIONIST")
    mechanics = client.get("/api/services/mechanics?available_only=true").json()
    mechanic_id = mechanics[0]["user_id"]

    conf = client.post(
        f"/api/appointments/{appt_id}/confirm",
        json={"mechanic_id": mechanic_id},
        headers=rec_headers,
    )
    assert conf.status_code == 200
    assert conf.json()["status"] == "CONFIRMED"

    # 5. UC06: Mechanic moves to IN_PROGRESS & requests extra part cost
    mech_headers = auth_header(client, "MECHANIC")
    in_prog = client.patch(
        f"/api/appointments/{appt_id}/status",
        json={"status": "IN_PROGRESS"},
        headers=mech_headers,
    )
    assert in_prog.status_code == 200
    assert in_prog.json()["status"] == "IN_PROGRESS"

    extra = client.post(
        f"/api/appointments/{appt_id}/extra-cost",
        json={"extra_cost": 450000, "description": "تعویض واشر درب سوپاپ"},
        headers=mech_headers,
    )
    assert extra.status_code == 200

    # Mechanic cannot mark READY before customer approves extra cost
    blocked_ready = client.patch(
        f"/api/appointments/{appt_id}/status",
        json={"status": "READY"},
        headers=mech_headers,
    )
    assert blocked_ready.status_code == 400

    # Customer approves extra cost
    approve = client.post(
        f"/api/appointments/{appt_id}/extra-cost/decision",
        json={"approved": True},
        headers=cust_headers,
    )
    assert approve.status_code == 200
    assert float(approve.json()["total_amount"]) == base_price + 450000

    # Mechanic marks READY
    ready = client.patch(
        f"/api/appointments/{appt_id}/status",
        json={"status": "READY"},
        headers=mech_headers,
    )
    assert ready.status_code == 200
    assert ready.json()["status"] == "READY"

    # 6. UC07: Customer pays online -> COMPLETED
    pay = client.post(
        "/api/payments",
        json={"appointment_id": appt_id, "method": "ONLINE"},
        headers=cust_headers,
    )
    assert pay.status_code == 201
    assert float(pay.json()["amount"]) == base_price + 450000

    # Cannot cancel COMPLETED appointment (FR-04)
    cancel_completed = client.post(f"/api/appointments/{appt_id}/cancel", headers=cust_headers)
    assert cancel_completed.status_code == 400

    # 7. FR-08: Admin financial report & SMS notifications log
    admin_headers = auth_header(client, "ADMIN")
    report = client.get("/api/admin/reports", headers=admin_headers)
    assert report.status_code == 200
    assert report.json()["completed_appointments"] >= 1
    assert float(report.json()["total_revenue"]) >= base_price + 450000

    notifs = client.get("/api/admin/notifications", headers=admin_headers)
    assert notifs.status_code == 200
    assert len(notifs.json()) >= 5

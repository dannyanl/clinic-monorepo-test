"""Payment endpoint security regressions."""
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.database.database import SessionLocal
from app.models import Appointment, AppointmentStatus, Payment


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _appointment(client, token: str, fee: str = "125.00") -> int:
    uid = uuid.uuid4().hex[:12]
    specialties = client.get("/api/v1/specialties", headers=_auth(token))
    specialty_id = specialties.json()[0]["id"] if specialties.status_code == 200 and specialties.json() else None
    if specialty_id is None:
        response = client.post(
            "/api/v1/specialties", json={"name": f"Payment-{uid}"},
            headers=_auth(token),
        )
        assert response.status_code == 201, response.text
        specialty_id = response.json()["id"]

    doctor = client.post("/api/v1/doctors/", headers=_auth(token), json={
        "email": f"payment-doctor-{uid}@test.com",
        "full_name": "Payment Test Doctor",
        "password": "SecurePass123!",
        "specialty_id": specialty_id,
        "license_number": f"PAY-{uid}",
        "consultation_fee": fee,
    })
    assert doctor.status_code == 201, doctor.text

    patient = client.post("/api/v1/patients/", headers=_auth(token), json={
        "email": f"payment-patient-{uid}@test.com",
        "full_name": "Payment Test Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text

    # Keep the booking away from the end-of-day boundary so the 30-minute
    # consultation fits inside the full-day schedule in every CI timezone.
    starts = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=3)
    schedule = client.post(
        f"/api/v1/doctors/{doctor.json()['id']}/schedules",
        headers=_auth(token),
        json={
            "weekday": starts.weekday(),
            "start_time": "00:00",
            "end_time": "23:59",
            "slot_minutes": 30,
        },
    )
    assert schedule.status_code == 201, schedule.text
    appointment = client.post("/api/v1/appointments", headers=_auth(token), json={
        "doctor_id": doctor.json()["id"],
        "patient_id": patient.json()["id"],
        "starts_at": starts.isoformat(),
    })
    assert appointment.status_code == 201, appointment.text
    return appointment.json()["id"]


def test_payment_amount_and_currency_are_derived_from_doctor(client, admin_token):
    appointment_id = _appointment(client, admin_token, "125.00")

    response = client.post("/api/v1/payments", headers=_auth(admin_token), json={
        "appointment_id": appointment_id,
        "amount": "0.01",
        "currency": "EUR",
        "provider": "manual",
    })

    assert response.status_code == 201, response.text
    assert Decimal(response.json()["amount"]) == Decimal("125.00")
    assert response.json()["currency"] == "USD"

    history = client.get("/api/v1/payments", headers=_auth(admin_token))
    assert history.status_code == 200, history.text
    assert any(item["id"] == response.json()["id"] for item in history.json())


def test_payment_rejected_when_doctor_fee_is_not_configured(client, admin_token):
    appointment_id = _appointment(client, admin_token, "0")

    response = client.post("/api/v1/payments", headers=_auth(admin_token), json={
        "appointment_id": appointment_id,
        "amount": "999.99",
        "currency": "USD",
        "provider": "manual",
    })

    assert response.status_code == 409
    assert "fee is not configured" in response.json()["detail"]


def test_staff_cannot_manually_settle_online_provider_payment(client, admin_token):
    appointment_id = _appointment(client, admin_token, "90.00")
    db = SessionLocal()
    try:
        payment = Payment(
            appointment_id=appointment_id,
            amount=Decimal("90.00"),
            currency="USD",
            provider="stripe",
            status="pending",
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)
        payment_id = payment.id
    finally:
        db.close()

    response = client.post(
        f"/api/v1/payments/{payment_id}/mark-paid",
        headers=_auth(admin_token),
    )
    assert response.status_code == 409
    assert "Only manual payments" in response.json()["detail"]

    db = SessionLocal()
    try:
        stored = db.get(Payment, payment_id)
        assert stored.status == "pending"
    finally:
        db.close()



def test_doctor_can_only_read_payments_for_own_appointments(client, admin_token):
    own_appointment_id = _appointment(client, admin_token)
    other_appointment_id = _appointment(client, admin_token)

    db = SessionLocal()
    try:
        own_appointment = db.get(Appointment, own_appointment_id)
        doctor_email = own_appointment.doctor.user.email
        own_payment = Payment(
            appointment_id=own_appointment_id,
            amount=Decimal("125.00"),
            currency="USD",
            provider="manual",
            status="pending",
        )
        other_payment = Payment(
            appointment_id=other_appointment_id,
            amount=Decimal("125.00"),
            currency="USD",
            provider="manual",
            status="pending",
        )
        db.add_all([own_payment, other_payment])
        db.commit()
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": doctor_email,
        "password": "SecurePass123!",
    })
    assert login.status_code == 200, login.text
    doctor_headers = _auth(login.json()["access_token"])

    own = client.get(
        f"/api/v1/payments/appointment/{own_appointment_id}",
        headers=doctor_headers,
    )
    assert own.status_code == 200, own.text

    other = client.get(
        f"/api/v1/payments/appointment/{other_appointment_id}",
        headers=doctor_headers,
    )
    assert other.status_code == 403


def test_cancelled_appointment_payment_cannot_be_manually_settled(client, admin_token):
    appointment_id = _appointment(client, admin_token, "90.00")
    db = SessionLocal()
    try:
        payment = Payment(
            appointment_id=appointment_id,
            amount=Decimal("90.00"),
            currency="USD",
            provider="manual",
            status="pending",
        )
        db.add(payment)
        db.commit()
        db.refresh(payment)
        payment_id = payment.id
        appointment = db.get(Appointment, appointment_id)
        appointment.status = AppointmentStatus.CANCELLED.value
        db.commit()
    finally:
        db.close()

    response = client.post(
        f"/api/v1/payments/{payment_id}/mark-paid",
        headers=_auth(admin_token),
    )
    assert response.status_code == 409
    assert "cancelled appointment" in response.json()["detail"]

    db = SessionLocal()
    try:
        stored = db.get(Payment, payment_id)
        assert stored.status == "pending"
    finally:
        db.close()



def test_payment_return_url_allows_only_configured_origins(monkeypatch):
    from fastapi import HTTPException

    from app.api.v1.endpoints.payments import _validated_return_url
    from app.config.settings import settings

    monkeypatch.setattr(settings, "PUBLIC_FRONTEND_URL", "https://clinic.example")
    monkeypatch.setattr(settings, "BACKEND_CORS_ORIGINS", ["https://portal.example"])

    assert _validated_return_url("/billing/success", "payments/success") == "https://clinic.example/billing/success"
    assert _validated_return_url("https://portal.example/return", "payments/success") == "https://portal.example/return"

    for unsafe in (
        "https://attacker.example/phishing",
        "//attacker.example/phishing",
        "javascript:alert(1)",
        "https://user:pass@clinic.example/return",
        r"https://clinic.example\\@attacker.example/return",
    ):
        try:
            _validated_return_url(unsafe, "payments/success")
        except HTTPException as exc:
            assert exc.status_code == 400
        else:
            raise AssertionError(f"Unsafe return URL was accepted: {unsafe}")

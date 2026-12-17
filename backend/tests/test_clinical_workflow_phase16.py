from datetime import UTC, datetime, timedelta
from decimal import Decimal
import uuid


def _headers(token):
    # TestClient uses the shared `testserver` host, which cannot identify a
    # clinic by subdomain. Pin every workflow request to the bootstrap tenant
    # so tenant resolution matches the tenant embedded in the admin JWT.
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-Slug": "demo",
    }


def _seed_completed_appointment(client, token, receptionist_token, clinic_service_id=None):
    marker = uuid.uuid4().hex[:8]
    specialty = client.post("/api/v1/specialties", headers=_headers(token), json={
        "name": f"Workflow-{marker}",
    })
    assert specialty.status_code == 201, specialty.text
    doctor = client.post("/api/v1/doctors/", headers=_headers(token), json={
        "email": f"workflow-doc-{marker}@example.com",
        "full_name": "Workflow Test Doctor",
        "password": "SecurePass123!",
        "specialty_id": specialty.json()["id"],
        "license_number": f"WF-{marker}",
    })
    assert doctor.status_code == 201, doctor.text
    doctor_id = doctor.json()["id"]
    schedule = client.post(f"/api/v1/doctors/{doctor_id}/schedules",
        headers=_headers(token), json={
            "weekday": 0, "start_time": "09:00", "end_time": "17:00",
            "slot_minutes": 30,
        })
    assert schedule.status_code == 201, schedule.text
    patient = client.post("/api/v1/patients/", headers=_headers(token), json={
        "email": f"workflow-patient-{marker}@example.com",
        "full_name": "Workflow Test Patient",
        "password": "SecurePass123!",
    })
    assert patient.status_code == 201, patient.text

    now = datetime.now(UTC)
    days = (0 - now.weekday()) % 7
    if days == 0 and now.hour >= 10:
        days = 7
    starts = (now + timedelta(days=days)).replace(
        hour=10, minute=0, second=0, microsecond=0,
    )
    appointment = client.post("/api/v1/appointments", headers=_headers(token), json={
        "doctor_id": doctor_id, "patient_id": patient.json()["id"],
        "starts_at": starts.isoformat(),
        **({"clinic_service_id": clinic_service_id} if clinic_service_id else {}),
    })
    assert appointment.status_code == 201, appointment.text
    appointment_id = appointment.json()["id"]
    confirmed = client.patch(f"/api/v1/appointments/{appointment_id}",
        headers=_headers(receptionist_token), json={"status": "confirmed"})
    assert confirmed.status_code == 200, confirmed.text

    doctor_login = client.post("/api/v1/auth/login", json={
        "email": f"workflow-doc-{marker}@example.com",
        "password": "SecurePass123!",
    })
    assert doctor_login.status_code == 200, doctor_login.text
    doctor_token = doctor_login.json()["access_token"]
    checked_in = client.post(f"/api/v1/appointments/{appointment_id}/check-in",
        headers=_headers(doctor_token))
    assert checked_in.status_code == 200, checked_in.text

    # The assigned doctor authors the encounter; patient and receptionist
    # subsequently exercise their own scoped views of the same synthetic visit.
    record = client.post("/api/v1/medical-records", headers=_headers(doctor_token), json={
        "patient_id": patient.json()["id"],
        "appointment_id": appointment_id,
        "chief_complaint": "Workflow test consultation",
        "diagnosis": "Workflow test diagnosis",
        "icd10_code": "Z00.0",
        "prescriptions": [{
            "drug": "Test medication",
            "dosage": "1 tablet",
            "frequency": "Once daily",
            "duration": "5 days",
        }],
    })
    assert record.status_code == 201, record.text
    assert record.json()["appointment_id"] == appointment_id
    assert record.json()["icd10_code"] == "Z00.0"
    assert len(record.json()["prescriptions"]) == 1

    patient_login = client.post("/api/v1/auth/login", json={
        "email": f"workflow-patient-{marker}@example.com",
        "password": "SecurePass123!",
    })
    assert patient_login.status_code == 200, patient_login.text
    patient_token = patient_login.json()["access_token"]
    patient_records = client.get(
        f"/api/v1/medical-records/patient/{patient.json()['id']}",
        headers=_headers(patient_token),
    )
    assert patient_records.status_code == 200, patient_records.text
    assert [row["id"] for row in patient_records.json()] == [record.json()["id"]]

    # Patient-uploaded document remains retrievable from database-backed storage.
    from pypdf import PdfWriter
    import io
    pdf_buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf_buffer)
    patient_upload = client.post(
        "/api/v1/patient-documents",
        headers=_headers(patient_token),
        data={"patient_id": str(patient.json()["id"]), "title": "Synthetic lab result", "appointment_id": str(appointment_id)},
        files={"file": ("synthetic-lab.pdf", pdf_buffer.getvalue(), "application/pdf")},
    )
    assert patient_upload.status_code == 201, patient_upload.text
    assert patient_upload.json()["appointment_id"] == appointment_id
    patient_download = client.get(
        f"/api/v1/patient-documents/{patient_upload.json()['id']}/download",
        headers=_headers(patient_token),
    )
    assert patient_download.status_code == 200, patient_download.text
    assert patient_download.content == pdf_buffer.getvalue()

    consent = client.post("/api/v1/consents/templates", headers=_headers(token), json={
        "code": f"workflow-consent-{marker}",
        "title": "Synthetic visit consent",
        "body": "Synthetic consent terms for acceptance testing",
        "version": 1,
    })
    assert consent.status_code == 201, consent.text
    signed = client.post("/api/v1/consents/sign", headers=_headers(patient_token), json={
        "template_id": consent.json()["id"],
        "signature_text": "Synthetic Patient Signature",
        "appointment_id": appointment_id,
    })
    assert signed.status_code == 201, signed.text
    assert signed.json()["appointment_id"] == appointment_id

    duplicate_record = client.post("/api/v1/medical-records", headers=_headers(doctor_token), json={
        "patient_id": patient.json()["id"],
        "doctor_id": doctor_id,
        "appointment_id": appointment_id,
        "diagnosis": "Duplicate encounter must be rejected",
    })
    assert duplicate_record.status_code == 409

    completed = client.patch(f"/api/v1/appointments/{appointment_id}",
        headers=_headers(doctor_token), json={"status": "completed"})
    assert completed.status_code == 200, completed.text
    return appointment_id, patient.json()["id"], patient_token


def test_completed_appointment_can_be_invoiced_from_tenant_service_catalog(
    client, admin_token, receptionist_token,
):
    appointment_id, patient_id, _patient_token = _seed_completed_appointment(
        client, admin_token, receptionist_token
    )
    service = client.post("/api/v1/clinic-services", headers=_headers(admin_token), json={
        "name": f"Consultation {uuid.uuid4().hex[:6]}",
        "category": "consultation", "duration_minutes": 30,
        "price": "45.00", "currency": "USD",
    })
    assert service.status_code == 201, service.text

    visible_services = client.get("/api/v1/clinic-services", headers=_headers(admin_token))
    assert visible_services.status_code == 200, visible_services.text
    assert any(row["id"] == service.json()["id"] for row in visible_services.json())

    invoice = client.post(
        f"/api/v1/clinic-invoices/from-appointment/{appointment_id}",
        headers=_headers(receptionist_token),
        json={"service_ids": [service.json()["id"]], "tax_rate": "10.00"},
    )
    assert invoice.status_code == 201, invoice.text
    body = invoice.json()
    assert body["appointment_id"] == appointment_id
    assert body["patient_id"] == patient_id
    assert Decimal(body["subtotal"]) == Decimal("45.00")
    assert Decimal(body["tax_total"]) == Decimal("4.50")
    assert Decimal(body["total"]) == Decimal("49.50")
    assert body["items"][0]["description"] == service.json()["name"]

    # The completed visit continues through partial and full cash settlement.
    partial = client.post(
        f"/api/v1/clinic-invoices/{body['id']}/payments",
        headers=_headers(receptionist_token),
        json={"amount": "20.00", "method": "cash", "reference": "DEMO-PARTIAL"},
    )
    assert partial.status_code == 201, partial.text
    assert partial.json()["status"] == "partially_paid"
    assert Decimal(partial.json()["amount_paid"]) == Decimal("20.00")
    assert Decimal(partial.json()["balance_due"]) == Decimal("29.50")

    overpayment = client.post(
        f"/api/v1/clinic-invoices/{body['id']}/payments",
        headers=_headers(receptionist_token),
        json={"amount": "30.00", "method": "cash"},
    )
    assert overpayment.status_code == 409

    settlement = client.post(
        f"/api/v1/clinic-invoices/{body['id']}/payments",
        headers=_headers(receptionist_token),
        json={"amount": "29.50", "method": "cash", "reference": "DEMO-FINAL"},
    )
    assert settlement.status_code == 201, settlement.text
    assert settlement.json()["status"] == "paid"
    assert Decimal(settlement.json()["amount_paid"]) == Decimal("49.50")
    assert Decimal(settlement.json()["balance_due"]) == Decimal("0.00")

    duplicate = client.post(
        f"/api/v1/clinic-invoices/from-appointment/{appointment_id}",
        headers=_headers(receptionist_token),
        json={"service_ids": [service.json()["id"]]},
    )
    assert duplicate.status_code == 409


def test_appointment_invoice_requires_completed_status_and_active_same_tenant_services(client, admin_token):
    # A pending appointment cannot be billed.
    marker = uuid.uuid4().hex[:8]
    specialty = client.post("/api/v1/specialties", headers=_headers(admin_token), json={
        "name": f"WorkflowPending-{marker}",
    })
    doctor = client.post("/api/v1/doctors/", headers=_headers(admin_token), json={
        "email": f"workflow-pending-{marker}@example.com",
        "full_name": "Workflow Pending Doctor", "password": "SecurePass123!",
        "specialty_id": specialty.json()["id"], "license_number": f"WFP-{marker}",
    })
    doctor_id = doctor.json()["id"]
    schedule = client.post(f"/api/v1/doctors/{doctor_id}/schedules",
        headers=_headers(admin_token), json={
            "weekday": 0, "start_time": "09:00", "end_time": "17:00", "slot_minutes": 30,
        })
    assert schedule.status_code == 201, schedule.text
    patient = client.post("/api/v1/patients/", headers=_headers(admin_token), json={
        "email": f"workflow-pending-patient-{marker}@example.com",
        "full_name": "Workflow Pending Patient", "password": "SecurePass123!",
    })
    now = datetime.now(UTC)
    days = (0 - now.weekday()) % 7
    if days == 0 and now.hour >= 10:
        days = 7
    starts = (now + timedelta(days=days)).replace(hour=10, minute=0, second=0, microsecond=0)
    appointment = client.post("/api/v1/appointments", headers=_headers(admin_token), json={
        "doctor_id": doctor_id, "patient_id": patient.json()["id"], "starts_at": starts.isoformat(),
    })
    assert appointment.status_code == 201, appointment.text
    pending_invoice = client.post(
        f"/api/v1/clinic-invoices/from-appointment/{appointment.json()['id']}",
        headers=_headers(admin_token), json={"service_ids": [1]},
    )
    assert pending_invoice.status_code == 409


def test_receptionist_can_read_active_clinic_services_for_billing_but_cannot_manage_catalog(
    client, admin_token, receptionist_token,
):
    marker = uuid.uuid4().hex[:8]
    created = client.post("/api/v1/clinic-services", headers=_headers(admin_token), json={
        "name": f"Reception Billing Service {marker}",
        "category": "consultation",
        "duration_minutes": 30,
        "price": "35.00",
        "currency": "USD",
    })
    assert created.status_code == 201, created.text

    visible = client.get(
        "/api/v1/clinic-services",
        headers=_headers(receptionist_token),
    )
    assert visible.status_code == 200, visible.text
    assert any(row["id"] == created.json()["id"] for row in visible.json())

    denied = client.post("/api/v1/clinic-services", headers=_headers(receptionist_token), json={
        "name": f"Reception Must Not Create {marker}",
        "category": "consultation",
        "duration_minutes": 30,
        "price": "10.00",
        "currency": "USD",
    })
    assert denied.status_code == 403



def test_booking_service_snapshot_survives_catalog_edit_and_drives_invoice(
    client, admin_token, receptionist_token,
):
    service = client.post("/api/v1/clinic-services", headers=_headers(admin_token), json={
        "name": "Historical Service {}".format(uuid.uuid4().hex[:6]),
        "category": "consultation", "duration_minutes": 45,
        "price": "72.50", "currency": "USD",
    })
    assert service.status_code == 201, service.text
    service_id = service.json()["id"]
    appointment_id, _patient_id, _patient_token = _seed_completed_appointment(
        client, admin_token, receptionist_token, clinic_service_id=service_id
    )

    appointment = client.get(
        "/api/v1/appointments/{}".format(appointment_id), headers=_headers(admin_token)
    )
    assert appointment.status_code == 200, appointment.text
    assert appointment.json()["clinic_service_name_snapshot"] == service.json()["name"]
    assert appointment.json()["clinic_service_duration_snapshot"] == 45
    assert Decimal(str(appointment.json()["clinic_service_price_snapshot"])) == Decimal("72.50")
    assert appointment.json()["clinic_service_currency_snapshot"] == "USD"
    assert appointment.json()["duration_minutes"] == 45

    edited = client.patch("/api/v1/clinic-services/{}".format(service_id), headers=_headers(admin_token), json={
        "name": "Renamed Historical Service", "duration_minutes": 60,
        "price": "99.00", "currency": "EUR",
    })
    assert edited.status_code == 200, edited.text
    archived = client.delete("/api/v1/clinic-services/{}".format(service_id), headers=_headers(admin_token))
    assert archived.status_code == 200, archived.text
    options = client.get("/api/v1/clinic-services/booking-options", headers=_headers(admin_token))
    assert options.status_code == 200, options.text
    assert all(row["id"] != service_id for row in options.json())

    invoice = client.post(
        "/api/v1/clinic-invoices/from-appointment/{}".format(appointment_id),
        headers=_headers(receptionist_token),
        json={"service_ids": [], "tax_rate": "0"},
    )
    assert invoice.status_code == 201, invoice.text
    body = invoice.json()
    assert body["currency"] == "USD"
    assert Decimal(body["subtotal"]) == Decimal("72.50")
    assert body["items"][0]["description"] == service.json()["name"]
    assert Decimal(body["items"][0]["unit_price"]) == Decimal("72.50")


def test_patient_documents_and_consents_reject_appointments_of_other_patients(
    client, admin_token, receptionist_token,
):
    appointment_a, patient_a, patient_token_a = _seed_completed_appointment(
        client, admin_token, receptionist_token
    )
    appointment_b, _patient_b, _patient_token_b = _seed_completed_appointment(
        client, admin_token, receptionist_token
    )
    assert appointment_a != appointment_b

    from pypdf import PdfWriter
    import io
    pdf_buffer = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf_buffer)
    upload = client.post(
        "/api/v1/patient-documents",
        headers=_headers(patient_token_a),
        data={
            "patient_id": str(patient_a),
            "title": "Wrong appointment synthetic document",
            "appointment_id": str(appointment_b),
        },
        files={"file": ("wrong-appointment.pdf", pdf_buffer.getvalue(), "application/pdf")},
    )
    assert upload.status_code == 404, upload.text

    template = client.post("/api/v1/consents/templates", headers=_headers(admin_token), json={
        "code": "cross-patient-{}".format(uuid.uuid4().hex[:10]),
        "title": "Synthetic cross-patient consent",
        "body": "Synthetic consent text",
        "version": 1,
    })
    assert template.status_code == 201, template.text
    signed = client.post("/api/v1/consents/sign", headers=_headers(patient_token_a), json={
        "template_id": template.json()["id"],
        "signature_text": "Synthetic Patient A",
        "appointment_id": appointment_b,
    })
    assert signed.status_code == 404, signed.text

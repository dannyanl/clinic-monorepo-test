"""API-level authorization and membership checks for cross-network transfers."""
from uuid import uuid4

from app.core.security import decode_token, hash_password
from app.database.database import SessionLocal
from app.models import Tenant, TenantNetwork, TenantNetworkAdmin, User


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_patient_must_join_destination_clinic_before_requesting_transfer(client, admin_token):
    suffix = uuid4().hex[:10]
    destination_slug = f"transfer-destination-{suffix}"
    destination_email = f"transfer-destination-admin-{suffix}@example.com"

    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Transfer Network {suffix}")
        db.add(network)
        db.flush()
        destination = Tenant(
            slug=destination_slug, name="Transfer Destination",
            plan="starter", status="active", network_id=network.id,
        )
        db.add(destination)
        db.flush()
        db.commit()
        destination_id = destination.id
    finally:
        db.close()

    patient_email = f"transfer-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email, "full_name": "Transfer Test Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text
    patient_login = client.post("/api/v1/auth/login", json={
        "email": patient_email, "password": "PatientPass!123",
    })
    assert patient_login.status_code == 200, patient_login.text
    patient_token = patient_login.json()["access_token"]

    payload = {
        "destination_tenant_id": destination_id,
        "consent_confirmed": True,
        "idempotency_key": f"transfer-{suffix}-key",
    }
    denied = client.post("/api/v1/patient-record-transfers/requests",
                         headers=_auth(patient_token), json=payload)
    assert denied.status_code == 403, denied.text

    linked = client.post(
        f"/api/v1/patients/me/clinics/{destination_id}",
        headers=_auth(patient_token),
        json={"current_password": "PatientPass!123"},
    )
    assert linked.status_code == 201, linked.text

    accepted = client.post("/api/v1/patient-record-transfers/requests",
                           headers=_auth(patient_token), json=payload)
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["status"] == "submitted"
    request_id = accepted.json()["id"]

    patient_denied = client.get(
        f"/api/v1/patient-record-transfers/origin/{request_id}/available-records",
        headers=_auth(patient_token),
    )
    assert patient_denied.status_code == 403, patient_denied.text

    db = SessionLocal()
    try:
        owner_id = int(decode_token(admin_token)["sub"])
        source_admin = db.get(User, owner_id)
        source_tenant = db.get(Tenant, source_admin.tenant_id)
        unrelated_network = TenantNetwork(name=f"Unrelated Network {suffix}")
        db.add(unrelated_network)
        db.flush()
        unrelated_tenant = Tenant(
            slug=f"unrelated-{suffix}", name="Unrelated Clinic",
            plan="starter", status="active", network_id=unrelated_network.id,
        )
        db.add(unrelated_tenant)
        db.flush()
        unrelated_user = User(
            email=f"unrelated-admin-{suffix}@example.com",
            full_name="Unrelated Network Admin",
            hashed_password=hash_password("Unrelated!12345"),
            role="admin", tenant_id=unrelated_tenant.id,
            is_active=True, email_verified=True,
        )
        db.add(unrelated_user)
        db.flush()
        db.add(TenantNetworkAdmin(
            user_id=unrelated_user.id, network_id=unrelated_network.id,
            tenant_id=None, is_active=True,
        ))
        source_slug = source_tenant.slug
        unrelated_email = unrelated_user.email
        db.commit()
    finally:
        db.close()

    unrelated_login = client.post("/api/v1/auth/login", json={
        "email": unrelated_email, "password": "Unrelated!12345",
    })
    assert unrelated_login.status_code == 200, unrelated_login.text
    unrelated_headers = {
        **_auth(unrelated_login.json()["access_token"]),
        "X-Tenant-Slug": source_slug,
    }
    unrelated_denied = client.get(
        f"/api/v1/patient-record-transfers/origin/{request_id}/available-records",
        headers=unrelated_headers,
    )
    assert unrelated_denied.status_code == 403, unrelated_denied.text

    # A specific grant for the request's source clinic unlocks only this source-side review.
    db = SessionLocal()
    try:
        reviewer = db.query(User).filter(User.email == unrelated_email).one()
        source_tenant = db.query(Tenant).filter(Tenant.slug == source_slug).one()
        db.add(TenantNetworkAdmin(
            user_id=reviewer.id,
            network_id=None,
            tenant_id=source_tenant.id,
            is_active=True,
        ))
        db.commit()
    finally:
        db.close()

    source_allowed = client.get(
        f"/api/v1/patient-record-transfers/origin/{request_id}/available-records",
        headers=unrelated_headers,
    )
    assert source_allowed.status_code == 200, source_allowed.text


def test_patient_cannot_open_source_administration_inbox(client, admin_token):
    suffix = uuid4().hex[:10]
    email = f"transfer-inbox-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": email, "full_name": "Inbox Isolation Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "PatientPass!123",
    })
    assert login.status_code == 200, login.text
    response = client.get("/api/v1/patient-record-transfers/origin/inbox",
                          headers=_auth(login.json()["access_token"]))
    assert response.status_code == 403, response.text



def test_destination_clinical_imports_are_staff_only_and_tenant_scoped(client, admin_token, receptionist_token):
    allowed = client.get(
        "/api/v1/patient-record-transfers/destination/clinical-imports",
        headers=_auth(admin_token),
    )
    assert allowed.status_code == 200, allowed.text
    assert isinstance(allowed.json()["items"], list)
    assert allowed.json()["offset"] == 0
    assert allowed.json()["has_more"] is False

    receptionist_denied = client.get(
        "/api/v1/patient-record-transfers/destination/clinical-imports",
        headers=_auth(receptionist_token),
    )
    assert receptionist_denied.status_code == 403, receptionist_denied.text

    suffix = uuid4().hex[:10]
    email = f"transfer-destination-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": email, "full_name": "Destination Access Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/auth/login", json={
        "email": email, "password": "PatientPass!123",
    })
    assert login.status_code == 200, login.text
    denied = client.get(
        "/api/v1/patient-record-transfers/destination/clinical-imports",
        headers=_auth(login.json()["access_token"]),
    )
    assert denied.status_code == 403, denied.text


def test_doctor_only_sees_imported_records_for_patients_in_their_care(client, admin_token):
    from datetime import datetime, timedelta, timezone
    from hashlib import sha256
    import json
    from uuid import uuid4
    from app.core.security import hash_password
    from app.database.database import SessionLocal
    from app.models import (
        Appointment, Doctor, Patient, PatientRecordTransferItem,
        PatientRecordTransferRequest, PatientTransferredRecord, Specialty, Tenant, User,
    )

    suffix = uuid4().hex[:10]
    patient_email = f"transfer-visible-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email, "full_name": "Synthetic Imported Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text

    db = SessionLocal()
    try:
        patient = db.query(Patient).join(User).filter(User.email == patient_email).one()
        owner = db.query(User).filter(User.email == "admin@clinic.app").one()
        destination_tenant_id = owner.tenant_id
        source = Tenant(slug=f"transfer-source-{suffix}", name="Synthetic Source",
                        plan="starter", status="active")
        specialty = Specialty(name=f"Transfer Specialty {suffix}")
        doctor_user = User(
            email=f"transfer-doctor-{suffix}@example.com",
            full_name="Synthetic Treating Doctor",
            hashed_password=hash_password("Doctor!12345"),
            role="doctor", tenant_id=destination_tenant_id,
            is_active=True, email_verified=True,
        )
        db.add_all([source, specialty, doctor_user])
        db.flush()
        doctor = Doctor(user_id=doctor_user.id, tenant_id=destination_tenant_id,
                        specialty_id=specialty.id, license_number=f"LIC-{suffix}")
        db.add(doctor)
        now = datetime.now(timezone.utc)
        transfer = PatientRecordTransferRequest(
            patient_id=patient.id, source_tenant_id=source.id,
            destination_tenant_id=destination_tenant_id, status="transferred",
            patient_consent_at=now, expires_at=now + timedelta(days=14),
            idempotency_key=f"test-{suffix}",
        )
        db.add(transfer)
        db.flush()
        item = PatientRecordTransferItem(
            request_id=transfer.id, resource_type="medical_record",
            source_record_id="9001", approved=True, source_checksum="a" * 64,
        )
        db.add(item)
        db.flush()
        payload_json = json.dumps({"diagnosis": "synthetic"}, sort_keys=True)
        imported = PatientTransferredRecord(
            request_id=transfer.id, transfer_item_id=item.id, patient_id=patient.id,
            destination_tenant_id=destination_tenant_id, source_tenant_id=source.id,
            source_resource_type="medical_record", source_record_id="9001",
            payload_json=payload_json, checksum_sha256=sha256(payload_json.encode()).hexdigest(),
            approved_at=now, provenance_json="{}",
        )
        db.add(imported)
        db.commit()
        doctor_email = doctor_user.email
    finally:
        db.close()

    login = client.post("/api/v1/auth/login", json={
        "email": doctor_email, "password": "Doctor!12345",
    })
    assert login.status_code == 200, login.text
    doctor_headers = _auth(login.json()["access_token"])
    before_assignment = client.get(
        "/api/v1/patient-record-transfers/destination/clinical-imports",
        headers=doctor_headers,
    )
    assert before_assignment.status_code == 200, before_assignment.text
    assert before_assignment.json()["items"] == []

    db = SessionLocal()
    try:
        patient = db.query(Patient).join(User).filter(User.email == patient_email).one()
        doctor = db.query(Doctor).join(User).filter(User.email == doctor_email).one()
        appointment = Appointment(
            tenant_id=doctor.tenant_id, doctor_id=doctor.id, patient_id=patient.id,
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=1, minutes=30),
            status="confirmed", appointment_type="consultation",
        )
        db.add(appointment)
        db.commit()
    finally:
        db.close()

    after_assignment = client.get(
        "/api/v1/patient-record-transfers/destination/clinical-imports",
        headers=doctor_headers,
    )
    assert after_assignment.status_code == 200, after_assignment.text
    assert len(after_assignment.json()["items"]) == 1
    assert after_assignment.json()["items"][0]["patient_id"] > 0


def test_source_admin_can_approve_exact_record_and_export_audit_is_atomic(client, admin_token):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4
    from app.core.security import decode_token, hash_password
    from app.database.database import SessionLocal
    from app.models import (
        Doctor, MedicalRecord, Patient, PatientRecordTransferRequest,
        PatientTransferredRecord, PatientClinicMembership, Specialty,
        Tenant, TenantNetworkAdmin, User, PHIAccessLog,
    )

    suffix = uuid4().hex[:10]
    patient_email = f"transfer-e2e-patient-{suffix}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email, "full_name": "Synthetic Transfer Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text

    db = SessionLocal()
    try:
        owner = db.get(User, int(decode_token(admin_token)["sub"]))
        source = db.get(Tenant, owner.tenant_id)
        destination = Tenant(
            slug=f"transfer-e2e-dest-{suffix}", name="Synthetic Destination",
            plan="starter", status="active",
        )
        specialty = Specialty(name=f"Transfer E2E Specialty {suffix}")
        doctor_user = User(
            email=f"transfer-e2e-doctor-{suffix}@example.com",
            full_name="Synthetic Source Doctor",
            hashed_password=hash_password("Doctor!12345"),
            role="doctor", tenant_id=source.id, is_active=True, email_verified=True,
        )
        db.add_all([destination, specialty, doctor_user])
        db.flush()
        doctor = Doctor(user_id=doctor_user.id, tenant_id=source.id,
                        specialty_id=specialty.id, license_number=f"E2E-{suffix}")
        db.add(doctor)
        db.flush()
        patient = db.query(Patient).join(User).filter(User.email == patient_email).one()
        record = MedicalRecord(
            patient_id=patient.id, doctor_id=doctor.id,
            chief_complaint="Synthetic transfer test",
            diagnosis="Synthetic diagnosis only",
            notes="No real patient information",
        )
        db.add(record)
        db.add(TenantNetworkAdmin(
            user_id=owner.id, network_id=None, tenant_id=source.id, is_active=True,
        ))
        db.commit()
        destination_id = destination.id
        source_id = source.id
        record_id = record.id
        owner_id = owner.id
        patient_id = patient.id
    finally:
        db.close()

    patient_login = client.post("/api/v1/auth/login", json={
        "email": patient_email, "password": "PatientPass!123",
    })
    assert patient_login.status_code == 200, patient_login.text
    patient_headers = _auth(patient_login.json()["access_token"])
    linked = client.post(
        f"/api/v1/patients/me/clinics/{destination_id}",
        headers=patient_headers,
        json={"current_password": "PatientPass!123"},
    )
    assert linked.status_code == 201, linked.text

    submitted = client.post("/api/v1/patient-record-transfers/requests",
        headers=patient_headers, json={
            "destination_tenant_id": destination_id,
            "consent_confirmed": True,
            "idempotency_key": f"transfer-e2e-{suffix}",
        })
    assert submitted.status_code == 201, submitted.text
    request_id = submitted.json()["id"]

    candidates = client.get(
        f"/api/v1/patient-record-transfers/origin/{request_id}/available-records",
        headers=_auth(admin_token),
    )
    assert candidates.status_code == 200, candidates.text
    candidate = next(item for item in candidates.json()["items"]
                     if item["resource_type"] == "medical_record"
                     and item["record_id"] == str(record_id))

    approved = client.post(
        f"/api/v1/patient-record-transfers/origin/{request_id}/decision",
        headers=_auth(admin_token),
        json={"decision": "approve", "selections": [{
            "resource_type": "medical_record",
            "record_id": str(record_id),
            "preview_checksum": candidate["preview_checksum"],
        }]},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "transferred"
    assert approved.json()["transferred_records"] == 1

    db = SessionLocal()
    try:
        imported = db.query(PatientTransferredRecord).filter_by(
            destination_tenant_id=destination_id, source_tenant_id=source_id,
            source_resource_type="medical_record", source_record_id=str(record_id),
        ).one()
        audit = db.query(PHIAccessLog).filter_by(
            user_id=owner_id, patient_id=patient_id, tenant_id=source_id,
            action="export", resource="transfer_export_medical_record",
            resource_id=record_id,
        ).one_or_none()
        assert imported.checksum_sha256
        assert audit is not None
        assert db.query(PatientRecordTransferRequest).filter_by(id=request_id).one().status == "transferred"
    finally:
        db.close()

"""Endpoint-level regression tests for missing and cross-clinic ownership."""
import uuid

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.appointments import _patient_for_user
from app.api.v1.endpoints.doctors import list_doctors
from app.api.v1.endpoints.ehr import _assert_patient_access
from app.api.v1.endpoints.patients import list_patients
from app.database.database import SessionLocal
from app.models import Patient, Tenant, TenantNetwork, User


def _suffix():
    return uuid.uuid4().hex


def _tenant(db, network_id=None):
    suffix = _suffix()
    obj = Tenant(
        slug=f"endpoint-{suffix[:16]}",
        name=f"Endpoint clinic {suffix[:8]}",
        status="active",
        network_id=network_id,
    )
    db.add(obj)
    db.flush()
    return obj


def _user(db, tenant_id, role):
    suffix = _suffix()
    obj = User(
        email=f"{role}-{suffix}@endpoint.test",
        hashed_password="not-used",
        full_name=f"Endpoint {role}",
        role=role,
        tenant_id=tenant_id,
    )
    db.add(obj)
    db.flush()
    return obj


def _patient(db, tenant_id):
    user = _user(db, tenant_id, "patient")
    patient = Patient(user_id=user.id, tenant_id=tenant_id)
    db.add(patient)
    db.flush()
    return patient


def test_ehr_denies_staff_without_tenant_access_to_tenant_patient():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        patient = _patient(db, tenant.id)
        unassigned_staff = _user(db, None, "receptionist")
        db.commit()

        with pytest.raises(HTTPException) as exc:
            _assert_patient_access(patient.id, unassigned_staff, db)
        assert exc.value.status_code == 403
    finally:
        db.close()


def test_appointment_patient_lookup_denies_staff_without_tenant():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        patient = _patient(db, tenant.id)
        unassigned_staff = _user(db, None, "receptionist")
        db.commit()

        with pytest.raises(HTTPException) as exc:
            _patient_for_user(unassigned_staff, db, patient.id)
        assert exc.value.status_code == 403
    finally:
        db.close()


def test_ehr_and_appointments_require_explicit_membership_across_networks():
    db = SessionLocal()
    try:
        network = TenantNetwork(name=f"Endpoint network {_suffix()}")
        db.add(network)
        db.flush()
        own = _tenant(db, network.id)
        peer = _tenant(db, network.id)
        patient = _patient(db, peer.id)
        admin = _user(db, own.id, "admin")
        db.commit()

        with pytest.raises(HTTPException):
            _assert_patient_access(patient.id, admin, db)
        with pytest.raises(HTTPException):
            _patient_for_user(admin, db, patient.id)
        from app.models import TenantMembership
        db.add(TenantMembership(tenant_id=peer.id, user_id=admin.id, role='admin', status='active'))
        db.commit()
        with pytest.raises(HTTPException):
            _assert_patient_access(patient.id, admin, db)
        with pytest.raises(HTTPException):
            _patient_for_user(admin, db, patient.id)
        from app.models import TenantMembership
        db.add(TenantMembership(tenant_id=peer.id, user_id=admin.id, role='admin', status='active'))
        db.commit()
        assert _assert_patient_access(patient.id, admin, db).id == patient.id
        assert _patient_for_user(admin, db, patient.id).id == patient.id
    finally:
        db.close()

def test_unassigned_staff_gets_no_patient_or_doctor_directory_records():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        patient = _patient(db, tenant.id)
        unassigned_staff = _user(db, None, "receptionist")
        db.commit()

        assert list_patients(request=None, db=db, me=unassigned_staff) == []
        assert list_doctors(
            db=db, me=unassigned_staff, specialty_id=None, q=None
        ) == []
    finally:
        db.close()


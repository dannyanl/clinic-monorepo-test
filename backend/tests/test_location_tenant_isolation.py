"""Tenant ownership regressions for physical clinic locations."""
import uuid

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.locations import (
    create_location, delete_location, list_locations, update_location,
)
from app.database.database import SessionLocal
from app.models import Appointment, Doctor, Location, Patient, Schedule, Tenant, User
from app.schemas.location import LocationCreate, LocationUpdate


def _tenant(db):
    suffix = uuid.uuid4().hex[:12]
    obj = Tenant(slug=f"loc-{suffix}", name=f"Location clinic {suffix}", status="active")
    db.add(obj)
    db.flush()
    return obj


def _user(db, tenant_id, role="admin"):
    suffix = uuid.uuid4().hex
    obj = User(
        email=f"{role}-{suffix}@location.test", hashed_password="unused",
        full_name="Location test", role=role, tenant_id=tenant_id,
    )
    db.add(obj)
    db.flush()
    return obj


def test_location_crud_is_tenant_scoped_and_duplicate_names_are_per_tenant():
    db = SessionLocal()
    try:
        first, second = _tenant(db), _tenant(db)
        admin_a, admin_b = _user(db, first.id), _user(db, second.id)
        db.commit()

        a = create_location(LocationCreate(name="Main"), db, admin_a)
        b = create_location(LocationCreate(name="Main"), db, admin_b)
        assert a.tenant_id == first.id
        assert b.tenant_id == second.id
        assert [x.id for x in list_locations(db, admin_a)] == [a.id]
        assert [x.id for x in list_locations(db, admin_b)] == [b.id]

        with pytest.raises(HTTPException) as exc:
            update_location(b.id, LocationUpdate(name="Hijacked"), db, admin_a)
        assert exc.value.status_code == 404
        with pytest.raises(HTTPException) as exc:
            delete_location(b.id, db, admin_a)
        assert exc.value.status_code == 404
    finally:
        db.close()


def test_location_delete_is_blocked_when_referenced_by_schedule_or_clinical_records():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        admin = _user(db, tenant.id)
        patient_user = _user(db, tenant.id, "patient")
        patient = Patient(user_id=patient_user.id, tenant_id=tenant.id)
        db.add(patient)
        db.flush()
        doctor_user = _user(db, tenant.id, "doctor")
        doctor = Doctor(
            user_id=doctor_user.id, tenant_id=tenant.id, specialty_id=1,
            license_number="TEST-LIC", location_id=None,
        )
        db.add(doctor)
        db.flush()
        location = Location(tenant_id=tenant.id, name="Referenced")
        db.add(location)
        db.flush()
        doctor.location_id = location.id
        db.add(Schedule(
            doctor_id=doctor.id, location_id=location.id, weekday=1,
            start_time="09:00", end_time="17:00", slot_minutes=30,
        ))
        db.commit()

        with pytest.raises(HTTPException) as exc:
            delete_location(location.id, db, admin)
        assert exc.value.status_code == 409
        assert db.get(Location, location.id) is not None
    finally:
        db.close()


def test_unassigned_legacy_locations_are_not_exposed_to_any_tenant():
    db = SessionLocal()
    try:
        tenant = _tenant(db)
        admin = _user(db, tenant.id)
        legacy = Location(tenant_id=None, name=f"Legacy-{uuid.uuid4().hex[:8]}")
        db.add(legacy)
        db.commit()
        assert list_locations(db, admin) == []
    finally:
        db.close()

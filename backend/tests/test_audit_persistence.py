import logging
from uuid import uuid4

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.audit import ActivityAuditPersistenceError, log_activity
from app.core.phi_audit import AuditPersistenceError, log_phi
from app.database.database import SessionLocal
from app.models import ActivityLog, PHIAccessLog, Patient, Tenant, User


def _patient_with_tenant(db):
    suffix = uuid4().hex
    tenant = Tenant(slug=f"audit-{suffix}", name="Audit retention")
    db.add(tenant)
    db.flush()
    user = User(
        email=f"audit-{suffix}@example.test", full_name="Audit Retention",
        hashed_password="not-used", role="patient", is_active=True,
        tenant_id=tenant.id,
    )
    db.add(user)
    db.flush()
    patient = Patient(user_id=user.id, tenant_id=tenant.id)
    db.add(patient)
    db.flush()
    return tenant, user, patient


def test_phi_audit_survives_patient_deletion_and_is_immutable():
    db = SessionLocal()
    try:
        tenant, user, patient = _patient_with_tenant(db)
        log_phi(
            db, user_id=user.id, patient_id=patient.id, tenant_id=tenant.id,
            action="view", resource="medical_record", resource_id=44,
        )
        patient_id = patient.id
        event_id = db.query(PHIAccessLog).filter(
            PHIAccessLog.patient_id == patient_id
        ).one().id
        db.delete(patient)
        db.commit()

        retained = db.get(PHIAccessLog, event_id)
        assert retained is not None
        assert retained.patient_id == patient_id
        retained.action = "tampered"
        with pytest.raises(ValueError, match="immutable"):
            db.flush()
        db.rollback()

        retained = db.get(PHIAccessLog, event_id)
        db.delete(retained)
        with pytest.raises(ValueError, match="immutable"):
            db.flush()
        db.rollback()
    finally:
        db.close()


def test_activity_audit_is_immutable():
    db = SessionLocal()
    action = f"patient.read.{uuid4().hex}"
    try:
        row = ActivityLog(action=action, entity="patient", entity_id=1)
        db.add(row)
        db.commit()
        row.action = "tampered"
        with pytest.raises(ValueError, match="immutable"):
            db.flush()
        db.rollback()
        row = db.query(ActivityLog).filter(ActivityLog.action == action).one()
        db.delete(row)
        with pytest.raises(ValueError, match="immutable"):
            db.flush()
        db.rollback()
    finally:
        db.close()


def test_phi_audit_commit_failure_rolls_back_and_raises(monkeypatch, caplog):
    db = SessionLocal()
    rollbacks = []
    original_rollback = db.rollback
    def fail_commit():
        raise SQLAlchemyError("database unavailable")
    def tracked_rollback():
        rollbacks.append(True)
        original_rollback()
    monkeypatch.setattr(db, "commit", fail_commit)
    monkeypatch.setattr(db, "rollback", tracked_rollback)
    with caplog.at_level(logging.ERROR):
        with pytest.raises(AuditPersistenceError):
            log_phi(db, user_id=None, patient_id=1234, tenant_id=5678,
                    action="view", resource="medical_record")
    assert rollbacks
    assert "phi_audit_persistence_failed" in caplog.text
    assert "1234" not in caplog.text
    db.close()


def test_activity_audit_commit_failure_rolls_back_and_raises(monkeypatch, caplog):
    db = SessionLocal()
    rollbacks = []
    original_rollback = db.rollback
    def fail_commit():
        raise SQLAlchemyError("database unavailable")
    def tracked_rollback():
        rollbacks.append(True)
        original_rollback()
    monkeypatch.setattr(db, "commit", fail_commit)
    monkeypatch.setattr(db, "rollback", tracked_rollback)
    with caplog.at_level(logging.ERROR):
        with pytest.raises(ActivityAuditPersistenceError):
            log_activity(db, user_id=None, action="patient.read",
                         entity="patient", entity_id=1234)
    assert rollbacks
    assert "activity_audit_persistence_failed" in caplog.text
    assert "1234" not in caplog.text
    db.close()

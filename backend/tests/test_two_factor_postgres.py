"""PostgreSQL-only integration tests for TOTP locking and migrations.

These tests intentionally run against PostgreSQL because SQLite does not
implement SELECT ... FOR UPDATE row-level locking.
"""
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pyotp
import pytest
from sqlalchemy import inspect, text
from passlib.hash import bcrypt

from app.database.database import SessionLocal
from app.models import Appointment, AppointmentStatus, Doctor, InventoryItem, Patient, Specialty, TwoFactorSecret, User
from app.api.v1.endpoints.appointments import _has_overlap, _lock_doctor_for_booking
from app.api.v1.endpoints.inventory import _lock_inventory_stock
from datetime import UTC, datetime, timedelta
from app.core.security import hash_password
from app.services import totp_service


pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL", "").startswith("postgresql"),
    reason="Requires PostgreSQL row-level locking",
)


def _create_enabled_factor():
    email = f"2fa-pg-{uuid4().hex}@clinic.app"
    db = SessionLocal()
    try:
        user = User(
            email=email,
            hashed_password=hash_password("Strong123!"),
            full_name="PostgreSQL MFA Test",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        row, _uri, backup_codes = totp_service.setup(db, user)
        secret = totp_service.get_plain_secret(db, row)
        assert totp_service.confirm(db, user, pyotp.TOTP(secret).now())
        return user.id, backup_codes[0]
    finally:
        db.close()


def test_postgres_migrations_reach_current_head():
    db = SessionLocal()
    try:
        revision = db.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        assert revision == "0059_patient_transfer_attachments"

        attachment_columns = {column["name"] for column in inspect(db.get_bind()).get_columns("patient_transferred_attachments")}\n        assert {"transferred_record_id", "patient_id", "source_tenant_id", "destination_tenant_id", "source_document_id", "storage_path", "file_name", "mime_type", "file_size", "checksum_sha256", "provenance_json"} <= attachment_columns\n\n        pharmacy_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("pharmacy_products")
        }
        assert {
            "tenant_id", "sku", "barcode", "active_ingredient",
            "sale_condition", "jurisdiction_code", "is_active",
        } <= pharmacy_columns
        for table, required in {
            "pharmacy_warehouses": {"tenant_id", "code", "name", "is_active"},
            "pharmacy_suppliers": {"tenant_id", "code", "name", "email"},
            "pharmacy_batches": {"tenant_id", "product_id", "warehouse_id", "batch_number", "expires_on", "quantity"},
            "pharmacy_stock_movements": {"tenant_id", "batch_id", "quantity_delta", "movement_type", "user_id"},
            "pharmacy_purchase_orders": {"tenant_id", "supplier_id", "warehouse_id", "order_number", "status"},
            "pharmacy_purchase_order_lines": {"purchase_order_id", "product_id", "ordered_quantity", "received_quantity"},
            "pharmacy_transfers": {"source_warehouse_id", "destination_warehouse_id", "status"},
            "pharmacy_transfer_lines": {"transfer_id", "batch_id", "quantity"},
        }.items():
            actual = {column["name"] for column in inspect(db.get_bind()).get_columns(table)}
            assert required <= actual

        for table, required in {
            "pharmacy_prescriptions": {"tenant_id", "prescription_number", "patient_id", "prescriber_id", "status"},
            "pharmacy_prescription_items": {"tenant_id", "prescription_id", "product_id", "quantity_prescribed", "quantity_dispensed"},
            "pharmacy_interaction_rules": {"tenant_id", "ingredient_pair", "severity", "source_reference"},
            "pharmacy_prescription_reviews": {"tenant_id", "prescription_id", "reviewer_id", "findings_json", "review_context_hash"},
            "pharmacy_dispenses": {"tenant_id", "prescription_id", "warehouse_id", "dispensed_by"},
            "pharmacy_dispense_lines": {"tenant_id", "dispense_id", "prescription_item_id", "batch_id", "quantity"},
        }.items():
            actual = {column["name"] for column in inspect(db.get_bind()).get_columns(table)}
            assert required <= actual

        tenant_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("tenants")
        }
        assert "ai_phi_enabled" in tenant_columns

        assert "pharmacy_jurisdiction_code" in tenant_columns
        for table, required in {
            "pharmacy_cash_sessions": {"tenant_id", "warehouse_id", "status", "currency", "opening_amount", "closing_amount"},
            "pharmacy_sales": {"tenant_id", "cash_session_id", "sale_number", "currency", "total", "client_request_id"},
            "pharmacy_sale_lines": {"tenant_id", "sale_id", "batch_id", "quantity", "unit_cost", "line_cost"},
            "pharmacy_sale_payments": {"tenant_id", "sale_id", "amount", "method"},
            "pharmacy_sale_returns": {"tenant_id", "sale_id", "cash_session_id", "return_number", "refund_total", "client_request_id"},
            "pharmacy_sale_return_lines": {"tenant_id", "return_id", "sale_line_id", "quantity", "refund_amount"},
        }.items():
            actual = {column["name"] for column in inspect(db.get_bind()).get_columns(table)}
            assert required <= actual


        pathology_case_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("pathology_cases")
        }
        assert {
            "tenant_id", "encounter_id", "clinical_order_id", "patient_id",
            "accession_number", "case_type", "status", "priority",
        } <= pathology_case_columns
        pathology_specimen_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("pathology_specimens")
        }
        assert {"tenant_id", "case_id", "barcode", "site", "condition"} <= pathology_specimen_columns
        pathology_report_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("pathology_reports")
        }
        assert {
            "tenant_id", "case_id", "microscopic_description", "diagnosis",
            "status", "amended_from_id", "signed_by_id", "signed_at",
        } <= pathology_report_columns

        columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("two_factor_secrets")
        }
        assert {"secret", "pending_secret", "backup_codes", "pending_backup_codes", "last_used_step"} <= columns

        consultation_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("clinical_encounters")
        }
        assert {"history_present_illness", "physical_exam", "closed_at", "closed_by_id"} <= consultation_columns
        vital_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("clinical_vitals")
        }
        assert {"systolic_bp", "diastolic_bp", "heart_rate", "oxygen_saturation"} <= vital_columns

        surgical_case_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("surgical_cases")
        }
        assert {
            "tenant_id", "encounter_id", "surgeon_id", "operating_room",
            "scheduled_at", "preoperative_assessment", "consent_confirmed_at",
            "anesthesia_type", "operative_report", "closure_at",
        } <= surgical_case_columns
        assert {"event_type", "occurred_at"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("surgical_events")
        }
        assert {"item_name", "lot_number", "serial_number"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("surgical_materials")
        }
        assert {"recovery_notes", "discharge_ready"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("surgical_recoveries")
        }

        assert {"name", "unit_type", "location_id", "is_active"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("inpatient_units")
        }
        assert {"unit_id", "bed_label", "bed_type", "status"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("inpatient_beds")
        }
        assert {
            "encounter_id", "patient_id", "attending_doctor_id", "current_bed_id",
            "admission_reason", "status", "discharge_summary", "discharged_at",
        } <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("inpatient_admissions")
        }
        assert {"from_bed_id", "to_bed_id", "reason", "transferred_at"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("inpatient_transfers")
        }
        assert {"note_type", "note", "observations", "pain_score", "recorded_by_id"} <= {
            column["name"] for column in inspect(db.get_bind()).get_columns("nursing_notes")
        }

        subscription_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("saas_subscriptions")
        }
        invoice_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("saas_invoices")
        }
        assert "last_event_created" in subscription_columns
        assert "last_event_created" in invoice_columns

        consent_column_info = {
            column["name"]: column
            for column in inspect(db.get_bind()).get_columns("consent_signatures")
        }
        assert "template_version" in consent_column_info

        transfer_tables = {
            "tenant_network_admins": {"network_id", "tenant_id", "user_id", "is_active"},
            "patient_record_transfer_requests": {"patient_id", "source_tenant_id", "destination_tenant_id", "status", "patient_consent_at", "expires_at", "idempotency_key"},
            "patient_record_transfer_items": {"request_id", "resource_type", "source_record_id", "approved", "source_checksum"},
            "patient_transferred_records": {"request_id", "transfer_item_id", "patient_id", "destination_tenant_id", "source_tenant_id", "payload_json", "checksum_sha256", "provenance_json"},
        }
        for table, required in transfer_tables.items():
            actual = {column["name"] for column in inspect(db.get_bind()).get_columns(table)}
            assert required <= actual

        document_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("patient_documents")
        }
        assert {"file_data", "storage_backend", "appointment_id"} <= document_columns

        appointment_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("appointments")
        }
        assert {
            "clinic_service_id", "clinic_service_name_snapshot",
            "clinic_service_duration_snapshot", "clinic_service_price_snapshot",
            "clinic_service_currency_snapshot",
        } <= appointment_columns

        consent_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("consent_signatures")
        }
        assert "appointment_id" in consent_columns

        request_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("data_export_requests")
        }
        assert {"requested_changes", "decision_notes", "reviewed_by_user_id", "reviewed_at"} <= request_columns
        retention_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("data_retention_policies")
        }
        assert {
            "tenant_id", "category", "retention_days", "enabled", "legal_hold"
        } <= retention_columns
        subscription_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("saas_subscriptions")
        }
        assert {
            "plan_code_snapshot", "plan_name_snapshot", "currency", "unit_amount_cents"
        } <= subscription_columns
        consent_appointment_fk = next(
            fk for fk in inspect(db.get_bind()).get_foreign_keys("consent_signatures")
            if fk.get("constrained_columns") == ["appointment_id"]
        )
        # Signed consent evidence is immutable; hard-deleting an appointment
        # must not trigger ON DELETE SET NULL on the signature row.
        assert consent_appointment_fk.get("options", {}).get("ondelete") is None


        template_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("consent_templates")
        }
        assert "tenant_id" in template_columns
        # Existing signatures cannot be assigned a historical version reliably.
        assert consent_column_info["template_version"]["nullable"] is True

        consent_indexes = inspect(db.get_bind()).get_indexes("consent_signatures")
        assert any(
            index["name"] == "uq_consent_signature_patient_template_version"
            and index.get("unique") is True
            for index in consent_indexes
        )

        signature_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns("consent_signatures")
        }
        assert {
            "snapshot_code", "snapshot_title", "snapshot_sha256", "signature_sha256"
        } <= signature_columns
        trigger = db.execute(text("""
            SELECT tgname FROM pg_trigger
            WHERE tgrelid = 'consent_signatures'::regclass
              AND tgname = 'trg_consent_signatures_immutable'
              AND NOT tgisinternal
        """)).scalar_one_or_none()
        assert trigger == "trg_consent_signatures_immutable"

        audit_inspector = inspect(db.get_bind())
        assert audit_inspector.get_foreign_keys("phi_access_logs") == []
        assert audit_inspector.get_foreign_keys("activity_logs") == []
        assert any(index["name"] == "ix_phi_access_logs_user_id"
                   for index in audit_inspector.get_indexes("phi_access_logs"))
        assert any(index["name"] == "ix_activity_logs_user_id"
                   for index in audit_inspector.get_indexes("activity_logs"))

        audit_triggers = {
            row[0] for row in db.execute(text("""
                SELECT tgname FROM pg_trigger
                WHERE tgrelid IN ('phi_access_logs'::regclass, 'activity_logs'::regclass)
                  AND tgname IN (
                    'trg_phi_access_logs_append_only',
                    'trg_activity_logs_append_only'
                  )
                  AND NOT tgisinternal
            """)).all()
        }
        assert audit_triggers == {
            "trg_phi_access_logs_append_only",
            "trg_activity_logs_append_only",
        }
    finally:
        db.close()


def test_postgres_audit_rows_reject_direct_update_and_delete():
    from uuid import uuid4
    from sqlalchemy.exc import SQLAlchemyError

    db = SessionLocal()
    suffix = uuid4().hex
    try:
        phi_id = db.execute(text("""
            INSERT INTO phi_access_logs
                (tenant_id, user_id, patient_id, action, resource)
            VALUES (NULL, NULL, -900001, 'view', :resource)
            RETURNING id
        """), {"resource": f"audit-test-{suffix}"}).scalar_one()
        activity_id = db.execute(text("""
            INSERT INTO activity_logs (user_id, action, entity)
            VALUES (NULL, :action, 'audit-test')
            RETURNING id
        """), {"action": f"audit-test-{suffix}"}).scalar_one()
        db.commit()

        with pytest.raises(SQLAlchemyError):
            db.execute(text("UPDATE phi_access_logs SET action='tampered' WHERE id=:id"),
                       {"id": phi_id})
        db.rollback()
        with pytest.raises(SQLAlchemyError):
            db.execute(text("DELETE FROM phi_access_logs WHERE id=:id"), {"id": phi_id})
        db.rollback()
        with pytest.raises(SQLAlchemyError):
            db.execute(text("UPDATE activity_logs SET action='tampered' WHERE id=:id"),
                       {"id": activity_id})
        db.rollback()
        with pytest.raises(SQLAlchemyError):
            db.execute(text("DELETE FROM activity_logs WHERE id=:id"), {"id": activity_id})
        db.rollback()

        assert db.execute(text("SELECT action FROM phi_access_logs WHERE id=:id"),
                          {"id": phi_id}).scalar_one() == "view"
        assert db.execute(text("SELECT action FROM activity_logs WHERE id=:id"),
                          {"id": activity_id}).scalar_one() == f"audit-test-{suffix}"
    finally:
        db.close()


def test_recovery_code_can_only_be_consumed_once_under_concurrency():
    user_id, recovery_code = _create_enabled_factor()
    barrier = threading.Barrier(2)

    def consume_code():
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            assert user is not None
            # Ensure both transactions are ready before either attempts the
            # SELECT FOR UPDATE in verify_code().
            barrier.wait(timeout=15)
            return totp_service.verify_code(db, user, recovery_code)
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(consume_code) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]

    assert sorted(results) == [False, True]

    db = SessionLocal()
    try:
        row = db.query(TwoFactorSecret).filter(
            TwoFactorSecret.user_id == user_id
        ).one()
        import json
        remaining = json.loads(row.backup_codes or "[]")
        assert len(remaining) == 7
        assert all(not bcrypt.verify(recovery_code, hashed) for hashed in remaining)
    finally:
        db.close()



def test_legacy_totp_backfill_dry_run_apply_and_idempotency():
    from scripts.migrate_totp_secrets import migrate

    email = f"2fa-backfill-{uuid4().hex}@clinic.app"
    legacy_secret = pyotp.random_base32()
    legacy_pending = pyotp.random_base32()
    db = SessionLocal()
    try:
        user = User(
            email=email,
            hashed_password=hash_password("Strong123!"),
            full_name="TOTP Backfill Test",
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        row = TwoFactorSecret(
            user_id=user.id,
            secret=legacy_secret,
            pending_secret=legacy_pending,
            enabled=True,
            backup_codes="[]",
            pending_backup_codes="[]",
        )
        db.add(row)
        db.commit()
        row_id = row.id

        dry_legacy, _dry_encrypted, _dry_scanned = migrate(
            apply=False, batch_size=1
        )
        db.expire_all()
        unchanged = db.get(TwoFactorSecret, row_id)
        assert unchanged.secret == legacy_secret
        assert unchanged.pending_secret == legacy_pending
        assert dry_legacy >= 2

        applied_legacy, _applied_encrypted, _applied_scanned = migrate(
            apply=True, batch_size=1
        )
        db.expire_all()
        encrypted = db.get(TwoFactorSecret, row_id)
        assert encrypted.secret.startswith("fernet:v1:")
        assert encrypted.pending_secret.startswith("fernet:v1:")
        assert totp_service.get_plain_secret(db, encrypted) == legacy_pending
        assert applied_legacy >= 2

        second_legacy, _second_encrypted, _second_scanned = migrate(
            apply=True, batch_size=1
        )
        assert second_legacy == 0
    finally:
        db.close()


def test_postgres_concurrent_bookings_for_same_doctor_cannot_overlap():
    """The same doctor row lock must serialize booking check-and-insert transactions."""
    suffix = uuid4().hex
    db = SessionLocal()
    try:
        specialty = Specialty(name=f"Booking Lock {suffix}")
        doctor_user = User(
            email=f"booking-doctor-{suffix}@clinic.app",
            hashed_password=hash_password("Strong123!"),
            full_name="Booking Lock Doctor",
            role="doctor",
            is_active=True,
        )
        patient_user = User(
            email=f"booking-patient-{suffix}@clinic.app",
            hashed_password=hash_password("Strong123!"),
            full_name="Booking Lock Patient",
            role="patient",
            is_active=True,
        )
        db.add_all([specialty, doctor_user, patient_user])
        db.flush()
        doctor = Doctor(
            user_id=doctor_user.id,
            specialty_id=specialty.id,
            license_number=f"LOCK-{suffix}",
        )
        patient = Patient(user_id=patient_user.id)
        db.add_all([doctor, patient])
        db.commit()
        doctor_id, patient_id = doctor.id, patient.id
    finally:
        db.close()

    starts = datetime.now(UTC) + timedelta(days=10)
    ends = starts + timedelta(minutes=30)
    barrier = threading.Barrier(2)

    def try_booking():
        session = SessionLocal()
        try:
            barrier.wait(timeout=15)
            locked = _lock_doctor_for_booking(session, doctor_id)
            assert locked is not None
            if _has_overlap(session, doctor_id, starts, ends):
                session.rollback()
                return False
            session.add(Appointment(
                doctor_id=doctor_id,
                patient_id=patient_id,
                starts_at=starts,
                ends_at=ends,
                status=AppointmentStatus.PENDING.value,
            ))
            session.commit()
            return True
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [future.result(timeout=30) for future in [
            executor.submit(try_booking),
            executor.submit(try_booking),
        ]]

    assert sorted(results) == [False, True]

    db = SessionLocal()
    try:
        count = db.query(Appointment).filter(
            Appointment.doctor_id == doctor_id,
            Appointment.starts_at < ends,
            Appointment.ends_at > starts,
            Appointment.status != AppointmentStatus.CANCELLED.value,
            Appointment.deleted_at.is_(None),
        ).count()
        assert count == 1
    finally:
        db.close()


def test_postgres_concurrent_inventory_movements_cannot_overdraw_stock():
    """Concurrent stock decrements serialize before checking the available quantity."""
    db = SessionLocal()
    try:
        item = InventoryItem(
            sku=f"STOCK-{uuid4().hex}",
            name="Concurrent stock test",
            unit="unit",
            stock=10,
            min_stock=0,
            cost=1,
            medication_type="supply",
            is_active=True,
        )
        db.add(item)
        db.commit()
        item_id = item.id
    finally:
        db.close()

    barrier = threading.Barrier(2)

    def decrement_stock():
        session = SessionLocal()
        try:
            barrier.wait(timeout=15)
            _lock_inventory_stock(session, item_id)
            current = session.query(InventoryItem).filter(
                InventoryItem.id == item_id,
            ).first()
            if current.stock < 7:
                session.rollback()
                return False
            current.stock -= 7
            session.commit()
            return True
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = [future.result(timeout=30) for future in [
            executor.submit(decrement_stock),
            executor.submit(decrement_stock),
        ]]

    assert sorted(results) == [False, True]
    db = SessionLocal()
    try:
        stored = db.get(InventoryItem, item_id)
        assert stored.stock == 3
    finally:
        db.close()


def test_postgres_consent_signature_survives_physical_patient_deletion():
    """Signed consent is legal evidence and must not cascade-delete with a patient."""
    from app.models import ConsentSignature, ConsentTemplate

    suffix = uuid4().hex
    db = SessionLocal()
    try:
        user = User(
            email=f"consent-retention-{suffix}@clinic.app",
            hashed_password=hash_password("Strong123!"),
            full_name="Consent Retention Patient",
            role="patient",
            is_active=True,
        )
        db.add(user)
        db.flush()
        patient = Patient(user_id=user.id)
        template = ConsentTemplate(
            code=f"RET-{suffix[:24]}",
            title="Retention test",
            body="Consent text retained for legal evidence.",
            version=1,
            active="active",
        )
        db.add_all([patient, template])
        db.flush()

        signature = ConsentSignature(
            template_id=template.id,
            template_version=1,
            patient_id=patient.id,
            signature_text="Patient signed",
            snapshot=template.body,
            snapshot_code=template.code,
            snapshot_title=template.title,
            snapshot_sha256="a" * 64,
            signature_sha256="b" * 64,
        )
        db.add(signature)
        db.commit()
        patient_id = patient.id
        signature_id = signature.id

        consent_fks = inspect(db.get_bind()).get_foreign_keys("consent_signatures")
        assert not any(
            fk.get("constrained_columns") == ["patient_id"]
            and fk.get("referred_table") == "patients"
            for fk in consent_fks
        )

        db.execute(text("DELETE FROM patients WHERE id=:patient_id"), {"patient_id": patient_id})
        db.commit()

        retained = db.get(ConsentSignature, signature_id)
        assert retained is not None
        assert retained.patient_id == patient_id
        assert retained.signature_sha256 == "b" * 64
    finally:
        db.close()

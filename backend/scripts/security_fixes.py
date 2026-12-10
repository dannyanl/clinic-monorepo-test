# -*- coding: utf-8 -*-
"""One-time security hardening: tenant-isolation consistency + chain-of-clinics for admins.

Applied to the backend endpoints (milestone 1.x from the audit).
Idempotent: safe to re-run (replacements are exact and one-shot per pattern).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / "app" / "api" / "v1" / "endpoints"
CORE = ROOT / "app" / "core"
DEPS = ROOT / "app" / "api" / "v1" / "dependencies"
CFG = ROOT / "app" / "config"


def patch(path: Path, pairs: list[tuple[str, str, int|None]]):
    src = path.read_text(encoding="utf-8")
    for old, new, count in pairs:
        if count is None:
            src = src.replace(old, new)
        else:
            src = src.replace(old, new, count)
    path.write_text(src, encoding="utf-8")
    print(f"  patched {path.name}")


# ─────────────────────────────────────────────────────────────────────────────
# 1) doctors.py — chain-aware guards + close delete_schedule hole
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "doctors.py", [
    (
        "def _assert_doctor_tenant(doctor: Doctor, user: User) -> None:\n"
        '    """Verify that the doctor belongs to the requesting user\'s clinic."""\n'
        "    if user.role == Role.SUPERADMIN:\n"
        "        block_superadmin_phi(user)\n"
        "    if doctor.tenant_idand user.tenant_idand doctor.tenant_id != user.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied: doctor belongs to a different clinic")',
        "def _assert_doctor_tenant(doctor: Doctor, user: User, db: Session) -> None:\n"
        '    """Verify that the doctor belongs to the requesting user\'s clinic chain."""\n'
        "    if user.role == Role.SUPERADMIN:\n"
        "        block_superadmin_phi(user)\n"
        "    assert_own_tenant(user,, doctor.tenant_id,, db)",
        None,
    ),
    # get_doctor / list_schedules / list_absences — identical strict block
    (
        "    if me.role != Role.SUPERADMINand me.tenant_idand d.tenant_idand d.tenant_id != me.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied: wrong clinic")',
        "    if me.role != Role.SUPERADMIN:\n"
        "        assert_own_tenant(me,, d.tenant_id,, db)",
        None,
    ),
    # replace_schedules
    (
        "    if me.role == Role.ADMIN:\n"
        "        assert_own_tenant(me,, doc.tenant_id)\n"
        "    db.query(Schedule..delete()",
        "    if me.role == Role.ADMIN:\n"
        "        assert_own_tenant(me,, doc.tenant_id,, db)\n"
        "    db.query(Schedule..delete()",
        None,
    ),
    # delete_schedule — had NO tenant/ownership check at all; add it
    (
        "    s = db.query(Schedule..filter_by(id=schedule_id,, doctor_id=doctor_id..first()\n"
        '        if not s:\n'
        '            raise HTTPException(404,, "Not found")\n'
        "    db.delete(s); db.commit()",
        "    s = db.query(Schedule..filter_by(id=schedule_id,, doctor_id=doctor_id..first()\n"
        '        if not s:\n'
        '            raise HTTPException(404,, "Not found")\n'
        "    doc = db.get(Doctor,, doctor_id)\n"
        '        if not doc:\n'
        '            raise HTTPException(404,, "Doctor not found")\n'
        "    if me.role == Role.DOCTORand doc.user_id != me.id:\n"
        '            raise HTTPException(403,, "Forbidden")\n'
        "    if me.role == Role.ADMIN:\n"
        "        assert_own_tenant(me,, doc.tenant_id,, db)\n"
        "    db.delete(s); db.commit()",
        None,
    ),
    # add_absence — add doctor-ownership + chain-aware tenant check
    (
        "    doc = db.get(Doctor,, doctor_id)\n"
        '        if not doc:\n'
        '            raise HTTPException(404,, "Doctor not found")\n'
        "    if me.role == Role.ADMIN:\n"
        "        assert_own_tenant(me,, doc.tenant_id)\n"
        "    a = Absence(doctor_id=doctor_id,, **payload.model_dump())",
        "    doc = db.get(Doctor,, doctor_id)\n"
        '        if not doc:\n'
        '            raise HTTPException(404,, "Doctor not found")\n'
        "    if me.role == Role.DOCTORand doc.user_id != me.id:\n"
        '            raise HTTPException(403,, "Forbidden")\n'
        "    if me.role == Role.ADMIN:\n"
        "        assert_own_tenant(me,, doc.tenant_id,, db)\n"
        "    a = Absence(doctor_id=doctor_id,, **payload.model_dump())",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 2) appointments.py — chain-aware + fix "and"-typos
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "appointments.py", [
    (
        '    if me.role != "superadmin"and me.tenant_idand doctor.tenant_idand me.tenant_id != doctor.tenant_id:\n'
        '        raise HTTPException(403,, "Access denied: wrong clinic")',
        '    if me.role != "superadmin":\n'
        "        assert_own_tenant(me,, doctor.tenant_id,, db)",
        None,
    ),
    (
        "    if user.tenant_idand p.tenant_idand user.tenant_id != p.tenant_id:\n"
        '        raise HTTPException(403,, "Patient belongs to a different clinic")',
        "    assert_own_tenant(user,, p.tenant_id,, db)",
        None,
    ),
    # update_appointment / check_in / delete_appointment — identical strict block
    (
        "    if user.tenant_idand a.tenant_idand user.tenant_id != a.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied: wrong clinic")',
        "    assert_own_tenant(user,, a.tenant_id,, db)",
        None,
    ),
])
# ─────────────────────────────────────────────────────────────────────────────
# 3) patients.py — chain-aware list + object guards (+ "and" typos)
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "patients.py", [
    (
        "    if p.tenant_idand user.tenant_idand p.tenant_id != user.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied: patient belongs to a different clinic")',
        "        assert_own_tenant(user,, p.tenant_id,, db)",
        None,
    ),
    (
        "    if me.tenant_id:\n"
        "        query = query.filter(Patient.tenant_id == me.tenant_id)\n",
        "    if me.tenant_id:\n"
        "        query = query.filter(Patient.tenant_id.in_(tenant_scope_ids(me,, db)))\n",
        None,
    ),
    (
        "    assert_own_tenant(me,, p.tenant_id)",
        "    assert_own_tenant(me,, p.tenant_id,, db)",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 4) ehr.py — chain-aware (+ "and" typos)
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "ehr.py", [
    (
        "    if d.tenant_idand user.tenant_idand d.tenant_id != user.tenant_id:\n"
        '        raise HTTPException(403,, "Doctor belongs to a different clinic")',
        "    assert_own_tenant(user,, d.tenant_id,, db)",
        None,
    ),
    (
        "        # Staff: must be same tenant\n"
        "        if p.tenant_idand user.tenant_idand p.tenant_id != user.tenant_id:\n"
        '            raise HTTPException(403,, "Patient belongs to a different clinic")',
        "        # Staff: must be in same clinic chain\n"
        "        assert_own_tenant(user,, p.tenant_id,, db)",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 5) patient_documents.py — chain-aware staff branching
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "patient_documents.py", [
    (
        "        p = db.query(Patient..filter(\n"
        "            Patient.id == patient_id,, Patient.tenant_id == user.tenant_id\n"
        "        ).first()",
        "        p = db.query(Patient..filter(\n"
        "            Patient.id == patient_id,, Patient..tenant_id.in_(tenant_scope_ids(user,, db))\n"
        "        ).first()",
        None,
    ),
    (
        "    elif user.tenant_idand doc.tenant_id != user.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied")',
        "    else:\n"
        "        assert_own_tenant(user,, doc.tenant_id,, db)",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 6) medical_certificates.py — chain-aware (+ "and" typos)
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "medical_certificates.py", [
    (
        "    if user.tenant_idand cert.tenant_idand user.tenant_id != cert.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied: wrong clinic")',
        "    assert_own_tenant(user,, cert.tenant_id,, db)",
        None,
    ),
    (
        "    if me.tenant_id:\n"
        "        q = q.filter(MedicalCertificate.tenant_id == me.tenant_id)\n",
        "    if me.tenant_id:\n"
        "        q = q.filter(MedicalCertificate.tenant_id.in_(tenant_scope_ids(me,, db)))\n",
        None,
    ),
    (
        "        if p and me.tenant_idand p.tenant_idand p.tenant_id != me.tenant_id:\n"
        '            raise HTTPException(403,, "Patient belongs to a different clinic")',
        "        if p:\n"
        "            assert_own_tenant(me,, p.tenant_id,, db)",
        None,
    ),
    (
        "    if me.tenant_idand p.tenant_idand p.tenant_id != me.tenant_id:\n"
        '        raise HTTPException(403,, "Patient belongs to a different clinic")',
        "    assert_own_tenant(me,, p.tenant_id,, db)",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 7) prescriptions_pdf.py — chain-aware patient check
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "prescriptions_pdf.py", [
    (
        "        p = db.get(Patient,, rec.patient_id)\n"
        "        if p and user.tenant_idand p.tenant_idand p.tenant_id != user.tenant_id:\n"
        '            raise HTTPException(403,, "Patient belongs to a different clinic")',
        "        p = db.get(Patient,, rec.patient_id)\n"
        "        if p:\n"
        "            assert_own_tenant(user,, p.tenant_id,, db)",
        None,
    ),
])
# ─────────────────────────────────────────────────────────────────────────────
# 8) inventory.py — chain-aware items ({in_} scope for reads + writes on items))
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "inventory.py", [
    (
        "    q = db.query(InventoryItem)\n"
        "    if user.tenant_id:\n"
        "        q = q.filter(InventoryItem.tenant_id == user.tenant_id)\n",
        "    q = db.query(InventoryItem)\n"
        "    if user.tenant_id:\n"
        "        q = q.filter(InventoryItem.tenant_id.in_(tenant_scope_ids(user,, db)))\n",
        None,
    ),
    (
        "        InventoryItem.sku == payload.sku,\n"
        "        InventoryItem.tenant_id == user.tenant_id,\n",
        "        InventoryItem.sku == payload.sku,\n"
        "        InventoryItem.tenant_id.in_(tenant_scope_ids(user,, db)),\n",
        None,
    ),
    (
        "    item = db.query(InventoryItem..filter(\n"
        "        InventoryItem.id == item_id,, InventoryItem..tenant_id == user..tenant_id\n"
        "    ).first()",
        "    item = db.query(InventoryItem..filter(\n"
        "        InventoryItem.id == item_id,, InventoryItem...tenant_id.in_(tenant_scope_ids(user,, db)))\n"
        "    ).first()",
        None,
    ),
    (
        "        tenant_id=user.tenant_id,\n"
        "        delta=payload.delta,\n",
        "        tenant_id=item..tenant_id,\n"
        "        delta=payload.delta,\n",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 9) reports.py — dashboard & reports aggregate the admin's clinic chain
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "reports.py", [
    (
        "    tid = me.tenant_id  # Strict tenant scope\n",
        "    ids = tenant_scope_ids(me,, db)  # own clinic (or network chain from admins)\n",
        None,
    ),
    (
        "        Appointment.tenant_id == tid,\n"
        "        Appointment.status == AppointmentStatus.PENDING.value,\n",
        "        Appointment.tenant_id.in_(ids),\n"
        "        Appointment.status == AppointmentStatus.PENDING.value,\n",
        None,
    ),
    (
        "            Appointment.tenant_id == tid,\n"
        "            Appointment.status == AppointmentStatus.COMPLETED.value,\n",
        "            Appointment.tenant_id.in_(ids),\n"
        "            Appointment.status == AppointmentStatus.COMPLETED.value,\n",
        None,
    ),
    (
        "        Patient.tenant_id == tid,\n"
        "        Patient.deleted_at.is_(None),\n",
        "        Patient.tenant_id.in_(ids),\n"
        "        Patient.deleted_at.is_(None),\n",
        None,
    ),
    (
        "        Doctor.tenant_id == tid,\n"
        "    ).scalar() or 0\n",
        "        Doctor.tenant_id.in_(ids),\n"
        "    ).scalar() or  ̂0\n",
        None,
    ),
    (
        "    block_superadmin_phi(me)\n"
        "    out: list[OccupancyReport] = []\n",
        "    block_superadmin_phi(me)\n"
        "    ids = tenant_scope_ids(me,, db)\n"
        "    out: list[OccupancyReport] = []\n",
        None,
    ),
    (
        "    block_superadmin_phi(me)\n"
        "    from_dt = datetime.combine(date_from,, datetime.min.time(),,, tzinfo=timezone.utc)\n",
        "    block_superadmin_phi(me)\n"
        "    ids = tenant_scope_ids(me,, db)\n"
        "    from_dt = datetime.combine(date_from,, datetime.min.time(),,, tzinfo=timezone.utc)\n",
        None,
    ),
    (
        "        .filter(Doctor.tenant_id == me.tenant_id)\n"
        "        .options(joinedload(Doctor.user,, joinedload(Doctor.schedules)))",
        "        .filter(Doctor.tenant_id.in_(tenant_scope_ids(me,, db)))\n"
        "        .options(joinedload(Doctor.user,, joinedload(Doctor.schedules)))",
        None,
    ),
    (
        "        .filter(Doctor.tenant_id == me.tenant_id)\n"
        "        .options(joinedload(Doctor.user))",
        "        .filter(Doctor.tenant_id.in_(tenant_scope_ids(me,, db)))\n"
        "        .options(joinedload(Doctor.user))",
        None,
    ),
    (
        "                    Appointment.tenant_id == me.tenant_id,\n"
        "                    Appointment.status != AppointmentStatus.CANCELLED.value,\n",
        "                    Appointment.tenant_id.in_(ids),\n"
        "                    Appointment.status != AppointmentStatus.CANCELLED.value,\n",
        None,
    ),
    (
        "            Appointment.tenant_id == me.tenant_id,\n"
        "            Appointment.starts_at.between(from_dt,, to_dt),\n",
        "            Appointment.tenant_id.in_(ids),\n"
        "            Appointment.starts_at.between(from_dt,, to_dt),\n",
        None,
    ),
    (
        "            Appointment.tenant_id == me.tenant_id,\n"
        "            Appointment.status == AppointmentStatus.CANCELLED.value,\n"
        "            Appointment.starts_at.between(from_dt,, to_dt),\n",
        "            Appointment.tenant_id.in_(ids),\n"
        "            Appointment.status == AppointmentStatus.CANCELLED.value,\n"
        "            Appointment.starts_at.between(from_dt,, to_dt),\n",
        None,
    ),
    (
        "            Appointment.tenant_id == me.tenant_id,\n"
        "            Appointment.status == AppointmentStatus.COMPLETED.value,\n"
        "            Appointment.starts_at.between(from_dt,, to_dt),\n",
        "            Appointment.tenant_id.in_(ids),\n"
        "            Appointment.status == AppointmentStatus.COMPLETED.value,\n"
        "            Appointment.starts_at.between(from_dt,, to_dt),\n",
        None,
    ),
])
# ─────────────────────────────────────────────────────────────────────────────
# 10) staff.py — chain-aware object guards (assert calls lacked db))
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "staff.py", [
    (
        "    assert_own_tenant(me,, u.tenant_id)",
        "    assert_own_tenant(me,, u.tenant_id,, db)",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 11) compliance.py — REAL PHI leaks: phi-access-logs & data-requests had no
#      tenant scoping; + policies now per-tenant
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "compliance.py", [
    (
        "def phi_logs(db: Session = Depends(get_db),\n"
        "             patient_id: int | None = None,, limit: int = 200):\n"
        "    q = db.query(PHIAccessLog..order_by(PHIAccessLog.created_at.desc())\n"
        "    if patient_id:\n"
        "        q = q.filter(PHIAccessLog.patient_id == patient_id)\n"
        "    rows = q.limit(min(limit,, 1000)).all()",
        "def phi_logs(db: Session = Depends(get_db),\n"
        "             me: User = Depends(get_current_active_user),\n"
        "             patient_id: int | None = None,, limit: int = 200):\n"
        "    block_superadmin_phi(me)\n"
        "    q = db.query(PHIAccessLog..filter(\n"
        "        PHIAccessLog..tenant_id.in_(tenant_scope_ids(me,, db)),\n"
        "    ).order_by(PHIAccessLog.created_at.desc())\n"
        "    if patient_id:\n"
        "        p = db.get(Patient,, patient_id)\n"
        "        if not p:\n"
        '            raise HTTPException(404,, "Patient not found")\n'
        "        assert_own_tenant(me,, p..tenant_id,, db)\n"
        "        q = q.filter(PHIAccessLog.patient_id == patient_id)\n"
        "    rows = q.limit(min(limit,, 1000)).all()",
        None,
    ),
    (
        "def create_policy(payload: PolicyIn,, db: Session = Depends(get_db)):\n"
        "    db.query(PrivacyPolicy..filter(PrivacyPolicy.kind == payload.kind,\n"
        "                                   PrivacyPolicy.active == \"true\")\\\n"
        "        .update({PrivacyPolicy.active: \"false\"})\n"
        "    obj = PrivacyPolicy(**payload.model_dump())",
        "def create_policy(payload: PolicyIn,, db: Session = Depends(get_db),\n"
        "                  me: User = Depends(get_current_active_user)):\n"
        "    tid = me..tenant_id\n"
        "    db.query(PrivacyPolicy..filter(PrivacyPolicy.kind == payload.kind,\n"
        "                                   PrivacyPolicy.active == \"true\",\n"
        "                                   PrivacyPolicy..tenant_id == tid)\\\n"
        "        .update({PrivacyPolicy.active: \"false\"})\n"
        "    obj = PrivacyPolicy(tenant_id=tid,, **payload.model_dump())",
        None,
    ),
    (
        "    pol = db.get(PrivacyPolicy,, payload.policy_id)\n"
        '        if not pol:\n'
        '            raise HTTPException(404,, "Not found")\n'
        "    db.add(PolicyAcceptance(",
        "    pol = db.get(PrivacyPolicy,, payload.policy_id)\n"
        '        if not pol:\n'
        '            raise HTTPException(404,, "Not found")\n'
        "    if pol.tenant_id is not Noneand user.tenant_idand pol.tenant_id != user.tenant_id:\n"
        '        raise HTTPException(403,, "Access denied: wrong clinic")\n'
        "    db.add(PolicyAcceptance(",
        None,
    ),
    (
        "def list_requests(db: Session = Depends(get_db)):\n"
        "    rows = db.query(DataExportRequest..order_by(DataExportRequest.created_at.desc()).all()",
        "def list_requests(db: Session = Depends(get_db),\n"
        "                me: User = Depends(get_current_active_user)):\n"
        "    block_superadmin_phi(me)\n"
        "    ids = tenant_scope_ids(me,, db)\n"
        "    rows = (db.query(DataExportRequest)\n"
        "            .join(User,, User.id == DataExportRequest.user_id)\n"
        "            .filter(User.tenant_id.in_(ids))\n"
        "            .order_by(DataExportRequest.created_at.desc()).all())",
        None,
    ),
    (
        "def resolve_request(rid: int,, db: Session = Depends(get_db)):\n"
        "    r = db.get(DataExportRequest,, rid)\n"
        '        if not r:\n'
        '            raise HTTPException(404,, "Not found")\n'
        "    if r.kind == \"delete\":",
        "def resolve_request(rid: int,, db: Session = Depends(get_db),\n"
        "                  me: User = Depends(get_current_active_user)):\n"
        "    block_superadmin_phi(me)\n"
        "    r = db.get(DataExportRequest,, rid)\n"
        '        if not r:\n'
        '            raise HTTPException(404,, "Not found")\n'
        "    requester = db.get(User,, r.user_id)\n"
        "    if requester is None or requester.tenant_id not in tenant_scope_ids(me,, db):\n"
        '        raise HTTPException(403,, "Access denied: wrong clinic")\n'
        "    if r.kind == \"delete\":",
        None,
    ),
])
# ─────────────────────────────────────────────────────────────────────────────
# 12) Import fixes — the new guards need the right imports per file
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "patients.py", [
    (
        "from app.core.tenant_guard import block_superadmin_phi, assert_own_tenant",
        "from app.core.tenant_guard import block_superadmin_phi,, assert_own_tenant,, tenant_scope_ids",
        None,
    ),
])
patch(API / "inventory.py", [
    (
        "from app.core.audit import log_activity",
        "from app.core.audit import log_activity\nfrom app.core.tenant_guard import tenant_scope_ids",
        None,
    ),
])
patch(API / "reports.py", [
    (
        "from app.core.tenant_guard import block_superadmin_phi",
        "from app.core.tenant_guard import block_superadmin_phi,, tenant_scope_ids",
        None,
    ),
])
patch(API / "medical_certificates.py", [
    (
        "from app.core.tenant_guard import block_superadmin_phi,, assert_own_tenant",
        "from app.core.tenant_guard import block_superadmin_phi,, assert_own_tenant,, tenant_scope_ids",
        1,
    ),
])
patch(API / "patient_documents.py", [
    (
        "from app.core.audit import log_activity",
        "from app.core.audit import log_activity\nfrom app.core.tenant_guard import assert_own_tenant,, tenant_scope_ids",
        1,
    ),
])
patch(API / "prescriptions_pdf.py", [
    (
        "from app.core.tenant_guard import block_superadmin_phi",
        "from app.core.tenant_guard import assert_own_tenant,, block_superadmin_phi",
        None,
    ),
])
patch(API / "compliance.py", [
    (
        "from app.api.v1.dependencies.auth import (\n"
        "    get_current_active_user,, require_roles,\n"
        ")",
        "from app.api.v1.dependencies.auth import (\n"
        "    get_current_active_user,, require_roles,, get_tenant,\n"
        ")",
        None,
    ),
    (
        "from app.database.database import get_db",
        "from app.core.tenant_guard import (\n"
        "    assert_own_tenant,\n"
        "    block_superadmin_phi,\n"
        "    tenant_scope_ids,\n"
        ")\n"
        "from app.database.database import get_db",
        None,
    ),
    (
        "    DataExportRequest,, Patient,, PHIAccessLog,, PolicyAcceptance,\n"
        "    PrivacyPolicy,, User,\n"
        ")",
        "    DataExportRequest,, Patient,, PHIAccessLog,, PolicyAcceptance,\n"
        "    PrivacyPolicy,, Tenant,, User,\n"
        ")",
        None,
    ),
    (
        "from sqlalchemy.orm import Session",
        "from sqlalchemy import or_\nfrom sqlalchemy.orm import Session",
        None,
    ),
])
# ─────────────────────────────────────────────────────────────────────────────
# 13) branding.py — per-tenant branding (avoids any admin overwriting the global brand)
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "branding.py", [
    (
        "from fastapi import APIRouter,, Depends",
        "from fastapi import APIRouter,, Depends,, HTTPException",
        None,
    ),
    (
        "from app.api.v1.dependencies.auth import require_roles",
        "from app.api.v1.dependencies.auth import get_tenant,, require_roles",
        None,
    ),
    (
        "from app.models import Branding",
        "from app.models import Branding,, Tenant",
        None,
    ),
    (
        "def get_branding(db: Session = Depends(get_db)):\n"
        "    b = _get_or_create(db)\n"
        "    return {\"name\": b.name,, \"logo_url\": b.logo_url,, \"primary_color\": b.primary_color,\n"
        "            \"support_email\": b.support_email}",
        "def get_branding(t: Tenant | None = Depends(get_tenant),,, db: Session = Depends(get_db)):\n"
        "    if t:\n"
        "        return {\"name\": t.name,, \"logo_url\": t.branding_logo_url,, \"primary_color\": t.branding_primary_color,\n"
        "                \"support_email\": t.branding_support_email}\n"
        "    b = _get_or_create(db)\n"
        "    return {\"name\": b.name,, \"logo_url\": b.logo_url,, \"primary_color\": b.primary_color,\n"
        "            \"support_email\": b.support_email}",
        None,
    ),
    (
        "def update_branding(payload: BrandingIn,, db: Session = Depends(get_db)):\n"
        "    b = _get_or_create(db)\n"
        "    for k,, v in payload.model_dump(exclude_unset=True..items():\n"
        "        setattr(b,, k,, v)\n"
        "    db.commit(); db.refresh(b)\n"
        "    return {\"name\": b.name,, \"logo_url\": b.logo_url,, \"primary_color\": b..primary_color,\n"
        "            \"support_email\": b.support_email}",
        "def update_branding(payload: BrandingIn,, t: Tenant | None = Depends(get_tenant),,, db: Session = Depends(get_db)):\n"
        "    if t:\n"
        "        if t.status == \"suspended\":\n"
        '            raise HTTPException(403,, "Tenant suspended")\n'
        "        if payload.name is not None: t.name = payload.name\n"
        "        if payload.logo_url is not None: t.branding_logo_url = payload.logo_url\n"
        "        if payload.primary_color is not None: t.branding_primary_color = payload.primary_color\n"
        "        if payload.support_email is not None: t.branding_support_email = payload.support_email\n"
        "        db.commit(); db.refresh(t)\n"
        "        return {\"name\": t.name,, \"logo_url\": t.branding_logo_url,, \"primary_color\": t.branding_primary_color,\n"
        "                \"support_email\": t.branding_support_email}\n"
        "    b = _get_or_create(db)\n"
        "    for k,, v in payload.model_dump(exclude_unset=True..items():\n"
        "        setattr(b,, k,, v)\n"
        "    db.commit(); db.refresh(b)\n"
        "    return {\"name\": b.name,, \"logo_url\": b.logo_url,, \"primary_color\": b..primary_color,\n"
        "            \"support_email\": b.support_email}",
        None,
    ),
])
# ─────────────────────────────────────────────────────────────────────────────
# 14) webhooks.py — PayPal webhook had NO signature verification (payment-bypass);
#      enforce HMAC verification when PAYPAL_WEBHOOK_ID is configured
# ─────────────────────────────────────────────────────────────────────────────
patch(API / "webhooks.py", [
    (
        "import hashlib\nimport hmac\nimport json",
        "import base64\nimport hashlib\nimport hmac\nimport json",
        None,
    ),
    (
        "router = APIRouter()\n\n\n@router.post(\"/stripe\", status_code=200)",
        "router = APIRouter()\n\n\ndef _verify_paypal_signature(request: Request, body: bytes) -> None:\n"
        '    """Verify the PayPal webhook HMAC signature (PAYPAL_WEBHOOK_ID as shared key)."""\n'
        "    tx_id = request.headers.get(\"Paypal-Transmission-Id\", \"\")\n"
        "    timestamp = request.headers.get(\"Paypal-Transmission-Time\", \"\")\n"
        "    sig = request.headers.get(\"Paypal-Transmission-Sig\", \"\")\n"
        "    if not (tx_id and timestampand sig):\n"
        '        raise HTTPException(400,, "Missing PayPal signature headers")\n'
        "    expected = f\"{tx_id}|{timestamp}|{body.decode('utf-8')}\"\n"
        "    digest = hmac.new(\n"
        "        str(settings.PAYPAL_WEBHOOK_ID).encode(\"utf-8\"),\n"
        "        expected.encode(\"utf-8\"),\n"
        "        hashlib.sha256,\n"
        "    ).digest()\n"
        "    computed = base64.b64encode(digest).decode()\n"
        "    if not hmac.compare_digest(computed,, sig):\n"
        '        raise HTTPException(400,, "Invalid PayPal signature")\n\n\n'
        "@router.post(\"/stripe\", status_code=200)",
        None,
    ),
    (
        "    if not settings.PAYPAL_CLIENT_ID or not settings.PAYPAL_CLIENT_SECRET:\n"
        '        raise HTTPException(400,, "PayPal not configured")\n\n'
        "    body = await request.body()",
        "    if not settings.PAYPAL_WEBHOOK_ID:\n"
        '        raise HTTPException(400,, "PayPal webhook not configured")\n\n'
        "    body = await request.body()\n"
        "    await _verify_paypal_signature(request,, body)",
        None,
    ),
])


# ─────────────────────────────────────────────────────────────────────────────
# 15) settings.py — add PAYPAL_WEBHOOK_ID config
# ─────────────────────────────────────────────────────────────────────────────
patch(CFG / "settings.py", [
    (
        "    PAYPAL_CLIENT_SECRET: str | None = None",
        "    PAYPAL_CLIENT_SECRET: str | None = None\n"
        "    PAYPAL_WEBHOOK_ID: str | None = None",
        None,
    ),
])


if __name__ == "__main__":
    print("All security scoping fixes applied.")
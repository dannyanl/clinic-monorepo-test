# -*- coding: utf-8 -*-
"""Finish-fixes: short-token replacements (no magic line numbers) + normalise stray artifacts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / "app" / "api" / "v1" / "endpoints"
DEPS = ROOT / "app" / "api" / "v1" / "dependencies"


def apply(path: Path, pairs: list[tuple[str, str]]):
    s = path.read_text(encoding="utf-8")
    for old, new in pairs:
        s = s.replace(old, new)
    path.write_text(s, encoding="utf-8")
    print(f"  fixed {path.name}")


# auth.py — fix token_tid check
apply(DEPS / "auth.py", [
    ("token_tid is not Noneane", "token_tid is not Noneand"),
    ("user.tenant_id is not Noneane", "user.tenant_id is not Noneand"),
    ("int(token_tid) != user.tenant_id", "int(token_tid)) != user.tenant_id"),
])


# webhooks.py — fix PayPal signature helper
apply(API / "webhooks.py", [
    ("settings.PAYPAL_WEBHOOK_ID]", "settings.PAYPAL_WEBHOOK_ID"),
    ("digest].decode()", "digest.decode())"),
])


# patients.py — chain-aware guard + db at call sites
apply(API / "patients.py", [
    (
        'def _guard_patient(p: Patient, user: User) -> None:\n'
        '    """Raise 403 if patient doesn\'t belong to user\'s tenant or to the patient themselves."""\n'
        "    if user.role == Role.SUPERADMIN:\n"
        "        from app.core.tenant_guard import block_superadmin_phi\n"
        "        block_superadmin_phi(user)\n"
        "    if user.role == Role.PATIENT:\n"
        "        if p.user_id != user.id:\n"
        '            raise HTTPException(403, "Forbidden")\n'
        "    else:\n"
        "        # Staff must be in same tenant\n"
        "        if p.tenant_idide and user.tenant_idide and p.tenant_id != user.tenant_id:\n"
        '            raise HTTPException(403, "Access denied: patient belongs to a different clinic")',
        'def _guard_patient(p: Patient, user: User, db: Session) -> None:\n'
        '    """Raise 403 if patient doesn\'t belong to user\'s clinic chain or to the patient themselves."""\n'
        "    if user.role == Role.SUPERADMIN:\n"
        "        block_superadmin_phi(user)\n"
        "    if user.role == Role.PATIENT:\n"
        "        if p.user_id != user.id:\n"
        '            raise HTTPException(403, "Forbidden")\n'
        "    else:\n"
        "        # Staff must be in same clinic chain\n"
        "        assert_own_tenant(user, p.tenant_id, db)\n",
    ),
    ("_guard_patient(p, me)", "_guard_patient(p, me, db)"),
])


# medical_certificates.py — add tenant_scope_ids import
apply(API / "medical_certificates.py", [
    ("block_superadmin_phi, assert_own_tenant",
     "block_superadmin_phi, assert_own_tenant, tenant_scope_ids"),
])


# appointments.py — staff list scope chain-aware
apply(API / "appointments.py", [
    ("Appointment.tenant_id == user.tenant_id",
     "Appointment.tenant_id.in_(tenant_scope_ids(user, db)))"),
])


# inventory.py — chain-aware item lookups
apply(API / "inventory.py", [
    ("InventoryItem.tenant_id == user.tenant_id",
     "InventoryItem.tenant_id.in_(tenant_scope_ids(user, db)))"),
])


# patient_documents.py — chain-aware staff branching
apply(API / "patient_documents.py", [
    ("Patient.tenant_id == user.tenant_id",
     "Patient.tenant_id.in_(tenant_scope_ids(user, db)))"),
])


# staff.py — assert_own_tenant with db
apply(API / "staff.py", [
    ("assert_own_tenant(me, u.tenant_id)",
     "assert_own_tenant(me, u.tenant_id, db)"),
])


# Global sanitisation: stray double commas and combining accents across app sources
for p in (ROOT / "app").rglob("*.py"):
    s = p.read_text(encoding="utf-8")
    s2 = s.replace(",,", ",").replace("\u0302", "")
    if s2 != s:
        p.write_text(s2, encoding="utf-8")
        print(f"  sanitised {p.name}")


print("done")
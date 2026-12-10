# -*- coding: utf-8 -*-
"""One-shot stabiliser (run once, then delete):
1) fixes the two syntax blockers (auth.py stray parenthetical, webhooks.py timestampand)
2) completes the chain-aware v6 tenant scoping (staff/doctors assert_own_tenant db arg,
   patients _guard_patient(db), medical_certificates tenant_scope_ids import,
   appointments/inventory/patient_documents network-scope filters).
Every replacement asserts its exact expected match count before writing.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / "app" / "api" / "v1" / "endpoints"
DEPS = ROOT / "app" / "api" / "v1" / "dependencies"


def apply(path: Path, pairs):
    raw = path.read_text(encoding="utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    s = raw
    for old, new, expected in pairs:
        old = old.replace("\n", nl)
        new = new.replace("\n", nl)
        n = s.count(old)
        assert n == expected, f"{path.name}: expected {expected} match(es) for {old[:60]!r}..., found {n}"
        s = s.replace(old, new)
    if s != raw:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(s)
        print(f"  fixed {path.name}")
    else:
        print(f"  no-op {path.name}")


# 1) auth.py — comment the stray parenthetical continuation (syntax blocker)
apply(DEPS / "auth.py", [
    ("    (protects against tenant reassignments after login; superadmin tokens carry no tid)\n",
     "    # (protects against tenant reassignments after login; superadmin tokens carry no tid)\n",
     1),
])

# 2) webhooks.py — missing space in header check (syntax blocker)
apply(API / "webhooks.py", [
    ("tx_id and timestampand sig", "tx_id and timestamp and sig", 1),
])

# 3) staff.py — assert_own_tenant now requires db (3 call sites)
apply(API / "staff.py", [
    ("assert_own_tenant(me, u.tenant_id)\n", "assert_own_tenant(me, u.tenant_id, db)\n", 3),
])

# 4) doctors.py — two remaining 2-arg assert_own_tenant calls
apply(API / "doctors.py", [
    ("assert_own_tenant(me, doc.tenant_id)\n", "assert_own_tenant(me, doc.tenant_id, db)\n", 2),
])

# 5) patients.py — chain-aware guard + db at call sites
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
        "        if p.tenant_id and user.tenant_id and p.tenant_id != user.tenant_id:\n"
        '            raise HTTPException(403, "Access denied: patient belongs to a different clinic")\n',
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
        1,
    ),
    ("_guard_patient(p, me)\n", "_guard_patient(p, me, db)\n", 3),
])

# 6) medical_certificates.py — tenant_scope_ids is used but was not imported
apply(API / "medical_certificates.py", [
    ("from app.core.tenant_guard import block_superadmin_phi, assert_own_tenant\n",
     "from app.core.tenant_guard import block_superadmin_phi, assert_own_tenant, tenant_scope_ids\n",
     1),
])

# 7) appointments.py — staff list scoped to clinic chain
apply(API / "appointments.py", [
    ("q = q.filter(Appointment.tenant_id == user.tenant_id)\n",
     "q = q.filter(Appointment.tenant_id.in_(tenant_scope_ids(user, db)))\n", 1),
])

# 8) inventory.py — item lookups scoped to clinic chain (4 sites)
apply(API / "inventory.py", [
    ("InventoryItem.tenant_id == user.tenant_id",
     "InventoryItem.tenant_id.in_(tenant_scope_ids(user, db))", 4),
])

# 9) patient_documents.py — staff patient lookup scoped to clinic chain (2 sites)
apply(API / "patient_documents.py", [
    ("Patient.tenant_id == user.tenant_id",
     "Patient.tenant_id.in_(tenant_scope_ids(user, db))", 2),
])

print("stabilise done")

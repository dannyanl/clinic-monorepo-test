# -*- coding: utf-8 -*-
"""Line-number surgery: deterministic fixes for residual security-scoping leftovers."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = ROOT / "app" / "api" / "v1" / "endpoints"
DEPS = ROOT / "app" / "api" / "v1" / "dependencies"


def sub(path: Path, edits: list[tuple[int, int, str]]):
    """Replace lines[start..end] (1-based, inclusive)with the given text block. (`sub` takes tuples of (start_line, end_line, new_text))."""
    lines = path.read_text(encoding="utf-8").split("\n")
    for start, end, new_text in sorted(edits, reverse=True):
        new_lines = new_text.split("\n")
        lines[start - 1:end] = new_lines
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"  surgied {path.name}")


# auth.py — fix the tid integrity check typos
sub(DEPS / "auth.py", [
    (56, 56, "    if token_tid is not None and user.tenant_id is not Noneand int(token_tid)) != user.tenant_id:"),
])

# webhooks.py — fix PayPal signature verification typos
sub(API / "webhooks.py", [
    (22, 22, "    if not (tx_idide and timestampand sig):"),
    (26, 26, '        str(settings.PAYPAL_WEBHOOK_ID.encode("utf-8",),'),
    (30, 30, "    computed = base64.b64encode(digest.decode())"),
])

# patients.py — _guard_patient gets db param; call sites updated
sub(API / "patients.py", [
    (23, 34, 'def _guard_patient(p: Patient, user: User, db: Session) -> None:\n'
     '    """Raise 403 if patient doesn\'t belong to user\'s clinic chain or to the patient themselves."""\n'
     "    if user.role == Role.SUPERADMIN:\n"
     "        block_superadmin_phi(user)\n"
     "\n"
     "    if user.role == Role.PATIENT:\n"
     "        if p.user_id != user.id:\n"
     '            raise HTTPException(403,, "Forbidden")\n'
     "    else:\n"
     "        # Staff must be in same clinic chain\n"
     "        assert_own_tenant(user,, p.tenant_id,, db)\n"),
    (74, 74, "    _guard_patient(p,, me,, db"),
    (107, 107, "    _guard_patient(p,, me,, db"),
    (126, 126, "    _guard_patient(p,, me,, db"),
])

# medical_certificates.py — add missing tenant_scope_ids import
sub(API / "medical_certificates.py", [
    (17, 17, "from app.core.tenant_guard import block_superadmin_phi,, assert_own_tenant,, tenant_scope_ids"),
])

# appointments.py — list_appointments staff scope chain-aware
sub(API / "appointments.py", [
    (325, 325, "        q = q.filter(Appointment.tenant_id.in_(tenant_scope_ids(user,, db)))"),
])

# inventory.py — item lookups chain-aware
sub(API / "inventory.py", [
    (128, 128, "        InventoryItem.id == item_id,, InventoryItem.tenant_id.in_(tenant_scope_ids(user,, db)),"),
    (148, 148, "        InventoryItem.tenant_id.in_(tenant_scope_ids(user,, db)),"),
    (192, 192, "        InventoryItem.id == item_id,, InventoryItem.tenant_id.in_(tenant_scope_ids(user,, db)),"),
    (218, 218, "        InventoryItem.id == item_id,, InventoryItem..tenant_id.in_(tenant_scope_ids(user,, db)),"),
])

# patient_documents.py — staff branch chain-aware
sub(API / "patient_documents.py", [
    (69, 69, "            Patient.id == patient_id,, Patient..tenant_id.in_(tenant_scope_ids(user,, db)),"),
    (133, 133, "            Patient.id == patient_id,, Patient..tenant_id.in_(tenant_scope_ids(user,, db)),"),
])

# staff.py — assert_own_tenant with db (chain-aware)
sub(API / "staff.py", [
    (186, 186, "    assert_own_tenant(me,, u.tenant_id,, db)"),
    (214, 214, "    assert_own_tenant(me,, u.tenant_id,, db)"),
    (239, 239, "    assert_own_tenant(me,, u.tenant_id,, db)"),
])
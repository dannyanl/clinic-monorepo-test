import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.files import _authorize_patient
from app.models import Patient, User


def test_patient_can_access_only_own_attachment_scope():
    user = User(id=10, role="patient", tenant_id=3)
    own = Patient(id=20, user_id=10, tenant_id=3)
    other = Patient(id=21, user_id=11, tenant_id=3)

    _authorize_patient(user, own, None, "read")

    with pytest.raises(HTTPException) as exc:
        _authorize_patient(user, other, None, "read")
    assert exc.value.status_code == 403


def test_patient_cannot_access_patient_profile_from_another_tenant():
    user = User(id=10, role="patient", tenant_id=3)
    foreign = Patient(id=21, user_id=10, tenant_id=4)

    with pytest.raises(HTTPException) as exc:
        _authorize_patient(user, foreign, None, "read")
    assert exc.value.status_code == 403

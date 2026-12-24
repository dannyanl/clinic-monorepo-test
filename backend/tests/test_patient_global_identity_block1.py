"""Patient global identity and clinic membership tests (Block 1)."""
from uuid import uuid4

from app.core.security import decode_token, hash_password
from app.database.database import SessionLocal
from app.models import Patient, PatientClinicMembership, Tenant, TenantNetwork, User


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _clinic_admin(db, slug):
    tenant = Tenant(
        slug=slug,
        name=f"Clinic {slug}",
        plan="starter",
        status="active",
    )
    db.add(tenant)
    db.flush()
    admin = User(
        email=f"admin-{slug}@example.com",
        full_name=f"Admin {slug}",
        hashed_password=hash_password("ClinicAdmin!123"),
        role="admin",
        tenant_id=tenant.id,
        is_active=True,
        email_verified=True,
    )
    db.add(admin)
    db.commit()
    return tenant, admin


def _login(client, email):
    response = client.post("/api/v1/auth/login", json={
        "email": email,
        "password": "ClinicAdmin!123",
    })
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_same_network_patient_identity_is_visible_in_every_network_clinic(client, admin_token):
    db = SessionLocal()
    try:
        owner_id = int(decode_token(admin_token)["sub"])
        owner = db.get(User, owner_id)
        home_tenant_id = owner.tenant_id
        home = db.get(Tenant, home_tenant_id)
        original_network_id = home.network_id
        network = TenantNetwork(name=f"Network {uuid4().hex[:8]}")
        db.add(network)
        db.flush()
        home.network_id = network.id
        sibling, sibling_admin = _clinic_admin(db, f"sibling-{uuid4().hex[:8]}")
        sibling.network_id = network.id
        db.commit()
        sibling_email = sibling_admin.email
        sibling_slug = sibling.slug
        sibling_id = sibling.id
        network_id = network.id
    finally:
        db.close()

    patient_email = f"shared-{uuid4().hex[:8]}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email,
        "full_name": "Shared Network Patient",
        "password": "PatientPass!123",
        "dni": "IDENTITY-SECRET",
        "identity_country_code": "CU",
        "allergies": "Clinical allergy must remain private",
        "notes": "Private clinical note",
    })
    assert created.status_code == 201, created.text
    patient_id = created.json()["id"]

    db = SessionLocal()
    try:
        memberships = db.query(PatientClinicMembership).filter(
            PatientClinicMembership.patient_id == patient_id,
            PatientClinicMembership.status == "active",
        ).all()
        assert len(memberships) == 2
        assert {m.source for m in memberships} == {"home", "network"}
        patient = db.get(Patient, patient_id)
        assert patient.global_id
    finally:
        db.close()

    sibling_token = _login(client, sibling_email)
    listed = client.get(
        "/api/v1/patients/",
        headers={**_auth(sibling_token), "X-Tenant-Slug": sibling_slug},
    )
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["id"] == patient_id)
    assert row["full_name"] == "Shared Network Patient"
    assert row["email"] == patient_email
    assert row["dni"] is None
    assert row["identity_country_code"] is None
    assert row["allergies"] is None
    assert row["notes"] is None

    # Restore the shared bootstrap tenant so this test cannot affect unrelated
    # test cases that use the session-scoped database.
    cleanup = SessionLocal()
    try:
        bootstrap = cleanup.get(Tenant, home_tenant_id)
        if bootstrap:
            bootstrap.network_id = original_network_id
        cleanup.query(PatientClinicMembership).filter(
            PatientClinicMembership.patient_id == patient_id,
            PatientClinicMembership.tenant_id == sibling_id,
        ).delete(synchronize_session=False)
        sibling_tenant = cleanup.get(Tenant, sibling_id)
        sibling_user = cleanup.query(User).filter(User.email == sibling_email).first()
        if sibling_user:
            cleanup.delete(sibling_user)
        if sibling_tenant:
            cleanup.delete(sibling_tenant)
        network_row = cleanup.get(TenantNetwork, network_id)
        if network_row:
            cleanup.delete(network_row)
        cleanup.commit()
    finally:
        cleanup.close()


def test_patient_can_opt_in_to_another_network_and_switch_active_clinic(client, admin_token):
    db = SessionLocal()
    try:
        external, external_admin = _clinic_admin(db, f"external-{uuid4().hex[:8]}")
        network = TenantNetwork(name=f"External Network {uuid4().hex[:8]}")
        db.add(network)
        db.flush()
        external.network_id = network.id
        sibling, sibling_admin = _clinic_admin(db, f"external-sibling-{uuid4().hex[:8]}")
        sibling.network_id = network.id
        db.commit()
        external_id = external.id
        external_email = external_admin.email
        external_slug = external.slug
        sibling_email = sibling_admin.email
        sibling_slug = sibling.slug
        sibling_id = sibling.id
    finally:
        db.close()

    patient_email = f"travelling-{uuid4().hex[:8]}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email,
        "full_name": "Travelling Patient",
        "password": "PatientPass!123",
        "allergies": "Home clinic only",
    })
    assert created.status_code == 201, created.text
    patient_id = created.json()["id"]

    login = client.post("/api/v1/auth/login", json={
        "email": patient_email,
        "password": "PatientPass!123",
    })
    assert login.status_code == 200, login.text
    patient_token = login.json()["access_token"]
    home_profile = client.get("/api/v1/patients/me", headers=_auth(patient_token))
    assert home_profile.status_code == 200, home_profile.text
    assert home_profile.json()["allergies"] == "Home clinic only"

    linked = client.post(
        f"/api/v1/patients/me/clinics/{external_id}",
        headers=_auth(patient_token),
        json={"current_password": "PatientPass!123"},
    )
    assert linked.status_code == 201, linked.text
    assert linked.json()["source"] == "patient_opt_in"

    switched = client.post(
        f"/api/v1/patients/me/clinics/{external_id}/activate",
        headers=_auth(patient_token),
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["active_tenant_id"] == external_id

    new_patient_token = switched.json()["access_token"]
    refreshed = client.post("/api/v1/auth/refresh", json={
        "refresh_token": switched.json()["refresh_token"],
    })
    assert refreshed.status_code == 200, refreshed.text
    new_patient_token = refreshed.json()["access_token"]
    clinics = client.get("/api/v1/patients/me/clinics", headers=_auth(new_patient_token))
    assert clinics.status_code == 200, clinics.text
    active = next(item for item in clinics.json() if item["tenant_id"] == external_id)
    assert active["is_active"] is True
    assert any(item["tenant_id"] == sibling_id for item in clinics.json())

    me = client.get("/api/v1/patients/me", headers=_auth(new_patient_token))
    assert me.status_code == 200, me.text
    assert me.json()["full_name"] == "Travelling Patient"
    assert me.json()["allergies"] is None
    assert me.json()["notes"] is None

    by_id = client.get(f"/api/v1/patients/{patient_id}", headers=_auth(new_patient_token))
    assert by_id.status_code == 200, by_id.text
    assert by_id.json()["allergies"] is None
    assert by_id.json()["notes"] is None
    assert by_id.json()["dni"] is None
    assert by_id.json()["identity_country_code"] is None

    patched = client.patch(
        f"/api/v1/patients/{patient_id}",
        headers=_auth(new_patient_token),
        json={"full_name": "Travelling Patient Updated"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["full_name"] == "Travelling Patient Updated"
    assert patched.json()["allergies"] is None
    assert patched.json()["notes"] is None
    assert patched.json()["dni"] is None
    assert patched.json()["identity_country_code"] is None

    external_token = _login(client, external_email)
    listed = client.get(
        "/api/v1/patients/",
        headers={**_auth(external_token), "X-Tenant-Slug": external_slug},
    )
    assert listed.status_code == 200, listed.text
    row = next(item for item in listed.json() if item["email"] == patient_email)
    assert row["allergies"] is None

    sibling_token = _login(client, sibling_email)
    sibling_list = client.get(
        "/api/v1/patients/",
        headers={**_auth(sibling_token), "X-Tenant-Slug": sibling_slug},
    )
    assert sibling_list.status_code == 200, sibling_list.text
    assert any(item["email"] == patient_email for item in sibling_list.json())


def test_patient_cannot_link_external_clinic_without_password_confirmation(client, admin_token):
    patient_email = f"no-consent-{uuid4().hex[:8]}@example.com"
    created = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": patient_email,
        "full_name": "No Consent Patient",
        "password": "PatientPass!123",
    })
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/auth/login", json={
        "email": patient_email,
        "password": "PatientPass!123",
    })
    assert login.status_code == 200, login.text

    db = SessionLocal()
    try:
        target, _ = _clinic_admin(db, f"no-consent-{uuid4().hex[:8]}")
        target_id = target.id
    finally:
        db.close()

    response = client.post(
        f"/api/v1/patients/me/clinics/{target_id}",
        headers=_auth(login.json()["access_token"]),
        json={"current_password": "WrongPassword!123"},
    )
    assert response.status_code == 401


def test_country_scoped_identity_prevents_second_patient_account(client, admin_token):
    identity = f"ID-{uuid4().hex[:10]}"
    first = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": f"identity-a-{uuid4().hex[:8]}@example.com",
        "full_name": "Identity Candidate",
        "password": "PatientPass!123",
        "dni": identity,
        "identity_country_code": "CU",
    })
    assert first.status_code == 201, first.text

    duplicate = client.post("/api/v1/patients/", headers=_auth(admin_token), json={
        "email": f"identity-b-{uuid4().hex[:8]}@example.com",
        "full_name": "Possible Duplicate",
        "password": "PatientPass!123",
        "dni": identity.lower(),
        "identity_country_code": "cu",
    })
    assert duplicate.status_code == 409, duplicate.text

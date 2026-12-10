from app.core.security import hash_password, verify_password


def test_admin_login(client, admin_token):
    assert admin_token


def test_long_password_hash_and_verify():
    password = "a" * 100
    hashed = hash_password(password)
    assert verify_password(password, hashed)


def test_register_and_login(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "newuser@clinic.app",
        "password": "Strong123!",
        "full_name": "New User",
    })
    assert r.status_code in (200, 201), r.text
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "newuser@clinic.app", "password": "Strong123!"},
    )
    assert r.status_code == 200, r.text
    assert "access_token" in r.json()


def test_login_wrong_password(client):
    import os
    r = client.post(
        "/api/v1/auth/login",
        json={"email": os.environ["FIRST_ADMIN_EMAIL"], "password": "WrongPass123!"},
    )
    assert r.status_code in (401, 403)


def test_new_login_invalidates_previous_session(client):
    """Single-session-per-account: logging in again must invalidate the
    previous access + refresh tokens (old device is logged out)."""
    email = "single-session@clinic.app"
    password = "Strong123!"
    r = client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": "Single Session",
    })
    assert r.status_code in (200, 201), r.text

    first = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert first.status_code == 200, first.text
    first_access = first.json()["access_token"]
    first_refresh = first.json()["refresh_token"]

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first_access}"})
    assert me.status_code == 200

    second = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert second.status_code == 200, second.text

    old_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {first_access}"})
    assert old_me.status_code == 401, "old access token must be invalid after re-login"

    stale_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert stale_refresh.status_code == 401, "old refresh token must be invalid after re-login"

    new_refresh = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second.json()["refresh_token"]},
    )
    assert new_refresh.status_code == 200, new_refresh.text
    new_me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_refresh.json()['access_token']}"},
    )
    assert new_me.status_code == 200

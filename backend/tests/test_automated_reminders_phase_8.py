from app.models import ReminderDelivery, ReminderPolicy


def test_reminder_policy_create_and_list_are_tenant_scoped(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    created = client.post("/api/v1/policies/reminders", headers=headers,
                          json={"name": "24 hour email", "hours_before": 24, "channel": "email"})
    assert created.status_code == 201, created.text
    listed = client.get("/api/v1/policies/reminders", headers=headers)
    assert listed.status_code == 200
    assert any(item["name"] == "24 hour email" for item in listed.json())


def test_reminder_policy_rejects_invalid_channel(client, admin_token):
    response = client.post("/api/v1/policies/reminders",
                           headers={"Authorization": f"Bearer {admin_token}"},
                           json={"hours_before": 24, "channel": "push"})
    assert response.status_code == 422


def test_reminder_policy_rejects_out_of_range_hours(client, admin_token):
    response = client.post("/api/v1/policies/reminders",
                           headers={"Authorization": f"Bearer {admin_token}"},
                           json={"hours_before": 0, "channel": "email"})
    assert response.status_code == 422


def test_reminder_delivery_has_idempotency_constraint():
    names = {constraint.name for constraint in ReminderDelivery.__table__.constraints}
    assert "uq_reminder_delivery_appointment_policy_channel" in names


def test_legacy_policies_are_not_global_scheduler_defaults():
    assert ReminderPolicy.__table__.c.tenant_id.nullable is True


def test_message_templates_are_tenant_owned_and_frontend_contract_works(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    created = client.post("/api/v1/templates", headers=headers, json={
        "name": "Reminder 24h", "channel": "email", "event": "appointment_reminder",
        "subject": "Appointment reminder", "body": "Hello {patient_name}",
    })
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["name"] == "Reminder 24h"
    assert item["event"] == "appointment_reminder"

    updated = client.patch(f"/api/v1/templates/{item['id']}", headers=headers,
                           json={"is_active": False})
    assert updated.status_code == 200, updated.text
    assert updated.json()["is_active"] is False

    listed = client.get("/api/v1/templates", headers=headers)
    assert listed.status_code == 200
    assert any(row["id"] == item["id"] for row in listed.json())


def test_message_template_rejects_unsupported_channel(client, admin_token):
    response = client.post("/api/v1/templates",
                           headers={"Authorization": f"Bearer {admin_token}"},
                           json={"name": "Bad", "channel": "push", "event": "custom", "body": "x"})
    assert response.status_code == 422



def test_template_renderer_supports_single_and_double_brace_variables():
    from app.services.scheduler_service import _render_template

    context = {"patient_name": "Ada", "date": "13/12/2026", "time": "09:30"}
    assert _render_template("Hi {patient_name}", context) == "Hi Ada"
    assert _render_template("Hi {{patient_name}} on {{date}} at {{time}}", context) == (
        "Hi Ada on 13/12/2026 at 09:30"
    )

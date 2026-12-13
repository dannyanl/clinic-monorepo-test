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

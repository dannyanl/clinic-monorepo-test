"""Regression tests for report response contracts and date validation."""

def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_report_endpoints_match_aggregate_contracts(client, admin_token):
    headers = _headers(admin_token)
    params = {"date_from": "2026-01-01", "date_to": "2026-01-02"}

    occupancy = client.get("/api/v1/reports/occupancy", params=params, headers=headers)
    cancellations = client.get("/api/v1/reports/cancellations", params=params, headers=headers)
    revenue = client.get("/api/v1/reports/revenue", params=params, headers=headers)

    assert occupancy.status_code == 200, occupancy.text
    assert isinstance(occupancy.json(), list)
    assert cancellations.status_code == 200, cancellations.text
    assert cancellations.json() == {
        "period_start": "2026-01-01",
        "period_end": "2026-01-02",
        "total": 0,
        "cancelled": 0,
        "no_show": 0,
        "cancellation_rate": 0.0,
    }
    assert revenue.status_code == 200, revenue.text
    assert revenue.json() == {
        "period_start": "2026-01-01",
        "period_end": "2026-01-02",
        "total_revenue": "0",
        "by_doctor": {},
    }


def test_report_endpoints_reject_reversed_dates(client, admin_token):
    headers = _headers(admin_token)
    params = {"date_from": "2026-01-03", "date_to": "2026-01-01"}

    for endpoint in ("occupancy", "cancellations", "revenue"):
        response = client.get(f"/api/v1/reports/{endpoint}", params=params, headers=headers)
        assert response.status_code == 422, (endpoint, response.text)


def test_report_endpoints_limit_date_range(client, admin_token):
    headers = _headers(admin_token)
    params = {"date_from": "2025-01-01", "date_to": "2026-01-02"}

    for endpoint in ("occupancy", "cancellations", "revenue"):
        response = client.get(f"/api/v1/reports/{endpoint}", params=params, headers=headers)
        assert response.status_code == 422, (endpoint, response.text)


def test_executive_analytics_returns_aggregates_and_comparison(client, admin_token):
    response = client.get(
        "/api/v1/reports/executive",
        params={"date_from": "2026-01-01", "date_to": "2026-01-07"},
        headers=_headers(admin_token),
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["current"]["appointments"] == 0
    assert payload["current"]["unique_patients"] == 0
    assert payload["current"]["billed_by_currency"] == {}
    assert payload["previous"]["appointments"] == 0
    assert payload["appointment_change_pct"] == 0.0
    assert len(payload["trend"]) == 7
    assert payload["insights"] == []


def test_executive_analytics_rejects_reversed_dates(client, admin_token):
    response = client.get(
        "/api/v1/reports/executive",
        params={"date_from": "2026-01-08", "date_to": "2026-01-01"},
        headers=_headers(admin_token),
    )
    assert response.status_code == 422


def test_executive_analytics_is_admin_only(client, receptionist_token):
    response = client.get(
        "/api/v1/reports/executive",
        params={"date_from": "2026-01-01", "date_to": "2026-01-07"},
        headers=_headers(receptionist_token),
    )
    assert response.status_code == 403, response.text

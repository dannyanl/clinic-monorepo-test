from datetime import datetime, timezone


def _to_ical_datetime(value) -> str:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def doctor_calendar(doctor_name: str, appointments: list[dict]) -> str:
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Clinic App//Calendar//EN",
        "CALSCALE:GREGORIAN",
    ]

    for idx, a in enumerate(appointments, start=1):
        summary = f"Turno: {a.get('patient_name', 'Paciente')}"
        description = (a.get("reason") or "").replace("\n", " ")
        telemedicine_url = a.get("telemedicine_url") or ""
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{doctor_name.lower().replace(' ', '-')}-{idx}-{_to_ical_datetime(a['starts_at'])}@clinicapp",
            "DTSTAMP:" + _to_ical_datetime(datetime.now(timezone.utc)),
            "DTSTART:" + _to_ical_datetime(a["starts_at"]),
            "DTEND:" + _to_ical_datetime(a["ends_at"]),
            "SUMMARY:" + summary,
            "DESCRIPTION:" + description,
            "URL:" + telemedicine_url,
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)

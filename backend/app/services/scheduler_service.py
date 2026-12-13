import asyncio
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.config.settings import settings
from app.core.logging import log
from app.core.security import new_random_token
from app.database.database import SessionLocal, engine
from app.models import (Appointment, AppointmentStatus, Doctor, NoShowEvent, Patient,
                        MessageTemplate, ReminderDelivery, ReminderPolicy, SurveyResponse, Tenant)
from app.services import signed_links
from app.services.notification_service import send_appointment_reminder_with_links, send_email, send_sms
from app.services.whatsapp_service import send_whatsapp

scheduler = BackgroundScheduler()
_loop: asyncio.AbstractEventLoop | None = None
_REMINDER_LOCK_ID = 731904821
_NO_SHOW_LOCK_ID = 731904822
_SURVEY_LOCK_ID = 731904823


def _get_loop() -> asyncio.AbstractEventLoop:
    global _loop
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
    return _loop


def _run_async(coro):
    return _get_loop().run_until_complete(coro)


def _local_time(value: datetime, timezone_name: str) -> str:
    try:
        tz = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("UTC")
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(tz).strftime("%d/%m/%Y %H:%M")


def _acquire_job_lock(connection, lock_id: int) -> bool:
    if connection.dialect.name != "postgresql":
        return True
    return bool(connection.execute(text("SELECT pg_try_advisory_lock(:lock_id)"),
                                   {"lock_id": lock_id}).scalar())


def _release_job_lock(connection, lock_id: int) -> None:
    if connection.dialect.name == "postgresql":
        connection.execute(text("SELECT pg_advisory_unlock(:lock_id)"), {"lock_id": lock_id})
        connection.commit()


def _render_template(value: str | None, context: dict[str, str]) -> str:
    if not value:
        return ""
    # Accept both {variable} and {{variable}} syntax used by existing templates/UI.
    return re.sub(r"\{\{?([a-z_]+)\}\}?", lambda match: context.get(match.group(1), ""), value)


def _deliver(channel: str, appointment: Appointment, when: str,
             confirm_url: str, cancel_url: str, template: MessageTemplate | None = None,
             clinic_name: str = "") -> bool:
    patient_user = appointment.patient.user if appointment.patient else None
    doctor_user = appointment.doctor.user if appointment.doctor else None
    if not patient_user or not doctor_user or not patient_user.is_active or patient_user.is_blocked:
        return False
    context = {
        "patient_name": patient_user.full_name or "",
        "doctor_name": doctor_user.full_name or "",
        "when": when,
        "date": when.split(" ", 1)[0],
        "time": when.split(" ", 1)[1] if " " in when else "",
        "confirm_url": confirm_url,
        "cancel_url": cancel_url,
        "clinic_name": clinic_name,
    }
    if template:
        body = _render_template(template.body, context)
        subject = _render_template(template.subject, context) or "Appointment reminder"
        if channel == "email":
            return bool(_run_async(send_email(patient_user.email, subject, body, user_id=patient_user.id))) if patient_user.email else False
        recipient = appointment.patient.phone_e164 or patient_user.phone
        if not recipient:
            return False
        if channel == "sms":
            return bool(_run_async(send_sms(recipient, body, user_id=patient_user.id)))
        if channel == "whatsapp":
            return bool(_run_async(send_whatsapp(recipient, body, user_id=patient_user.id)))
    if channel == "email":
        if not patient_user.email:
            return False
        return bool(_run_async(send_appointment_reminder_with_links(
            patient_user.email, patient_user.full_name, doctor_user.full_name,
            when, confirm_url, cancel_url, user_id=patient_user.id,
            lang=(appointment.patient.preferred_lang or settings.DEFAULT_LANG))))
    recipient = appointment.patient.phone_e164 or patient_user.phone
    if not recipient:
        return False
    message = f"Appointment reminder: {doctor_user.full_name}, {when}."
    if channel == "sms":
        return bool(_run_async(send_sms(recipient, message, user_id=patient_user.id)))
    if channel == "whatsapp":
        return bool(_run_async(send_whatsapp(recipient, message, user_id=patient_user.id)))
    return False


def reminders_job() -> None:
    db: Session = SessionLocal()
    lock_connection = engine.connect()
    locked = False
    try:
        locked = _acquire_job_lock(lock_connection, _REMINDER_LOCK_ID)
        if not locked:
            log.info("reminders_skipped_lock_held")
            return
        policies = (db.query(ReminderPolicy, Tenant)
                    .join(Tenant, Tenant.id == ReminderPolicy.tenant_id)
                    .filter(ReminderPolicy.enabled.is_(True), Tenant.status == "active")
                    .order_by(ReminderPolicy.tenant_id, ReminderPolicy.id).all())
        now = datetime.now(timezone.utc)
        for policy, tenant in policies:
            lower = now + timedelta(hours=policy.hours_before) - timedelta(minutes=15)
            upper = now + timedelta(hours=policy.hours_before)
            channels = [c.strip() for c in policy.channels.split(",") if c.strip()]
            appointments = (db.query(Appointment)
                .options(joinedload(Appointment.doctor).joinedload(Doctor.user),
                         joinedload(Appointment.patient).joinedload(Patient.user))
                .filter(Appointment.tenant_id == tenant.id,
                        Appointment.starts_at > lower, Appointment.starts_at <= upper,
                        Appointment.deleted_at.is_(None),
                        Appointment.status.in_([AppointmentStatus.PENDING.value,
                                                 AppointmentStatus.CONFIRMED.value])).all())
            for appointment in appointments:
                when = _local_time(appointment.starts_at, tenant.timezone or "UTC")
                confirm = signed_links.make({"appt_id": appointment.id}, salt="appt.confirm")
                cancel = signed_links.make({"appt_id": appointment.id}, salt="appt.cancel")
                confirm_url = f"{settings.PUBLIC_FRONTEND_URL}/api/v1/links/appointment/{quote(confirm)}/confirm"
                cancel_url = f"{settings.PUBLIC_FRONTEND_URL}/api/v1/links/appointment/{quote(cancel)}/cancel"
                for channel in channels:
                    if channel not in {"email", "sms", "whatsapp"}:
                        continue
                    locale = ((appointment.patient.preferred_lang if appointment.patient else None)
                      or tenant.default_lang or settings.DEFAULT_LANG).split("-", 1)[0].lower()
                    template = (db.query(MessageTemplate)
                        .filter(MessageTemplate.tenant_id == tenant.id,
                                MessageTemplate.event == "appointment_reminder",
                                MessageTemplate.channel == channel,
                                MessageTemplate.locale == locale,
                                MessageTemplate.is_active.is_(True))
                        .order_by(MessageTemplate.id.desc()).first())
                    delivery = (db.query(ReminderDelivery)
                        .filter(ReminderDelivery.appointment_id == appointment.id,
                                ReminderDelivery.policy_id == policy.id,
                                ReminderDelivery.channel == channel).first())
                    if delivery and delivery.status == "sent":
                        continue
                    if delivery is None:
                        delivery = ReminderDelivery(tenant_id=tenant.id, appointment_id=appointment.id,
                                                    policy_id=policy.id, channel=channel, status="pending")
                        db.add(delivery)
                        db.flush()
                    delivery.attempted_at = datetime.now(timezone.utc)
                    try:
                        sent = _deliver(channel, appointment, when, confirm_url, cancel_url, template, tenant.name)
                        delivery.status = "sent" if sent else "failed"
                        delivery.sent_at = datetime.now(timezone.utc) if sent else None
                        delivery.error = None if sent else "Provider did not accept delivery"
                    except Exception as exc:
                        delivery.status = "failed"
                        delivery.error = str(exc)[:500]
                        log.exception("reminder_delivery_failed", appointment_id=appointment.id,
                                      policy_id=policy.id, channel=channel)
                    db.commit()
    except Exception:
        db.rollback()
        log.exception("reminders_job_failed")
    finally:
        if locked:
            try:
                _release_job_lock(lock_connection, _REMINDER_LOCK_ID)
            except Exception:
                log.exception("reminders_lock_release_failed")
        db.close()
        lock_connection.close()


def no_show_job() -> None:
    db: Session = SessionLocal()
    lock_connection = engine.connect()
    locked = False
    try:
        locked = _acquire_job_lock(lock_connection, _NO_SHOW_LOCK_ID)
        if not locked:
            return
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=settings.NO_SHOW_GRACE_MINUTES)
        items = db.query(Appointment).filter(
            Appointment.starts_at <= cutoff,
            Appointment.status.in_([AppointmentStatus.PENDING.value, AppointmentStatus.CONFIRMED.value]),
            Appointment.deleted_at.is_(None),
        ).all()
        for appointment in items:
            appointment.status = AppointmentStatus.NO_SHOW.value
            db.add(NoShowEvent(appointment_id=appointment.id, patient_id=appointment.patient_id,
                               fee_charged=settings.NO_SHOW_FEE))
        db.commit()
    except Exception:
        db.rollback()
        log.exception("no_show_job_failed")
    finally:
        if locked:
            _release_job_lock(lock_connection, _NO_SHOW_LOCK_ID)
        db.close()
        lock_connection.close()


def survey_dispatch_job() -> None:
    db: Session = SessionLocal()
    lock_connection = engine.connect()
    locked = False
    try:
        locked = _acquire_job_lock(lock_connection, _SURVEY_LOCK_ID)
        if not locked:
            return
        items = db.query(Appointment).outerjoin(SurveyResponse).filter(
            Appointment.status == AppointmentStatus.COMPLETED.value,
            SurveyResponse.id.is_(None), Appointment.deleted_at.is_(None),
        ).limit(50).all()
        for appointment in items:
            db.add(SurveyResponse(appointment_id=appointment.id, patient_id=appointment.patient_id,
                                  token=new_random_token(), sent_at=datetime.now(timezone.utc)))
        db.commit()
    except Exception:
        db.rollback()
        log.exception("survey_dispatch_job_failed")
    finally:
        if locked:
            _release_job_lock(lock_connection, _SURVEY_LOCK_ID)
        db.close()
        lock_connection.close()


def start_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(reminders_job, IntervalTrigger(minutes=15), id="reminders",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(no_show_job, IntervalTrigger(minutes=10), id="no_show",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.add_job(survey_dispatch_job, IntervalTrigger(hours=1), id="surveys",
                      replace_existing=True, max_instances=1, coalesce=True)
    scheduler.start()
    log.info("scheduler_started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)

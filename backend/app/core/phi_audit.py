import logging
from typing import Optional

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import PHIAccessLog

logger = logging.getLogger(__name__)


class AuditPersistenceError(RuntimeError):
    """Raised when an audit event cannot be durably committed."""


def _rollback_after_failure(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        logger.exception("audit_rollback_failed")


def log_phi(
    db: Session, *, user_id: Optional[int], patient_id: Optional[int], action: str,
    resource: str, resource_id: Optional[int] = None,
    purpose: Optional[str] = None, request: Optional[Request] = None,
    tenant_id: Optional[int] = None,
) -> None:
    """Commit one PHI audit event; never leave a failed transaction attached to the session."""
    try:
        db.add(PHIAccessLog(
            tenant_id=tenant_id, user_id=user_id, patient_id=patient_id,
            action=action, resource=resource, resource_id=resource_id,
            purpose=purpose,
            ip=(request.client.host if request and request.client else None),
            user_agent=(request.headers.get("user-agent") if request else None),
        ))
        db.commit()
    except Exception as exc:
        _rollback_after_failure(db)
        logger.exception(
            "phi_audit_persistence_failed",
            extra={"audit_action": action, "audit_resource": resource},
        )
        raise AuditPersistenceError("Unable to persist PHI audit event") from exc


def log_phi_batch(
    db: Session, *, user_id: Optional[int], accesses: list[dict],
    action: str, resource: str, request: Optional[Request] = None,
) -> None:
    """Write a group of PHI access events atomically."""
    if not accesses:
        return
    ip = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    try:
        db.add_all([
            PHIAccessLog(
                tenant_id=entry.get("tenant_id"), user_id=user_id,
                patient_id=entry["patient_id"], action=action,
                resource=resource, resource_id=entry.get("resource_id"),
                ip=ip, user_agent=user_agent,
            )
            for entry in accesses
        ])
        db.commit()
    except Exception as exc:
        _rollback_after_failure(db)
        logger.exception(
            "phi_audit_batch_persistence_failed",
            extra={"audit_action": action, "audit_resource": resource,
                   "audit_event_count": len(accesses)},
        )
        raise AuditPersistenceError("Unable to persist PHI audit batch") from exc

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import tenant_scope_ids
from app.database.database import get_db
from app.models import ActivityLog, User

router = APIRouter()


@router.get("/logs",
            dependencies=[Depends(require_permission("admin", "read",
                            Role.ADMIN, Role.SUPERADMIN))])
def list_logs(user: User = Depends(get_current_active_user),
              db: Session = Depends(get_db), limit: int = Query(100, le=500)):
    q = db.query(ActivityLog)
    if user.role == Role.SUPERADMIN:
        # Platform operators may inspect tenant administration events, not patient-linked audit entries.
        q = q.filter(ActivityLog.entity.in_({"tenant", "clinic_role", "tenant_network"}))
    else:
        ids = tenant_scope_ids(user, db)
        q = q.join(User, User.id == ActivityLog.user_id).filter(User.tenant_id.in_(ids))
    return (
        q.order_by(ActivityLog.created_at.desc())
        .limit(limit)
        .all()
    )

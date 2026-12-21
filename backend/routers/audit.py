import os

from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.auth import can_view_request, get_current_user, get_viewable, require_role
from backend.db import get_session
from backend.errors import ApiError
from backend.models import AuditLog, Notification, Request, User
from backend.serializers import ListParams, paginate, ser_request

router = APIRouter(prefix="/api", tags=["audit"])


def _rows(session: Session, logs: list[AuditLog]) -> list[dict]:
    names = {u.id: u.name for u in session.exec(select(User)).all()}
    return [log.model_dump() | {"actor": names.get(log.actor_id, "system")} for log in logs]


@router.get("/audit")
def audit(entity: str | None = None, entity_id: int | None = None, actor_id: int | None = None,
          action: str | None = None, request_id: int | None = None, params: ListParams = Depends(),
          user: User = Depends(require_role("hr")), session: Session = Depends(get_session)):
    stmt = select(AuditLog)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if request_id:
        stmt = stmt.where(AuditLog.request_id == request_id)
    rows = _rows(session, session.exec(stmt).all())
    if action:
        rows = [r for r in rows if action in r["action"]]
    return paginate(rows, params, ("action", "actor", "entity"), default_sort="-ts")


@router.get("/recruitments")
def recruitments(user: User = Depends(require_role("hr", "manager", "recruiter")), session: Session = Depends(get_session)):
    rows = [r for r in session.exec(select(Request)).all() if can_view_request(session, user, r)]
    return [ser_request(session, r) for r in sorted(rows, key=lambda r: r.id, reverse=True)]


@router.get("/recruitments/{rid}/timeline")
def recruitment_timeline(rid: int, user: User = Depends(require_role("hr", "manager", "recruiter")),
                         session: Session = Depends(get_session)):
    """Full history of one recruitment on one screen: request, posting versions, strategy, applications,
    interviews, evaluations, decisions, AI actions - who, what, when."""
    r = get_viewable(session, user, "request", session.get(Request, rid))
    logs = session.exec(select(AuditLog).where(AuditLog.request_id == rid).order_by(AuditLog.ts, AuditLog.id)).all()
    return {"request": ser_request(session, r), "events": _rows(session, logs)}


@router.get("/notifications")
def notifications(unread: bool = False, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread:
        stmt = stmt.where(Notification.read == False)  # noqa: E712
    rows = session.exec(stmt.order_by(Notification.ts.desc(), Notification.id.desc())).all()[:50]
    count = len(session.exec(select(Notification).where(Notification.user_id == user.id, Notification.read == False)).all())  # noqa: E712
    return {"unread": count, "items": [n.model_dump() for n in rows]}


@router.post("/notifications/{nid}/read")
def mark_read(nid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    n = session.get(Notification, nid)
    if not n or n.user_id != user.id:
        raise ApiError(404, "Notification not found", "not_found")
    n.read = True
    session.add(n)
    session.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    for n in session.exec(select(Notification).where(Notification.user_id == user.id, Notification.read == False)).all():  # noqa: E712
        n.read = True
        session.add(n)
    session.commit()
    return {"ok": True}


@router.post("/dev/reset")
def reset():
    """Demo reset (no auth so the login screen can use it). Disabled when DEV_MODE=0."""
    if os.getenv("DEV_MODE", "1") != "1":
        raise ApiError(403, "Reset disabled", "forbidden")
    from backend.seed import reset_and_seed
    return reset_and_seed()

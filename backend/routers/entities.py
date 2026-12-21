"""Generic transition endpoints: the frontend renders buttons from /actions, never hardcodes permissions."""
from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlmodel import Session, select

from backend.auth import get_current_user, get_viewable
from backend.db import get_session
from backend.models import Application, AuditLog, Interview, User
from backend.serializers import ser_application, ser_interview, ser_posting, ser_request
from backend.workflow import advance, available_actions, get_entity

router = APIRouter(prefix="/api/entities", tags=["workflow"])


def serialize(session: Session, etype: str, e, user: User) -> dict:
    if etype == "request":
        return ser_request(session, e)
    if etype == "posting":
        return ser_posting(session, e, full=True)
    if etype == "application":
        return ser_application(session, e, user, full=True)
    if etype == "interview":
        return ser_interview(session, e, user)
    return e.model_dump()


@router.get("/{etype}/{eid}/actions")
def actions(etype: str, eid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    e = get_viewable(session, user, etype, get_entity(session, etype, eid))
    return {"entity": etype, "id": eid, "status": e.status, "actions": available_actions(session, etype, e, user)}


@router.post("/{etype}/{eid}/actions/{action}")
def do_action(etype: str, eid: int, action: str, payload: dict[str, Any] = Body(default={}),
              user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    e = get_entity(session, etype, eid)
    out = advance(session, etype, e, action, user, payload)
    return serialize(session, etype, out, user)


CANDIDATE_EVENTS = {"application.received": "Application received", "application.shortlist": "Selected for interviews",
                    "application.reject": "Application not retained",
                    "application.evaluate": "Interviews completed", "application.send_to_hr": "Final review started",
                    "application.request_extra": "Additional interview needed", "application.decide": "Decision step"}


@router.get("/{etype}/{eid}/timeline")
def timeline(etype: str, eid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """History of one entity (status changes with author + date). Candidates get a sanitized view."""
    e = get_viewable(session, user, etype, get_entity(session, etype, eid))
    ids = [eid]
    rows = session.exec(select(AuditLog).where(AuditLog.entity == etype, AuditLog.entity_id.in_(ids))
                        .order_by(AuditLog.ts, AuditLog.id)).all()
    if etype == "application":
        iv_ids = [iv.id for iv in session.exec(select(Interview).where(Interview.application_id == eid)).all()]
        rows += session.exec(select(AuditLog).where(AuditLog.entity == "interview", AuditLog.entity_id.in_(iv_ids or [-1]))).all()
        rows = sorted(rows, key=lambda r: (r.ts, r.id))
    if user.role == "candidate":
        out = []
        for r in rows:
            label = CANDIDATE_EVENTS.get(r.action)
            if r.action == "application.decide" and isinstance(e, Application):
                if e.status != "DECIDED":
                    continue
                label = "Decision made"
            if r.action.startswith("interview."):
                label = {"interview.schedule": "Interview proposed", "interview.confirm": "You confirmed the interview",
                         "interview.request_alternative": "You asked for another date", "interview.reschedule": "Interview rescheduled",
                         "interview.cancel": "Interview cancelled", "interview.complete": "Interview held"}.get(r.action)
            if label:
                out.append({"ts": r.ts, "label": label, "status": r.payload.get("to")})
        return out
    names = {}
    out = []
    for r in rows:
        if r.actor_id not in names:
            u = session.get(User, r.actor_id) if r.actor_id else None
            names[r.actor_id] = u.name if u else "system"
        out.append({"ts": r.ts, "action": r.action, "actor": names[r.actor_id], "actor_role": r.actor_role,
                    "from": r.payload.get("from"), "to": r.payload.get("to"), "payload": r.payload})
    return out

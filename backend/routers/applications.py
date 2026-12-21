from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlmodel import Session

from backend.auth import get_current_user, get_viewable, scoped_applications
from backend.db import UPLOAD_DIR, get_session
from backend.errors import ApiError
from backend.models import Application, User
from backend.serializers import ListParams, paginate, ser_application
from backend.workflow import available_actions, log, request_id_of

router = APIRouter(prefix="/api/applications", tags=["applications"])


@router.get("")
def list_applications(posting_id: int | None = None, status: str | None = None, decision_state: str | None = None,
                      params: ListParams = Depends(), user: User = Depends(get_current_user),
                      session: Session = Depends(get_session)):
    rows = scoped_applications(session, user, posting_id)
    if status:
        rows = [a for a in rows if a.status in status.split(",")]
    items = [ser_application(session, a, user) for a in rows]
    if decision_state:
        items = [i for i in items if i["decision_state"] in decision_state.split(",")]
    return paginate(items, params, ("candidate.name", "posting.title", "status"), default_sort="id")


@router.get("/{aid}")
def detail(aid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    a = get_viewable(session, user, "application", session.get(Application, aid))
    return ser_application(session, a, user, full=user.role != "candidate") | \
        {"actions": available_actions(session, "application", a, user)}


@router.get("/{aid}/resume")
def resume_file(aid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    """Permission-checked on every call: /uploads is never served statically."""
    a = get_viewable(session, user, "application", session.get(Application, aid))
    path = (UPLOAD_DIR / Path(a.resume_path).name) if a.resume_path else None
    if not path or not path.is_file():
        raise ApiError(404, "No resume file", "not_found")
    log(session, user, "resume.download", "application", a.id, {}, request_id_of(session, "application", a))
    session.commit()
    return FileResponse(path, media_type="application/pdf", filename=path.name)

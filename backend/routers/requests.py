from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlmodel import Session, select

from backend.auth import can_view_request, get_current_user, get_viewable, require_role
from backend.db import get_session
from backend.models import Request, User
from backend.schemas import RequestIn
from backend.serializers import ListParams, paginate, ser_request
from backend.workflow import advance, available_actions, create_request

router = APIRouter(prefix="/api/requests", tags=["requests"])


@router.get("")
def list_requests(status: str | None = None, params: ListParams = Depends(),
                  user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    rows = [r for r in session.exec(select(Request)).all() if can_view_request(session, user, r)]
    if status:
        rows = [r for r in rows if r.status in status.split(",")]
    return paginate([ser_request(session, r) for r in rows], params, ("title", "location", "manager.name", "status"))


@router.post("", status_code=201)
def create(body: RequestIn, user: User = Depends(require_role("manager")), session: Session = Depends(get_session)):
    r = create_request(session, user, body.model_dump(exclude={"submit"}))
    if body.submit:
        r = advance(session, "request", r, "submit", user)
    return ser_request(session, r)


@router.get("/{rid}")
def detail(rid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    r = get_viewable(session, user, "request", session.get(Request, rid))
    return ser_request(session, r) | {"actions": available_actions(session, "request", r, user)}


@router.patch("/{rid}")
def edit(rid: int, body: dict[str, Any] = Body(...), user: User = Depends(require_role("manager")),
         session: Session = Depends(get_session)):
    r = get_viewable(session, user, "request", session.get(Request, rid))
    return ser_request(session, advance(session, "request", r, "edit", user, body))

from typing import Any

from fastapi import APIRouter, Body, Depends
from sqlmodel import Session, select

from backend.auth import can_view_posting, current_posting, get_current_user, get_viewable, require_role
from backend.db import get_session
from backend.errors import ApiError
from backend.models import JobPosting, SearchStrategy, User
from backend.schemas import PostingIn, StrategyIn
from backend.serializers import ListParams, paginate, ser_posting
from backend.workflow import advance, available_actions, create_posting, create_strategy

router = APIRouter(prefix="/api", tags=["postings"])


@router.get("/postings")
def list_postings(status: str | None = None, params: ListParams = Depends(),
                  user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    rows = session.exec(select(JobPosting).where(JobPosting.is_current == True)).all()  # noqa: E712
    rows = [p for p in rows if can_view_posting(session, user, p.root_id)]
    if status:
        rows = [p for p in rows if p.status in status.split(",")]
    return paginate([ser_posting(session, p) for p in rows], params, ("title", "status", "request.location"))


@router.post("/postings", status_code=201)
def create(body: PostingIn, user: User = Depends(require_role("recruiter")), session: Session = Depends(get_session)):
    p = create_posting(session, user, body.request_id, body.content, body.must_have, body.nice_to_have)
    return ser_posting(session, p, full=True)


@router.get("/postings/{pid}")
def detail(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    p = get_viewable(session, user, "posting", current_posting(session, pid))
    out = ser_posting(session, p, full=True) | {"actions": available_actions(session, "posting", p, user)}
    s = out.get("strategy")
    if s:
        out["strategy_actions"] = available_actions(session, "strategy", session.get(SearchStrategy, s["id"]), user)
    return out


@router.get("/postings/{pid}/versions")
def versions(pid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    get_viewable(session, user, "posting", current_posting(session, pid))
    rows = session.exec(select(JobPosting).where(JobPosting.root_id == pid).order_by(JobPosting.version)).all()
    return [r.model_dump() for r in rows]


@router.post("/postings/{pid}/versions", status_code=201)
def new_version(pid: int, body: dict[str, Any] = Body(...), user: User = Depends(require_role("recruiter")),
                session: Session = Depends(get_session)):
    """Edit = new version (never overwrite)."""
    p = get_viewable(session, user, "posting", current_posting(session, pid))
    return ser_posting(session, advance(session, "posting", p, "revise", user, body), full=True)


@router.get("/strategies")
def list_strategies(status: str | None = None, user: User = Depends(require_role("hr", "recruiter")),
                    session: Session = Depends(get_session)):
    rows = session.exec(select(SearchStrategy).order_by(SearchStrategy.id.desc())).all()
    rows = [s for s in rows if user.role == "hr" or can_view_posting(session, user, s.posting_id)]
    if status:
        rows = [s for s in rows if s.status in status.split(",")]
    out = []
    for s in rows:
        p = current_posting(session, s.posting_id)
        out.append(s.model_dump() | {"posting": {"id": s.posting_id, "title": p.title, "status": p.status, "version": p.version},
                                     "actions": available_actions(session, "strategy", s, user)})
    return out


@router.post("/strategies", status_code=201)
def propose(body: StrategyIn, user: User = Depends(require_role("recruiter")), session: Session = Depends(get_session)):
    s = create_strategy(session, user, body.posting_id, body.channels, body.note)
    return s.model_dump()


@router.get("/strategies/{sid}")
def strategy(sid: int, user: User = Depends(require_role("hr", "recruiter")), session: Session = Depends(get_session)):
    s = session.get(SearchStrategy, sid)
    if not s:
        raise ApiError(404, "Strategy not found", "not_found")
    get_viewable(session, user, "strategy", s)
    return s.model_dump() | {"actions": available_actions(session, "strategy", s, user)}

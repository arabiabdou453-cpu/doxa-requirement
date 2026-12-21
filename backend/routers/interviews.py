from fastapi import APIRouter, Depends
from sqlmodel import Session

from backend.auth import ACTIVE_IV, get_current_user, get_viewable, require_role, scoped_interviews
from backend.clock import now
from backend.db import get_session
from backend.errors import ApiError
from backend.models import Application, Interview, User
from backend.scheduling import availability
from backend.schemas import InterviewIn, WithdrawIn
from backend.serializers import ListParams, paginate, ser_interview
from backend.workflow import advance, available_actions, create_interview, rubric

router = APIRouter(prefix="/api", tags=["interviews"])


@router.get("/interviews")
def list_interviews(status: str | None = None, evaluator_id: int | None = None, application_id: int | None = None,
                    posting_id: int | None = None, upcoming: bool = False, params: ListParams = Depends(),
                    user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    rows = scoped_interviews(session, user)
    if status:
        rows = [iv for iv in rows if iv.status in status.split(",")]
    if evaluator_id:
        rows = [iv for iv in rows if iv.evaluator_id == evaluator_id]
    if application_id:
        rows = [iv for iv in rows if iv.application_id == application_id]
    if posting_id:
        rows = [iv for iv in rows if session.get(Application, iv.application_id).posting_id == posting_id]
    if upcoming:
        rows = [iv for iv in rows if iv.slot_start >= now()]
    return paginate([ser_interview(session, iv, user) for iv in rows], params,
                    ("candidate.name", "evaluator.name", "posting_title", "status"), default_sort="slot_start")


@router.post("/interviews", status_code=201)
def schedule(body: InterviewIn, user: User = Depends(require_role("internal_evaluator")),
             session: Session = Depends(get_session)):
    iv = create_interview(session, user, body.application_id, body.evaluator_id, body.slot_start, body.slot_end,
                          body.kind, body.skills)
    return ser_interview(session, iv, user)


@router.get("/interviews/{iid}")
def detail(iid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    iv = get_viewable(session, user, "interview", session.get(Interview, iid))
    out = ser_interview(session, iv, user) | {"actions": available_actions(session, "interview", iv, user)}
    if user.role != "candidate":
        out["rubric"] = rubric(session, iv)
    return out


@router.post("/interviews/withdraw")
def withdraw(body: WithdrawIn, user: User = Depends(require_role("external_evaluator")),
             session: Session = Depends(get_session)):
    """Evaluator withdraws from several interviews at once (e.g. emergency client visit)."""
    targets = [iv for iv in scoped_interviews(session, user) if iv.status in ACTIVE_IV and
               (iv.id in body.interview_ids or
                (body.posting_id and session.get(Application, iv.application_id).posting_id == body.posting_id))]
    if not targets:
        raise ApiError(404, "No upcoming interview to withdraw from", "not_found")
    done = [advance(session, "interview", iv, "withdraw", user, {"reason": body.reason}).id for iv in targets]
    return {"withdrawn": done}


@router.get("/availability")
def list_availability(evaluator_id: int | None = None,
                      user: User = Depends(require_role("internal_evaluator", "hr", "recruiter")),
                      session: Session = Depends(get_session)):
    return availability(session, evaluator_id)

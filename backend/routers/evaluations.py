from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.auth import current_posting, get_current_user, get_viewable, require_role
from backend.db import get_session
from backend.models import Application, Evaluation, Interview, User
from backend.schemas import EvaluationIn
from backend.serializers import ser_evaluation
from backend.workflow import rubric, submit_evaluation, submit_opinion

router = APIRouter(prefix="/api", tags=["evaluations"])


@router.get("/interviews/{iid}/rubric")
def interview_rubric(iid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    iv = get_viewable(session, user, "interview", session.get(Interview, iid))
    return rubric(session, iv) | {"assigned_skills": iv.skills}


@router.post("/interviews/{iid}/evaluation", status_code=201)
def evaluate(iid: int, body: EvaluationIn, user: User = Depends(require_role("external_evaluator")),
             session: Session = Depends(get_session)):
    return ser_evaluation(session, submit_evaluation(session, user, iid, body.criteria_scores, body.comment, body.overall))


@router.get("/applications/{aid}/rubric")
def application_rubric(aid: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    a = get_viewable(session, user, "application", session.get(Application, aid))
    return rubric(session, (a.posting_id, current_posting(session, a.posting_id).version))


@router.post("/applications/{aid}/opinion", status_code=201)
def opinion(aid: int, body: EvaluationIn, user: User = Depends(require_role("manager")),
            session: Session = Depends(get_session)):
    return ser_evaluation(session, submit_opinion(session, user, aid, body.criteria_scores, body.comment, body.overall))


@router.get("/applications/{aid}/evaluations")
def list_evaluations(aid: int, user: User = Depends(require_role("hr", "manager", "recruiter", "internal_evaluator", "external_evaluator")),
                     session: Session = Depends(get_session)):
    a = get_viewable(session, user, "application", session.get(Application, aid))
    rows = session.exec(select(Evaluation).where(Evaluation.application_id == a.id).order_by(Evaluation.created_at)).all()
    if user.role == "external_evaluator":  # operational evaluators only see their own rubric
        rows = [e for e in rows if e.evaluator_id == user.id]
    return [ser_evaluation(session, e) for e in rows]

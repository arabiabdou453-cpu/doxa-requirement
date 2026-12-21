from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from backend.ai import llm
from backend.ai.tools import compare_evaluations
from backend.auth import get_viewable, require_role
from backend.db import get_session
from backend.models import Application, Decision, User
from backend.serializers import ser_application
from backend.workflow import decision_state

router = APIRouter(prefix="/api/applications", tags=["decisions"])


@router.get("/{aid}/decisions")
def decisions(aid: int, user: User = Depends(require_role("hr", "manager", "recruiter")),
              session: Session = Depends(get_session)):
    a = get_viewable(session, user, "application", session.get(Application, aid))
    rows = session.exec(select(Decision).where(Decision.application_id == a.id).order_by(Decision.created_at, Decision.id)).all()
    return {"state": decision_state(session, a), "final_verdict": a.final_verdict, "decided_at": a.decided_at,
            "history": [d.model_dump() | {"actor": session.get(User, d.actor_id).name} for d in rows],
            "application": ser_application(session, a, user)}


@router.get("/{aid}/compare")
def compare(aid: int, ai: bool = False, user: User = Depends(require_role("hr", "manager", "recruiter")),
            session: Session = Depends(get_session)):
    """HR decision helper. ?ai=true adds an LLM narrative grounded on the same table (optional)."""
    out = compare_evaluations(session, user, aid)
    out["narrative"] = None
    if ai and llm.available():
        try:
            resp = llm.create(system="You help an HR director. Use ONLY the JSON given. 5 bullet points max: where manager "
                                     "and evaluators diverge, whether they assessed the same skills/version, what to verify.",
                              messages=[{"role": "user", "content": str({k: out[k] for k in ("columns", "rows", "divergences", "points_to_verify")})}],
                              max_tokens=600)
            out["narrative"] = llm.text_of(resp)
        except Exception as e:
            out["narrative_error"] = f"AI unavailable ({type(e).__name__})"
    return out

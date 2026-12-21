from fastapi import APIRouter, Depends
from sqlmodel import Session

from backend.ai import agent, llm, tools
from backend.ai.rag import search_resumes
from backend.auth import get_current_user, require_role
from backend.db import get_session
from backend.errors import ApiError
from backend.models import Proposal, User
from backend.schemas import ChatIn, SearchIn
from backend.workflow import log

router = APIRouter(prefix="/api/ai", tags=["ai"])
STAFF = ("recruiter", "internal_evaluator", "external_evaluator", "hr", "manager")


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    return {"llm": llm.available(), "model": llm.model() if llm.available() else None,
            "tools": [t["name"] for t in tools.tools_for(user.role)]}


@router.post("/search")
def search(body: SearchIn, user: User = Depends(require_role("recruiter", "hr", "external_evaluator")),
           session: Session = Depends(get_session)):
    """RAG resume search, scoped to what the user may access."""
    out = search_resumes(session, user, body.query, body.posting_id)
    log(session, user, "ai.search", "ai", user.id, {"query": body.query, "posting_id": body.posting_id,
                                                     "mode": out["mode"], "relevant": out["relevant_count"]}, via="ai")
    session.commit()
    return out


@router.post("/chat")
def chat(body: ChatIn, user: User = Depends(require_role(*STAFF)), session: Session = Depends(get_session)):
    return agent.chat(session, user, [m.model_dump() for m in body.messages][-20:])


@router.get("/proposals/{pid}")
def get_proposal(pid: int, user: User = Depends(require_role(*STAFF)), session: Session = Depends(get_session)):
    p = session.get(Proposal, pid)
    if not p or p.user_id != user.id:
        raise ApiError(404, "Proposal not found", "not_found")
    return p.model_dump()


@router.post("/confirm/{pid}")
def confirm(pid: int, user: User = Depends(require_role(*STAFF)), session: Session = Depends(get_session)):
    """Step 2 of every AI write: executes the stored proposal through workflow.advance."""
    return tools.confirm(session, user, pid)


@router.post("/cancel/{pid}")
def cancel(pid: int, user: User = Depends(require_role(*STAFF)), session: Session = Depends(get_session)):
    return tools.cancel(session, user, pid)

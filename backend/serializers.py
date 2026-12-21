"""Entity -> dict for the API, plus list helpers (search / filter / sort / pagination)."""
from datetime import datetime

from fastapi import Query
from sqlmodel import Session, select

from backend.auth import current_posting
from backend.models import (Application, Decision, Evaluation, Interview, JobPosting, Request, SearchStrategy, User)


class ListParams:
    def __init__(self, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=200),
                 sort: str | None = None, q: str | None = None):
        self.page, self.size, self.sort, self.q = page, size, sort, (q or "").strip().lower()


def paginate(rows: list[dict], p: ListParams, search_fields: tuple = (), default_sort: str = "-id") -> dict:
    if p.q and search_fields:
        rows = [r for r in rows if any(p.q in str(_get(r, f) or "").lower() for f in search_fields)]
    sort = p.sort or default_sort
    desc = sort.startswith("-")
    key = sort.lstrip("-")
    rows = sorted(rows, key=lambda r: _sort_key(_get(r, key)), reverse=desc)
    total = len(rows)
    start = (p.page - 1) * p.size
    return {"items": rows[start:start + p.size], "total": total, "page": p.page, "size": p.size,
            "pages": max(1, -(-total // p.size))}


def _get(row: dict, path: str):
    cur = row
    for part in path.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def _sort_key(v):
    if v is None:
        return (0, "")
    if isinstance(v, (int, float)):
        return (1, v)
    if isinstance(v, datetime):
        return (1, v.timestamp())
    return (2, str(v).lower())


def _user(session: Session, uid):
    u = session.get(User, uid) if uid else None
    return {"id": u.id, "name": u.name, "role": u.role} if u else None


def ser_request(session: Session, r: Request) -> dict:
    d = r.model_dump()
    d["manager"] = _user(session, r.manager_id)
    p = session.exec(select(JobPosting).where(JobPosting.request_id == r.id, JobPosting.is_current == True)).first()  # noqa: E712
    d["posting"] = {"id": p.root_id, "status": p.status, "version": p.version} if p else None
    return d


def ser_posting(session: Session, p: JobPosting, full: bool = False) -> dict:
    d = p.model_dump()
    d["id"], d["row_id"] = p.root_id, p.id
    req = session.get(Request, p.request_id)
    d["request"] = {"id": req.id, "title": req.title, "location": req.location, "headcount": req.headcount,
                    "manager_id": req.manager_id} if req else None
    d["recruiter"] = _user(session, p.recruiter_id)
    s = session.exec(select(SearchStrategy).where(SearchStrategy.posting_id == p.root_id)
                     .order_by(SearchStrategy.id.desc())).first()
    d["strategy"] = s.model_dump() if s else None
    apps = session.exec(select(Application).where(Application.posting_id == p.root_id)).all()
    d["application_count"] = len(apps)
    d["counts"] = {}
    for a in apps:
        d["counts"][a.status] = d["counts"].get(a.status, 0) + 1
    if full:
        d["versions"] = [v.model_dump() for v in session.exec(
            select(JobPosting).where(JobPosting.root_id == p.root_id).order_by(JobPosting.version)).all()]
    return d


def ser_application(session: Session, a: Application, user: User | None = None, full: bool = False) -> dict:
    from backend.workflow import decision_state, latest_decisions
    d = a.model_dump(exclude={"resume_text", "resume_path"})
    d["candidate"] = _user(session, a.candidate_id)
    p = current_posting(session, a.posting_id)
    d["posting"] = {"id": a.posting_id, "title": p.title if p else "", "version": p.version if p else None,
                    "must_have": p.must_have if p else [], "nice_to_have": p.nice_to_have if p else []}
    ivs = session.exec(select(Interview).where(Interview.application_id == a.id)).all()
    d["interview_count"] = len(ivs)
    d["decision_state"] = decision_state(session, a)
    if user and user.role == "candidate":
        for k in ("reject_reason", "shortlist_note", "summary", "decision_epoch"):
            d.pop(k, None)
        d["status_label"] = CANDIDATE_LABELS.get(a.status, a.status)
        return d
    if full:
        d["resume_text"] = a.resume_text
        d["has_resume_file"] = bool(a.resume_path)
        d["decisions"] = [x.model_dump() | {"actor": _user(session, x.actor_id)} for x in session.exec(
            select(Decision).where(Decision.application_id == a.id).order_by(Decision.created_at, Decision.id)).all()]
        latest = latest_decisions(session, a)
        d["latest_decisions"] = {k: v.model_dump() for k, v in latest.items()}
    return d


CANDIDATE_LABELS = {"RECEIVED": "Received - under review", "SHORTLISTED": "Selected for interviews",
                    "REJECTED": "Not retained", "INTERVIEW_SCHEDULED": "Interviews in progress",
                    "EVALUATED": "Evaluation in progress", "SENT_TO_HR": "Final review",
                    "DECIDED": "Decision made"}


def ser_interview(session: Session, iv: Interview, user: User | None = None) -> dict:
    d = iv.model_dump()
    a = session.get(Application, iv.application_id)
    p = current_posting(session, a.posting_id) if a else None
    d["application"] = {"id": a.id, "status": a.status, "posting_id": a.posting_id} if a else None
    d["posting_title"] = p.title if p else ""
    d["candidate"] = _user(session, a.candidate_id) if a else None
    d["evaluator"] = _user(session, iv.evaluator_id)
    d["has_evaluation"] = session.exec(select(Evaluation).where(Evaluation.interview_id == iv.id)).first() is not None
    if user and user.role == "candidate":
        for k in ("questions", "cancel_reason", "skills"):
            d.pop(k, None)
        d["focus"] = ", ".join(iv.skills or [])
    return d


def ser_evaluation(session: Session, e: Evaluation) -> dict:
    d = e.model_dump()
    d["evaluator"] = _user(session, e.evaluator_id)
    return d


"""Authentication (JWT + bcrypt) and access rules (AGENTS.md section 6).

Access is decided here, server-side, from the token's user. Never from the request body.
"""
import os
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlmodel import Session, select

from backend.clock import now
from backend.db import get_session
from backend.errors import ApiError
from backend.models import Application, Interview, JobPosting, Request, User
from backend.schemas import LoginIn

JWT_SECRET = os.getenv("JWT_SECRET") or "dev-only-secret-change-me"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "480"))
ALGO = "HS256"
ROLES = ("manager", "hr", "recruiter", "internal_evaluator", "external_evaluator", "candidate")

ACTIVE_IV = ("PROPOSED", "CONFIRMED", "ALT_REQUESTED")
EXT_ACCESS_WINDOW = timedelta(days=30)
MANAGER_VISIBLE = ("SHORTLISTED", "INTERVIEW_SCHEDULED", "EVALUATED", "SENT_TO_HR", "DECIDED")
COORDINATOR_VISIBLE = MANAGER_VISIBLE


# ---------- passwords / tokens ----------
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=10)).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)  # JWT exp is UTC
    return jwt.encode({"sub": str(user.id), "role": user.role, "exp": exp}, JWT_SECRET, algorithm=ALGO)


_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> User:
    if not creds:
        raise ApiError(401, "Not authenticated", "unauthenticated")
    try:
        data = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[ALGO])
    except JWTError:
        raise ApiError(401, "Invalid or expired token", "invalid_token")
    user = session.get(User, int(data.get("sub", 0)))
    if not user or user.role != data.get("role"):
        raise ApiError(401, "Unknown user", "invalid_token")
    return user


def require_role(*roles: str):
    def dep(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ApiError(403, f"Role '{user.role}' is not allowed here", "forbidden_role")
        return user
    return dep


def public_user(u: User | None) -> dict | None:
    if not u:
        return None
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "skills": u.skills or []}


# ---------- access rules ----------
def root_posting(session: Session, root_id: int) -> JobPosting | None:
    return session.get(JobPosting, root_id)


def current_posting(session: Session, root_id: int) -> JobPosting | None:
    return session.exec(
        select(JobPosting).where(JobPosting.root_id == root_id, JobPosting.is_current == True)  # noqa: E712
    ).first()


def ext_interview_ok(iv: Interview, user: User) -> bool:
    """External evaluator: only own interviews, never withdrawn ones, and not once closed > 30 days."""
    if iv.evaluator_id != user.id or iv.status == "WITHDRAWN":
        return False
    if iv.closed_at and now() - iv.closed_at > EXT_ACCESS_WINDOW:
        return False
    return True


def _ext_interviews(session: Session, user: User) -> list[Interview]:
    ivs = session.exec(select(Interview).where(Interview.evaluator_id == user.id)).all()
    return [iv for iv in ivs if ext_interview_ok(iv, user)]


def can_view_request(session: Session, user: User, r: Request) -> bool:
    if user.role == "hr":
        return True
    if user.role == "manager":
        return r.manager_id == user.id
    if user.role == "recruiter":
        return r.status == "APPROVED"
    return False


def can_view_posting(session: Session, user: User, root_id: int) -> bool:
    p = root_posting(session, root_id)
    if not p:
        return False
    if user.role in ("hr", "internal_evaluator"):
        return True
    if user.role == "recruiter":
        return p.recruiter_id == user.id
    if user.role == "manager":
        req = session.get(Request, p.request_id)
        return bool(req and req.manager_id == user.id)
    if user.role == "external_evaluator":
        app_ids = {iv.application_id for iv in _ext_interviews(session, user)}
        return any(session.get(Application, a).posting_id == root_id for a in app_ids)
    if user.role == "candidate":
        return session.exec(
            select(Application).where(Application.posting_id == root_id, Application.candidate_id == user.id)
        ).first() is not None
    return False


def can_view_application(session: Session, user: User, a: Application) -> bool:
    r = user.role
    if r == "hr":
        return True
    if r == "candidate":
        return a.candidate_id == user.id
    if r == "internal_evaluator":
        return a.status in COORDINATOR_VISIBLE
    if r == "external_evaluator":
        ivs = session.exec(select(Interview).where(Interview.application_id == a.id)).all()
        return any(ext_interview_ok(iv, user) for iv in ivs)
    p = root_posting(session, a.posting_id)
    if not p:
        return False
    if r == "recruiter":
        return p.recruiter_id == user.id
    if r == "manager":
        req = session.get(Request, p.request_id)
        return bool(req and req.manager_id == user.id and a.status in MANAGER_VISIBLE)
    return False


def can_view_interview(session: Session, user: User, iv: Interview) -> bool:
    r = user.role
    if r in ("hr", "internal_evaluator"):
        return True
    if r == "external_evaluator":
        return ext_interview_ok(iv, user)
    a = session.get(Application, iv.application_id)
    if r == "candidate":
        return bool(a and a.candidate_id == user.id)
    if r in ("recruiter", "manager"):
        return bool(a and can_view_application(session, user, a))
    return False


def can_view(session: Session, user: User, etype: str, e) -> bool:
    if etype == "request":
        return can_view_request(session, user, e)
    if etype == "posting":
        return can_view_posting(session, user, e.root_id)
    if etype == "strategy":
        return user.role == "hr" or (user.role == "recruiter" and can_view_posting(session, user, e.posting_id))
    if etype == "application":
        return can_view_application(session, user, e)
    if etype == "interview":
        return can_view_interview(session, user, e)
    return False


def scoped_applications(session: Session, user: User, posting_id: int | None = None) -> list[Application]:
    """The ONLY way to list applications: used by routers AND by AI retrieval (RAG is permission-scoped)."""
    stmt = select(Application)
    if posting_id:
        stmt = stmt.where(Application.posting_id == posting_id)
    if user.role == "candidate":
        stmt = stmt.where(Application.candidate_id == user.id)
    elif user.role == "external_evaluator":
        ids = {iv.application_id for iv in _ext_interviews(session, user)}
        stmt = stmt.where(Application.id.in_(ids or {-1}))
    rows = session.exec(stmt).all()
    return [a for a in rows if can_view_application(session, user, a)]


def scoped_interviews(session: Session, user: User) -> list[Interview]:
    if user.role == "external_evaluator":
        return _ext_interviews(session, user)
    rows = session.exec(select(Interview)).all()
    return [iv for iv in rows if can_view_interview(session, user, iv)]


def get_viewable(session: Session, user: User, etype: str, e):
    if e is None:
        raise ApiError(404, f"{etype} not found", "not_found")
    if not can_view(session, user, etype, e):
        raise ApiError(403, f"You do not have access to this {etype}", "forbidden")
    return e


# ---------- routes ----------
router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/login")
def login(body: LoginIn, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == body.email.strip().lower())).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise ApiError(401, "Wrong email or password", "bad_credentials")
    return {"access_token": create_token(user), "token_type": "bearer", "user": public_user(user)}


@router.get("/auth/demo-users")
def demo_users(session: Session = Depends(get_session)):
    """Login dropdown for the demo (role switch). Seed data only, no real people."""
    users = session.exec(select(User).where(User.is_demo == True)).all()  # noqa: E712
    order = {r: i for i, r in enumerate(ROLES)}
    return sorted([public_user(u) for u in users], key=lambda u: (order.get(u["role"], 9), u["name"]))


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return public_user(user)


@router.get("/users")
def list_users(
    role: str | None = None,
    user: User = Depends(require_role("hr", "recruiter", "internal_evaluator", "manager")),
    session: Session = Depends(get_session),
):
    """Staff directory (evaluators + skills). Candidates are never listed here."""
    stmt = select(User).where(User.role != "candidate")
    if role:
        stmt = stmt.where(User.role == role)
    return [public_user(u) for u in session.exec(stmt).all()]


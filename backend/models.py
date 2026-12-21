"""All tables (AGENTS.md section 4) + the few additions logged in HANDOFF.md."""
from typing import Any, Dict, List, Optional

from pydantic import NaiveDatetime as datetime  # local naive times (see HANDOFF)

from sqlmodel import JSON, Column, Field, SQLModel

from backend.clock import now


def _json_list():
    return Field(default_factory=list, sa_column=Column(JSON))


def _json_dict():
    return Field(default_factory=dict, sa_column=Column(JSON))


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str = Field(index=True, unique=True)
    password_hash: str
    role: str = Field(index=True)  # manager|hr|recruiter|internal_evaluator|external_evaluator|candidate
    skills: List[str] = _json_list()
    is_demo: bool = False  # shown in the login dropdown


class Request(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    manager_id: int = Field(foreign_key="user.id", index=True)
    title: str = ""
    headcount: int = 1
    location: str = ""
    reason: str = ""
    responsibilities: str = ""
    must_have: List[str] = _json_list()
    nice_to_have: List[str] = _json_list()
    status: str = Field(default="DRAFT", index=True)
    reject_reason: Optional[str] = None
    info_request: Optional[str] = None  # HR question while NEEDS_INFO
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class JobPosting(SQLModel, table=True):
    """One row per VERSION. root_id = id of version 1 (stable id used by applications)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    root_id: Optional[int] = Field(default=None, index=True)
    request_id: int = Field(foreign_key="request.id", index=True)
    recruiter_id: Optional[int] = Field(default=None, foreign_key="user.id")
    version: int = 1
    title: str = ""
    content: str = ""
    must_have: List[str] = _json_list()
    nice_to_have: List[str] = _json_list()
    is_current: bool = True
    status: str = "DRAFT"
    hr_comment: Optional[str] = None
    change_note: Optional[str] = None
    created_at: datetime = Field(default_factory=now)


class SearchStrategy(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    posting_id: int = Field(index=True)  # root posting id
    channels: List[str] = _json_list()
    note: str = ""
    status: str = "PROPOSED"
    approved_by: Optional[int] = None
    reject_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=now)


class Application(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    posting_id: int = Field(index=True)  # root posting id
    candidate_id: int = Field(foreign_key="user.id", index=True)
    resume_path: str = ""
    resume_text: str = ""
    status: str = Field(default="RECEIVED", index=True)
    reject_reason: Optional[str] = None
    shortlist_note: Optional[str] = None
    summary: Optional[str] = None  # recruiter summary sent to HR
    final_verdict: Optional[str] = None  # selected | none
    decided_at: Optional[datetime] = None
    decision_epoch: int = 0
    created_at: datetime = Field(default_factory=now)


class Interview(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    application_id: int = Field(foreign_key="application.id", index=True)
    evaluator_id: int = Field(foreign_key="user.id", index=True)
    slot_start: datetime
    slot_end: datetime
    kind: str = "technical"  # hr | technical | test | role_play
    status: str = "PROPOSED"
    posting_version: int = 1
    skills: List[str] = _json_list()
    questions: List[str] = _json_list()
    candidate_note: Optional[str] = None
    confirmed_at: Optional[datetime] = None  # kept when only the evaluator changes
    cancel_reason: Optional[str] = None
    closed_at: Optional[datetime] = None
    created_by: Optional[int] = None
    created_at: datetime = Field(default_factory=now)


class Evaluation(SQLModel, table=True):
    """Operational evaluator rubric (interview_id set) or manager opinion (interview_id None)."""
    id: Optional[int] = Field(default=None, primary_key=True)
    interview_id: Optional[int] = Field(default=None, foreign_key="interview.id", index=True)
    application_id: int = Field(foreign_key="application.id", index=True)
    evaluator_id: int = Field(foreign_key="user.id")
    evaluator_role: str = "external_evaluator"  # external_evaluator | manager
    posting_version: int = 1
    criteria_scores: Dict[str, Any] = _json_dict()
    comment: str = ""
    overall: int = 3
    created_at: datetime = Field(default_factory=now)


class Decision(SQLModel, table=True):
    """Append-only. Changing a decision = new row."""
    id: Optional[int] = Field(default=None, primary_key=True)
    application_id: int = Field(foreign_key="application.id", index=True)
    actor_id: int = Field(foreign_key="user.id")
    actor_role: str
    verdict: str  # selected | none
    comment: str = ""
    epoch: int = 0
    created_at: datetime = Field(default_factory=now)


class AuditLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    actor_id: Optional[int] = Field(default=None, index=True)
    actor_role: Optional[str] = None
    action: str
    entity: str = Field(index=True)
    entity_id: int = Field(index=True)
    request_id: Optional[int] = Field(default=None, index=True)
    payload: Dict[str, Any] = _json_dict()
    ts: datetime = Field(default_factory=now, index=True)


class Notification(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    message: str
    link: Optional[str] = None
    read: bool = False
    ts: datetime = Field(default_factory=now)


class Assignment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    posting_id: int = Field(index=True)  # root posting id


class Availability(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    slot_start: datetime
    slot_end: datetime


class Proposal(SQLModel, table=True):
    """AI write proposal: LLM proposes, the user confirms, workflow.advance executes."""
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    kind: str  # shortlist | reject | schedule | reschedule | withdraw
    summary: str = ""
    items: List[Any] = _json_list()
    status: str = "PENDING"  # PENDING | CONFIRMED | CANCELLED | FAILED
    result: Dict[str, Any] = _json_dict()
    created_at: datetime = Field(default_factory=now)

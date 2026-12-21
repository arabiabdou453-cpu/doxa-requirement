"""Pydantic IO models. Outputs are plain dicts built in backend/serializers.py."""
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class RequestIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    headcount: int = Field(default=1, ge=1, le=100)
    location: str = Field(default="", max_length=200)
    reason: str = Field(default="", max_length=2000)
    responsibilities: str = Field(default="", max_length=5000)
    must_have: List[str] = []
    nice_to_have: List[str] = []
    submit: bool = False


class PostingIn(BaseModel):
    request_id: int
    content: str = ""
    must_have: Optional[List[str]] = None
    nice_to_have: Optional[List[str]] = None


class StrategyIn(BaseModel):
    posting_id: int
    channels: List[str] = Field(min_length=1)
    note: str = ""


class InterviewIn(BaseModel):
    application_id: int
    evaluator_id: int
    slot_start: datetime
    slot_end: datetime
    kind: str = "technical"
    skills: List[str] = []


class EvaluationIn(BaseModel):
    criteria_scores: Dict[str, Optional[int]]
    comment: str = Field(min_length=3, max_length=5000)
    overall: int = Field(ge=1, le=5)


class WithdrawIn(BaseModel):
    posting_id: Optional[int] = None
    interview_ids: List[int] = []
    reason: str = Field(min_length=3)


class SearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    posting_id: Optional[int] = None


class ChatMsg(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    messages: List[ChatMsg] = Field(min_length=1)

"""THE state machine: single source of truth for every status change (AGENTS.md section 5).

advance(session, etype, entity, action, user, payload):
  role allowed (403) -> state valid (409) -> required payload (422) -> guard -> effect
  -> status -> AuditLog + Notifications, all in one transaction.
Creations (create_*) set the initial state here too, so no router ever writes `status`.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional

from sqlmodel import Session, select

from backend.auth import can_view, current_posting, root_posting
from backend.clock import now
from backend.errors import ApiError
from backend.models import (Application, Assignment, AuditLog, Decision, Evaluation, Interview, JobPosting,
                            Notification, Request, SearchStrategy, User)
from backend.scheduling import check_slot

MODELS = {"request": Request, "posting": JobPosting, "strategy": SearchStrategy,
          "application": Application, "interview": Interview}
VERDICTS = ("selected", "none")


@dataclass
class T:
    roles: tuple
    to: Any = None                      # str | callable(session, e, user, payload) -> str | None (no change)
    required: tuple = ()                # payload fields that must be non-empty
    label: str = ""
    guard: Optional[Callable] = None    # (session, e, user, payload) -> raise ApiError
    effect: Optional[Callable] = None   # (session, e, user, payload) -> optional replacement entity
    notify: Optional[Callable] = None   # (session, e, user, payload) -> [(user_id, message, link)]
    hidden: bool = False                # internal step, not offered as a UI action
    fields: tuple = ()                  # UI hints: ((name, kind, label), ...)


# ---------------- helpers ----------------
def _blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip()) or (isinstance(v, (list, dict)) and not v)


def _ids(session: Session, role: str) -> list[int]:
    return [u.id for u in session.exec(select(User).where(User.role == role)).all()]


def _name(session: Session, uid: int | None) -> str:
    u = session.get(User, uid) if uid else None
    return u.name if u else "system"


def _parse_dt(v, field: str) -> datetime:
    if isinstance(v, datetime):
        return v
    try:
        return datetime.fromisoformat(str(v).replace("Z", ""))
    except ValueError:
        raise ApiError(422, f"Invalid date for {field}", "invalid_field", {field: "Invalid date/time"})


def request_id_of(session: Session, etype: str, e) -> int | None:
    if etype == "request":
        return e.id
    if etype == "posting":
        return e.request_id
    if etype == "strategy":
        p = root_posting(session, e.posting_id)
        return p.request_id if p else None
    if etype == "application":
        p = root_posting(session, e.posting_id)
        return p.request_id if p else None
    if etype in ("interview", "evaluation"):
        a = session.get(Application, e.application_id)
        return request_id_of(session, "application", a) if a else None
    return None


def log(session: Session, user: User | None, action: str, entity: str, entity_id: int,
        payload: dict | None = None, request_id: int | None = None, via: str | None = None) -> None:
    data = dict(payload or {})
    if via:
        data["via"] = via
    session.add(AuditLog(actor_id=user.id if user else None, actor_role=user.role if user else None,
                         action=action, entity=entity, entity_id=entity_id, request_id=request_id,
                         payload=_jsonable(data), ts=now()))


def notify(session: Session, user_id: int, message: str, link: str | None = None) -> None:
    session.add(Notification(user_id=user_id, message=message, link=link, ts=now()))


def _jsonable(v):
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items() if not str(k).startswith("_")}
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return v


def get_entity(session: Session, etype: str, eid: int):
    if etype not in MODELS:
        raise ApiError(404, f"Unknown entity type '{etype}'", "not_found")
    e = current_posting(session, eid) if etype == "posting" else session.get(MODELS[etype], eid)
    if not e:
        raise ApiError(404, f"{etype} {eid} not found", "not_found")
    return e


def _app_of(session, iv):
    return session.get(Application, iv.application_id)


def _posting_title(session, root_id):
    p = current_posting(session, root_id)
    return p.title if p else f"posting {root_id}"


def _app_label(session, a):
    return f"{_name(session, a.candidate_id)} ({_posting_title(session, a.posting_id)})"


# ---------------- request ----------------
REQUEST_FIELDS = ("title", "headcount", "location", "reason", "responsibilities", "must_have", "nice_to_have")


def _req_complete(session, e, user, payload):
    missing = {f: "Required before submitting" for f in ("title", "location", "reason", "responsibilities")
               if _blank(getattr(e, f))}
    if not e.must_have:
        missing["must_have"] = "List at least one must-have skill"
    if (e.headcount or 0) < 1:
        missing["headcount"] = "At least 1 position"
    if missing:
        raise ApiError(422, "The request is incomplete", "missing_fields", missing)


def _req_edit(session, e, user, payload):
    for f in REQUEST_FIELDS:
        if f in payload and payload[f] is not None:
            v = payload[f]
            if f in ("must_have", "nice_to_have"):
                v = [s.strip() for s in v if str(s).strip()]
            if f == "headcount":
                v = int(v)
                if v < 1:
                    raise ApiError(422, "Invalid headcount", "invalid_field", {"headcount": "At least 1"})
            setattr(e, f, v)


def _req_needs_info(session, e, user, payload):
    e.info_request = payload["comment"].strip()


def _req_resubmit(session, e, user, payload):
    _req_edit(session, e, user, payload)
    _req_complete(session, e, user, payload)


def _req_reject(session, e, user, payload):
    e.reject_reason = payload["reject_reason"].strip()


def _to_hr(msg):
    return lambda s, e, u, p: [(i, msg.format(t=e.title), f"#/hr/requests/{e.id}") for i in _ids(s, "hr")]


def _to_manager(msg):
    return lambda s, e, u, p: [(e.manager_id, msg.format(t=e.title, **{k: v for k, v in p.items() if isinstance(v, str)}),
                                f"#/manager/requests/{e.id}")]


# ---------------- posting ----------------
def _post_complete(session, e, user, payload):
    missing = {}
    if _blank(e.content):
        missing["content"] = "The posting text is empty"
    if not e.must_have:
        missing["must_have"] = "List at least one must-have skill"
    if missing:
        raise ApiError(422, "The posting is incomplete", "missing_fields", missing)


def _post_send_back(session, e, user, payload):
    e.hr_comment = payload["comment"].strip()


def _post_publish_guard(session, e, user, payload):
    ok = session.exec(select(SearchStrategy).where(SearchStrategy.posting_id == e.root_id,
                                                   SearchStrategy.status == "APPROVED")).first()
    if not ok:
        raise ApiError(409, "Publish requires a search strategy approved by HR", "strategy_not_approved")


def _post_revise(session, e, user, payload):
    """Editing never overwrites: a new version row becomes current, the old one stays readable."""
    new = JobPosting(root_id=e.root_id, request_id=e.request_id, recruiter_id=e.recruiter_id,
                     version=e.version + 1, title=payload.get("title") or e.title,
                     content=payload.get("content") or e.content,
                     must_have=[s.strip() for s in (payload.get("must_have") if payload.get("must_have") is not None else e.must_have) if str(s).strip()],
                     nice_to_have=[s.strip() for s in (payload.get("nice_to_have") if payload.get("nice_to_have") is not None else e.nice_to_have) if str(s).strip()],
                     is_current=True, status="DRAFT", change_note=(payload.get("change_note") or "").strip() or None,
                     created_at=now())
    e.is_current = False
    session.add(e)
    session.add(new)
    session.flush()
    return new


def _posting_to_hr(msg):
    return lambda s, e, u, p: [(i, msg.format(t=e.title, v=e.version), f"#/hr/postings/{e.root_id}") for i in _ids(s, "hr")]


def _posting_to_recruiter(msg):
    return lambda s, e, u, p: [(e.recruiter_id, msg.format(t=e.title, v=e.version), f"#/recruiter/postings/{e.root_id}")] if e.recruiter_id else []


# ---------------- strategy ----------------
def _strat_approve(session, e, user, payload):
    e.approved_by = user.id
    e.reject_reason = None


def _strat_reject(session, e, user, payload):
    e.reject_reason = payload["reject_reason"].strip()


def _strat_repropose(session, e, user, payload):
    if payload.get("channels"):
        e.channels = [c.strip() for c in payload["channels"] if c.strip()]
    if payload.get("note") is not None:
        e.note = payload["note"]


def _strat_notify_recruiter(msg):
    def f(s, e, u, p):
        r = root_posting(s, e.posting_id)
        return [(r.recruiter_id, msg.format(t=_posting_title(s, e.posting_id)), f"#/recruiter/postings/{e.posting_id}")] if r and r.recruiter_id else []
    return f


# ---------------- application ----------------
def _app_shortlist(session, e, user, payload):
    e.shortlist_note = (payload.get("comment") or "").strip() or None


def _app_reject(session, e, user, payload):
    e.reject_reason = payload["reject_reason"].strip()


def _app_summary(session, e, user, payload):
    e.summary = payload["summary"].strip()


def _app_extra(session, e, user, payload):
    e.decision_epoch = (e.decision_epoch or 0) + 1
    e.final_verdict, e.decided_at = None, None


def _app_evaluated_guard(session, e, user, payload):
    ivs = [iv for iv in session.exec(select(Interview).where(Interview.application_id == e.id)).all()
           if iv.status not in ("CANCELLED",)]
    if not ivs or any(iv.status != "COMPLETED" for iv in ivs):
        raise ApiError(409, "All interviews must be evaluated first", "interviews_pending")


def latest_decisions(session: Session, a: Application) -> dict:
    rows = session.exec(select(Decision).where(Decision.application_id == a.id, Decision.epoch == a.decision_epoch)
                        .order_by(Decision.created_at, Decision.id)).all()
    out = {}
    for d in rows:
        out[d.actor_role] = d
    return out


def decision_state(session: Session, a: Application) -> str:
    if a.status not in ("SENT_TO_HR", "DECIDED"):
        return "NOT_READY"
    d = latest_decisions(session, a)
    hr, mg = d.get("hr"), d.get("manager")
    if not hr and not mg:
        return "PENDING_BOTH"
    if not mg:
        return "PENDING_MANAGER"
    if not hr:
        return "PENDING_HR"
    return "FINAL" if hr.verdict == mg.verdict else "CONFLICT"


def _app_decide_guard(session, e, user, payload):
    if payload.get("verdict") not in VERDICTS:
        raise ApiError(422, "Verdict must be 'selected' or 'none'", "invalid_field",
                       {"verdict": "Choose 'selected' or 'none'"})


def _app_decide(session, e, user, payload):
    session.add(Decision(application_id=e.id, actor_id=user.id, actor_role=user.role, verdict=payload["verdict"],
                         comment=(payload.get("comment") or "").strip(), epoch=e.decision_epoch, created_at=now()))
    session.flush()
    st = decision_state(session, e if e.status == "SENT_TO_HR" else _as_sent(e))
    if st == "FINAL":
        e.final_verdict, e.decided_at = payload["verdict"], now()
    else:
        e.final_verdict, e.decided_at = None, None


def _as_sent(e):
    e.status = "SENT_TO_HR"  # recomputed right after; DECIDED -> SENT_TO_HR when a party changes its verdict
    return e


def _app_decide_to(session, e, user, payload):
    return "DECIDED" if e.final_verdict else "SENT_TO_HR"


def _app_decide_notify(session, e, user, payload):
    p = root_posting(session, e.posting_id)
    req = session.get(Request, p.request_id)
    label = _app_label(session, e)
    if e.status == "DECIDED" or e.final_verdict:
        out = [(i, f"Final decision recorded for {label}: {e.final_verdict}", f"#/hr/applications/{e.id}") for i in _ids(session, "hr")]
        out.append((req.manager_id, f"Final decision recorded for {label}: {e.final_verdict}", f"#/manager/applications/{e.id}"))
        if p.recruiter_id:
            out.append((p.recruiter_id, f"Final decision recorded for {label}", f"#/recruiter/applications/{e.id}"))
        out.append((e.candidate_id, f"A final decision was made on your application to {_posting_title(session, e.posting_id)}.", "#/candidate"))
        return out
    st = decision_state(session, e)
    if st == "CONFLICT":
        msg = f"HR and manager disagree on {label}: discussion needed"
        return [(i, msg, f"#/hr/applications/{e.id}") for i in _ids(session, "hr")] + [(req.manager_id, msg, f"#/manager/applications/{e.id}")]
    if user.role == "hr":
        return [(req.manager_id, f"HR recorded its verdict on {label}: your approval is needed", f"#/manager/applications/{e.id}")]
    return [(i, f"Manager recorded a verdict on {label}: your decision is needed", f"#/hr/applications/{e.id}") for i in _ids(session, "hr")]


def _app_notify_candidate(msg):
    return lambda s, e, u, p: [(e.candidate_id, msg.format(t=_posting_title(s, e.posting_id)), "#/candidate")]


def _app_sent_notify(session, e, user, payload):
    p = root_posting(session, e.posting_id)
    req = session.get(Request, p.request_id)
    label = _app_label(session, e)
    return [(i, f"Evaluation summary ready for {label}", f"#/hr/applications/{e.id}") for i in _ids(session, "hr")] + \
           [(req.manager_id, f"Evaluation summary ready for {label}: your verdict is needed", f"#/manager/applications/{e.id}")]


def _app_extra_notify(session, e, user, payload):
    p = root_posting(session, e.posting_id)
    msg = f"HR requested an additional evaluation for {_app_label(session, e)}: {payload.get('comment', '')}"
    out = [(i, msg, "#/internal_evaluator") for i in _ids(session, "internal_evaluator")]
    if p.recruiter_id:
        out.append((p.recruiter_id, msg, f"#/recruiter/applications/{e.id}"))
    return out


def _app_shortlist_notify(session, e, user, payload):
    p = root_posting(session, e.posting_id)
    req = session.get(Request, p.request_id)
    title = _posting_title(session, e.posting_id)
    return [(e.candidate_id, f"Good news: your application to {title} moves to the evaluation stage.", "#/candidate"),
            (req.manager_id, f"New shortlisted candidate for {title}: {_name(session, e.candidate_id)}", f"#/manager/applications/{e.id}")] + \
           [(i, f"Candidate to schedule for {title}: {_name(session, e.candidate_id)}", "#/internal_evaluator") for i in _ids(session, "internal_evaluator")]


# ---------------- interview ----------------
def _iv_reschedule_guard(session, e, user, payload):
    s0, s1 = _parse_dt(payload["slot_start"], "slot_start"), _parse_dt(payload["slot_end"], "slot_end")
    ev_id = int(payload.get("evaluator_id") or e.evaluator_id)
    ev = session.get(User, ev_id)
    if not ev or ev.role != "external_evaluator":
        raise ApiError(422, "Unknown evaluator", "invalid_field", {"evaluator_id": "Pick an operational evaluator"})
    reason = check_slot(session, ev_id, _app_of(session, e).candidate_id, s0, s1, exclude={e.id})
    if reason:
        raise ApiError(409, reason, "slot_conflict", {"slot_start": reason})


def _iv_reschedule(session, e, user, payload):
    s0, s1 = _parse_dt(payload["slot_start"], "slot_start"), _parse_dt(payload["slot_end"], "slot_end")
    payload["_slot_changed"] = (s0, s1) != (e.slot_start, e.slot_end)
    payload["_old_evaluator"] = e.evaluator_id
    e.slot_start, e.slot_end = s0, s1
    new_ev = int(payload.get("evaluator_id") or e.evaluator_id)
    if new_ev != e.evaluator_id:
        e.evaluator_id = new_ev
        e.questions = []
        _ensure_assignment(session, new_ev, _app_of(session, e).posting_id)


def _iv_reschedule_to(session, e, user, payload):
    """Same slot + candidate had confirmed -> stays CONFIRMED (no new confirmation needed)."""
    if payload.get("_slot_changed"):
        e.confirmed_at = None
    return "CONFIRMED" if e.confirmed_at else "PROPOSED"


def _iv_reschedule_notify(session, e, user, payload):
    a = _app_of(session, e)
    when = e.slot_start.strftime("%a %d %b %H:%M")
    out = []
    if payload.get("_slot_changed"):
        out.append((a.candidate_id, f"Your interview for {_posting_title(session, a.posting_id)} was moved to {when}. Please confirm.", "#/candidate"))
    else:
        out.append((a.candidate_id, f"Your interview on {when} is kept; the interviewer changed.", "#/candidate"))
    out.append((e.evaluator_id, f"Interview assigned to you: {_name(session, a.candidate_id)} on {when}", f"#/external_evaluator/interviews/{e.id}"))
    old = payload.get("_old_evaluator")
    if old and old != e.evaluator_id:
        out.append((old, f"Interview #{e.id} was reassigned to another evaluator.", "#/external_evaluator"))
    return out


def _iv_close(field):
    def f(session, e, user, payload):
        setattr(e, field, (payload.get("reason") or payload.get("comment") or "").strip())
        e.closed_at = now()
    return f


def _iv_alt(session, e, user, payload):
    e.candidate_note = payload["comment"].strip()


def _iv_withdraw(session, e, user, payload):
    e.cancel_reason = payload["reason"].strip()


def _iv_cancel_notify(session, e, user, payload):
    a = _app_of(session, e)
    when = e.slot_start.strftime("%a %d %b %H:%M")
    return [(a.candidate_id, f"Your interview on {when} for {_posting_title(session, a.posting_id)} is CANCELLED. Please do not come; we will contact you.", "#/candidate"),
            (e.evaluator_id, f"Interview #{e.id} on {when} was cancelled.", "#/external_evaluator")]


def _iv_withdraw_notify(session, e, user, payload):
    a = _app_of(session, e)
    when = e.slot_start.strftime("%a %d %b %H:%M")
    msg = f"{_name(session, e.evaluator_id)} withdrew from interview #{e.id} ({_name(session, a.candidate_id)}, {when}). Reschedule needed."
    return [(i, msg, "#/internal_evaluator") for i in _ids(session, "internal_evaluator")] + \
           [(a.candidate_id, f"Your interview on {when} may change (interviewer unavailable). Wait for our confirmation before coming.", "#/candidate")]


def _iv_to_coordinators(msg):
    def f(session, e, user, payload):
        a = _app_of(session, e)
        m = msg.format(c=_name(session, a.candidate_id), when=e.slot_start.strftime("%a %d %b %H:%M"), note=e.candidate_note or "")
        return [(i, m, "#/internal_evaluator") for i in _ids(session, "internal_evaluator")] + [(e.evaluator_id, m, f"#/external_evaluator/interviews/{e.id}")]
    return f


# ---------------- transition table ----------------
SLOT_FIELDS = (("slot_start", "datetime", "New start"), ("slot_end", "datetime", "New end"),
               ("evaluator_id", "evaluator", "Evaluator (optional)"))

TRANSITIONS: dict[tuple, T] = {
    # Request: DRAFT -> SUBMITTED -> NEEDS_INFO <-> SUBMITTED -> APPROVED | REJECTED
    ("request", "DRAFT", "edit"): T(("manager",), None, label="Save changes", effect=_req_edit, hidden=True),
    ("request", "NEEDS_INFO", "edit"): T(("manager",), None, label="Save changes", effect=_req_edit, hidden=True),
    ("request", "DRAFT", "submit"): T(("manager",), "SUBMITTED", label="Submit to HR", guard=_req_complete,
                                      notify=_to_hr("New recruitment request to review: {t}")),
    ("request", "NEEDS_INFO", "resubmit"): T(("manager",), "SUBMITTED", label="Resubmit to HR", effect=_req_resubmit,
                                             notify=_to_hr("Request completed and resubmitted: {t}")),
    ("request", "SUBMITTED", "approve"): T(("hr",), "APPROVED", label="Approve",
                                           notify=lambda s, e, u, p: [(e.manager_id, f"Your request '{e.title}' is APPROVED. A recruiter will prepare the posting.", f"#/manager/requests/{e.id}")] +
                                           [(i, f"Approved request to turn into a posting: {e.title}", "#/recruiter") for i in _ids(s, "recruiter")]),
    ("request", "SUBMITTED", "needs_info"): T(("hr",), "NEEDS_INFO", ("comment",), "Ask for more info",
                                              effect=_req_needs_info, fields=(("comment", "textarea", "What is missing?"),),
                                              notify=_to_manager("HR needs more information on '{t}'. This is NOT a rejection: {comment}")),
    ("request", "SUBMITTED", "reject"): T(("hr",), "REJECTED", ("reject_reason",), "Reject", effect=_req_reject,
                                          fields=(("reject_reason", "textarea", "Reason for rejection"),),
                                          notify=_to_manager("Your request '{t}' was rejected: {reject_reason}")),

    # Posting: DRAFT -> PENDING_HR -> APPROVED -> PUBLISHED ; any edit = new version
    ("posting", "DRAFT", "submit_hr"): T(("recruiter",), "PENDING_HR", label="Submit to HR", guard=_post_complete,
                                         notify=_posting_to_hr("Job posting to approve: {t} (v{v})")),
    ("posting", "PENDING_HR", "approve"): T(("hr",), "APPROVED", label="Approve posting",
                                            notify=_posting_to_recruiter("Posting approved by HR: {t} (v{v})")),
    ("posting", "PENDING_HR", "send_back"): T(("hr",), "DRAFT", ("comment",), "Send back for changes", effect=_post_send_back,
                                              fields=(("comment", "textarea", "What should change?"),),
                                              notify=_posting_to_recruiter("HR sent back the posting {t} (v{v}) for changes")),
    ("posting", "APPROVED", "publish"): T(("recruiter",), "PUBLISHED", label="Publish", guard=_post_publish_guard),
    ("posting", "*", "revise"): T(("recruiter",), None, ("content",), "Edit (new version)", effect=_post_revise, hidden=True),

    # Search strategy: PROPOSED -> APPROVED | REJECTED -> PROPOSED
    ("strategy", "PROPOSED", "approve"): T(("hr",), "APPROVED", label="Approve strategy", effect=_strat_approve,
                                           notify=_strat_notify_recruiter("Search strategy approved for {t}: you can publish")),
    ("strategy", "PROPOSED", "reject"): T(("hr",), "REJECTED", ("reject_reason",), "Reject strategy", effect=_strat_reject,
                                          fields=(("reject_reason", "textarea", "Reason"),),
                                          notify=_strat_notify_recruiter("Search strategy rejected for {t}")),
    ("strategy", "REJECTED", "repropose"): T(("recruiter",), "PROPOSED", ("channels",), "Propose again", effect=_strat_repropose,
                                             fields=(("channels", "list", "Channels (comma separated)"), ("note", "textarea", "Note")),
                                             notify=lambda s, e, u, p: [(i, f"Search strategy re-proposed for {_posting_title(s, e.posting_id)}", "#/hr/strategies") for i in _ids(s, "hr")]),

    # Application: RECEIVED -> SHORTLISTED | REJECTED -> INTERVIEW_SCHEDULED -> EVALUATED -> SENT_TO_HR -> DECIDED
    ("application", "RECEIVED", "shortlist"): T(("recruiter",), "SHORTLISTED", label="Shortlist", effect=_app_shortlist,
                                                fields=(("comment", "textarea", "Why this candidate? (optional)"),),
                                                notify=_app_shortlist_notify),
    ("application", "RECEIVED", "reject"): T(("recruiter",), "REJECTED", ("reject_reason",), "Reject", effect=_app_reject,
                                             fields=(("reject_reason", "textarea", "Reason for rejection"),),
                                             notify=_app_notify_candidate("Thank you for applying to {t}. Your application was not retained.")),
    ("application", "SHORTLISTED", "reject"): T(("recruiter",), "REJECTED", ("reject_reason",), "Reject", effect=_app_reject,
                                                fields=(("reject_reason", "textarea", "Reason for rejection"),),
                                                notify=_app_notify_candidate("Thank you for applying to {t}. Your application was not retained.")),
    ("application", "SHORTLISTED", "schedule"): T(("internal_evaluator",), "INTERVIEW_SCHEDULED", hidden=True),
    ("application", "INTERVIEW_SCHEDULED", "schedule"): T(("internal_evaluator",), "INTERVIEW_SCHEDULED", hidden=True),
    ("application", "INTERVIEW_SCHEDULED", "evaluate"): T(("external_evaluator", "internal_evaluator", "recruiter"), "EVALUATED",
                                                          guard=_app_evaluated_guard, hidden=True,
                                                          notify=lambda s, e, u, p: [(root_posting(s, e.posting_id).recruiter_id, f"All evaluations are in for {_app_label(s, e)}: write the summary", f"#/recruiter/applications/{e.id}")]),
    ("application", "EVALUATED", "send_to_hr"): T(("recruiter",), "SENT_TO_HR", ("summary",), "Send summary to HR & manager",
                                                  effect=_app_summary, fields=(("summary", "textarea", "Summary of evaluations"),),
                                                  notify=_app_sent_notify),
    ("application", "SENT_TO_HR", "request_extra"): T(("hr",), "INTERVIEW_SCHEDULED", ("comment",), "Request extra evaluation",
                                                      effect=_app_extra, fields=(("comment", "textarea", "What must be evaluated?"),),
                                                      notify=_app_extra_notify),
    ("application", "SENT_TO_HR", "decide"): T(("hr", "manager"), _app_decide_to, ("verdict",), "Record my verdict",
                                               guard=_app_decide_guard, effect=_app_decide, notify=_app_decide_notify,
                                               fields=(("verdict", "verdict", "Verdict"), ("comment", "textarea", "Comment"))),
    ("application", "DECIDED", "decide"): T(("hr", "manager"), _app_decide_to, ("verdict",), "Change my verdict",
                                            guard=_app_decide_guard, effect=_app_decide, notify=_app_decide_notify,
                                            fields=(("verdict", "verdict", "Verdict"), ("comment", "textarea", "Comment"))),

    # Interview: PROPOSED -> CONFIRMED | ALT_REQUESTED ; WITHDRAWN / CANCELLED / COMPLETED
    ("interview", "PROPOSED", "confirm"): T(("candidate",), "CONFIRMED", label="Confirm this slot",
                                            effect=lambda s, e, u, p: setattr(e, "confirmed_at", now()),
                                            notify=_iv_to_coordinators("{c} confirmed the interview on {when}")),
    ("interview", "PROPOSED", "request_alternative"): T(("candidate",), "ALT_REQUESTED", ("comment",), "Ask for another date",
                                                        effect=_iv_alt, fields=(("comment", "textarea", "Your availability"),),
                                                        notify=_iv_to_coordinators("{c} asks for another date than {when}: {note}")),
    **{("interview", st, "reschedule"): T(("internal_evaluator",), _iv_reschedule_to, ("slot_start", "slot_end"), "Reschedule",
                                          guard=_iv_reschedule_guard, effect=_iv_reschedule, notify=_iv_reschedule_notify,
                                          fields=SLOT_FIELDS)
       for st in ("PROPOSED", "CONFIRMED", "ALT_REQUESTED", "WITHDRAWN")},
    **{("interview", st, "cancel"): T(("internal_evaluator",), "CANCELLED", ("reason",), "Cancel interview",
                                      effect=_iv_close("cancel_reason"), notify=_iv_cancel_notify,
                                      fields=(("reason", "textarea", "Reason (sent to candidate)"),))
       for st in ("PROPOSED", "CONFIRMED", "ALT_REQUESTED", "WITHDRAWN")},
    **{("interview", st, "withdraw"): T(("external_evaluator",), "WITHDRAWN", ("reason",), "I can't attend (withdraw)",
                                        effect=_iv_withdraw, notify=_iv_withdraw_notify,
                                        fields=(("reason", "textarea", "Reason"),))
       for st in ("PROPOSED", "CONFIRMED", "ALT_REQUESTED")},
    ("interview", "CONFIRMED", "complete"): T(("external_evaluator",), "COMPLETED", effect=lambda s, e, u, p: setattr(e, "closed_at", now()), hidden=True),
}


def _lookup(etype, status, action):
    return TRANSITIONS.get((etype, status, action)) or TRANSITIONS.get((etype, "*", action))


def advance(session: Session, etype: str, e, action: str, user: User, payload: dict | None = None,
            *, commit: bool = True, via: str | None = None):
    payload = dict(payload or {})
    defs = [t for (et, _, act), t in TRANSITIONS.items() if et == etype and act == action]
    if not defs:
        raise ApiError(404, f"Unknown action '{action}' for {etype}", "unknown_action")
    if not any(user.role in t.roles for t in defs):
        raise ApiError(403, f"Role '{user.role}' cannot '{action}' a {etype}", "forbidden_role")
    t = _lookup(etype, e.status, action)
    if t is None:
        raise ApiError(409, f"Invalid transition: a {etype} in state {e.status} cannot '{action}'", "invalid_transition")
    if user.role not in t.roles:
        raise ApiError(403, f"Role '{user.role}' cannot '{action}' a {etype} in state {e.status}", "forbidden_role")
    if not can_view(session, user, etype, e):
        raise ApiError(403, f"You do not own this {etype}", "forbidden")
    missing = {f: "This field is required" for f in t.required if _blank(payload.get(f))}
    if missing:
        raise ApiError(422, f"Missing required field(s): {', '.join(missing)}", "missing_fields", missing)
    try:
        if t.guard:
            t.guard(session, e, user, payload)
        prev = e.status
        target = (t.effect(session, e, user, payload) if t.effect else None) or e
        new_status = t.to(session, e, user, payload) if callable(t.to) else t.to
        if new_status:
            target.status = new_status
        if hasattr(target, "updated_at"):
            target.updated_at = now()
        session.add(target)
        session.flush()
        log(session, user, f"{etype}.{action}", etype, target.root_id if etype == "posting" else target.id,
            {"from": prev, "to": target.status, **({"version": target.version} if etype == "posting" else {}), **payload},
            request_id_of(session, etype, target), via)
        for uid, msg, link in (t.notify(session, target, user, payload) if t.notify else []):
            if uid and uid != user.id:
                notify(session, uid, msg, link)
        if commit:
            session.commit()
            session.refresh(target)
        return target
    except Exception:
        if commit:
            session.rollback()
        raise


def available_actions(session: Session, etype: str, e, user: User) -> list[dict]:
    if not can_view(session, user, etype, e):
        return []
    out = []
    for (et, frm, act), t in TRANSITIONS.items():
        if et != etype or t.hidden or user.role not in t.roles or frm not in ("*", e.status):
            continue
        out.append({"action": act, "label": t.label or act, "required": list(t.required),
                    "fields": [{"name": n, "kind": k, "label": lbl} for n, k, lbl in t.fields]})
    return out


# ---------------- creations (initial states) ----------------
def create_request(session: Session, user: User, data: dict, via: str | None = None) -> Request:
    if user.role != "manager":
        raise ApiError(403, "Only managers create requests", "forbidden_role")
    r = Request(manager_id=user.id, status="DRAFT", created_at=now(), updated_at=now())
    _req_edit(session, r, user, data)
    session.add(r)
    session.flush()
    log(session, user, "request.create", "request", r.id, {"to": "DRAFT", "title": r.title}, r.id, via)
    session.commit()
    session.refresh(r)
    return r


def default_posting_text(r: Request) -> str:
    return (f"Job title: {r.title}\nLocation: {r.location}\nPositions: {r.headcount}\n\n"
            f"Context\n{r.reason}\n\nResponsibilities\n{r.responsibilities}\n\n"
            f"Must have (on arrival): {', '.join(r.must_have)}\n"
            f"Nice to have (can be learned after hiring): {', '.join(r.nice_to_have) or '-'}\n\n"
            "Terms: permanent contract, full time.")


def create_posting(session: Session, user: User, request_id: int, content: str = "",
                   must_have: list | None = None, nice_to_have: list | None = None) -> JobPosting:
    if user.role != "recruiter":
        raise ApiError(403, "Only recruiters create postings", "forbidden_role")
    r = session.get(Request, request_id)
    if not r:
        raise ApiError(404, "Request not found", "not_found")
    if r.status != "APPROVED":
        raise ApiError(409, "Only an HR-approved request can become a posting", "invalid_transition")
    if session.exec(select(JobPosting).where(JobPosting.request_id == request_id)).first():
        raise ApiError(409, "A posting already exists for this request", "duplicate")
    p = JobPosting(request_id=r.id, recruiter_id=user.id, version=1, title=r.title,
                   content=content.strip() or default_posting_text(r),
                   must_have=must_have if must_have is not None else list(r.must_have),
                   nice_to_have=nice_to_have if nice_to_have is not None else list(r.nice_to_have),
                   status="DRAFT", is_current=True, created_at=now())
    session.add(p)
    session.flush()
    p.root_id = p.id
    log(session, user, "posting.create", "posting", p.id, {"to": "DRAFT", "version": 1}, r.id)
    session.commit()
    session.refresh(p)
    return p


def create_strategy(session: Session, user: User, posting_id: int, channels: list[str], note: str = "") -> SearchStrategy:
    p = current_posting(session, posting_id)
    if not p:
        raise ApiError(404, "Posting not found", "not_found")
    if user.role != "recruiter" or p.recruiter_id != user.id:
        raise ApiError(403, "Only the posting's recruiter proposes a strategy", "forbidden")
    existing = session.exec(select(SearchStrategy).where(SearchStrategy.posting_id == posting_id,
                                                         SearchStrategy.status != "REJECTED")).first()
    if existing:
        raise ApiError(409, f"A strategy is already {existing.status.lower()} for this posting", "duplicate")
    channels = [c.strip() for c in channels if c.strip()]
    if not channels:
        raise ApiError(422, "Pick at least one channel", "missing_fields", {"channels": "Required"})
    s = SearchStrategy(posting_id=posting_id, channels=channels, note=note, status="PROPOSED", created_at=now())
    session.add(s)
    session.flush()
    log(session, user, "strategy.propose", "strategy", s.id, {"to": "PROPOSED", "channels": channels}, p.request_id)
    for i in _ids(session, "hr"):
        notify(session, i, f"Search strategy to approve for {p.title}", "#/hr/strategies")
    session.commit()
    session.refresh(s)
    return s


def _ensure_assignment(session, user_id, posting_id):
    if not session.exec(select(Assignment).where(Assignment.user_id == user_id, Assignment.posting_id == posting_id)).first():
        session.add(Assignment(user_id=user_id, posting_id=posting_id))


def create_interview(session: Session, user: User, application_id: int, evaluator_id: int, slot_start, slot_end,
                     kind: str = "technical", skills: list | None = None, *, force: bool = False,
                     commit: bool = True, via: str | None = None) -> Interview:
    if user.role != "internal_evaluator":
        raise ApiError(403, "Only the internal evaluator schedules interviews", "forbidden_role")
    a = session.get(Application, application_id)
    if not a:
        raise ApiError(404, "Application not found", "not_found")
    if a.status not in ("SHORTLISTED", "INTERVIEW_SCHEDULED"):
        raise ApiError(409, f"Cannot schedule an interview for an application in state {a.status}", "invalid_transition")
    ev = session.get(User, evaluator_id)
    if not ev or ev.role != "external_evaluator":
        raise ApiError(422, "Pick an operational evaluator", "invalid_field", {"evaluator_id": "Unknown evaluator"})
    if kind not in ("hr", "technical", "test", "role_play"):
        raise ApiError(422, "Unknown interview kind", "invalid_field", {"kind": "hr, technical, test or role_play"})
    s0, s1 = _parse_dt(slot_start, "slot_start"), _parse_dt(slot_end, "slot_end")
    if not force:
        reason = check_slot(session, evaluator_id, a.candidate_id, s0, s1)
        if reason:
            raise ApiError(409, reason, "slot_conflict", {"slot_start": reason})
    posting = current_posting(session, a.posting_id)
    iv = Interview(application_id=a.id, evaluator_id=evaluator_id, slot_start=s0, slot_end=s1, kind=kind,
                   status="PROPOSED", posting_version=posting.version,
                   skills=list(skills if skills else posting.must_have), created_by=user.id, created_at=now())
    session.add(iv)
    session.flush()
    _ensure_assignment(session, evaluator_id, a.posting_id)
    log(session, user, "interview.schedule", "interview", iv.id,
        {"to": "PROPOSED", "evaluator": ev.name, "slot_start": s0, "posting_version": posting.version, "skills": iv.skills},
        request_id_of(session, "application", a), via)
    when = s0.strftime("%a %d %b %H:%M")
    notify(session, a.candidate_id, f"Interview proposed for {posting.title}: {when} ({kind} interview, skills: {', '.join(iv.skills)}). Please confirm or ask for another date.", "#/candidate")
    notify(session, evaluator_id, f"New interview: {_name(session, a.candidate_id)} on {when}", f"#/external_evaluator/interviews/{iv.id}")
    advance(session, "application", a, "schedule", user, {"interview_id": iv.id}, commit=False, via=via)
    if commit:
        session.commit()
        session.refresh(iv)
    return iv


def rubric(session: Session, iv_or_version) -> dict:
    """Same rubric for every evaluator: criteria of the PINNED posting version."""
    if isinstance(iv_or_version, Interview):
        a = session.get(Application, iv_or_version.application_id)
        root, version = a.posting_id, iv_or_version.posting_version
    else:
        root, version = iv_or_version
    p = session.exec(select(JobPosting).where(JobPosting.root_id == root, JobPosting.version == version)).first()
    return {"posting_id": root, "posting_version": version, "title": p.title if p else "",
            "must_have": list(p.must_have if p else []), "nice_to_have": list(p.nice_to_have if p else []),
            "criteria": list((p.must_have or []) + (p.nice_to_have or [])) if p else []}


def _validate_scores(criteria: list[str], required: list[str], scores: dict, overall) -> dict:
    errs = {}
    clean = {}
    for k, v in (scores or {}).items():
        if k not in criteria:
            errs[f"criteria_scores.{k}"] = "Not a criterion of this posting version"
        elif v is not None:
            if not isinstance(v, int) or not 1 <= v <= 5:
                errs[f"criteria_scores.{k}"] = "Score must be 1 to 5"
            clean[k] = v
    for k in required:
        if clean.get(k) is None:
            errs[f"criteria_scores.{k}"] = "Required: this skill was assigned to you"
    if not isinstance(overall, int) or not 1 <= overall <= 5:
        errs["overall"] = "Overall must be 1 to 5"
    if errs:
        raise ApiError(422, "Invalid rubric", "invalid_rubric", errs)
    return {c: clean.get(c) for c in criteria}


def submit_evaluation(session: Session, user: User, interview_id: int, scores: dict, comment: str, overall: int,
                      via: str | None = None) -> Evaluation:
    iv = session.get(Interview, interview_id)
    if not iv:
        raise ApiError(404, "Interview not found", "not_found")
    if user.role != "external_evaluator" or iv.evaluator_id != user.id or not can_view(session, user, "interview", iv):
        raise ApiError(403, "Only the assigned evaluator can fill this rubric", "forbidden")
    if iv.status != "CONFIRMED":
        raise ApiError(409, f"Interview must be confirmed by the candidate first (state {iv.status})", "invalid_transition")
    if session.exec(select(Evaluation).where(Evaluation.interview_id == iv.id)).first():
        raise ApiError(409, "This interview is already evaluated", "duplicate")
    rb = rubric(session, iv)
    required = [c for c in rb["criteria"] if any(c.lower() == s.lower() for s in (iv.skills or []))]
    clean = _validate_scores(rb["criteria"], required, scores, overall)
    if _blank(comment):
        raise ApiError(422, "Comment required", "missing_fields", {"comment": "Describe your observations"})
    a = session.get(Application, iv.application_id)
    ev = Evaluation(interview_id=iv.id, application_id=a.id, evaluator_id=user.id, evaluator_role=user.role,
                    posting_version=iv.posting_version, criteria_scores=clean, comment=comment.strip(),
                    overall=overall, created_at=now())
    session.add(ev)
    session.flush()
    log(session, user, "evaluation.submit", "evaluation", ev.id,
        {"interview_id": iv.id, "posting_version": iv.posting_version, "overall": overall},
        request_id_of(session, "application", a), via)
    advance(session, "interview", iv, "complete", user, {}, commit=False, via=via)
    ivs = [x for x in session.exec(select(Interview).where(Interview.application_id == a.id)).all() if x.status != "CANCELLED"]
    if a.status == "INTERVIEW_SCHEDULED" and ivs and all(x.status == "COMPLETED" for x in ivs):
        advance(session, "application", a, "evaluate", user, {}, commit=False, via=via)
    session.commit()
    session.refresh(ev)
    return ev


def submit_opinion(session: Session, user: User, application_id: int, scores: dict, comment: str, overall: int) -> Evaluation:
    """Manager's opinion on a shortlisted candidate, on the same rubric (current posting version)."""
    a = session.get(Application, application_id)
    if not a:
        raise ApiError(404, "Application not found", "not_found")
    if user.role != "manager" or not can_view(session, user, "application", a):
        raise ApiError(403, "Only the hiring manager can give an opinion", "forbidden")
    if a.status in ("DECIDED",):
        raise ApiError(409, "The decision is final", "invalid_transition")
    p = current_posting(session, a.posting_id)
    rb = rubric(session, (a.posting_id, p.version))
    clean = _validate_scores(rb["criteria"], [], scores, overall)
    if _blank(comment):
        raise ApiError(422, "Comment required", "missing_fields", {"comment": "Explain your opinion"})
    ev = Evaluation(interview_id=None, application_id=a.id, evaluator_id=user.id, evaluator_role="manager",
                    posting_version=p.version, criteria_scores=clean, comment=comment.strip(), overall=overall,
                    created_at=now())
    session.add(ev)
    session.flush()
    log(session, user, "evaluation.manager_opinion", "evaluation", ev.id,
        {"application_id": a.id, "posting_version": p.version, "overall": overall}, request_id_of(session, "application", a))
    session.commit()
    session.refresh(ev)
    return ev

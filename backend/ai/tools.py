"""Tool registry (AGENTS.md 7.B). Tools are filtered by role; read tools go through the same access rules
as the UI; write tools only create a Proposal. Execution happens in confirm() via workflow.advance."""
import json

from sqlmodel import Session, select

from backend.ai import llm
from backend.ai.rag import search_resumes
from backend.auth import (can_view_posting, current_posting, get_viewable, scoped_applications, scoped_interviews)
from backend.clock import now
from backend.errors import ApiError
from backend.models import Application, Evaluation, Interview, JobPosting, Proposal, User
from backend.scheduling import affected_interviews, availability, evaluators, plan_reschedule, plan_schedule, skill_match
from backend.workflow import advance, create_interview, get_entity, log, request_id_of


# ---------------- read tools ----------------
def t_list_postings(s: Session, u: User, a: dict) -> dict:
    rows = s.exec(select(JobPosting).where(JobPosting.is_current == True)).all()  # noqa: E712
    return {"postings": [{"posting_id": p.root_id, "title": p.title, "version": p.version, "status": p.status,
                          "must_have": p.must_have, "nice_to_have": p.nice_to_have}
                         for p in rows if can_view_posting(s, u, p.root_id)]}


def t_list_applications(s: Session, u: User, a: dict) -> dict:
    rows = scoped_applications(s, u, a.get("posting_id"))
    if a.get("status"):
        rows = [x for x in rows if x.status == a["status"].upper()]
    return {"count": len(rows), "applications": [
        {"application_id": x.id, "candidate": s.get(User, x.candidate_id).name, "posting_id": x.posting_id,
         "status": x.status} for x in rows[:60]]}


def t_list_interviews(s: Session, u: User, a: dict) -> dict:
    rows = scoped_interviews(s, u)
    if a.get("status"):
        rows = [iv for iv in rows if iv.status == a["status"].upper()]
    if a.get("evaluator_id"):
        rows = [iv for iv in rows if iv.evaluator_id == a["evaluator_id"]]
    return {"interviews": [{"interview_id": iv.id, "application_id": iv.application_id,
                            "candidate": s.get(User, s.get(Application, iv.application_id).candidate_id).name,
                            "evaluator_id": iv.evaluator_id, "evaluator": s.get(User, iv.evaluator_id).name,
                            "slot_start": iv.slot_start.isoformat(), "status": iv.status, "skills": iv.skills,
                            "posting_version": iv.posting_version} for iv in rows[:60]]}


def t_find_evaluators(s: Session, u: User, a: dict) -> dict:
    skills = a.get("skills") or []
    out = []
    for ev in evaluators(s):
        matched = [sk for sk in skills if skill_match(ev.skills, sk)]
        out.append({"evaluator_id": ev.id, "name": ev.name, "skills": ev.skills, "matches": matched})
    out.sort(key=lambda x: -len(x["matches"]))
    return {"evaluators": out}


def t_availability(s: Session, u: User, a: dict) -> dict:
    slots = availability(s, a.get("evaluator_id"))
    free = [x for x in slots if not x["booked"]]
    by_ev = {}
    for x in free:
        by_ev.setdefault(x["user_id"], []).append(x["slot_start"].isoformat())
    return {"free_slots": {s.get(User, k).name + f" (#{k})": v[:12] for k, v in by_ev.items()},
            "booked_count": len(slots) - len(free)}


def t_propose_schedule(s: Session, u: User, a: dict) -> dict:
    return plan_schedule(s, int(a["posting_id"]), a.get("application_ids"))


def t_propose_reschedule(s: Session, u: User, a: dict) -> dict:
    if a.get("interview_ids"):
        ids = [int(i) for i in a["interview_ids"]]
    elif a.get("evaluator_id"):
        ids = [iv.id for iv in affected_interviews(s, int(a["evaluator_id"]))]
    else:  # default: every upcoming interview whose evaluator withdrew
        ids = [iv.id for iv in s.exec(select(Interview).where(Interview.status == "WITHDRAWN")).all() if iv.slot_start > now()]
    if not ids:
        return {"items": [], "unresolved": [], "message": "No affected upcoming interview found"}
    return plan_reschedule(s, ids)


def t_search(s: Session, u: User, a: dict) -> dict:
    return search_resumes(s, u, a["query"], a.get("posting_id"))


def t_versions(s: Session, u: User, a: dict) -> dict:
    pid = int(a["posting_id"])
    get_viewable(s, u, "posting", current_posting(s, pid))
    rows = s.exec(select(JobPosting).where(JobPosting.root_id == pid).order_by(JobPosting.version)).all()
    return {"versions": [{"version": p.version, "status": p.status, "is_current": p.is_current, "must_have": p.must_have,
                          "nice_to_have": p.nice_to_have, "change_note": p.change_note,
                          "created_at": p.created_at.isoformat()} for p in rows]}


def compare_evaluations(s: Session, u: User, application_id: int) -> dict:
    """HR decision helper: manager vs evaluators per criterion, divergences, points to verify (deterministic)."""
    app = get_viewable(s, u, "application", s.get(Application, application_id))
    evals = s.exec(select(Evaluation).where(Evaluation.application_id == app.id).order_by(Evaluation.created_at)).all()
    latest_manager = [e for e in evals if e.evaluator_role == "manager"][-1:]
    evals = [e for e in evals if e.evaluator_role != "manager"] + latest_manager
    current = current_posting(s, app.posting_id)
    columns, criteria = [], []
    for e in evals:
        iv = s.get(Interview, e.interview_id) if e.interview_id else None
        who = s.get(User, e.evaluator_id).name
        columns.append({"key": f"e{e.id}", "who": who, "role": e.evaluator_role, "overall": e.overall,
                        "comment": e.comment, "posting_version": e.posting_version,
                        "assigned_skills": iv.skills if iv else None, "kind": iv.kind if iv else "opinion"})
        for c in e.criteria_scores:
            if c not in criteria:
                criteria.append(c)
    rows, divergences, points = [], [], []
    for c in criteria:
        scores = {f"e{e.id}": e.criteria_scores.get(c) for e in evals}
        vals = [v for v in scores.values() if v is not None]
        spread = (max(vals) - min(vals)) if len(vals) > 1 else 0
        assessed_by = [col["who"] for col, e in zip(columns, evals) if e.criteria_scores.get(c) is not None]
        rows.append({"criterion": c, "scores": scores, "spread": spread, "divergent": spread >= 2,
                     "assessed_by": assessed_by})
        if spread >= 2:
            hi = max(((col, e.criteria_scores.get(c)) for col, e in zip(columns, evals) if e.criteria_scores.get(c) is not None), key=lambda x: x[1])
            lo = min(((col, e.criteria_scores.get(c)) for col, e in zip(columns, evals) if e.criteria_scores.get(c) is not None), key=lambda x: x[1])
            divergences.append(f"{c}: {hi[0]['who']} gives {hi[1]}/5, {lo[0]['who']} gives {lo[1]}/5")
            points.append(f"Clarify '{c}': ask {hi[0]['who']} and {lo[0]['who']} which facts support their score.")
        if len(assessed_by) == 1 and len(evals) > 1:
            points.append(f"'{c}' was assessed by {assessed_by[0]} only: the others did not evaluate this skill.")
    mgr = [col for col in columns if col["role"] == "manager"]
    evs = [col for col in columns if col["role"] != "manager"]
    gap = None
    if mgr and evs:
        avg = sum(c["overall"] for c in evs) / len(evs)
        gap = round(avg - mgr[0]["overall"], 1)
        if abs(gap) >= 2:
            divergences.insert(0, f"Overall: evaluators average {avg:.1f}/5 vs manager {mgr[0]['overall']}/5")
            points.insert(0, "Manager and evaluators disagree overall: check they judged the same skills before deciding.")
    if mgr:
        m_scored = {c for c, v in latest_manager[0].criteria_scores.items() if v is not None}
        for col, e in zip(columns, evals):
            if col["role"] == "manager":
                continue
            missing = sorted(m_scored - {c for c, v in e.criteria_scores.items() if v is not None})
            if missing:
                points.append(f"{col['who']} did not assess {', '.join(missing)}: their overall score is not based "
                              "on the same skills as the manager's.")
    versions = sorted({col["posting_version"] for col in columns})
    if len(versions) > 1 or (versions and current and versions[-1] != current.version):
        points.append(f"Evaluations used posting version(s) {', '.join('v%d' % v for v in versions)}; current version is "
                      f"v{current.version}.")
        now_must = set(current.must_have or [])
        for v in versions:
            old = s.exec(select(JobPosting).where(JobPosting.root_id == app.posting_id, JobPosting.version == v)).first()
            for c in sorted(set(old.must_have or []) - now_must):
                points.append(f"'{c}' was a must-have in v{v} but is only nice-to-have in v{current.version}: "
                              "low scores on it should weigh less.")
    if not evs:
        points.append("No operational evaluation yet.")
    return {"application_id": app.id, "candidate": s.get(User, app.candidate_id).name,
            "posting": {"id": app.posting_id, "title": current.title, "current_version": current.version},
            "columns": columns, "rows": rows, "overall_gap": gap, "divergences": divergences,
            "points_to_verify": points or ["No major divergence detected."], "summary": app.summary}


def t_compare(s: Session, u: User, a: dict) -> dict:
    return compare_evaluations(s, u, int(a["application_id"]))


# ---------------- write tools (proposals only) ----------------
def _proposal(s: Session, u: User, kind: str, summary: str, items: list) -> dict:
    if not items:
        return {"error": "Nothing to propose", "items": []}
    p = Proposal(user_id=u.id, kind=kind, summary=summary, items=json.loads(json.dumps(items, default=str)))
    s.add(p)
    s.commit()
    s.refresh(p)
    return {"proposal_id": p.id, "kind": kind, "summary": summary, "items": p.items,
            "requires_confirmation": True, "message": "Proposal ready: the user must click Confirm."}


def _check_apps(s, u, ids):
    out = []
    for i in ids:
        a = s.get(Application, int(i))
        get_viewable(s, u, "application", a)
        out.append(a)
    return out


def w_shortlist(s: Session, u: User, a: dict) -> dict:
    apps = _check_apps(s, u, a.get("application_ids") or [])
    items = [{"application_id": x.id, "candidate": s.get(User, x.candidate_id).name, "comment": a.get("comment", "")}
             for x in apps if x.status == "RECEIVED"]
    return _proposal(s, u, "shortlist", f"Shortlist {len(items)} candidate(s)", items)


def w_reject(s: Session, u: User, a: dict) -> dict:
    if not (a.get("reason") or "").strip():
        return {"error": "A rejection reason is mandatory. Ask the user for it."}
    apps = _check_apps(s, u, [a["application_id"]])
    items = [{"application_id": x.id, "candidate": s.get(User, x.candidate_id).name, "reject_reason": a["reason"]}
             for x in apps if x.status in ("RECEIVED", "SHORTLISTED")]
    return _proposal(s, u, "reject", f"Reject {len(items)} application(s)", items)


def w_schedule(s: Session, u: User, a: dict) -> dict:
    plan = plan_schedule(s, int(a["posting_id"]), a.get("application_ids"))
    if plan.get("error"):
        return plan
    res = _proposal(s, u, "schedule", f"Schedule {len(plan['items'])} interview(s) for posting #{a['posting_id']}", plan["items"])
    return res | {"notes": plan["notes"], "unscheduled": plan["unscheduled"]}


def w_reschedule(s: Session, u: User, a: dict) -> dict:
    plan = t_propose_reschedule(s, u, a)
    res = _proposal(s, u, "reschedule", f"Reassign/reschedule {len(plan['items'])} interview(s)", plan["items"])
    return res | {"unresolved": plan.get("unresolved", [])}


def w_withdraw(s: Session, u: User, a: dict) -> dict:
    if not (a.get("reason") or "").strip():
        return {"error": "A reason is mandatory."}
    ivs = [iv for iv in scoped_interviews(s, u) if iv.status in ("PROPOSED", "CONFIRMED", "ALT_REQUESTED") and
           (iv.id in (a.get("interview_ids") or []) or
            (a.get("posting_id") and s.get(Application, iv.application_id).posting_id == a["posting_id"]) or
            (not a.get("interview_ids") and not a.get("posting_id")))]
    items = [{"interview_id": iv.id, "slot_start": iv.slot_start.isoformat(),
              "candidate": s.get(User, s.get(Application, iv.application_id).candidate_id).name, "reason": a["reason"]}
             for iv in ivs]
    return _proposal(s, u, "withdraw", f"Withdraw from {len(items)} interview(s)", items)


def _schema(props: dict, required: list | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


INT, STR = {"type": "integer"}, {"type": "string"}
INTS, STRS = {"type": "array", "items": INT}, {"type": "array", "items": STR}

TOOLS = {
    "list_postings": dict(fn=t_list_postings, mutating=False, roles=("recruiter", "internal_evaluator", "hr", "manager"),
                          desc="List job postings visible to the user (ids, versions, must-have skills).", schema=_schema({})),
    "list_applications": dict(fn=t_list_applications, mutating=False,
                              roles=("recruiter", "internal_evaluator", "external_evaluator", "hr", "manager"),
                              desc="List applications visible to the user. Filter by posting_id and/or status (RECEIVED, SHORTLISTED, ...).",
                              schema=_schema({"posting_id": INT, "status": STR})),
    "list_interviews": dict(fn=t_list_interviews, mutating=False, roles=("internal_evaluator", "external_evaluator"),
                            desc="List interviews visible to the user, optionally by status or evaluator_id.",
                            schema=_schema({"status": STR, "evaluator_id": INT})),
    "search_resumes": dict(fn=t_search, mutating=False, roles=("recruiter", "external_evaluator", "hr"),
                           desc="Semantic search over the resumes the user may access. Returns per candidate: relevant (real experience, not a course), reasoning and exact quotes.",
                           schema=_schema({"query": STR, "posting_id": INT}, ["query"])),
    "get_posting_versions": dict(fn=t_versions, mutating=False,
                                 roles=("recruiter", "internal_evaluator", "external_evaluator", "hr", "manager"),
                                 desc="All versions of a posting (must-have / nice-to-have per version).",
                                 schema=_schema({"posting_id": INT}, ["posting_id"])),
    "find_evaluators": dict(fn=t_find_evaluators, mutating=False, roles=("internal_evaluator",),
                            desc="Operational evaluators and which of the given skills they can assess.",
                            schema=_schema({"skills": STRS}, ["skills"])),
    "list_evaluator_availability": dict(fn=t_availability, mutating=False, roles=("internal_evaluator",),
                                        desc="Free availability slots of evaluators (optionally one evaluator).",
                                        schema=_schema({"evaluator_id": INT})),
    "propose_schedule": dict(fn=t_propose_schedule, mutating=False, roles=("internal_evaluator",),
                             desc="Compute (read-only) an interview schedule for the shortlisted candidates of a posting: skills from must_have, evaluators by skill, free slots, conflicts resolved with alternatives.",
                             schema=_schema({"posting_id": INT, "application_ids": INTS}, ["posting_id"])),
    "propose_reschedule": dict(fn=t_propose_reschedule, mutating=False, roles=("internal_evaluator",),
                               desc="Compute (read-only) replacements for interviews of an evaluator who withdrew (or given interview_ids). Keeps the candidate's slot when another qualified evaluator is free.",
                               schema=_schema({"evaluator_id": INT, "interview_ids": INTS})),
    "compare_evaluations": dict(fn=t_compare, mutating=False, roles=("hr", "manager"),
                                desc="Compare manager vs evaluator assessments of one application: criteria table, divergences, points to verify.",
                                schema=_schema({"application_id": INT}, ["application_id"])),
    "shortlist": dict(fn=w_shortlist, mutating=True, roles=("recruiter",),
                      desc="PROPOSE shortlisting applications (user must confirm).",
                      schema=_schema({"application_ids": INTS, "comment": STR}, ["application_ids"])),
    "reject": dict(fn=w_reject, mutating=True, roles=("recruiter",),
                   desc="PROPOSE rejecting one application. reason is mandatory (user must confirm).",
                   schema=_schema({"application_id": INT, "reason": STR}, ["application_id", "reason"])),
    "schedule_interviews": dict(fn=w_schedule, mutating=True, roles=("internal_evaluator",),
                                desc="PROPOSE the computed schedule for a posting's shortlisted candidates (user must confirm). On confirmation, interview questions are generated for each evaluator.",
                                schema=_schema({"posting_id": INT, "application_ids": INTS}, ["posting_id"])),
    "reschedule_interviews": dict(fn=w_reschedule, mutating=True, roles=("internal_evaluator",),
                                  desc="PROPOSE reassigning/rescheduling the interviews of an evaluator who withdrew (user must confirm).",
                                  schema=_schema({"evaluator_id": INT, "interview_ids": INTS})),
    "withdraw_from_interviews": dict(fn=w_withdraw, mutating=True, roles=("external_evaluator",),
                                     desc="PROPOSE withdrawing from your upcoming interviews (all, by posting_id, or by interview_ids). reason mandatory.",
                                     schema=_schema({"interview_ids": INTS, "posting_id": INT, "reason": STR}, ["reason"])),
}


def tools_for(role: str) -> list[dict]:
    return [{"name": n, "description": t["desc"], "input_schema": t["schema"]} for n, t in TOOLS.items() if role in t["roles"]]


def run_tool(s: Session, u: User, name: str, args: dict) -> dict:
    t = TOOLS.get(name)
    if not t or u.role not in t["roles"]:
        return {"error": f"Tool '{name}' is not available for role {u.role}"}
    try:
        result = t["fn"](s, u, args or {})
    except ApiError as e:
        s.rollback()
        result = {"error": e.detail}
    except (KeyError, ValueError, TypeError) as e:
        s.rollback()
        result = {"error": f"Bad arguments: {e}"}
    log(s, u, f"ai.tool.{name}", "ai", u.id, {"args": args, "error": result.get("error"),
                                              "proposal_id": result.get("proposal_id")}, via="ai")
    s.commit()
    return result


# ---------------- confirmation (the only AI write path) ----------------
def generate_questions(s: Session, iv: Interview) -> list[str]:
    a = s.get(Application, iv.application_id)
    p = current_posting(s, a.posting_id)
    if llm.available():
        try:
            out = llm.forced_tool(
                "You prepare interview questions for an operational evaluator. Focus on the skills to assess and on the "
                "candidate's reasoning, not only final answers. Base resume-specific questions only on the resume text given.",
                f"Posting: {p.title}\nSkills to assess: {', '.join(iv.skills)}\nInterview kind: {iv.kind}\n\nResume:\n{a.resume_text[:4000]}",
                "submit_questions", _schema({"questions": STRS}, ["questions"]), max_tokens=1200)
            qs = [q.strip() for q in out.get("questions", []) if q.strip()]
            if qs:
                return qs[:8]
        except Exception:
            pass
    qs = []
    for sk in iv.skills or []:
        qs.append(f"[{sk}] Walk me through a real project where you used {sk}: the problem, your approach, the result.")
        qs.append(f"[{sk}] Explain your reasoning on a {sk} decision you would make differently today, and why.")
    qs.append("What did you learn in your last role that you could apply at Doxa in the first 3 months?")
    return qs


def confirm(s: Session, u: User, proposal_id: int) -> dict:
    p = s.get(Proposal, proposal_id)
    if not p or p.user_id != u.id:
        raise ApiError(404, "Proposal not found", "not_found")
    if p.status != "PENDING":
        raise ApiError(409, f"Proposal already {p.status.lower()}", "invalid_transition")
    results = []
    for item in p.items:
        try:
            if p.kind in ("shortlist", "reject"):
                app = get_entity(s, "application", item["application_id"])
                payload = {"comment": item.get("comment", "")} if p.kind == "shortlist" else {"reject_reason": item["reject_reason"]}
                advance(s, "application", app, p.kind, u, payload, via="ai")
                results.append({"ok": True, "application_id": app.id})
            elif p.kind == "schedule":
                iv = create_interview(s, u, item["application_id"], item["evaluator_id"], item["slot_start"],
                                      item["slot_end"], item.get("kind", "technical"), item.get("skills"), via="ai")
                iv.questions = generate_questions(s, iv)
                s.add(iv)
                log(s, u, "interview.questions_generated", "interview", iv.id, {"count": len(iv.questions)},
                    request_id_of(s, "interview", iv), via="ai")
                s.commit()
                results.append({"ok": True, "interview_id": iv.id})
            elif p.kind == "reschedule":
                iv = get_entity(s, "interview", item["interview_id"])
                iv = advance(s, "interview", iv, "reschedule", u, {"slot_start": item["slot_start"], "slot_end": item["slot_end"],
                                                                   "evaluator_id": item["evaluator_id"]}, via="ai")
                if not iv.questions:
                    iv.questions = generate_questions(s, iv)
                    s.add(iv)
                    s.commit()
                results.append({"ok": True, "interview_id": iv.id})
            elif p.kind == "withdraw":
                iv = get_entity(s, "interview", item["interview_id"])
                advance(s, "interview", iv, "withdraw", u, {"reason": item["reason"]}, via="ai")
                results.append({"ok": True, "interview_id": iv.id})
        except ApiError as e:
            s.rollback()
            results.append({"ok": False, "error": e.detail, **{k: v for k, v in item.items() if k.endswith("_id")}})
    p = s.get(Proposal, proposal_id)
    p.status = "CONFIRMED" if any(r["ok"] for r in results) else "FAILED"
    p.result = {"results": results}
    s.add(p)
    log(s, u, "ai.proposal.confirm", "proposal", p.id, {"kind": p.kind, "ok": sum(r["ok"] for r in results),
                                                        "failed": sum(not r["ok"] for r in results)}, via="ai")
    s.commit()
    return {"proposal_id": p.id, "status": p.status, "results": results}


def cancel(s: Session, u: User, proposal_id: int) -> dict:
    p = s.get(Proposal, proposal_id)
    if not p or p.user_id != u.id:
        raise ApiError(404, "Proposal not found", "not_found")
    if p.status != "PENDING":
        raise ApiError(409, f"Proposal already {p.status.lower()}", "invalid_transition")
    p.status = "CANCELLED"
    s.add(p)
    log(s, u, "ai.proposal.cancel", "proposal", p.id, {"kind": p.kind}, via="ai")
    s.commit()
    return {"proposal_id": p.id, "status": p.status}
